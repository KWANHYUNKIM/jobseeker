"""한 회차: 새 줄 라벨 → 다시 학습 → 회사 묶음 시험 → 나을 때만 교체 → 기록.

회사별로 시험 줄을 고정하고 사람 판정만 추가·정정한다. 같은 줄을 다시 뽑아 개선 폭을 잰다.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import random
import threading
from collections import Counter
from pathlib import Path

import numpy as np

from . import teacher
from .data import OUT, load_lines
from .model import TYPES, Model, confusion, features, macro_f1, rule_type

BATCH = 200
MIN_TEST = 300
RESUME_AFTER = 200
SEED_FIRST = 400        # 첫 회차는 종류가 고르게 들어가도록 규칙 종류별로 나눠 뽑는다


def _read_jsonl(p: Path) -> list[dict]:
    if not p.exists():
        return []
    out = []
    for ln in p.read_text("utf-8").splitlines():
        try:
            out.append(json.loads(ln))
        except ValueError:
            pass
    return out


def is_test(company: str) -> bool:
    return int(hashlib.md5(company.encode("utf-8")).hexdigest(), 16) % 5 == 0


def _votes(name: str) -> dict[str, str]:
    return {x["h"]: x["t"] for x in _read_jsonl(OUT / name) if x.get("t") in TYPES}


def agreement() -> dict:
    teacher_votes, human = _votes("labels.jsonl"), _votes("human.jsonl")
    keys = teacher_votes.keys() & human.keys()
    n = len(keys)
    if not n:
        return {"n": 0, "rate": None, "kappa": None, "text": "대기"}
    same = sum(teacher_votes[h] == human[h] for h in keys)
    a = Counter(teacher_votes[h] for h in keys)
    b = Counter(human[h] for h in keys)
    chance = sum(a[t] * b[t] for t in TYPES)
    kappa = (same * n - chance) / (n * n - chance) if chance != n * n else None
    value = f"{kappa:.3f}" if kappa is not None else "산출 불가"
    return {"n": n, "rate": same / n, "kappa": kappa,
            "text": f"{n}줄 · 일치율 {same / n:.1%} · 코헨의 카파 {value}"}


def labels() -> tuple[dict[str, str], set[str]]:
    lab, human = _votes("labels.jsonl"), _votes("human.jsonl")
    lab.update(human)
    return lab, set(human)


def active() -> Model | None:
    meta = OUT / "active.json"
    if not (meta.exists() and (OUT / "active.npz").exists()):
        return None
    return Model.load(OUT / "active.npz", json.loads(meta.read_text("utf-8")))


def evaluation(lines: dict, lab: dict, human: set[str]) -> list[dict]:
    path = OUT / "evalset.jsonl"
    fixed = {r["h"]: r for r in _read_jsonl(path)}
    changes = {h for h in human if h in lines or h in fixed}
    if not fixed:
        changes.update(h for h in lab if h in lines and is_test(lines[h]["company"]))
        if len(changes) < MIN_TEST:
            extra = sorted((h for h in lab if h in lines and h not in changes),
                           key=lambda h: hashlib.md5(lines[h]["company"].encode()).digest())
            changes.update(extra[:MIN_TEST - len(changes)])
    dirty = False
    for h in sorted(changes):
        row = {**(fixed[h] if h in fixed else lines[h]), "t": lab[h], "src": "human" if h in human else "teacher"}
        if fixed.get(h) != row:
            fixed[h] = row
            dirty = True
    if dirty and len(fixed) >= MIN_TEST:
        tmp = path.with_suffix(".tmp")
        tmp.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in fixed.values()), "utf-8")
        tmp.replace(path)
    return list(fixed.values())


def bootstrap(truth: list[str], pred: list[str], reference: list[str] | None = None) -> list[float]:
    """같은 줄 인덱스로 두 예측을 재표집한다. 비교 대상이 없으면 점수 자체의 구간."""
    idx = np.random.default_rng(20261215).integers(len(truth), size=(1000, len(truth)))
    y = np.array([TYPES.index(t) for t in truth])[idx]

    def scores(values: list[str]) -> np.ndarray:
        p = np.array([TYPES.index(t) for t in values])[idx]
        total = np.zeros(len(idx))
        present = np.zeros(len(idx))
        for i in range(len(TYPES)):
            actual, guessed = y == i, p == i
            n = actual.sum(1)
            present += n > 0
            total += 2 * (actual & guessed).sum(1) / np.maximum(1, n + guessed.sum(1))
        return total / present

    result = scores(pred)
    if reference is not None:
        result -= scores(reference)
    return np.quantile(result, [0.025, 0.975]).tolist()


def decide(rep: dict) -> None:
    lo, hi = rep["gain_ci"]
    if rep["f1_candidate"] <= rep["f1_rule"]:
        rep["reason"] = "규칙 기준선을 넘지 못함"
    elif lo <= 0:
        rep["reason"] = f"개선 불확실 ({rep['gain']:+.3f}, 95% 구간 {lo:+.3f} ~ {hi:+.3f})"
    else:
        rep["promote"] = True
        rep["reason"] = "후보 채택"


def pick(lines: dict[str, dict], lab: dict[str, str], model: Model | None, n: int) -> list[dict]:
    rng = random.Random(dt.date.today().toordinal())
    todo = [r for h, r in lines.items() if h not in lab]
    if not todo:
        return []
    if model is None:
        by = {t: [r for r in todo if rule_type(r["text"], r["tech"]) == t] for t in TYPES}
        out = []
        for t in TYPES:
            out += rng.sample(by[t], min(len(by[t]), n // 3))
        return out
    newest = sorted(todo, key=lambda r: r["seen"], reverse=True)[: n * 5]
    half = rng.sample(newest, min(len(newest), n // 2))
    taken = {r["h"] for r in half}
    pool = rng.sample(todo, min(len(todo), 6000))
    pool = [r for r in pool if r["h"] not in taken]
    pool.sort(key=lambda r: model.margin(features(r["text"], r["section"], r["tech"])))   # 헷갈리는 줄부터(능동 학습)
    return half + pool[: n - len(half)]


def teacher_gate(human_count: int) -> dict:
    misses = 0
    baseline = None
    for path in sorted((OUT / "rounds").glob("*.json"), reverse=True):
        rep = json.loads(path.read_text("utf-8"))
        if rep.get("promote"):
            break
        if not rep.get("added") or rep.get("gain_ci") is None:
            continue
        if baseline is None:
            baseline = rep["human"]
        misses += 1
        if misses == 3:
            remaining = max(0, baseline + RESUME_AFTER - human_count)
            reason = (f"3회 연속 미채택으로 선생 라벨 추가 중단 · 새 사람 판정 {remaining}줄 더 모이면 재개"
                      if remaining else "사람 검수 목표 달성 · 선생 라벨 추가 재개")
            return {"paused": bool(remaining), "remaining": remaining, "reason": reason, "resumed": not remaining}
        if rep.get("teacher_gate", {}).get("resumed"):
            break
    return {"paused": False, "remaining": 0, "reason": "선생 라벨 수집 중", "resumed": False}


def run_cycle(batch: int = BATCH, label_new: bool = True) -> dict:
    OUT.mkdir(parents=True, exist_ok=True)
    when = dt.datetime.now().strftime("%Y-%m-%d %H:%M")
    lines = load_lines()
    lab, human = labels()
    if not (OUT / "evalset.jsonl").exists():
        evaluation(lines, lab, human)
    cur = active()
    added = asked = 0
    gate = teacher_gate(len(human))
    if label_new and not gate["paused"]:
        rows = pick(lines, lab, cur, SEED_FIRST if not lab else batch)
        asked = len(rows)
        got = teacher.label(rows)
        dig = teacher.digest()
        with (OUT / "labels.jsonl").open("a", encoding="utf-8") as f:
            for h, t in got.items():
                f.write(json.dumps({"h": h, "t": t, "src": "teacher", "model": teacher.MODEL, "digest": dig,
                                    "at": when}, ensure_ascii=False) + "\n")
        added = len(got)
        lab, human = labels()
    rep_cases = None
    if label_new:
        try:
            from . import cases
            got_posts = cases.collect()
            st = cases.strictness()
            tmp = OUT / "strictness.tmp.json"
            tmp.write_text(json.dumps(st, ensure_ascii=False), "utf-8")
            tmp.replace(OUT / "strictness.json")
            rep_cases = {**got_posts, "posts": st["posts"], "cases": st["cases"], "with_years": st["with_years"],
                         "global": st["global"]}
        except Exception as e:                                         # noqa: BLE001 — 사례 수집이 깨져도 줄 학습은 돈다
            rep_cases = {"error": type(e).__name__}
    known = [(lines[h], t) for h, t in lab.items() if h in lines]
    fixed = evaluation(lines, lab, human)
    held = {r["company"] for r in fixed}
    hashes = {r["h"] for r in fixed}
    train = [(r, t) for r, t in known if r["company"] not in held and r["h"] not in hashes]
    test = [(r, r["t"]) for r in fixed]
    rep: dict = {"when": when, "asked": asked, "added": added, "labeled": len(known), "human": len(human),
                 "train": len(train), "test": len(test), "dist": dict(Counter(t for _, t in known)),
                 "teacher": teacher.MODEL, "teacher_gate": gate, "promote": False, "cases": rep_cases, "agreement": agreement(),
                 "eval_human": len(hashes & human), "ground_truth": "선생(LLM) 라벨, 사람 판정 우선"}
    truth = [t for _, t in test]
    tx = [features(r["text"], r["section"], r["tech"]) for r, _ in test]
    pr = [rule_type(r["text"], r["tech"]) for r, _ in test]
    pa = [cur.predict(f)[0] for f in tx] if cur else pr
    f_r = macro_f1(truth, pr)[0]
    f_a = macro_f1(truth, pa)[0]
    rep.update(f1_rule=f_r, f1_active=f_a if cur else None)
    if gate["paused"] and label_new:
        rep["reason"] = gate["reason"]
        rep.update(per=macro_f1(truth, pa)[1], confusion=confusion(truth, pa))
        return _save(rep, None, cur)
    if len(test) < MIN_TEST or len(train) < 100:
        rep["reason"] = f"시험 줄 {len(test)}/{MIN_TEST}, 학습 줄 {len(train)}/100 — 더 모으는 중"
        return _save(rep, None, cur)
    X = [features(r["text"], r["section"], r["tech"]) for r, _ in train]
    cand = Model.fit(X, [t for _, t in train])
    pc = [cand.predict(f)[0] for f in tx]
    f_c, per_c = macro_f1(truth, pc)
    rep.update(f1_candidate=f_c, per=per_c, confusion=confusion(truth, pc),
               gain=f_c - f_a, gain_ci=bootstrap(truth, pc, pa))
    decide(rep)
    # 전체 줄에 대한 지금 판정 — 우대 칸에 섞인 안내문이 몇 줄인지(점수에서 빠지는 줄)
    use = cand if rep["promote"] else cur
    if use:
        cnt = Counter()
        for r in lines.values():
            cnt[(r["section"], use.predict(features(r["text"], r["section"], r["tech"]))[0])] += r["n"]
        rep["corpus"] = {f"{s}:{t}": v for (s, t), v in cnt.items()}
    return _save(rep, cand if rep["promote"] else None, cur)


def _save(rep: dict, promoted: Model | None, cur: Model | None) -> dict:
    if promoted is not None:
        meta = {k: rep.get(k) for k in ("when", "f1_candidate", "f1_rule", "labeled", "train", "test")}
        promoted.save(OUT / "active.tmp.npz")
        (OUT / "active.tmp.npz").replace(OUT / "active.npz")
    elif cur:
        meta = {**cur.meta, "f1_candidate": rep["f1_active"]}
    if promoted or cur:
        meta.update(test=rep["test"], eval_human=rep["eval_human"], f1_rule=rep["f1_rule"],
                    f1_active=meta["f1_candidate"], evaluated_at=rep["when"])
        tmp = OUT / "active.tmp.json"
        tmp.write_text(json.dumps(meta, ensure_ascii=False), "utf-8")
        tmp.replace(OUT / "active.json")
    rounds = OUT / "rounds"
    rounds.mkdir(exist_ok=True)
    name = rep["when"].replace(":", "").replace(" ", "_") + ".json"
    (rounds / name).write_text(json.dumps(rep, ensure_ascii=False), "utf-8")
    return rep


_lock = threading.Lock()
_stamp: tuple[Path, int] | None = None
_model: Model | None = None


def _cached() -> Model | None:
    global _stamp, _model
    with _lock:
        try:
            stamp = (OUT, (OUT / "active.json").stat().st_mtime_ns)
            if _stamp != stamp:
                _model = active()
                _stamp = stamp
        except (OSError, ValueError, KeyError):
            _stamp = _model = None
        return _model


def model_version() -> str | None:
    model = _cached()
    return model.meta.get("when") if model else None


def kind_of(text: str, section: str = "req", has_tech: bool = False) -> str:
    m = _cached()
    if m is None:
        return rule_type(text, has_tech)
    return m.predict(features(text, section, has_tech))[0]


def classify(text: str, section: str = "req", has_tech: bool = False) -> str:
    return kind_of(text, section, has_tech)
