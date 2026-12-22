"""회원 API — 이메일 로그인·세션·간편로그인(카카오·네이버·구글)·계정 관리. 규칙은 AppSec spec_v1.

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

내 지원 기록·이력서·관심 분야는 `features/mypage`(같은 `/api/account` 아래). 모든 쓰기의 CSRF 검사와
no-store 헤더는 `middleware.AccountGuard` 한 곳에서 한다(§4.4·§8.1) — 경로마다 잊지 않게.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import RedirectResponse

from app.core import config
from app.features.account import audit, guard, service, sessions, social
from app.features.account.deps import current_user
from app.features.account.middleware import PREFIX
from app.features.account.schemas import (
    DeleteAccount, Empty, Login, OAuthComplete, OAuthStart, PasswordIn, Reauth, Signup,
)

router = APIRouter(prefix=PREFIX, tags=["account"])


# ── 요청 도우미 ───────────────────────────────────────────

def _ctx(request: Request) -> audit.Ctx:
    peer = request.client.host if request.client else None
    return audit.Ctx(ip=guard.client_ip(peer, request.headers), ua=request.headers.get("user-agent"))


def _token(request: Request) -> str | None:
    # 설정에 맞는 이름 하나만 읽는다 — 운영에서 접두사 없는 dg_session 을 심어도 무시된다(§4.3).
    return request.cookies.get(guard.session_cookie())


def _flow_cookie(request: Request) -> str | None:
    return request.cookies.get(guard.oauth_cookie())


def _set(resp: Response, name: str, value: str, max_age: int) -> None:
    resp.set_cookie(name, value, max_age=max_age, httponly=True, samesite="lax",
                    secure=config.settings.auth_cookie_secure, path="/")


def _clear(resp: Response, name: str) -> None:
    resp.delete_cookie(name, path="/", secure=config.settings.auth_cookie_secure, httponly=True, samesite="lax")


def _set_session(resp: Response, sess: sessions.Session) -> None:
    _set(resp, guard.session_cookie(), sess.token, sess.ttl)


def _end_session(resp: Response) -> None:
    _clear(resp, guard.session_cookie())
    resp.headers["Clear-Site-Data"] = '"cookies"'


# ── 공개 ─────────────────────────────────────────────────

@router.get("/providers")
def providers() -> dict:
    return social.providers()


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
    sessions.logout(_token(request), _ctx(request))
    _end_session(response)
    return {"ok": True}


# ── 로그인한 사람 ─────────────────────────────────────────

@router.get("/me")
def me(user: dict = Depends(current_user)) -> dict:
    return service.me(user)


@router.post("/reauth")
def reauth(body: Reauth, request: Request, response: Response, user: dict = Depends(current_user)) -> dict:
    sess = service.reauth_password(user, _token(request), body.password, _ctx(request))
    _set_session(response, sess)
    return {"ok": True}


@router.post("/password")
def password(body: PasswordIn, request: Request, response: Response, user: dict = Depends(current_user)) -> dict:
    sess = service.change_password(user, _token(request), body, _ctx(request))
    _set_session(response, sess)
    return {"ok": True}


@router.get("/sessions")
def my_sessions(user: dict = Depends(current_user)) -> dict:
    return sessions.list_sessions(user)


@router.post("/sessions/logout-others")
def logout_others(request: Request, _: Empty | None = None, user: dict = Depends(current_user)) -> dict:
    return {"ok": True, "ended": sessions.logout_others(user, _ctx(request))}


@router.delete("/sessions/{sid}")
def revoke_session(sid: str, request: Request, response: Response, user: dict = Depends(current_user)) -> dict:
    if sessions.revoke_session(user, sid, _ctx(request)):
        _end_session(response)
    return {"ok": True}


@router.delete("/identities/{provider}")
def unlink(provider: str, request: Request, response: Response, user: dict = Depends(current_user)) -> dict:
    sess = social.unlink_identity(user, _token(request), provider, _ctx(request))
    _set_session(response, sess)
    return {"ok": True}


@router.post("/delete")
def delete_account(body: DeleteAccount, request: Request, response: Response, user: dict = Depends(current_user)) -> dict:
    service.delete_account(user, body.confirm, _ctx(request))
    _end_session(response)
    _clear(response, guard.oauth_cookie())
    return {"ok": True}


# ── 간편로그인 ────────────────────────────────────────────

@router.post("/oauth/{provider}/start")
def oauth_start(provider: str, body: OAuthStart, request: Request, response: Response) -> dict:
    url, flow_secret = social.oauth_start(provider, body.intent, body.next, _ctx(request), _token(request))
    _set(response, guard.oauth_cookie(), flow_secret, 600)
    return {"url": url}


@router.get("/oauth/{provider}/callback", include_in_schema=False)
def oauth_callback(provider: str, request: Request) -> RedirectResponse:
    """CSRF 검사의 유일한 예외(제공자에서 오는 최상위 GET) — state 와 flow 쿠키가 지킨다."""
    r = social.oauth_callback(provider, request.query_params, _flow_cookie(request), _token(request),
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
    return social.oauth_pending(_flow_cookie(request))


@router.post("/oauth/complete")
def oauth_complete(body: OAuthComplete, request: Request, response: Response) -> dict:
    user, sess = social.oauth_complete(body, _flow_cookie(request), _ctx(request), _token(request))
    _clear(response, guard.oauth_cookie())
    _set_session(response, sess)
    return {"user": user}
