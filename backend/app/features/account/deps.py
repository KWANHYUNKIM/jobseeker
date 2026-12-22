"""다른 기능이 쓰는 회원 의존성 — 라우터의 사적인 이름(`router._user`)을 가져다 쓰지 않게 여기 둔다."""
from __future__ import annotations

from fastapi import Request

from app.features.account import guard, sessions


def current_user(request: Request) -> dict:
    """세션 쿠키의 회원. 없거나 만료면 401(exceptions.Unauthorized).

    설정에 맞는 이름 하나만 읽는다 — 운영에서 접두사 없는 dg_session 을 심어도 무시된다(spec §4.3)."""
    return sessions.current_user(request.cookies.get(guard.session_cookie()))
