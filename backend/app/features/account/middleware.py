"""`/api/account/*` 공통 — CSRF 검사·no-store 헤더(ASGI 미들웨어)와 오류 → 상태 코드.

`/api/account` 아래의 다른 기능(mypage·resume_review·messages·integrations…)도 같은 미들웨어 아래에 있다.
"""
from __future__ import annotations

import json

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from app.features.account import audit, guard
from app.features.account.exceptions import Forbidden, TooMany, Unauthorized

PREFIX = "/api/account"
CSRF_MESSAGE = "다른 사이트에서 온 요청은 받지 않습니다"

_NO_STORE = [(b"cache-control", b"no-store"), (b"pragma", b"no-cache"), (b"x-content-type-options", b"nosniff")]


class AccountGuard:
    """`/api/account/*` 만: ① 쓰기 요청 CSRF 검사(403) ② no-store 등 응답 헤더(§8.1).

    순수 ASGI 라 예외 처리기·리다이렉트가 만든 응답에도 헤더가 붙는다."""

    def __init__(self, app):                                        # noqa: ANN001
        self.app = app

    async def __call__(self, scope, receive, send):                 # noqa: ANN001
        path = scope.get("path", "")
        if scope["type"] != "http" or not (path == PREFIX or path.startswith(PREFIX + "/")):
            await self.app(scope, receive, send)
            return
        headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope.get("headers", [])}
        method = scope.get("method", "GET")
        extra = list(_NO_STORE)
        if path.startswith(PREFIX + "/oauth/") and (path.endswith("/start") or path.endswith("/callback")):
            extra.append((b"referrer-policy", b"no-referrer"))

        async def send_with_headers(msg):                           # noqa: ANN001
            if msg["type"] == "http.response.start":
                names = {k.lower() for k, _ in msg.get("headers", [])}
                msg["headers"] = [*msg.get("headers", []), *[(k, v) for k, v in extra if k not in names]]
            await send(msg)

        if not guard.csrf_ok(method, headers):
            client = scope.get("client")
            ctx = audit.Ctx(ip=guard.client_ip(client[0] if client else None, headers), ua=headers.get("user-agent"))
            await run_in_threadpool(audit.csrf_rejected, ctx, f"{method} {path}"[:100])
            body = json.dumps({"detail": {"error": CSRF_MESSAGE}}, ensure_ascii=False).encode()
            await send_with_headers({"type": "http.response.start", "status": 403,
                                     "headers": [(b"content-type", b"application/json"),
                                                 (b"content-length", str(len(body)).encode())]})
            await send({"type": "http.response.body", "body": body})
            return
        await self.app(scope, receive, send_with_headers)


def install(app) -> None:                                           # noqa: ANN001
    """오류 → 상태 코드(401 로그인 필요·만료, 403 CSRF·재인증, 429 제한)와 미들웨어."""
    app.add_middleware(AccountGuard)

    @app.exception_handler(Unauthorized)
    async def _unauth(_: Request, e: Unauthorized) -> JSONResponse:
        return JSONResponse({"detail": {"error": e.message}}, status_code=401)

    @app.exception_handler(Forbidden)
    async def _forbidden(_: Request, e: Forbidden) -> JSONResponse:
        return JSONResponse({"detail": {"error": e.message}}, status_code=403)

    @app.exception_handler(TooMany)
    async def _too_many(_: Request, e: TooMany) -> JSONResponse:
        return JSONResponse({"detail": {"error": e.message}}, status_code=429, headers={"Retry-After": "900"})
