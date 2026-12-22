"""요청 형식 — 가입·로그인·재인증·비밀번호·간편로그인·탈퇴."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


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
