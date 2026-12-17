"""공고 줄 종류 분류기 — numpy 만 쓰는 해시 특징 + 소프트맥스 회귀.

종류(TYPES):
  hard  이력서로 확인할 수 있는 요건(기술·경력 햇수·학력·자격증·구체적 업무 경험)
  soft  태도·일하는 방식·성향 — 이력서만으로 판단하기 어렵다(면접에서 확인)
  info  요건이 아님 — 근무지·수습·복지·전형 안내·법정 우대·머리말·지원 방법
"""
from __future__ import annotations

import hashlib
import math
import re

import numpy as np

TYPES = ("hard", "soft", "info")
DIM = 1 << 18

_YEARS = re.compile(r"\d{1,2}\s*년|\d{1,2}\+?\s*years?", re.I)
_EDU = re.compile(r"학사|석사|박사|대졸|졸업|전공|학위|degree|bachelor|master|ph\.?\s?d", re.I)
_INFO = re.compile(r"근무|수습|복지|전형|합류해요|채용\s*절차|지원\s*방법|제출|문의|보훈|장애인|산업기능요원|전문연구요원|"
                   r"참고해\s*주세요|우대하고\s*있어요|법률|연봉|처우|면접|서류|입사|정규직|계약직|hwp|노션|구글\s*드라이브|"
                   r"office|onsite|hybrid|remote|visa|benefit|salary|equal\s+opportunity", re.I)
_SOFT = re.compile(r"분|사람|태도|소통|커뮤니케이션|협업|주도|열정|책임감|성장|문화|가치|호기심|끈기|적극|문제를\s*정의|"
                   r"passion|curious|ownership|communicat|collaborat|growth\s+mindset", re.I)


def norm(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip().lower())


def _h(s: str) -> int:
    return int.from_bytes(hashlib.blake2b(s.encode("utf-8"), digest_size=8).digest(), "little") % DIM


def features(text: str, section: str = "", has_tech: bool = False) -> list[int]:
    t = norm(text)
    f = {_h("b"), _h("sec:" + section)}
    for w in re.findall(r"[0-9a-z가-힣+#.]+", t):
        f.add(_h("w:" + w))
        p = f"<{w}>"
        for n in (2, 3):
            for i in range(len(p) - n + 1):
                f.add(_h(f"c{n}:" + p[i:i + n]))
    for name, ok in (("years", bool(_YEARS.search(t))), ("edu", bool(_EDU.search(t))), ("tech", has_tech),
                     ("inforx", bool(_INFO.search(t))), ("softrx", bool(_SOFT.search(t))),
                     ("short", len(t) < 15), ("long", len(t) > 90), ("q", t.endswith("?")),
                     ("ends_bun", t.endswith("분") or t.endswith("분.")), ("ends_yo", t.endswith("요") or t.endswith("요."))):
        if ok:
            f.add(_h("flag:" + name))
    return sorted(f)


def rule_type(text: str, has_tech: bool = False) -> str:
    """학습 전 기준선 — 지금 서비스가 쓰는 규칙(경력·기술·학력이면 확인 가능, 나머지는 판단 못함)에 안내문 정규식을 더한 것."""
    t = norm(text)
    if _INFO.search(t) and not (has_tech or _YEARS.search(t)):
        return "info"
    if has_tech or _YEARS.search(t) or _EDU.search(t):
        return "hard"
    return "soft"


class Model:
    def __init__(self, w: np.ndarray | None = None, meta: dict | None = None):
        self.w = w if w is not None else np.zeros((DIM, len(TYPES)), dtype=np.float32)
        self.meta = meta or {}

    def scores(self, feats: list[int]) -> np.ndarray:
        z = self.w[feats].sum(0)
        z = z - z.max()
        e = np.exp(z)
        return e / e.sum()

    def predict(self, feats: list[int]) -> tuple[str, float]:
        p = self.scores(feats)
        i = int(p.argmax())
        return TYPES[i], float(p[i])

    def margin(self, feats: list[int]) -> float:
        p = np.sort(self.scores(feats))
        return float(p[-1] - p[-2])

    @classmethod
    def fit(cls, X: list[list[int]], y: list[str], weights: list[float] | None = None,
            epochs: int = 12, lr: float = 0.5, l2: float = 1e-6, seed: int = 20261215) -> "Model":
        m = cls()
        g2 = np.full((DIM, len(TYPES)), 1e-8, dtype=np.float32)        # Adagrad 누적
        idx = np.arange(len(X))
        rng = np.random.default_rng(seed)
        Y = [TYPES.index(t) for t in y]
        W = weights or [1.0] * len(X)
        # 종류별 표본 수가 크게 다르다 — 적은 종류에 무게를 더 준다(평균 1).
        cnt = np.bincount(Y, minlength=len(TYPES)).astype(float)
        cw = np.where(cnt > 0, len(Y) / (len(TYPES) * np.maximum(cnt, 1)), 0.0)
        for _ in range(epochs):
            rng.shuffle(idx)
            for i in idx:
                f = X[i]
                p = m.scores(f)
                p[Y[i]] -= 1.0
                grad = (p * cw[Y[i]] * W[i]).astype(np.float32)
                g = grad[None, :] + l2 * m.w[f]
                g2[f] += g * g
                m.w[f] -= lr * g / np.sqrt(g2[f])
        return m

    def save(self, path) -> None:                                     # noqa: ANN001
        nz = np.nonzero(np.abs(self.w).sum(1) > 0)[0]
        np.savez_compressed(path, idx=nz, w=self.w[nz])

    @classmethod
    def load(cls, path, meta: dict | None = None) -> "Model":         # noqa: ANN001
        d = np.load(path)
        m = cls(meta=meta)
        m.w[d["idx"]] = d["w"]
        return m


def macro_f1(truth: list[str], pred: list[str]) -> tuple[float, dict]:
    per = {}
    for t in TYPES:
        tp = sum(a == t and b == t for a, b in zip(truth, pred))
        fp = sum(a != t and b == t for a, b in zip(truth, pred))
        fn = sum(a == t and b != t for a, b in zip(truth, pred))
        p = tp / (tp + fp) if tp + fp else 0.0
        r = tp / (tp + fn) if tp + fn else 0.0
        per[t] = {"p": p, "r": r, "f1": 2 * p * r / (p + r) if p + r else 0.0, "n": tp + fn}
    present = [v["f1"] for v in per.values() if v["n"]]
    return (sum(present) / len(present) if present else 0.0), per


def confusion(truth: list[str], pred: list[str]) -> list[list[int]]:
    return [[sum(a == t and b == u for a, b in zip(truth, pred)) for u in TYPES] for t in TYPES]


def sigmoid(x: float) -> float:
    return 1 / (1 + math.exp(-x))
