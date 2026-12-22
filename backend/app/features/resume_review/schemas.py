"""요청 형식 — 이력서 본문·AI 점검·반응·동의.

길이 규칙(다섯 칸 합 20,000자 등)과 주민등록번호 검사는 여기 두지 않는다 — pydantic 의 기본 422 는 거절한
입력을 그대로 되돌려 보내므로, 정해진 문구의 400 을 service 가 낸다. 여기 max_length 는 바깥 울타리일 뿐이고
그것에 걸려도 router.install 의 처리기가 입력을 되돌려 주지 않는다.
"""
from __future__ import annotations

import uuid
from typing import Any, Literal

from pydantic import BaseModel, Field

OUTER = 60_000


class SectionsIn(BaseModel):
    intro: str = Field("", max_length=OUTER)
    career: str = Field("", max_length=OUTER)
    project: str = Field("", max_length=OUTER)
    skill: str = Field("", max_length=OUTER)
    edu: str = Field("", max_length=OUTER)


class AppliedIn(BaseModel):
    """반영한 제안 하나가 새 판의 어디에 들어갔나 — 그 항목의 칸(section) 안에서의 자리."""
    item_id: int
    span_start: int = Field(ge=0, le=OUTER)
    span_end: int = Field(ge=0, le=OUTER)


class BodyIn(BaseModel):
    sections: SectionsIn
    contact: str = Field("", max_length=OUTER)
    source: Literal["paste", "form"] = "form"
    base_seq: int | None = Field(None, ge=0)
    from_review_id: int | None = None
    applied: list[AppliedIn] = Field(default_factory=list, max_length=50)


class ReviewIn(BaseModel):
    version_id: int
    mode: Literal["general"] = "general"


class ShownIn(BaseModel):
    item_ids: list[int] = Field(min_length=1, max_length=50)


class ReactionIn(BaseModel):
    event_key: uuid.UUID
    item_id: int | None = None
    job_id: int | None = None
    action: Literal["accepted", "edited", "rejected", "thumb_up", "thumb_down"]
    reason_code: Literal["not_true", "too_generic", "not_my_voice", "already_there", "other"] | None = None


class ComposeIn(BaseModel):
    """사실 확인 카드의 물음에 단 내 답 — 물음 순서대로(길이·개수 맞춤은 service 가 본다)."""
    answers: list[str] = Field(min_length=1, max_length=3)


class ComposeOutcomeIn(BaseModel):
    outcome: Literal["accepted", "edited", "fallback", "rejected"]


class ConsentIn(BaseModel):
    version: str = Field(min_length=1, max_length=40)


class Empty(BaseModel):
    """본문이 없는 쓰기도 `{}` 를 받는다(Content-Type: application/json 강제)."""


class DraftIn(BaseModel):
    """자동 저장 한 번 — 폼 상태(form)는 화면이 정한 모양 그대로 둔다(서버는 크기·주민등록번호만 본다).

    rev: 이 창이 마지막으로 본 초안의 rev(없던 초안이면 0). 서버의 rev 와 다르면 409. None 이면 확인하지 않는다.
    """
    form: dict[str, Any]
    title: str = Field("", max_length=80)
    base_seq: int | None = Field(None, ge=0)
    rev: int | None = Field(None, ge=0)


class AnswerDraftIn(BaseModel):
    """지원서 문항 답 초안 요청 — 공고 키와 그 공고의 문항(공개 글). 한도는 문항의 'n자'가 이긴다."""
    job_key: str = Field(pattern=r"^[a-z]+-[A-Za-z0-9:_-]+$", max_length=256)
    question: str = Field(min_length=4, max_length=500)
    limit: int | None = Field(None, ge=50, le=5000)


class FileReadIn(BaseModel):
    """이력서 파일 읽기 — 파일 이름(형식 안내에만)과 base64 내용. /api/account 는 JSON 만 받는다(파일 업로드 형식을 쓰지 않는다)."""
    name: str = Field(default="", max_length=200)
    data: str = Field(min_length=1, max_length=14_000_000)          # 10MB 파일의 base64


class AiCheckTextIn(BaseModel):
    """AI 글 검사 — 아직 저장하지 않은 폼의 글. 저장하지도 기록하지도 않는다(길이는 service 가 본다)."""
    sections: SectionsIn
