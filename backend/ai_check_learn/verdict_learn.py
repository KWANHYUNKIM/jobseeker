"""서류 판정 자율 학습 — 독립 AI 채점자의 등급으로 판정 보정 모델을 회차마다 다시 배운다(사람 개입 없음).

한 회차(automation.loops 'verdict-learn'):
  1. claude -p(채점자)가 verdict_todo.jsonl 의 쌍을 회사 웹 조사와 함께 판정해 verdict_ai.jsonl 에 붙인다.
     채점자는 판정을 만드는 쪽(규칙 + 로컬 qwen3)과 다른 모델이고, 지금 판정을 보지 않는다.
  2. 러너 뒤처리가 `python -m ai_check_learn.verdict_learn cycle` 을 부른다:
     jury   다른 계열 채점자(codex — GPT)가 high·mid 와 확신 낮은 라벨을 한 번 더 본다. 둘이 갈리면 학습에서 뺀다
            (배심원제, Verga 2024 PoLL). 재채점 측정(2026-12-16, 30쌍): low 는 세 채점자 만장일치 11/11,
            high 6/11, mid 2/8 — 그래서 low 는 한 명으로 충분하고 나머지만 두 명이 본다.
     train  라벨이 붙은 쌍의 판정 특징값(규칙 등급·점수·필수 근거 비율·사유 코드·연차 차이 …)으로 소프트맥스 회귀를
            배운다. 시험은 학습에 안 쓴 공고에서만(공고 단위로 가른다 — 같은 공고가 양쪽에 있으면 외운다).
            시험 쌍이 MIN_TEST 이상이고, 규칙 판정 대비 일치율 개선 폭의 95% 부트스트랩 하한이 0 보다 크고,
            지금 쓰는 모델보다 나을 때만 verdict_model.json 을 바꾼다.
            학습 전에 교차 검증 확률로 '의심 라벨'을 찾아 뺀다(Confident Learning, Northcutt 2021 — 지우지 않고 기록).
     sample 새 쌍 BATCH 개를 verdict_pool.jsonl 에 더하고, 판정을 가린 재료를 verdict_todo.jsonl 로 쓴다.
            무작위가 아니라 실패가 있을 법한 곳부터(Tesla 데이터 엔진·능동 학습): 반은 모델과 규칙이 어긋나거나
            모델이 헷갈리는 쌍, 3할은 경계(mid) 후보, 나머지는 무작위(분포가 한쪽으로 쏠리지 않게).

  python -m ai_check_learn.verdict_learn status
  python -m ai_check_learn.verdict_learn sample [n]
  python -m ai_check_learn.verdict_learn jury [n]
  python -m ai_check_learn.verdict_learn train
  python -m ai_check_learn.verdict_learn cycle

기록: var/ai_check_learn/verdict_rounds.jsonl(회차마다 한 줄). 모델은 아직 회원 화면에 쓰지 않는다(그림자 판정).
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import random
import sys

import numpy as np

from . import verdict_gold as VG
from .data import OUT

BANDS = VG.BANDS
TODO = OUT / "verdict_todo.jsonl"
MODEL = OUT / "verdict_model.json"
JURY = OUT / "verdict_jury.jsonl"         # 둘째 채점자 등급 {key, band, reasons, judge, at}
JURY_LIMIT = 6                                   # 웹 검색까지 하므로 회차당 수를 줄였다(러너 뒤처리 15분 안)
JURY_CONF = 0.6
CAND = OUT / "verdict_candidate.json"     # 마지막에 배운 후보(채택 여부와 상관없이) — 표본을 고를 때 쓴다
ROUNDS = OUT / "verdict_rounds.jsonl"
BATCH = 12
MIN_TEST = 30
BOOT = 2000
SEED = 20261216
L2 = 0.3
FOLDS = 5
MAX_PRUNE = 0.1          # 쌍이 수십 개라 교차 검증 확률 자체가 흔들린다 — 가장 의심스러운 10% 까지만 뺀다
CODES = ("enroll", "years", "cond", "domain", "edge", "role", "req", "thin", "pref", "few", "stacks", "over", "prose",
         "senior", "nonum", "strong", "course")


def is_test(r: dict) -> bool:
    """공고 단위로 시험/학습을 가른다 — 3분의 1이 시험."""
    return int(hashlib.md5(r["job_key"].encode()).hexdigest()[:8], 16) % 3 == 0


def featurize(row: dict, v: dict, p: dict) -> dict[str, float]:
    req = v.get("required") or {}
    n = req.get("total") or 0
    codes = {r["code"] for r in v.get("reasons") or []}
    knock = any(r["kind"] == "knockout" for r in v.get("reasons") or [])
    years, cmin = p.get("years"), row.get("career_min")
    f = {"bias": 1.0, **{f"rule_{b}": float(v["band"] == b) for b in (*BANDS, "none")},
         "score": (v.get("score") or 0) / 100, "has_score": float(v.get("score") is not None),
         "req_n": min(n, 10) / 10, "req_met": (req.get("met") or 0) / n if n else 0.0,
         "req_thin": (req.get("thin") or 0) / n if n else 0.0, "req_weak": (req.get("weak") or 0) / n if n else 0.0,
         "knockout": float(knock), "role_match": float((v.get("roles") or {}).get("match") is True),
         "role_mismatch": float((v.get("roles") or {}).get("match") is False),
         "years": min(years or 0, 15) / 15, "years_unknown": float(years is None),
         "entry_ok": float(row.get("accepts_entry") is True),
         "gap": max(-5, min(5, cmin - years)) / 5 if cmin is not None and years is not None else 0.0,
         "gap_unknown": float(cmin is None or years is None)}
    f.update({f"code_{c}": float(c in codes) for c in CODES})
    return f


def labels() -> tuple[dict[str, str], list[str]]:
    """학습에 쓸 등급 — 둘째 채점자가 본 쌍은 둘이 같을 때만. (등급, 갈린 쌍)"""
    ai, jury = VG._bands(VG.AI), VG._bands(JURY)
    disputed = [k for k, b in ai.items() if k in jury and jury[k] != b]
    return {k: b for k, b in ai.items() if k not in disputed}, disputed


JURY_PROMPT = (
    "You are an independent senior tech recruiter acting as a second juror for a Korean job site. Each JSON line below "
    "is {key, resume, job}. For each, decide whether this resume passes DOCUMENT SCREENING for this posting: "
    "high = likely passes, mid = genuinely borderline, low = likely rejected (missing a hard requirement such as years "
    "stated in the posting text, must-have stack/domain, degree, entry not allowed, or a role mismatch usually means "
    "low; a training course recruiting students is low). Before judging, look the company up briefly on the web (1-2 "
    "searches: careers page, what it builds, size) so you judge like that company's hiring team. Never put resume "
    "content into searches. Answer with ONLY JSON lines, one per input in the same order, nothing else: "
    '{"key": <same>, "band": "high"|"mid"|"low", "reasons": [up to 3 short Korean strings]}\n\n')


def jury(limit: int = JURY_LIMIT) -> int:
    """둘째 채점. 채점자는 우리 판정을 보지 않고(재료는 packets 와 같다), 읽기 전용·일회성 세션으로 돈다.
    codex 가 없거나 실패하면 0 — 첫 채점만으로 학습은 계속된다."""
    import shutil
    import subprocess
    import tempfile
    from pathlib import Path
    exe = shutil.which("codex")
    if not exe or not VG.AI.exists():
        return 0
    first = [json.loads(ln) for ln in VG.AI.read_text("utf-8").splitlines() if ln.strip()]
    done = VG._bands(JURY)
    targets = list(dict.fromkeys(o["key"] for o in first if o["key"] not in done
                                 and (o.get("band") != "low" or (o.get("confidence") or 1) < JURY_CONF)))[:limit]
    if not targets:
        return 0
    with tempfile.TemporaryDirectory() as d:
        pk, out = Path(d) / "pairs.jsonl", Path(d) / "out.txt"
        VG.packets(set(targets), pk)
        subprocess.run([exe, "--search", "exec", "--skip-git-repo-check", "--ephemeral", "-s", "read-only", "-C", d, "-o", str(out), "-"],
                       input=JURY_PROMPT + pk.read_text("utf-8"), capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=420, check=False)   # 러너 뒤처리 제한(15분) 안에 학습·표본까지
        text = out.read_text("utf-8") if out.exists() else ""
    now = dt.datetime.now().isoformat(timespec="seconds")
    n = 0
    with JURY.open("a", encoding="utf-8") as f:
        for ln in text.splitlines():
            try:
                o = json.loads(ln.strip())
            except ValueError:
                continue
            if isinstance(o, dict) and o.get("key") in targets and o.get("band") in BANDS:
                f.write(json.dumps({"key": o["key"], "band": o["band"], "reasons": (o.get("reasons") or [])[:3],
                                    "judge": "codex+web", "at": now}, ensure_ascii=False) + "\n")
                n += 1
    return n


def _examples() -> list[dict]:
    """학습에 쓸 등급이 있는 쌍 → 특징값. 공고가 내려가 판정을 못 하면 뺀다."""
    ai = labels()[0]
    resumes = VG._resume_map()
    out = []
    for r in VG.rows():
        k = VG.key(r)
        if k not in ai or r["resume"] not in resumes:
            continue
        secs, prefs = resumes[r["resume"]]
        site, _, pid = r["job_key"].partition("-")
        got = VG._judge(secs, prefs, site, pid)
        if not got:
            continue
        row, v, _, p = got
        out.append({"key": k, "y": BANDS.index(ai[k]), "rule": v["band"], "test": is_test(r), "f": featurize(row, v, p)})
    return out


def _matrix(ex: list[dict], names: list[str]) -> np.ndarray:
    return np.array([[e["f"][n] for n in names] for e in ex], dtype=float)


def fit(x: np.ndarray, y: np.ndarray, steps: int = 3000, lr: float = 0.3) -> np.ndarray:
    """다항 로지스틱 회귀(소프트맥스) — 경사 하강 + L2. 쌍이 수십 개라 강하게 묶는다."""
    w = np.zeros((x.shape[1], len(BANDS)))
    onehot = np.eye(len(BANDS))[y]
    for _ in range(steps):
        z = x @ w
        z -= z.max(axis=1, keepdims=True)
        prob = np.exp(z)
        prob /= prob.sum(axis=1, keepdims=True)
        grad = x.T @ (prob - onehot) / len(x) + L2 * w / len(x)
        w -= lr * grad
    return w


def predict(w: np.ndarray, x: np.ndarray) -> np.ndarray:
    return (x @ w).argmax(axis=1)


def suspects(x: np.ndarray, y: np.ndarray) -> np.ndarray:
    """Confident Learning — 교차 검증 확률로, 단 라벨의 확률이 그 등급의 평균 자기 확신도보다 낮고 다른 등급이
    그 등급의 문턱을 넘는 쌍. 반환은 의심 여부 불 배열."""
    prob = np.zeros((len(y), len(BANDS)))
    folds = np.arange(len(y)) % FOLDS
    for k in range(FOLDS):
        tr = folds != k
        if len(set(y[tr])) < 2:
            return np.zeros(len(y), dtype=bool)
        z = x[~tr] @ fit(x[tr], y[tr], steps=1500)
        z -= z.max(axis=1, keepdims=True)
        prob[~tr] = np.exp(z) / np.exp(z).sum(axis=1, keepdims=True)
    thr = np.array([prob[y == j, j].mean() if (y == j).any() else 1.0 for j in range(len(BANDS))])
    own = prob[np.arange(len(y)), y]
    other = (prob >= thr) & (np.arange(len(BANDS)) != y[:, None])
    flagged = (own < thr[y]) & other.any(axis=1)
    keep = np.argsort(own - thr[y])[:int(len(y) * MAX_PRUNE)]           # 자기 문턱에서 가장 멀리 떨어진 것부터
    out = np.zeros(len(y), dtype=bool)
    out[keep] = flagged[keep]
    return out


def mid_recall(pred: np.ndarray, y: np.ndarray) -> float | None:
    m = y == BANDS.index("mid")
    return float((pred[m] == y[m]).mean()) if m.any() else None


def gain_ci(model_ok: np.ndarray, rule_ok: np.ndarray) -> tuple[float, float, float]:
    """규칙 대비 일치율 개선 폭과 95% 부트스트랩 구간(같은 쌍끼리 짝지어 다시 뽑는다)."""
    d = model_ok.astype(float) - rule_ok.astype(float)
    rng = np.random.default_rng(SEED)
    boots = d[rng.integers(0, len(d), (BOOT, len(d)))].mean(axis=1)
    return float(d.mean()), float(np.percentile(boots, 2.5)), float(np.percentile(boots, 97.5))


def active() -> dict | None:
    return json.loads(MODEL.read_text("utf-8")) if MODEL.exists() else None


def train() -> dict:
    ex = _examples()
    tr, te = [e for e in ex if not e["test"]], [e for e in ex if e["test"]]
    jury_n, disputed = len(VG._bands(JURY)), labels()[1]
    rec: dict = {"at": dt.datetime.now().isoformat(timespec="seconds"), "labeled": len(ex), "train": len(tr),
                 "test": len(te), "promote": False, "jury": jury_n, "disputed": len(disputed),
                 "jury_agree": round(1 - len(disputed) / jury_n, 3) if jury_n else None}
    names = sorted(ex[0]["f"]) if ex else []
    if len(tr) < 10 or not te or len({e["y"] for e in tr}) < 2:
        rec["reason"] = "라벨이 아직 적다"
        return _record(rec)
    x, y = _matrix(tr, names), np.array([e["y"] for e in tr])
    bad = suspects(x, y) if len(tr) >= 20 else np.zeros(len(tr), dtype=bool)
    rec["suspects"] = [tr[i]["key"] for i in np.flatnonzero(bad)]
    w = fit(x[~bad], y[~bad])
    CAND.write_text(json.dumps({"names": names, "w": w.tolist(), "trained_at": rec["at"]}), "utf-8")
    xt, yt = _matrix(te, names), np.array([e["y"] for e in te])
    pred = predict(w, xt)
    model_ok = pred == yt
    rule_ok = np.array([e["rule"] == BANDS[e["y"]] for e in te])
    rule_pred = np.array([BANDS.index(e["rule"]) if e["rule"] in BANDS else -1 for e in te])
    gain, lo, hi = gain_ci(model_ok, rule_ok)
    rec.update(mid_recall_model=mid_recall(pred, yt), mid_recall_rule=mid_recall(rule_pred, yt))
    rec.update(acc_rule=round(float(rule_ok.mean()), 3), acc_model=round(float(model_ok.mean()), 3),
               gain=round(gain, 3), gain_ci=[round(lo, 3), round(hi, 3)],
               confusion={BANDS[i]: {BANDS[j]: int(((yt == i) & (predict(w, xt) == j)).sum()) for j in range(3)}
                          for i in range(3)})
    cur = active()
    if cur and cur["names"] == names:                                     # 지금 모델도 같은 시험 쌍으로 다시 잰다
        rec["acc_active"] = round(float((predict(np.array(cur["w"]), xt) == yt).mean()), 3)
    if len(te) < MIN_TEST:
        rec["reason"] = f"시험 쌍 {len(te)}/{MIN_TEST}"
    elif lo <= 0:
        rec["reason"] = "규칙 대비 개선 폭 95% 구간이 0 을 포함"
    elif rec.get("acc_active") is not None and rec["acc_model"] <= rec["acc_active"]:
        rec["reason"] = "지금 모델보다 낫지 않다"
    elif rec["mid_recall_rule"] is not None and (rec["mid_recall_model"] or 0) < rec["mid_recall_rule"]:
        rec["reason"] = "경계(mid) 재현율이 규칙보다 나쁘다"
    else:
        rec["promote"] = True
        MODEL.write_text(json.dumps({"names": names, "w": w.tolist(), "trained_at": rec["at"], "train": len(tr),
                                     "test": len(te), "acc_rule": rec["acc_rule"], "acc_model": rec["acc_model"],
                                     "gain_ci": rec["gain_ci"]}, ensure_ascii=False), "utf-8")
    return _record(rec)


def _record(rec: dict) -> dict:
    with ROUNDS.open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return rec


def _probs(w: np.ndarray, f: dict, names: list[str]) -> np.ndarray:
    z = np.array([f[n] for n in names]) @ w
    z = np.exp(z - z.max())
    return z / z.sum()


def pick(cands: list[dict], n: int, model: dict | None, rng: random.Random) -> list[dict]:
    """후보에서 n 개 — 반은 모델·규칙 불일치와 높은 엔트로피, 3할은 경계(mid) 후보, 나머지 무작위. 모델이 없으면 무작위."""
    if not model:
        return rng.sample(cands, min(n, len(cands)))
    names, w = model["names"], np.array(model["w"])
    for c in cands:
        p = _probs(w, c["f"], names)
        c["entropy"] = float(-(p * np.log(p + 1e-9)).sum())
        c["disagree"] = BANDS[int(p.argmax())] != c["row"]["model_band"]
        c["p_mid"] = float(p[BANDS.index("mid")])
    out: list[dict] = []

    def take(pool: list[dict], k: int) -> None:
        for c in pool:
            if len(out) >= k:
                break
            if c not in out:
                out.append(c)
    take(sorted(cands, key=lambda c: (not c["disagree"], -c["entropy"])), round(n * 0.5))
    take(sorted(cands, key=lambda c: -max(c["p_mid"], float(c["row"]["model_band"] == "mid"))), round(n * 0.8))
    rest = [c for c in cands if c not in out]
    take(rng.sample(rest, len(rest)), n)
    return out


def sample(n: int = BATCH) -> int:
    """새 쌍 n 개 — 이력서마다 같은 직군 공고를 기술이 겹치는 순으로 훑어 후보를 모으고(시드는 회차마다
    바꾼다), pick 으로 고른다. 교육과정 공고와 이미 있는 쌍은 뺀다. 판정을 가린 재료는 TODO 로."""
    from app.db.session import fetch_all
    from app.features.resume_fit import repository as fit_repo
    from app.features.resume_fit import service as fit_service
    from app.features.resume_gap.screen import is_course, resume_roles
    have = {VG.key(r) for r in VG.rows()}
    seed = dt.datetime.now().strftime("%Y%m%d%H%M")
    cands: list[dict] = []
    for key, secs, prefs in VG._resumes():
        prof = fit_service.build_profile(secs, prefs, fit_repo.stack_vocab())
        roles = resume_roles(prof) or ["백엔드"]
        mine = [s.lower() for s in prof["stacks"]]
        rsum = f"{'·'.join(roles)} · 경력 {prof['years'] if prof['years'] is not None else '?'}년 · {', '.join(prof['stacks'][:6])}"
        found = fetch_all(VG._JOBS.format(op="="), (roles[0], mine, f"{seed}{key}", 60))
        random.Random(f"{seed}{key}").shuffle(found)
        mine_n = 0
        for j in found:
            jk = f"{j['site']}-{j['pid']}"
            if f"{key}|{jk}" in have:
                continue
            got = VG._judge(secs, prefs, j["site"], j["pid"])
            if not got or is_course(got[0]["title"], got[0]["company_name"]):
                continue
            row, v, lines, p = got
            req = [it["text"] for it in lines if it["kind"] == "required"][:3]
            cands.append({"f": featurize(row, v, p), "row": {
                "resume": key, "resume_summary": rsum, "job_key": jk, "company": row["company_name"], "title": row["title"],
                "roles": "·".join(row.get("roles") or []), "posting_summary": " / ".join(req)[:240],
                "model_band": v["band"], "model_reasons": " / ".join(r["text"] for r in v["reasons"]),
                "human_band": "", "note": "", "pair": f"p{seed}-{key}-{jk}"}})
            mine_n += 1
            if mine_n >= 15:
                break
    model = json.loads(CAND.read_text("utf-8")) if CAND.exists() else active()
    picked = [c["row"] for c in pick(cands, n, model, random.Random(seed))]
    with VG.POOL.open("a", encoding="utf-8") as f:
        for r in picked:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    write_todo()
    return len(picked)


def write_todo() -> int:
    """AI 등급이 아직 없는 쌍의 재료 — 채점자가 이 파일만 읽는다."""
    ai = VG._bands(VG.AI)
    keys = {VG.key(r) for r in VG.rows() if VG.key(r) not in ai}
    return VG.packets(keys, TODO)


def status() -> dict:
    ai = VG._bands(VG.AI)
    rows = VG.rows()
    last = ROUNDS.read_text("utf-8").splitlines()[-1] if ROUNDS.exists() and ROUNDS.read_text("utf-8").strip() else None
    return {"pairs": len(rows), "labeled": sum(VG.key(r) in ai for r in rows),
            "todo": sum(1 for ln in TODO.read_text("utf-8").splitlines() if ln.strip()) if TODO.exists() else 0,
            "active": {k: v for k, v in (active() or {}).items() if k != "w"} or None,
            "last_round": json.loads(last) if last else None}


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    if cmd == "sample":
        print("sampled", sample(int(sys.argv[2]) if len(sys.argv) > 2 else BATCH), "→", TODO)
    elif cmd == "train":
        print(json.dumps(train(), ensure_ascii=False))
    elif cmd == "jury":
        print("jury", jury(int(sys.argv[2]) if len(sys.argv) > 2 else JURY_LIMIT), "→", JURY)
    elif cmd == "cycle":
        print("jury", jury())
        rec = train()
        print(json.dumps(rec, ensure_ascii=False))
        print("sampled", sample(), "todo", write_todo())
    else:
        print(json.dumps(status(), ensure_ascii=False, indent=1))
