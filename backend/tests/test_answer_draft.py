"""지원서 문항 답 초안(042) — 한도 읽기·검증(DB·모델 없음)과 초안 쓰기(가짜 모델)."""
from __future__ import annotations

from app.features.resume_review import draft, llm

SECS = {"intro": "", "career": "주문 API 응답 시간을 120ms 에서 40ms 로 줄였습니다.", "project": "Redis 캐시 도입",
        "skill": "Java, Spring", "edu": ""}


def test_limit_of_reads_question_first():
    assert draft.limit_of("지원 동기를 적어 주세요 (700자 이내)", 300) == 700
    assert draft.limit_of("지원 동기", 300) == 300
    assert draft.limit_of("지원 동기", None) == draft.DEFAULT_LIMIT
    assert draft.limit_of("(10자)", None) == 50


def test_validate_keeps_resume_numbers_and_slots_invented_ones():
    a, why = draft.validate("응답 시간을 120ms 에서 40ms 로 줄였고 매출을 30% 올렸습니다.", limit=200, sections=SECS)
    assert why is None
    assert "120ms" in a and "40ms" in a and "[측정값]%" in a and "30" not in a


def test_validate_drops_pii_long_and_copy():
    assert draft.validate("연락처 010-1234-5678 로 주세요", limit=200, sections=SECS) == (None, "pii")
    assert draft.validate("가" * 300, limit=100, sections=SECS) == (None, "too_long")
    copy = "주문 API 응답 시간을 120ms 에서 40ms 로 줄였습니다." * 3
    assert draft.validate(copy, limit=500, sections={**SECS, "career": copy}) == (None, "copy")
    assert draft.validate("   ", limit=100, sections=SECS) == (None, "empty")


class _Fake:
    def __init__(self, answers):
        self.answers = list(answers)
        self.calls = 0

    def chat(self, system, user, schema, timeout=None):                # noqa: ANN001, ARG002
        self.calls += 1
        return llm.Reply([{"answer": self.answers.pop(0)}], 1, 1, 5)


def test_write_retries_once_when_too_long():
    c = _Fake(["가" * 400, "Redis 캐시로 응답 시간을 120ms 에서 40ms 로 줄인 경험을 살리겠습니다."])
    out = draft.write("지원 동기 (100자)", 100, {"title": "백엔드"}, SECS, c, timeout=1)
    assert c.calls == 2 and out["drop_reason"] is None and out["answer"].startswith("Redis")


def test_write_reports_model_errors():
    class Down:
        def chat(self, *a, **k):                                        # noqa: ANN002, ANN003
            raise llm.BadOutput("content")
    assert draft.write("q", 100, {}, SECS, Down(), timeout=1)["error_code"] == "schema_invalid"
