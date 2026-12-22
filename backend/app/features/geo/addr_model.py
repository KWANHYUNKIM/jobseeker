"""주소 후보를 믿을지 — 로지스틱 회귀(numpy). 라벨은 geo.addr_llm --learn 이 쌓는다(정답 = 공고 원본의 근무지 칸).

var/geo_addr/examples.jsonl 한 줄 = 후보 하나 {ck, src, f(특징), label, at}. model.json = 가중치·표준화·문턱·검증 지표.
검증은 회사 단위 FOLDS 겹 교차검증이다(같은 회사의 후보가 학습·검증에 갈라져 점수가 부풀지 않게). 처음에는
20% 하나만 떼어 검증했는데 30건뿐이라 문턱이 기준 정답률 근처에서 아무것도 거르지 못했다(2026-12-17 첫 학습) — 지금은 모든 라벨의
겹 밖 예측으로 문턱을 정한다. 겹 밖 정밀도가 TARGET_PRECISION 을 넘는 가장 낮은 문턱을 쓰고, 그런 문턱이 없거나 라벨이
MIN_EXAMPLES 보다 적으면 모델을 쓰지 않는다(active=False — 규칙만). 출처별 정밀도·통과율도 남긴다(by_src).
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
from pathlib import Path

import numpy as np

DIR = Path(__file__).resolve().parents[3] / "var" / "geo_addr"
EXAMPLES, MODEL = DIR / "examples.jsonl", DIR / "model.json"
FEATURES = ("src_rag", "src_kakao", "src_vworld", "road", "n_support", "sim", "keyword",
            "cat_office", "cat_bad", "name_exact", "district_known", "n_candidates")
MIN_EXAMPLES, MIN_ACCEPTED, TARGET_PRECISION, FOLDS = 40, 5, 0.9, 5
MIN_SOURCE = 20  # 출처별 문턱을 따로 정할 만큼의 라벨 — 모자라면 전체 문턱
L2, LR, STEPS = 1e-2, 0.2, 3000


def vector(f: dict) -> list[float]:
    return [float(f.get(k, 0.0)) for k in FEATURES]


def load_examples() -> list[dict]:
    if not EXAMPLES.exists():
        return []
    return [json.loads(line) for line in EXAMPLES.read_text(encoding="utf-8").splitlines() if line.strip()]


def append_examples(rows: list[dict]) -> None:
    DIR.mkdir(parents=True, exist_ok=True)
    with EXAMPLES.open("a", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")


def _fold(ck: str) -> int:
    """회사 키로 정해지는 겹 — 돌릴 때마다 같다"""
    return int(hashlib.sha256(ck.encode("utf-8")).hexdigest(), 16) % FOLDS


def _standardize(x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    mean, std = x.mean(0), x.std(0)
    std[std == 0] = 1.0
    return mean, std


def _fit(x: np.ndarray, y: np.ndarray) -> tuple[np.ndarray, float]:
    w, b = np.zeros(x.shape[1]), 0.0
    for _ in range(STEPS):
        p = 1 / (1 + np.exp(-(x @ w + b)))
        w -= LR * (x.T @ (p - y) / len(y) + L2 * w)
        b -= LR * float(np.mean(p - y))
    return w, b


def _threshold(p: np.ndarray, y: np.ndarray) -> float | None:
    """정밀도가 TARGET_PRECISION 을 넘는 가장 낮은 문턱(통과 MIN_ACCEPTED 건 이상). 없으면 None"""
    for t in sorted(set(p.tolist())):
        took = p >= t
        if took.sum() >= MIN_ACCEPTED and y[took].mean() >= TARGET_PRECISION:
            return t
    return None


def _auc(p: np.ndarray, y: np.ndarray) -> float | None:
    pos, neg = p[y == 1], p[y == 0]
    if not len(pos) or not len(neg):
        return None
    return float((pos[:, None] > neg[None, :]).mean() + 0.5 * (pos[:, None] == neg[None, :]).mean())


def train(examples: list[dict]) -> dict:
    """라벨 전부로 다시 학습해 model.json 에 둔다. 돌려준 dict 가 곧 저장한 모델이다."""
    model: dict = {"trained_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                   "features": list(FEATURES), "n": len(examples), "active": False}
    y = np.array([float(e["label"]) for e in examples])
    if len(examples) < MIN_EXAMPLES or len(set(y.tolist())) < 2:
        model["reason"] = f"라벨 {len(examples)}개(최소 {MIN_EXAMPLES}, 맞음·틀림 둘 다 필요)"
        return _save(model)
    x = np.array([vector(e["f"]) for e in examples])
    fold = np.array([_fold(e["ck"]) for e in examples])
    p = np.zeros(len(y))
    for k in range(FOLDS):                     # 겹 밖 예측 — 각 라벨을 그 회사를 못 본 모델이 매긴다
        out = fold == k
        if not out.any() or len(set(y[~out].tolist())) < 2:
            p[out] = y[~out].mean() if (~out).any() else 0.5
            continue
        mean, std = _standardize(x[~out])
        w, b = _fit((x[~out] - mean) / std, y[~out])
        p[out] = 1 / (1 + np.exp(-(((x[out] - mean) / std) @ w + b)))
    threshold = _threshold(p, y)
    model.update({"folds": FOLDS, "base_rate": float(y.mean()), "cv_auc": _auc(p, y)})
    if threshold is None:
        model["reason"] = f"교차검증 정밀도 {TARGET_PRECISION:.0%} 를 넘는 문턱이 없다"
        return _save(model)
    # 출처마다 문턱을 따로 — 전체 문턱 하나는 정확한 출처(RAG 95%)에 섞여 부정확한 출처(브이월드 56%)를
    # 통과시켰다. 라벨이 MIN_SOURCE 이상인데 기준을 넘는 문턱이 없으면 그 출처는 끈다(None).
    srcs = np.array([e["src"] for e in examples])
    thresholds = {s: _threshold(p[srcs == s], y[srcs == s]) if (srcs == s).sum() >= MIN_SOURCE else threshold
                  for s in sorted(set(srcs.tolist()))}
    took = np.array([thresholds[s] is not None and pi >= thresholds[s] for s, pi in zip(srcs, p)])
    model.update({"threshold": threshold, "thresholds": thresholds,
                  "cv_precision": float(y[took].mean()) if took.any() else None,
                  "cv_recall": float(y[took].sum() / max(1, y.sum())),
                  "by_src": {s: {"n": int((srcs == s).sum()), "correct": float(y[srcs == s].mean()),
                                  "pass": float(took[srcs == s].mean()),
                                  "precision": float(y[(srcs == s) & took].mean()) if (took & (srcs == s)).any() else None}
                              for s in sorted(set(srcs.tolist()))}})
    mean, std = _standardize(x)                # 문턱은 교차검증에서 정했고, 가중치는 라벨 전부로 다시 맞춘다
    w, b = _fit((x - mean) / std, y)
    model.update({"active": True, "weights": w.tolist(), "bias": b, "mean": mean.tolist(), "std": std.tolist()})
    return _save(model)


def _save(model: dict) -> dict:
    DIR.mkdir(parents=True, exist_ok=True)
    MODEL.write_text(json.dumps(model, ensure_ascii=False, indent=1), encoding="utf-8")
    return model


def load() -> dict | None:
    """쓸 수 있는 모델(active)만. 없으면 None — 부르는 쪽은 규칙만 쓴다"""
    if not MODEL.exists():
        return None
    model = json.loads(MODEL.read_text(encoding="utf-8"))
    return model if model.get("active") and model.get("features") == list(FEATURES) else None


def passes(model: dict, src: str, p: float) -> bool:
    """그 출처의 문턱을 넘는가 — 끈 출처는 늘 False, 라벨이 없던 출처는 전체 문턱"""
    t = model.get("thresholds", {}).get(src, model["threshold"])
    return t is not None and p >= t


def predict(model: dict, f: dict) -> float:
    x = (np.array(vector(f)) - np.array(model["mean"])) / np.array(model["std"])
    return float(1 / (1 + np.exp(-(x @ np.array(model["weights"]) + model["bias"]))))
