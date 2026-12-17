"""회원·내 정보 API — 간편로그인(카카오·네이버·구글)·이메일 로그인·세션·계정 관리, 내 지원 기록·이력서.

    GET    /api/account/providers               켜진 간편로그인 제공자(버튼 표시용)
    POST   /api/account/signup                  이메일 가입(동의 기록) → 세션 쿠키
    POST   /api/account/login                   이메일 로그인 → 세션 쿠키
    POST   /api/account/logout
    GET    /api/account/me                      지금 로그인한 사람 + 로그인 방법 + 세션(sid·재인증 신선도)
    POST   /api/account/reauth                  비밀번호로 재인증(토큰 회전)
    POST   /api/account/password                비밀번호 변경·설정(다른 세션 모두 종료)
    GET    /api/account/sessions                내 기기
    DELETE /api/account/sessions/{sid}          기기 하나 로그아웃(내 것만)
    POST   /api/account/sessions/logout-others  다른 기기 모두 로그아웃(재인증 필요)
    POST   /api/account/oauth/{p}/start         간편로그인 시작(login|link|reauth) → {url} + flow 쿠키
    GET    /api/account/oauth/{p}/callback      제공자에서 돌아오는 곳 → 303
    GET    /api/account/oauth/pending           첫 간편로그인의 가입 화면 정보
    POST   /api/account/oauth/complete          동의하고 가입 완료 → 세션 쿠키
    DELETE /api/account/identities/{p}          간편로그인 연결 해제(재인증 필요)
    POST   /api/account/delete                  회원탈퇴(재인증 필요, {"confirm":"탈퇴"})
    GET    /api/account/my · POST/PATCH/DELETE /applications · POST/PUT/DELETE /resumes  (지원 기록)

backend 에서 유일하게 DB 에 쓰는 기능이다(app_* 표만, db/migrations/021·022). 규칙은 AppSec spec_v1.
`/api/account/*` 의 모든 쓰기는 미들웨어(AccountGuard) 한 곳에서 Origin·Content-Type 을 본다(CSRF, §4.4) —
경로마다 잊지 않게. 응답에는 no-store 를 붙인다(§8.1).
"""
from __future__ import annotations

import json

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import JSONResponse, RedirectResponse
from starlette.concurrency import run_in_threadpool

from app.features.fit import service as fit_service
from app.features.jobs import service as jobs_service
from app.features.jobs.schemas import JobsQuery, jobs_query
from app.core import config
from app.features.account import deps, guard, service
from app.features.account.schemas import (
    PreferencesIn,
    ApplicationIn, ApplicationPatch, DeleteAccount, Empty, Login, OAuthComplete, OAuthStart, PasswordIn,
    Reauth, ResumeIn, Signup,
)

PREFIX = "/api/account"
router = APIRouter(prefix=PREFIX, tags=["account"])
CSRF_MESSAGE = "다른 사이트에서 온 요청은 받지 않습니다"


# ── 요청 도우미 ───────────────────────────────────────────

def _ctx(request: Request) -> service.Ctx:
    peer = request.client.host if request.client else None
    return service.Ctx(ip=guard.client_ip(peer, request.headers), ua=request.headers.get("user-agent"))


def _token(request: Request) -> str | None:
    # 설정에 맞는 이름 하나만 읽는다 — 운영에서 접두사 없는 dg_session 을 심어도 무시된다(§4.3).
    return request.cookies.get(guard.session_cookie())


def _flow_cookie(request: Request) -> str | None:
    return request.cookies.get(guard.oauth_cookie())


_user = deps.current_user     # 공개 이름은 account/deps.py — messages·integrations 가 쓰는 이 이름은 그대로 둔다


def _set(resp: Response, name: str, value: str, max_age: int) -> None:
    resp.set_cookie(name, value, max_age=max_age, httponly=True, samesite="lax",
                    secure=config.settings.auth_cookie_secure, path="/")


def _clear(resp: Response, name: str) -> None:
    resp.delete_cookie(name, path="/", secure=config.settings.auth_cookie_secure, httponly=True, samesite="lax")


