"""요청 형식 — 회원·이력서·지원 기록."""
from __future__ import annotations

import datetime as dt
from typing import Literal

from pydantic import BaseModel, Field

Stage = Literal["applied", "doc_pass", "test", "interview", "offer", "rejected", "withdrawn"]
Kind = Literal["job", "alba", "contest", "freelance", "manual"]


# 비밀번호 칸의 max_length 는 넉넉하게 둔다 — 8~128자·512바이트 규칙은 service 가 한 문구로 거절한다(spec §2.1).
# 로그인은 형식이 틀려도 422 가 아니라 같은 401 이 나가야 해서(§3) 이메일도 형식 검사를 service 에 맡긴다.
class Signup(BaseModel):
    email: str = Field(max_length=320)
    name: str = Field(max_length=200)
    password: str = Field(max_length=1024)
    agree_privacy: bool = False
    age14: bool = False


class Login(BaseModel):
    email: str = Field(max_length=320)
    password: str = Field(max_length=1024)


class Reauth(BaseModel):
    password: str = Field(max_length=1024)


class PasswordIn(BaseModel):
    current_password: str | None = Field(None, max_length=1024)
    new_password: str = Field(max_length=1024)
    email: str | None = Field(None, max_length=320)     # 소셜 전용 회원이 처음 비밀번호를 만들 때


class OAuthStart(BaseModel):
    intent: Literal["login", "link", "reauth"] = "login"
    next: str | None = Field(None, max_length=1000)


class OAuthComplete(BaseModel):
    name: str = Field(max_length=200)
    agree_privacy: bool = False
    age14: bool = False


class DeleteAccount(BaseModel):
    confirm: str = Field(max_length=20)


class Empty(BaseModel):
    """본문이 없는 쓰기 요청도 `{}` 를 받는다(Content-Type: application/json 강제, §4.4)."""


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


class PreferencesIn(BaseModel):
    """관심 분야 — 값은 뷰어 필터와 같은 낱말. 허용 목록 검사는 service 가 한다(모르는 값은 버린다)."""
    roles: list[str] = Field(default_factory=list, max_length=11)
    careers: list[str] = Field(default_factory=list, max_length=6)
    regions: list[str] = Field(default_factory=list, max_length=19)
    sizes: list[str] = Field(default_factory=list, max_length=3)
    stacks: list[str] = Field(default_factory=list, max_length=20)
    apply_default: bool = True
