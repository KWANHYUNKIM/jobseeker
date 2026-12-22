from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

JOB_KEY = r"^[a-z]+-[A-Za-z0-9:_-]+$"


class SettingsIn(BaseModel):
    mode: Literal["confirm", "auto"]
    sites: dict[str, bool]
    min_band: Literal["high", "mid"]
    daily_max: int = Field(ge=1, le=30)
    company_gap_days: int = Field(ge=0, le=365)
    hour_from: int = Field(ge=0, le=23)
    hour_to: int = Field(ge=1, le=24)
    paused: bool = False


class EnqueueIn(BaseModel):
    job_key: str = Field(pattern=JOB_KEY, max_length=256)
    submit: bool = True


class AnswerItem(BaseModel):
    label: str = Field(min_length=1, max_length=200)
    answer: str = Field(max_length=4000)


class AnswerIn(BaseModel):
    items: list[AnswerItem] = Field(min_length=1, max_length=20)


class AgentIn(BaseModel):
    name: str = Field("내 PC", max_length=40)


class ReportIn(BaseModel):
    status: Literal["submitted", "needs_answer", "needs_human", "failed"]
    question: list[dict[str, Any]] | None = Field(None, max_length=20)
    error: str | None = Field(None, max_length=500)
    receipt: dict[str, Any] | None = None
    steps: list[str] | None = Field(None, max_length=50)
