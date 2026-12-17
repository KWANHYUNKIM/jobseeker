"""AI 글 검사 문턱 보정 — 사람 글과 AI 글을 로컬에서 모아 지표마다 문턱을 고르고 `aicheck_thresholds.json` 을 쓴다.

    python -m app.features.resume_review.aicheck_calibrate --dry-run            # 모델·파일 쓰기 없이 사람 쪽 개수만
    python -m app.features.resume_review.aicheck_calibrate --limit 200          # 문단 200개로 생성 → 보정 → 파일
    python -m app.features.resume_review.aicheck_calibrate --no-generate        # 캐시에 있는 AI 글만으로 보정

데이터.
  사람: 정본 DB 의 취업 후기 원문(career_post.body, career_story.is_story) — 글쓴이가 손으로 쓴 한국어 경험담.
        ChatGPT 공개(2022-11-30) **전에 올라온 글만** 쓴다(그 뒤의 글은 사람 글이라고 장담할 수 없다).
        문단(빈 줄) → 이력서 길이의 덩어리(문장 MIN_SENTENCES~16개)로 자른다.
  AI:   같은 덩어리를 로컬 qwen3:14b(Ollama, resume_review/llm.py 의 클라이언트)에 두 가지로 맡긴다 —
        rewrite(같은 사실로 이력서 문장으로 다시 쓰기)와 generate(회사·직무·연도만 주고 이력서 경력 기술 쓰기).
        바깥 모델로 넘어가지 않는다(Ollama 가 없으면 생성을 건너뛴다).
  캐시: catch_capture/var/aicheck/ — 사람 덩어리·AI 글·지표 값. **저장소 밖, 공개하지 않는다**(남의 글이다).
        AI 글은 (원문 덩어리 해시, 방식, 모델 digest) 열쇠로 한 번만 만든다.

보정.
  글 묶음(원문 글 하나에서 나온 사람·AI 덩어리)을 단위로 반을 나눈다(같은 사실의 재작성이 양쪽에 새지 않게).
  학습 반에서 지표마다 방향(AUROC 가 0.5 아래면 뒤집는다)과 균형 정확도(balanced accuracy)가 가장 높은 문턱을 고르고,
  시험 반에서 AUROC·균형 정확도를 잰다. 시험 AUROC 가 USE_MIN_AUROC 밑인 지표는 수준 계산에서 뺀다(use=false).
  수준(level): 문턱을 넘은 지표 수 — mid_at = 균형 정확도 최대, high_at = AI 쪽 정밀도가 HIGH_PRECISION 이상인 가장 작은 수.
파일에는 숫자만 쓴다(데이터 크기·날짜·모델 digest·지표별 AUROC). 글은 들어가지 않는다.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import random
import re
import sys
from collections.abc import Callable, Iterable
from pathlib import Path

from app.features.resume_review import aicheck

REPO = Path(__file__).resolve().parents[4]
CACHE = REPO / "catch_capture" / "var" / "aicheck"
CUTOFF = dt.date(2022, 11, 30)          # ChatGPT 공개일 — 이 전에 올라온 후기만 사람 글로 쓴다
CHUNK_MAX_SENTENCES = 16
USE_MIN_AUROC = 0.6
HIGH_PRECISION = 0.9
SEED = 20261209


# ── 점수 매기기(순수 함수 — 테스트가 합성 숫자로 본다) ─────────────────────

def auroc(pos: list[float], neg: list[float]) -> float | None:
    """AI(pos) 값이 사람(neg) 값보다 클 확률(Mann–Whitney U, 같으면 반). 한쪽이 비면 None."""
    if not pos or not neg:
        return None
    allv = sorted([(v, 1) for v in pos] + [(v, 0) for v in neg])
    ranks: list[float] = [0.0] * len(allv)
    i = 0
    while i < len(allv):
        j = i
        while j + 1 < len(allv) and allv[j + 1][0] == allv[i][0]:
            j += 1
        r = (i + j) / 2 + 1
        for k in range(i, j + 1):
            ranks[k] = r
        i = j + 1
    rpos = sum(r for r, (_, lab) in zip(ranks, allv) if lab == 1)
    u = rpos - len(pos) * (len(pos) + 1) / 2
    return u / (len(pos) * len(neg))


def balanced_accuracy(pos: list[float], neg: list[float], thr: float, direction: str) -> float:
    tpr = sum(aicheck.hit(v, thr, direction) for v in pos) / len(pos)
    tnr = sum(not aicheck.hit(v, thr, direction) for v in neg) / len(neg)
    return (tpr + tnr) / 2


def orient(pos: list[float], neg: list[float], default: str = "ge") -> str:
    a = auroc(pos, neg)
    if a is None or a == 0.5:
        return default
    return "ge" if a > 0.5 else "le"


def best_threshold(pos: list[float], neg: list[float], direction: str) -> tuple[float, float]:
    """균형 정확도가 가장 높은 문턱(후보 = 관측값들). 같으면 가운데 쪽 값(작은 쪽)."""
    best = (float("nan"), -1.0)
    for t in sorted(set(pos) | set(neg)):
        ba = balanced_accuracy(pos, neg, t, direction)
        if ba > best[1] + 1e-12:
            best = (t, ba)
    return best


def level_cuts(pos_hits: list[int], neg_hits: list[int], k: int) -> dict:
    """문턱을 넘은 지표 수로 mid·high 자르기."""
    mid, mid_ba = 1, -1.0
    for t in range(1, k + 1):
        ba = balanced_accuracy(pos_hits, neg_hits, t, "ge")
        if ba > mid_ba + 1e-12:
            mid, mid_ba = t, ba
    high = k
    for t in range(mid, k + 1):
        tp = sum(h >= t for h in pos_hits)
        fp = sum(h >= t for h in neg_hits)
        if tp and tp / (tp + fp) >= HIGH_PRECISION:
            high = t
            break
    return {"mid_at": mid, "high_at": max(mid, high), "balanced_accuracy": round(mid_ba, 4)}


def split_groups(rows: list[dict], seed: int = SEED) -> tuple[list[dict], list[dict]]:
    """원문 글(group) 단위로 반을 나눈다 — 같은 사실의 사람·AI 덩어리가 학습·시험에 갈라 들어가지 않게."""
    groups = sorted({r["group"] for r in rows})
    random.Random(seed).shuffle(groups)
    test = set(groups[: len(groups) // 2])
    return [r for r in rows if r["group"] not in test], [r for r in rows if r["group"] in test]


def calibrate(rows: list[dict]) -> dict:
    """rows = [{group, label(1=AI, 0=사람), values: {지표 id: 값}}] → 문턱 파일 내용(숫자만)."""
    rows = [r for r in rows if r["values"].get("n_sentences", 0) >= aicheck.MIN_SENTENCES]
    train, test = split_groups(rows)
    if not (any(r["label"] for r in train) and any(not r["label"] for r in train)
            and any(r["label"] for r in test) and any(not r["label"] for r in test)):
        raise ValueError("사람·AI 글이 학습·시험 양쪽에 다 있어야 한다")

    def col(rs: Iterable[dict], sid: str, lab: int) -> list[float]:
        return [float(r["values"][sid]) for r in rs if r["label"] == lab and sid in r["values"]]

    sigs: dict[str, dict] = {}
    for s in aicheck.SIGNALS:
        p, n = col(train, s.id, 1), col(train, s.id, 0)
        if not p or not n:
            continue
        d = orient(p, n, s.direction)
        thr, ba = best_threshold(p, n, d)
        tp, tn = col(test, s.id, 1), col(test, s.id, 0)
        a = auroc(tp, tn)
        a_dir = None if a is None else (a if d == "ge" else 1 - a)
        sigs[s.id] = {"threshold": round(thr, 4), "direction": d, "use": bool(a_dir and a_dir >= USE_MIN_AUROC),
                      "auroc": None if a_dir is None else round(a_dir, 4),
                      "balanced_accuracy": round(balanced_accuracy(tp, tn, thr, d), 4) if tp and tn else None,
                      "train_balanced_accuracy": round(ba, 4)}

    def hits(r: dict) -> int:
        return sum(1 for sid, c in sigs.items() if c["use"] and sid in r["values"]
                   and aicheck.hit(float(r["values"][sid]), c["threshold"], c["direction"]))

    used = sum(c["use"] for c in sigs.values())
    lv = level_cuts([hits(r) for r in train if r["label"]], [hits(r) for r in train if not r["label"]], max(1, used))
    th, tn = [hits(r) for r in test if r["label"]], [hits(r) for r in test if not r["label"]]
    a = auroc([float(x) for x in th], [float(x) for x in tn])
    lv.update(auroc=None if a is None else round(a, 4),
              test_balanced_accuracy=round(balanced_accuracy(th, tn, lv["mid_at"], "ge"), 4))
    return {"signals": sigs, "level": lv,
            "dataset": {"n_docs": len(rows), "n_ai": sum(r["label"] for r in rows),
                        "n_human": sum(not r["label"] for r in rows), "n_train": len(train), "n_test": len(test),
                        "n_groups": len({r["group"] for r in rows})}}


def write_thresholds(result: dict, *, model: str, digest: str | None, path: Path = aicheck.THRESHOLDS_PATH,
                     today: str | None = None) -> Path:
    out = {"version": aicheck.VERSION, "created_at": today or dt.date.today().isoformat(),
           "model": model, "model_digest": digest, **result}
    path.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


# ── 사람 글 ─────────────────────────────────────────────

def chunk(body: str) -> list[str]:
    """후기 본문 → 이력서 길이 덩어리. 빈 줄로 문단을 나누고, 문장을 MIN~MAX 개씩 이어 붙인다."""
    out: list[str] = []
    buf: list[str] = []
    for para in re.split(r"\n\s*\n", body or ""):
        for s, e in aicheck.sentence_spans(para):
            sent = para[s:e]
            if len(sent) < aicheck.SENT_MIN_CHARS or re.search(r"https?://|#\w|@\w", sent):
                continue
            buf.append(sent)
            if len(buf) >= CHUNK_MAX_SENTENCES:
                out.append("\n".join(buf))
                buf = []
        if len(buf) >= aicheck.MIN_SENTENCES:
            out.append("\n".join(buf))
            buf = []
    if len(buf) >= aicheck.MIN_SENTENCES:
        out.append("\n".join(buf))
    return out


def human_posts(limit: int) -> list[dict]:
    """정본 DB 에서 읽기만 한다. ChatGPT 이전 글, 경험담만."""
    from app.db.session import fetch_all
    return fetch_all("SELECT p.id, p.body, s.company, s.role, s.year FROM career_post p "
                     "JOIN career_story s ON s.post_id = p.id "
                     "WHERE s.is_story AND p.posted_on IS NOT NULL AND p.posted_on < %s AND length(p.body) >= 400 "
                     "ORDER BY p.id LIMIT %s", (CUTOFF, limit))


# ── AI 글(로컬 Ollama) ─────────────────────────────────────

SYSTEM = ("너는 한국어 이력서를 쓰는 도우미다. 요청한 이력서 글만 쓴다. 서식 기호(**, #)는 쓰지 않는다. "
          'JSON {"findings": ["문단"]} 으로 답한다 — findings 에는 이력서 글 문단 하나만 넣는다.')
PROMPTS = {
    "rewrite": "아래 글의 사실만으로 개발자 이력서의 경력·프로젝트 기술 문단을 써 줘(문장 10개 안팎).\n\n{text}",
    "generate": "{company} {role} 자리에 {year}년에 들어간 개발자의 이력서 자기소개와 경력 기술 문단을 써 줘(문장 10개 안팎).",
}
SCHEMA = {"type": "object", "properties": {"findings": {"type": "array", "items": {"type": "string"}}},
          "required": ["findings"]}


def _key(*parts: str) -> str:
    return hashlib.sha256("\x1f".join(parts).encode("utf-8")).hexdigest()[:24]


def _read_jsonl(p: Path) -> dict[str, dict]:
    if not p.exists():
        return {}
    out = {}
    for line in p.read_text(encoding="utf-8").splitlines():
        try:
            r = json.loads(line)
            out[r["key"]] = r
        except (ValueError, KeyError):
            continue
    return out


def make_client():                                                  # noqa: ANN201
    from app.core import config
    from app.features.resume_review import llm
    s = config.settings
    return llm.Ollama(s.ollama_url, s.review_model, timeout=s.review_call_timeout_s, num_ctx=s.review_num_ctx,
                      num_predict=s.review_num_predict), s.review_model


def generate(client, items: list[dict], digest: str, cache: Path, log: Callable[[str], None]) -> list[dict]:  # noqa: ANN001
    """없는 것만 만든다. 만든 글은 cache/ai.jsonl 에 덧붙인다(한 건씩 — 끊겨도 이어서)."""
    from app.features.resume_review import llm
    path = cache / "ai.jsonl"
    have = _read_jsonl(path)
    out = []
    for it in items:
        for mode, tpl in PROMPTS.items():
            key = _key(it["key"], mode, digest)
            if key in have:
                out.append(have[key])
                continue
            user = tpl.format(text=it["text"], company=it.get("company") or "IT 회사",
                              role=it.get("role") or "백엔드 개발자", year=it.get("year") or 2021)
            try:
                reply = client.chat(SYSTEM, user, SCHEMA)
            except (llm.ModelDown, llm.ModelTimeout, llm.BadOutput) as e:
                log(f"  건너뜀 {mode} {it['key'][:8]}: {type(e).__name__}")
                if isinstance(e, llm.ModelDown):
                    return out
                continue
            text = "\n".join(x for x in reply.findings if isinstance(x, str)).strip()
            if not text:
                continue
            row = {"key": key, "group": it["group"], "mode": mode, "digest": digest, "text": text}
            with path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
            out.append(row)
    return out


# ── 실행 ────────────────────────────────────────────────

def as_row(group: str, label: int, text: str) -> dict:
    return {"group": group, "label": label, "values": aicheck.signal_values({"career": text})}


def main(argv: list[str] | None = None, *, posts: Callable[[int], list[dict]] = human_posts,
         client_factory=make_client, cache: Path = CACHE, out_path: Path = aicheck.THRESHOLDS_PATH,  # noqa: ANN001
         log: Callable[[str], None] = print) -> int:
    ap = argparse.ArgumentParser(prog="aicheck_calibrate", description=__doc__.split("\n")[0])
    ap.add_argument("--limit", type=int, default=200, help="읽을 후기 글 수(기본 200)")
    ap.add_argument("--dry-run", action="store_true", help="모델을 부르지 않고 파일도 쓰지 않는다 — 개수만")
    ap.add_argument("--no-generate", action="store_true", help="새로 만들지 않고 캐시의 AI 글만 쓴다")
    a = ap.parse_args(argv)

    rows = posts(a.limit)
    items = []
    for p in rows:
        for i, c in enumerate(chunk(p["body"])):
            items.append({"key": _key(p["id"], str(i), c), "group": _key(p["id"]), "text": c,
                          "company": p.get("company"), "role": p.get("role"), "year": p.get("year")})
    log(f"사람 글 {len(rows)}편 → 덩어리 {len(items)}개 (기준일 {CUTOFF} 이전)")
    if a.dry_run:
        log(f"dry-run: AI 글 {len(items) * len(PROMPTS)}개를 만들 예정 — 모델·파일 쓰기 없음")
        return 0
    if not items:
        log("사람 글이 없다 — 끝")
        return 1
    cache.mkdir(parents=True, exist_ok=True)
    client, model = client_factory()
    digest = client.digest() or "unknown"
    if a.no_generate:
        groups = {it["group"] for it in items}
        ai = [r for r in _read_jsonl(cache / "ai.jsonl").values() if r.get("digest") == digest and r["group"] in groups]
    else:
        ai = generate(client, items, digest, cache, log)
    data = [as_row(it["group"], 0, it["text"]) for it in items] + [as_row(r["group"], 1, r["text"]) for r in ai]
    with (cache / "features.jsonl").open("w", encoding="utf-8") as f:     # 숫자만(글 없음)
        for r in data:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    try:
        result = calibrate(data)
    except ValueError as e:
        log(f"보정 못 함: {e}")
        return 1
    path = write_thresholds(result, model=model, digest=digest, path=out_path)
    for sid, c in result["signals"].items():
        log(f"  {sid:22s} 문턱 {c['threshold']:>8} {c['direction']}  AUROC {c['auroc']}  사용 {c['use']}")
    log(f"  수준: {result['level']}")
    log(f"썼다: {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