def _set_session(resp: Response, sess: service.Session) -> None:
    _set(resp, guard.session_cookie(), sess.token, sess.ttl)


def _end_session(resp: Response) -> None:
    _clear(resp, guard.session_cookie())
    resp.headers["Clear-Site-Data"] = '"cookies"'


# ── 공개 ─────────────────────────────────────────────────

@router.get("/providers")
def providers() -> dict:
    return service.providers()


@router.post("/signup")
def signup(body: Signup, request: Request, response: Response) -> dict:
    user, sess = service.signup(body, _ctx(request), _token(request))
    _set_session(response, sess)
    return {"user": user}


@router.post("/login")
def login(body: Login, request: Request, response: Response) -> dict:
    user, sess = service.login(body.email, body.password, _ctx(request), _token(request))
    _set_session(response, sess)
    return {"user": user}


@router.post("/logout")
def logout(request: Request, response: Response, _: Empty | None = None) -> dict:
    service.logout(_token(request), _ctx(request))
    _end_session(response)
    return {"ok": True}


# ── 로그인한 사람 ─────────────────────────────────────────

@router.get("/me")
def me(user: dict = Depends(_user)) -> dict:
    return service.me(user)


@router.post("/reauth")
def reauth(body: Reauth, request: Request, response: Response, user: dict = Depends(_user)) -> dict:
    sess = service.reauth_password(user, _token(request), body.password, _ctx(request))
    _set_session(response, sess)
    return {"ok": True}


@router.post("/password")
def password(body: PasswordIn, request: Request, response: Response, user: dict = Depends(_user)) -> dict:
    sess = service.change_password(user, _token(request), body, _ctx(request))
    _set_session(response, sess)
    return {"ok": True}


@router.get("/sessions")
def sessions(user: dict = Depends(_user)) -> dict:
    return service.list_sessions(user)


@router.post("/sessions/logout-others")
def logout_others(request: Request, _: Empty | None = None, user: dict = Depends(_user)) -> dict:
    return {"ok": True, "ended": service.logout_others(user, _ctx(request))}


@router.delete("/sessions/{sid}")
def revoke_session(sid: str, request: Request, response: Response, user: dict = Depends(_user)) -> dict:
    if service.revoke_session(user, sid, _ctx(request)):
        _end_session(response)
    return {"ok": True}


@router.delete("/identities/{provider}")
def unlink(provider: str, request: Request, response: Response, user: dict = Depends(_user)) -> dict:
    sess = service.unlink_identity(user, _token(request), provider, _ctx(request))
    _set_session(response, sess)
    return {"ok": True}


@router.post("/delete")
def delete_account(body: DeleteAccount, request: Request, response: Response, user: dict = Depends(_user)) -> dict:
    service.delete_account(user, body.confirm, _ctx(request))
    _end_session(response)
    _clear(response, guard.oauth_cookie())
    return {"ok": True}


# ── 간편로그인 ────────────────────────────────────────────

@router.post("/oauth/{provider}/start")
def oauth_start(provider: str, body: OAuthStart, request: Request, response: Response) -> dict:
    url, flow_secret = service.oauth_start(provider, body.intent, body.next, _ctx(request), _token(request))
    _set(response, guard.oauth_cookie(), flow_secret, 600)
    return {"url": url}


@router.get("/oauth/{provider}/callback", include_in_schema=False)
def oauth_callback(provider: str, request: Request) -> RedirectResponse:
    """CSRF 검사의 유일한 예외(제공자에서 오는 최상위 GET) — state 와 flow 쿠키가 지킨다."""
    r = service.oauth_callback(provider, request.query_params, _flow_cookie(request), _token(request),
                               _ctx(request))
    resp = RedirectResponse(config.settings.auth_public_origin + r.location, status_code=303)
    if r.signup_cookie:
        _set(resp, guard.oauth_cookie(), r.signup_cookie, 600)
    else:
        _clear(resp, guard.oauth_cookie())
    if r.session:
        _set_session(resp, r.session)
    return resp


