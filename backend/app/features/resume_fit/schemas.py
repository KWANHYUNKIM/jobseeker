"""요청 형식 — 맞는 회사 카드. 글을 받는 칸이 없다(id·자리·정해진 낱말만)."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class CompaniesIn(BaseModel):
    resume_id: int = Field(ge=1)
    surface: Literal["resume_workspace", "resume_list"] = "resume_workspace"


class FitEventIn(BaseModel):
    list_id: int = Field(ge=1)
    position: int = Field(ge=1, le=20)
    action: Literal["click", "dismiss", "apply"]
