"""요청 형식 — 이력서·지원 기록·관심 분야."""
from __future__ import annotations

import datetime as dt
from typing import Literal

from pydantic import BaseModel, Field

Stage = Literal["applied", "doc_pass", "test", "interview", "offer", "rejected", "withdrawn"]
Kind = Literal["job", "alba", "contest", "freelance", "manual"]


class ResumeIn(BaseModel):
    title: str = Field(min_length=1, max_length=80)
    url: str | None = Field(None, max_length=1000)
    note: str | None = Field(None, max_length=2000)


class ApplicationIn(BaseModel):
    ref_kind: Kind = "manual"
    ref_id: str | None = Field(None, max_length=200)
    title: str = Field(min_length=1, max_length=300)
    company: str | None = Field(None, max_length=200)
    url: str | None = Field(None, max_length=1000)
    resume_id: int | None = None
    stage: Stage = "applied"
    applied_on: dt.date | None = None
    note: str | None = Field(None, max_length=4000)


class ApplicationPatch(BaseModel):
    title: str | None = Field(None, min_length=1, max_length=300)
    company: str | None = Field(None, max_length=200)
    url: str | None = Field(None, max_length=1000)
    resume_id: int | None = None
    clear_resume: bool = False
    stage: Stage | None = None
    stage_on: dt.date | None = None       # 그 단계가 된 날(안 주면 오늘)
    stage_note: str | None = Field(None, max_length=1000)
    applied_on: dt.date | None = None
    note: str | None = Field(None, max_length=4000)


class GoalIn(BaseModel):
    size: Literal["대기업", "중견기업", "중소기업"] | None = None


class PreferencesIn(BaseModel):
    """관심 분야 — 값은 뷰어 필터와 같은 낱말. 허용 목록 검사는 service 가 한다(모르는 값은 버린다)."""
    roles: list[str] = Field(default_factory=list, max_length=11)
    careers: list[str] = Field(default_factory=list, max_length=6)
    regions: list[str] = Field(default_factory=list, max_length=19)
    sizes: list[str] = Field(default_factory=list, max_length=3)
    stacks: list[str] = Field(default_factory=list, max_length=20)
    apply_default: bool = True
