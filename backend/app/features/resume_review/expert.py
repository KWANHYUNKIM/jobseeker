"""첨삭 영상 전문가 참고(피드백 RAG) — 진단 조각과 비슷한 전문가 '고치기 전' 문장을 찾아, 왜 고쳤는지를 진단 모델에 참고로 준다.

자료: `catch_capture/resume_clinic/clinic_pairs` 가 자막에서 뽑고 GPT 가 고른 짝(var/ai_check_learn/expert/pairs.jsonl +
curated.jsonl 의 keep). 고친 문장(after)은 주지 않는다 — 그 숫자·사실이 질문으로 옮겨 갈 수 있다. 이유(why)와 영상 여러 개에서
겹친 기준만 준다. 영상 글은 회원에게 보이지 않는다(모델 참고용). 짝이 없거나 Ollama 가 없으면 빈 목록 — 진단은 그대로 돈다.
"""
from __future__ import annotations

import json
from pathlib import Path

from app.features.search.embedding import embed_query

EXPERT = Path(__file__).resolve().parents[3] / "var" / "ai_check_learn" / "expert"
# 운영 진단이 참고를 붙이나. 정답셋 진단 블라인드 쌍비교(GPT 채점, 순서 바꿔 두 번)에서 이겼다 —
# dev 47:20(비김 18) · heldout 21:7(비김 12), 지어냄 0 · 지시 따름 0(12-17, docs/resume-ai-design.md 8장).
USE_IN_REVIEW = True
K = 2
# 영상 여러 개에서 겹친 기준(12-17: 영상 6개 · 3개 · 1개) — docs/resume-ai-design.md 8장
COMMON = ("문제(배경) → 본인이 한 일·기술 → 측정된 결과가 보이는가",
          "기술 이름만이 아니라 왜 그 기술을 골랐는지",
          "숫자가 있으면 어떻게 쟀는지까지")
_pairs: list[tuple[list[float], dict]] | None = None


def _load() -> list[tuple[list[float], dict]]:
    global _pairs
    if _pairs is None:
        _pairs = []
        try:
            rows = [json.loads(x) for x in (EXPERT / "pairs.jsonl").read_text("utf-8").splitlines() if x.strip()]
            keep = {c["i"] for c in map(json.loads, (EXPERT / "curated.jsonl").read_text("utf-8").splitlines()) if c.get("keep")}
        except FileNotFoundError:
            return _pairs
        for i, row in enumerate(rows):
            if i in keep and (vec := embed_query(row["before"], cache=False)):
                _pairs.append((vec, row))
    return _pairs


def notes(text: str, k: int = K) -> list[str]:
    """진단 조각 → 참고 글(가까운 전문가 고침의 이유 k 개 + 공통 기준). 자료가 없으면 []."""
    pairs = _load()
    vec = embed_query(text[:1500], cache=False) if pairs else None
    if not vec:
        return []
    near = sorted(pairs, key=lambda p: -sum(a * b for a, b in zip(vec, p[0])))[:k]
    return [f"전문가가 비슷한 문장을 고친 이유: {row['why']}" for _, row in near if row.get("why")] + \
           [f"공통 기준: {c}" for c in COMMON]
