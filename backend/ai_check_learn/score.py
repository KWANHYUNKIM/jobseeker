"""서류 준비 점수(100점) — 공고 줄 판정(met/missing/unknown + codes)과 줄 종류 분류기로 매긴다.

  지원 조건 25  경력 햇수·학력 줄. 모자랄 때 점수 = 1 − 엄격도(합격 사례로 잰 '연차 미달이면 떨어진 비율', cases.py).
                사례가 없을 때만 문구로 짐작한다('이에 준하는'·'또는'이 있으면 절반, 없으면 0).
  필수 요건 50  hard 로 분류된 자격요건 줄(조건 줄 제외). 근거 있음 1 · 낱말만 겹침(적기만) 0.5 · 없음 0.
  우대 사항 15  hard 로 분류된 우대 줄. 같은 방식.
  근거 품질 10  근거 있음 줄 가운데 기술·햇수로 확인된(낱말 겹침만이 아닌) 비율.
soft(면접에서 확인)·info(요건 아님) 줄은 점수에 넣지 않는다. 비어 있는 칸은 분모에서 빼고 100점으로 다시 맞춘다.
이 점수는 '서류 통과율'이 아니다 — 통과율은 passrate.py 가 실제 지원 결과로 보정해야 열린다.
"""
from __future__ import annotations

import re

WEIGHTS = {"cond": 25, "req": 50, "pref": 15, "quality": 10}
_COND_CODES = {"years_ok", "years_short", "entry_ok", "edu_ok", "edu_short"}
_SOFTEN = re.compile(r"준하는|또는|혹은|상당|or\s+equivalent", re.I)
SCORER_VER = "s2"


def _credit(line: dict) -> float:
    if line.get("status") == "met":
        return 0.5 if set(line.get("codes") or []) <= {"req_line_match"} else 1.0
    return 0.0


def score(lines: list[dict], kind_of, strict: float | None = None) -> dict:   # noqa: ANN001
    """lines: [{text, kind: required|preferred, status, codes}] · kind_of(text) → hard|soft|info ·
    strict: 이 회사(또는 유형)에서 연차가 모자란 지원이 떨어진 비율 — 없으면 문구로 짐작."""
    cond, req, pref, strong, met = [], [], [], 0, 0
    soft = info = 0
    for ln in lines:
        codes = set(ln.get("codes") or [])
        if codes & _COND_CODES:
            short = bool(codes & {"years_short", "edu_short"})
            if not short:
                cond.append(1.0)
            elif strict is not None and "years_short" in codes:
                cond.append(round(1.0 - strict, 3))
            else:
                cond.append(0.5 if _SOFTEN.search(ln.get("text", "")) else 0.0)
            continue
        t = kind_of(ln.get("text", ""))
        if t == "info":
            info += 1
            continue
        if t == "soft":
            soft += 1
            continue
        c = _credit(ln)
        (req if ln.get("kind") == "required" else pref).append(c)
        if c > 0:
            met += 1
            strong += c == 1.0
    parts = {"cond": cond, "req": req, "pref": pref}
    earned, avail, out = 0.0, 0.0, {}
    for k, xs in parts.items():
        if xs:
            v = WEIGHTS[k] * sum(xs) / len(xs)
            out[k] = (round(v, 1), WEIGHTS[k])
            earned, avail = earned + v, avail + WEIGHTS[k]
    if met:
        v = WEIGHTS["quality"] * strong / met
        out["quality"] = (round(v, 1), WEIGHTS["quality"])
        earned, avail = earned + v, avail + WEIGHTS["quality"]
    total = round(100 * earned / avail) if avail else None
    return {"score": total, "parts": out, "soft": soft, "info": info, "ver": SCORER_VER}
