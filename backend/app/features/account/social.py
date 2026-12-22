"""간편로그인 흐름(spec_v1 §5) — 시작·콜백·첫 가입(동의)·연결 해제. 제공자 HTTP·id_token 대조는 `oauth`.

flow 쿠키(브라우저 바인딩)와 state(요청 바인딩)는 서로 다른 값이고, flow 는 꺼내면서 지운다(1회용).
"""
from __future__ import annotations

import secrets
from dataclasses import dataclass

import psycopg

from app.core import config
from app.core.exceptions import BadRequest, NotFound
from app.features.account import guard, oauth
from app.features.account import repository as repo
from app.features.account import security as sec
from app.features.account.audit import Ctx, event
from app.features.account.exceptions import TooMany
from app.features.account.schemas import OAuthComplete
from app.features.account.service import CONSENT_NEEDED, clean_name, public_user
from app.features.account.sessions import Session, current_user, need_fresh, open_session, rotate, session_of


def _provider(name: str) -> oauth.Provider:
    p = oauth.get(name)
    if not p:
        raise NotFound("지원하지 않는 로그인 방법입니다")
    return p


def providers() -> dict:
    return {"providers": oauth.enabled()}


def oauth_start(name: str, intent: str, next_raw: str | None, ctx: Ctx, token: str | None) -> tuple[str, str]:
    """(제공자 인가 URL, flow 쿠키 값). flow 쿠키와 state 는 서로 다른 값이다(RFC 9700 §2.1)."""
    p = _provider(name)
    _, over = repo.reserve_attempts(((sec.key_hash("oauth-ip", ctx.ip), 10, 30),))   # 시작은 모두 센다(§3)
    if over:
        raise TooMany("시도가 많아요. 잠시 뒤에 다시 해 주세요")
    uid = None
    if intent in ("link", "reauth"):
        u = current_user(token)
        if intent == "link":
            need_fresh(u)
        uid = u["id"]
    default = "/me?tab=account" if intent != "login" else "/me"
    nxt = guard.safe_next(next_raw, default)
    flow_secret = secrets.token_urlsafe(32)
    state, nonce, verifier = secrets.token_urlsafe(32), secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    repo.create_flow(sec.token_hash(flow_secret), provider=p.name, intent=intent, state=state, nonce=nonce,
                     verifier=verifier, user_id=uid, next_path=nxt)
    event("oauth_start", ctx, user_id=uid, method=p.name, detail=intent)
    if p.legacy:
        event("naver_legacy", ctx, user_id=uid, method=p.name)
    url = oauth.authorize_url(p, state=state, nonce=nonce, challenge=sec.pkce_challenge(verifier), intent=intent)
    return url, flow_secret


@dataclass
class CallbackResult:
    location: str                       # 공개 주소 뒤에 붙일 경로(검사한 것만)
    session: Session | None = None      # 새로 굽거나 회전한 세션 쿠키
    signup_cookie: str | None = None    # 가입 단계로 넘길 새 flow 쿠키


def _fail_path(intent: str | None, reason: str) -> str:
    if intent in ("link", "reauth"):
        return f"/me?tab=account&error={reason}"
    return f"/login?error={reason}"


def oauth_callback(name: str, params, flow_cookie: str | None, session_token: str | None,
                   ctx: Ctx) -> CallbackResult:
    """제공자에서 돌아온 최상위 GET. 무엇이 틀려도 정해진 사유 코드로 화면에 돌려보낸다."""
    p = _provider(name)
    intent = None
    try:
        # ① 브라우저 바인딩(쿠키) → flow. 꺼내면서 지운다(1회용 — 실패해도 지워진다).
        flow = repo.take_flow(sec.token_hash(flow_cookie)) if flow_cookie and len(flow_cookie) <= 200 else None
        if not flow:
            raise oauth.OAuthFail("expired", "no_flow")
        intent = flow["intent"]
        if flow["expired"] or flow["stage"] != "start":
            raise oauth.OAuthFail("expired", "flow_expired")
        # ② mix-up 방어 — 경로의 제공자와 flow 의 제공자가 같아야 한다.
        if flow["provider"] != p.name:
            raise oauth.OAuthFail("failed", "provider_mismatch")
        # ③ 요청 바인딩(state)
        state = params.get("state") or ""
        if not secrets.compare_digest(state.encode(), flow["state"].encode()):
            raise oauth.OAuthFail("failed", "state_mismatch")
        if params.get("error"):
            raise oauth.OAuthFail("cancelled", f"provider_error:{str(params.get('error'))[:40]}")
        code = params.get("code") or ""
        if not code or len(code) > 2048:
            raise oauth.OAuthFail("failed", "no_code")
        prof = oauth.fetch_identity(p, code=code, verifier=flow["code_verifier"], state=flow["state"],
                                    nonce=flow["nonce"])
        return _finish(p, flow, prof, session_token, ctx)
    except oauth.OAuthFail as e:
        event("oauth_fail", ctx, method=p.name, ok=False, detail=f"{e.reason}:{e.detail}")
        return CallbackResult(_fail_path(intent, e.reason))


