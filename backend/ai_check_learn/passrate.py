"""예상 서류 통과율 — 서류 준비 점수를 실제 지원 결과로 보정한다. 결과가 모자라면 **열지 않는다**(지어낸 % 금지).

정답: 선택 동의(app_consent kind='improve', 철회 안 함)한 회원의 공고 지원(app_application ref_kind='job') 가운데
  통과 = reached 가 doc_pass 이상, 탈락 = stage 'rejected' 이면서 reached 'applied'(서류에서 떨어짐). 진행 중·취소는 뺀다.
특징: 지원할 때 낸 이력서 판(resume_version_id)으로 계산한 점수 — 점수 기록(app_gap_event 의 score)이 붙으면 쓴다.
모형: 점수 1개 → 로지스틱(플랫 보정). 시험은 회사 묶음으로 나눈다.
열림 조건(GATE): 결과 MIN_N 건 이상, 통과·탈락 각 MIN_CLASS 건 이상, 시험 Brier 가 기본 통과율(상수)보다 MIN_GAIN 이상 좋음.
"""
from __future__ import annotations

import hashlib
import math

MIN_N = 200
MIN_CLASS = 30
MIN_GAIN = 0.05

OUTCOMES_SQL = """
WITH consent AS (
  SELECT DISTINCT user_id FROM app_consent WHERE kind='improve' AND withdrawn_at IS NULL
)
SELECT
  count(*) FILTER (WHERE a.reached IN ('doc_pass','test','interview','offer')) AS passed,
  count(*) FILTER (WHERE a.stage='rejected' AND a.reached='applied')          AS failed,
  count(*) FILTER (WHERE a.stage='applied')                                   AS waiting
FROM app_application a JOIN consent c ON c.user_id=a.user_id
WHERE a.ref_kind='job'
"""


# 지원할 때 남긴 판정 사진(036, AI 검사의 '이 공고에 지원했어요') ↔ 서류 결과. 점수가 없는 지원은 보정에 쓸 수 없다.
ROWS_SQL = """
WITH consent AS (
  SELECT DISTINCT user_id FROM app_consent WHERE kind='improve' AND withdrawn_at IS NULL
)
SELECT a.fit_score AS score, (a.reached IN ('doc_pass','test','interview','offer'))::int AS y,
       coalesce(nullif(a.company, ''), a.ref_id) AS company, a.fit_ver AS ver
FROM app_application a JOIN consent c ON c.user_id = a.user_id
WHERE a.ref_kind = 'job' AND a.fit_score IS NOT NULL
  AND (a.reached IN ('doc_pass','test','interview','offer') OR (a.stage = 'rejected' AND a.reached = 'applied'))
  AND a.fit_ver = %s
"""


def current_ver() -> str:
    """지금 판정·점수 규칙의 판 — 사진의 fit_ver 와 같은 모양(규칙이 바뀜 점수끼리는 한 곡선에 섞지 않는다)."""
    from app.features.resume_gap import screen

    from .score import SCORER_VER
    return f"{screen.SCREEN_VER}/{SCORER_VER}"


def rows(ver: str | None = None) -> list[dict]:
    """보정에 쓸 짝 [{score, y, company, ver}] — 동의 회원의 공고 지원 가운데 그 판(기본 지금 판)의 점수 사진이
    있고 서류 결과가 난 것. DB 오류는 그대로 올린다(빈 목록과 '아직 없음'을 구별하게 — 부르는 쪽이 내보인다)."""
    from app.db.session import fetch_all
    return [{"score": float(r["score"]), "y": int(r["y"]), "company": r["company"], "ver": r["ver"]}
            for r in fetch_all(ROWS_SQL, (ver or current_ver(),))]


def outcome_counts() -> dict:
    """개수만 읽는다(회원 글·이력서는 읽지 않는다). DB 가 없으면 None 값."""
    try:
        from app.db.session import fetch_one
        row = fetch_one(OUTCOMES_SQL) or {}
        return {k: int(row.get(k) or 0) for k in ("passed", "failed", "waiting")}
    except Exception as e:                                             # noqa: BLE001
        return {"passed": None, "failed": None, "waiting": None, "error": type(e).__name__}


def _test(group: str) -> bool:
    return int(hashlib.md5(group.encode("utf-8")).hexdigest(), 16) % 5 == 0


def fit_platt(xs: list[float], ys: list[int], iters: int = 400, lr: float = 0.05) -> tuple[float, float]:
    a, b = 0.0, 0.0
    for _ in range(iters):
        ga = gb = 0.0
        for x, y in zip(xs, ys):
            p = 1 / (1 + math.exp(-(a * (x - 50) / 10 + b)))
            ga += (p - y) * (x - 50) / 10
            gb += p - y
        a -= lr * ga / len(xs)
        b -= lr * gb / len(xs)
    return a, b


def evaluate(rows: list[dict]) -> dict:
    """rows: [{score, y(0/1), company}] → 보고서. 열림 여부(open)와 이유를 같이 낸다."""
    n = len(rows)
    pos = sum(r["y"] for r in rows)
    rep = {"n": n, "passed": pos, "failed": n - pos, "open": False}
    if n < MIN_N or pos < MIN_CLASS or n - pos < MIN_CLASS:
        rep["reason"] = f"지원 결과 {n}/{MIN_N}건 · 통과 {pos} · 탈락 {n - pos} (각 {MIN_CLASS}건 필요)"
        return rep
    train = [r for r in rows if not _test(r["company"])]
    test = [r for r in rows if _test(r["company"])]
    a, b = fit_platt([r["score"] for r in train], [r["y"] for r in train])
    base = sum(r["y"] for r in train) / len(train)

    def p(x: float) -> float:
        return 1 / (1 + math.exp(-(a * (x - 50) / 10 + b)))
    brier = sum((p(r["score"]) - r["y"]) ** 2 for r in test) / len(test)
    brier0 = sum((base - r["y"]) ** 2 for r in test) / len(test)
    rep.update(a=a, b=b, base=base, brier=brier, brier_base=brier0, n_test=len(test))
    rep["open"] = brier <= brier0 * (1 - MIN_GAIN) and a > 0
    rep["reason"] = "보정 통과 — 화면에 % 를 연다" if rep["open"] else "점수가 기본 통과율보다 잘 맞히지 못함 — 닫아 둔다"
    return rep
