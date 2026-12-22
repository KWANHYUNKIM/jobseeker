"""회원 기능의 오류 — `middleware.install` 이 상태 코드로 바꾼다(401 로그인·만료, 403 CSRF·재인증, 429 제한)."""
from __future__ import annotations

THROTTLED = "시도가 많아요. 15분 뒤에 다시 하거나 간편로그인을 써 주세요"


class Unauthorized(Exception):
    def __init__(self, message: str = "로그인이 필요합니다"):
        super().__init__(message)
        self.message = message


class Forbidden(Exception):
    """403 — CSRF 거절·재인증 필요(`reauth_required`). 화면은 403 이면 로그아웃 처리하지 않는다."""

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class TooMany(Exception):
    def __init__(self, message: str = THROTTLED):
        super().__init__(message)
        self.message = message


def reauth_required() -> Forbidden:
    return Forbidden("reauth_required")