def _finish(p: oauth.Provider, flow: dict, prof: dict, session_token: str | None, ctx: Ctx) -> CallbackResult:
    owner = repo.identity_owner(p.name, prof["subject"])
    intent = flow["intent"]
    if intent == "login":
        if owner:
            repo.touch_identity(p.name, prof["subject"])
            sess = open_session(owner, p.name, ctx, session_token)
            event("oauth_ok", ctx, user_id=owner, method=p.name, detail="login")
            return CallbackResult(flow["next_path"], session=sess)
        # 처음 보는 신원 → 가입(동의) 단계. 이메일이 같아도 자동으로 합치지 않는다(D8).
        new_secret = secrets.token_urlsafe(32)
        repo.create_flow(sec.token_hash(new_secret), provider=p.name, intent="login", stage="signup",
                         state="", nonce="", verifier="", user_id=None, next_path=flow["next_path"],
                         profile=prof)
        return CallbackResult("/signup/social", signup_cookie=new_secret)
    # link·reauth — 콜백 때도 세션이 살아 있고 flow 를 시작한 그 사람이어야 한다.
    u = session_of(session_token)
    if not u or u["id"] != flow["user_id"]:
        raise oauth.OAuthFail("failed", "session_mismatch")
    if intent == "link":
        if owner is not None or any(i["provider"] == p.name for i in repo.identities(u["id"])):
            raise oauth.OAuthFail("already_linked", "owner" if owner else "same_provider")
        try:
            repo.add_identity(u["id"], p.name, prof["subject"], prof["email"], prof["email_verified"])
        except psycopg.errors.UniqueViolation:
            raise oauth.OAuthFail("already_linked", "race") from None
        event("identity_link", ctx, user_id=u["id"], method=p.name)
        return CallbackResult(f"/me?tab=account&linked={p.name}")
    if owner != u["id"]:
        raise oauth.OAuthFail("not_linked", "reauth_other")
    sess = rotate(session_token, mark_auth=True)
    event("reauth_ok", ctx, user_id=u["id"], method=p.name)
    return CallbackResult(flow["next_path"], session=sess)


def oauth_pending(flow_cookie: str | None) -> dict:
    row = repo.pending_flow(sec.token_hash(flow_cookie)) if flow_cookie and len(flow_cookie) <= 200 else None
    if not row:
        raise NotFound("간편로그인 시간이 지났어요. 다시 해 주세요")
    prof = row["profile"] or {}
    email, verified = prof.get("email"), bool(prof.get("email_verified"))
    # 인증된 이메일일 때만 '그 이메일의 계정이 있다' 를 알린다(네이버·미인증은 열거 방지로 안 알림).
    hint = bool(email and verified and repo.email_taken(email))
    return {"provider": row["provider"], "name": prof.get("name") or "", "email": email,
            "email_verified": verified, "hint_existing": hint}


def oauth_complete(b: OAuthComplete, flow_cookie: str | None, ctx: Ctx,
                   old_token: str | None) -> tuple[dict, Session]:
    if not (b.agree_privacy and b.age14):
        raise BadRequest(CONSENT_NEEDED)
    name = clean_name(b.name)
    if not flow_cookie or len(flow_cookie) > 200:
        raise NotFound("간편로그인 시간이 지났어요. 다시 해 주세요")
    try:
        r = repo.create_social_user(sec.token_hash(flow_cookie), name, config.settings.auth_consent_version)
    except psycopg.errors.UniqueViolation as e:
        raise BadRequest("이미 가입한 간편로그인 계정이에요. 다시 로그인해 주세요") from e
    if not r:
        raise NotFound("간편로그인 시간이 지났어요. 다시 해 주세요")
    u = r["user"]
    sess = open_session(u["id"], r["provider"], ctx, old_token)
    event("signup", ctx, user_id=u["id"], method=r["provider"])
    event("oauth_ok", ctx, user_id=u["id"], method=r["provider"], detail="signup")
    return public_user(u), sess


def unlink_identity(u: dict, token: str, provider: str, ctx: Ctx) -> Session:
    need_fresh(u)
    ids = repo.identities(u["id"])
    if provider not in {i["provider"] for i in ids}:
        raise NotFound("연결된 로그인 방법이 아닙니다")
    if not u["has_password"] and len(ids) <= 1:
        raise BadRequest("다른 로그인 방법을 먼저 만들어 주세요")
    repo.delete_identity(u["id"], provider)
    repo.delete_other_sessions(u["id"], u["sid"])
    sess = rotate(token, mark_auth=False)
    event("identity_unlink", ctx, user_id=u["id"], method=provider)
    return sess