@router.get("/oauth/pending")
def oauth_pending(request: Request) -> dict:
    return service.oauth_pending(_flow_cookie(request))


@router.post("/oauth/complete")
def oauth_complete(body: OAuthComplete, request: Request, response: Response) -> dict:
    user, sess = service.oauth_complete(body, _flow_cookie(request), _ctx(request), _token(request))
    _clear(response, guard.oauth_cookie())
    _set_session(response, sess)
    return {"user": user}


# ── 내 지원 기록·이력서 ───────────────────────────────────

@router.get("/my")
def my(user: dict = Depends(_user)) -> dict:
    return service.my_page(user["id"])


@router.post("/applications")
def add_application(body: ApplicationIn, user: dict = Depends(_user)) -> dict:
    return service.add_application(user["id"], body)


@router.patch("/applications/{aid}")
def edit_application(aid: int, body: ApplicationPatch, user: dict = Depends(_user)) -> dict:
    return service.edit_application(user["id"], aid, body)


@router.delete("/applications/{aid}")
def delete_application(aid: int, user: dict = Depends(_user)) -> dict:
    service.remove_application(user["id"], aid)
    return {"ok": True}


@router.get("/preferences")
def get_preferences(user: dict = Depends(_user)) -> dict:
    """관심 분야 — 없으면 빈 값(apply_default=true)."""
    return service.preferences(user["id"])


@router.put("/preferences")
def put_preferences(body: PreferencesIn, user: dict = Depends(_user)) -> dict:
    return service.save_preferences(user["id"], body)


@router.get("/fit")
def fit(limit: int = 3000, user: dict = Depends(_user)) -> dict:
    """나에게 맞는 순서 — 관심 분야 + 이력서 기준. 홈·캘린더·재공고가 화면에서 줄 세울 때 쓴다."""
    return fit_service.public_ranking(user["id"], max(1, min(limit, 20000)))


@router.get("/fit/jobs")
def fit_jobs(q: JobsQuery = Depends(jobs_query), user: dict = Depends(_user)) -> dict:
    """잡 리스트를 맞춤순으로 — /api/jobs 와 같은 모양. 관심 분야·이력서가 없으면 평소 순서."""
    if q.closed != "hide":           # 맞춤순은 모집중 공고 기준 — 마감 포함·마감만 보기는 평소 순서
        return jobs_service.list_jobs(q)
    ids = fit_service.order_ids(user["id"])
    return jobs_service.list_jobs_ordered(q, ids) if ids else jobs_service.list_jobs(q)


@router.post("/resumes")
def add_resume(body: ResumeIn, user: dict = Depends(_user)) -> dict:
    return service.add_resume(user["id"], body)


@router.put("/resumes/{rid}")
def edit_resume(rid: int, body: ResumeIn, user: dict = Depends(_user)) -> dict:
    return service.edit_resume(user["id"], rid, body)


@router.delete("/resumes/{rid}")
def delete_resume(rid: int, user: dict = Depends(_user)) -> dict:
    service.remove_resume(user["id"], rid)
    return {"ok": True}


# ── 미들웨어·오류 ─────────────────────────────────────────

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
            ctx = service.Ctx(ip=guard.client_ip(client[0] if client else None, headers), ua=headers.get("user-agent"))
            await run_in_threadpool(service.csrf_rejected, ctx, f"{method} {path}"[:100])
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

    @app.exception_handler(service.Unauthorized)
    async def _unauth(_: Request, e: service.Unauthorized) -> JSONResponse:
        return JSONResponse({"detail": {"error": e.message}}, status_code=401)

    @app.exception_handler(service.Forbidden)
    async def _forbidden(_: Request, e: service.Forbidden) -> JSONResponse:
        return JSONResponse({"detail": {"error": e.message}}, status_code=403)

    @app.exception_handler(service.TooMany)
    async def _too_many(_: Request, e: service.TooMany) -> JSONResponse:
        return JSONResponse({"detail": {"error": e.message}}, status_code=429, headers={"Retry-After": "900"})
