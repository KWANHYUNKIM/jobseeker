"""요청 형식 — 빈칸 화면. 받는 글은 증거 주소와 200자 메모뿐이다(그마저 모델에 가지 않는다)."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

# 공고 키 '<사이트>-<번호>' (ATS 번호에는 ':' 가 들어간다 — 'ats-ashby:42dot:…')
JOB_KEY = r"^[a-z]+-[A-Za-z0-9_.:\-]{1,120}$"


class ViewIn(BaseModel):
    resume_id: int = Field(ge=1)
    target: str = Field(pattern=r"^job:[a-z]+-[A-Za-z0-9_.:\-]{1,120}$", max_length=130)


class RoleIn(BaseModel):
    resume_id: int = Field(ge=1)
    role: str = Field(min_length=1, max_length=20)
    career: str = Field(min_length=1, max_length=10)


class CompanyIn(BaseModel):
    """회사 한 곳 × 직군(없으면 그 회사의 모집중 개발 공고 전부)."""
    resume_id: int = Field(ge=1)
    company_id: int = Field(ge=1, le=2**62)
    role: str | None = Field(default=None, max_length=20)


class MarkIn(BaseModel):
    target_id: int = Field(ge=1)
    line_hash: str = Field(pattern=r"^[0-9a-f]{16}$")
    line_kind: Literal["required", "preferred"]
    item_kind: Literal["learn", "project", "line"]
    item_ref: str = Field(min_length=1, max_length=200, pattern=r"^[A-Za-z0-9_.:#\-/가-힣]+$")
    status: Literal["todo", "doing", "done", "dropped"]
    reason: Literal["not_relevant", "too_big", "already_have", "wrong", "other"] | None = None
    evidence_url: str | None = Field(default=None, max_length=300)
    note: str | None = Field(default=None, max_length=200)


class EventIn(BaseModel):
    target_id: int = Field(ge=1)
    event: Literal["link_click", "insert_to_resume"]
    line_hash: str | None = Field(default=None, pattern=r"^[0-9a-f]{16}$")
    item_kind: Literal["learn", "project", "line"] | None = None
    item_ref: str | None = Field(default=None, max_length=200, pattern=r"^[A-Za-z0-9_.:#\-/가-힣]+$")


class IdeaGradeIn(BaseModel):
    """AI 초안에 단 판정 — 쓸만해요(good) / 별로예요(bad, + 이유) / 지우기(null)."""
    target_id: int = Field(ge=1)
    idea_id: str = Field(pattern=r"^ai:[0-9a-f]{32}:[0-9]$", max_length=40)
    verdict: Literal["good", "bad"] | None = None
    reason: Literal["vague", "off_line", "too_big", "invented", "already_guide", "other"] | None = None


class Empty(BaseModel):
    pass
