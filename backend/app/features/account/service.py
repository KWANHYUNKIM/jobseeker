"""회원·내 정보 규칙 — 가입·로그인·세션·간편로그인·계정 관리(AppSec spec_v1)와 지원 기록·집계."""
from __future__ import annotations

import datetime as dt
import random
import re
import secrets
import sys
import threading
import time
from dataclasses import dataclass

import psycopg

from app.core import config
from app.core.exceptions import BadRequest, NotFound
from app.features.account import guard, oauth, passwords, stages
from app.features.account import repository as repo
from app.features.account import security as sec
from app.features.account.schemas import (
    PreferencesIn,
    ApplicationIn, ApplicationPatch, OAuthComplete, PasswordIn, ResumeIn, Signup,
)

_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
LOGIN_FAIL = "이메일 또는 비밀번호가 맞지 않습니다"
THROTTLED = "시도가 많아요. 15분 뒤에 다시 하거나 간편로그인을 써 주세요"
CONSENT_NEEDED = "필수 항목(만 14세 이상, 개인정보 수집·이용)에 동의해 주세요"
MAX_SESSIONS = 10


def S():  # noqa: N802
    return config.settings


# ── 예외(라우터 install 이 상태 코드로 바꾼다) ──────────────────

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


@dataclass(frozen=True)
class Ctx:
    """요청의 바깥 정보 — 진짜 IP(신뢰 프록시의 X-Real-IP), 기기."""
    ip: str
    ua: str | None

    @property
    def ip_prefix(self) -> str | None:
        return guard.ip_prefix(self.ip)

    @property
    def ua200(self) -> str | None:
        return self.ua[:200] if self.ua else None


@dataclass
class Session:
    """새로 발급하거나 회전한 세션 — 라우터가 쿠키로 굽는다. 토큰 원문은 응답 본문에 싣지 않는다."""
    token: str
    ttl: int


# ── 감사 이벤트 ───────────────────────────────────────────

def event(kind: str, ctx: Ctx | None, *, user_id: int | None = None, method: str | None = None,
          ok: bool = True, email_hash: str | None = None, detail: str | None = None) -> None:
    """남길 것만 남긴다(§8.2). 비밀번호·토큰·code·state·쿠키·이메일 원문은 여기로 오지 않는다.
    기록이 실패해도 로그인은 막지 않는다(경고만)."""
    try:
        repo.add_event(kind, user_id=user_id, method=method, ok=ok,
                       ip_prefix=ctx.ip_prefix if ctx else None, ua=ctx.ua200 if ctx else None,
                       email_hash=email_hash, detail=(detail or None) and detail[:100])
    except psycopg.Error as e:
        print(f"[account] 이벤트 기록 실패({kind}): {type(e).__name__}", file=sys.stderr, flush=True)


# 무인증으로 얼마든지 부를 수 있는 시끄러운 이벤트 — 키(IP·이메일 해시)마다 창당 한 번만 남기고, 30일만 둔다.
# 예전엔 잘못된 Origin 의 POST 한 번 = 이벤트 한 줄이라 디스크를 부풀릴 수 있었다(펜테스트 P1-P1).
NOISY_KINDS = ("csrf_reject", "login_throttled", "signup_throttled", "stuffing_alert", "hibp_unavailable")
NOISY_DAYS = 30
NOISY_WINDOW_MIN = 15
NOISY_CAP = 300                    # 프로세스당 종류별 15분 상한(키를 바꿔 가며 와도 여기서 멈춘다)
_once: dict[str, float] = {}
_cap: dict[str, tuple[float, int]] = {}
_once_lock = threading.Lock()


def _first_time(kind: str, key: str, now: float) -> bool:
    """메모리 안에서 먼저 거른다 — 같은 키가 연달아 오면 DB 를 읽지도 않는다."""
    window = NOISY_WINDOW_MIN * 60
    with _once_lock:
        if len(_once) > 20000:
            for k in [k for k, t in _once.items() if t <= now]:
                del _once[k]
            if len(_once) > 20000:
                _once.clear()
        if _once.get(key, 0) > now:
            return False
        _once[key] = now + window
        start, n = _cap.get(kind, (now, 0))
        if now - start > window:
            start, n = now, 0
        _cap[kind] = (start, n + 1)
        if n + 1 > NOISY_CAP:
            if n + 1 == NOISY_CAP + 1:
                print(f"[account] 경고: {kind} 이 15분에 {NOISY_CAP}건을 넘어 기록을 멈춤", file=sys.stderr, flush=True)
            return False
    return True


def event_once(kind: str, ctx: Ctx | None, dedupe: str, **kw) -> None:          # noqa: ANN003
    """감사 이벤트를 키(dedupe — IP·이메일 같은 원문, 여기서 해시한다)마다 창당 한 번만 남긴다."""
    key = sec.key_hash(f"evt:{kind}", dedupe)
    if not _first_time(kind, key, time.monotonic()):
        return
    try:
        if not repo.mark_once(key, NOISY_WINDOW_MIN):   # 다른 워커·재시작 전에 이미 남겼다
            return
    except psycopg.Error as e:
        print(f"[account] 이벤트 기록 실패({kind}): {type(e).__name__}", file=sys.stderr, flush=True)
        return
    event(kind, ctx, **kw)
    _maybe_cleanup()


def csrf_rejected(ctx: Ctx, detail: str) -> None:
    """미들웨어가 CSRF 로 거절했을 때 — IP 마다 15분에 한 줄."""
    event_once("csrf_reject", ctx, f"ip:{ctx.ip}", ok=False, detail=detail)


# ── 입력 다듬기 ───────────────────────────────────────────

def _norm_email(v: str | None) -> str:
    return (v or "").strip().lower()


def _email(v: str) -> str:
    e = _norm_email(v)
    if len(e) > 254 or not _EMAIL.match(e):
        raise BadRequest("이메일 형식이 아닙니다")
    return e


def _name(v: str) -> str:
    n = (v or "").strip()
    if not (1 <= len(n) <= 40):
        raise BadRequest("이름은 1~40자로 적어 주세요")
    return n


def _url(v: str | None) -> str | None:
    """링크는 http(s) 만 받는다 — 화면이 href 로 그대로 쓰므로 javascript: 같은 것을 막는다."""
    v = (v or "").strip()
    if not v:
        return None
    if not re.match(r"^https?://", v, re.I):
        raise BadRequest("링크는 http:// 또는 https:// 로 시작해야 합니다")
    return v


def _txt(v: str | None) -> str | None:
    v = (v or "").strip()
    return v or None


def _check_new_password(pw: str, ctx: Ctx, *, uid: int | None, email: str | None, name: str | None) -> None:
    ok, hibp_down = passwords.check(pw, email=email, name=name)
    if hibp_down:
        event_once("hibp_unavailable", ctx, "global", user_id=uid, ok=False)
    if not ok:
        raise BadRequest(passwords.MESSAGE)


def public_user(u: dict) -> dict:
    return {"id": u["id"], "email": u["email"], "name": u["name"], "created_at": u["created_at"]}


# ── 실패 제한(DB, §3) ─────────────────────────────────────

def _blocked(key: str, minutes: int, limit: int) -> bool:
    return repo.fail_count(key, minutes) >= limit


def _maybe_cleanup() -> None:
    """로그인 시도·시끄러운 이벤트 경로에서 1% 확률로 — 성공한 로그인이 없어도 정리가 돈다."""
    if random.random() < 0.01:
        try:
            repo.cleanup_fails()
            repo.cleanup_events(NOISY_KINDS, NOISY_DAYS)
        except psycopg.Error as e:
            print(f"[account] 정리 실패: {type(e).__name__}", file=sys.stderr, flush=True)


def _stuffing_check(ctx: Ctx) -> None:
    n = repo.event_count("login_fail", 15)
    if n == 501 or (n > 501 and n % 250 == 1):
        print(f"[account] 경고: 15분에 로그인 실패 {n}회 — 자격 증명 대입 의심", file=sys.stderr, flush=True)
        event_once("stuffing_alert", ctx, "global", ok=False, detail=f"fails15m={n}")


# ── 세션 ─────────────────────────────────────────────────

def _open_session(uid: int, method: str, ctx: Ctx, old_token: str | None) -> Session:
    """새 세션. 요청에 이미 있던 세션은 지운다(ASVS 7.2.4, F14)."""
    if old_token:
        repo.delete_session(sec.token_hash(old_token))
    tok = sec.new_token()
    row = repo.create_session(sec.token_hash(tok), sec.new_sid(), uid, days=S().auth_session_absolute_days,
                              idle_days=S().auth_session_idle_days, method=method, ua=ctx.ua200,
                              ip_prefix=ctx.ip_prefix, max_sessions=MAX_SESSIONS)
    repo.touch_login(uid)
    repo.cleanup_events(NOISY_KINDS, NOISY_DAYS)
    return Session(tok, int(row["ttl"]))


def _rotate(old_token: str, *, mark_auth: bool) -> Session:
    tok = sec.new_token()
    row = repo.rotate_session(sec.token_hash(old_token), sec.token_hash(tok), mark_auth=mark_auth)
    if not row:
        raise Unauthorized("로그인이 만료되었습니다")
    return Session(tok, int(row["ttl"]))


def session_of(token: str | None) -> dict | None:
    if not token or len(token) > 200:
        return None
    s = S()
    u = repo.session_user(sec.token_hash(token), idle_days=s.auth_session_idle_days,
                          reauth_minutes=s.auth_reauth_minutes)
    if u and u["stale"]:
        repo.touch_session(sec.token_hash(token))   # 5분 넘게 지났을 때만 갱신(쓰기 줄이기)
    return u


def current_user(token: str | None) -> dict:
    if not token:
        raise Unauthorized()
    u = session_of(token)
    if not u:
        raise Unauthorized("로그인이 만료되었습니다")
    return u


def _need_fresh(u: dict) -> None:
    if not u.get("auth_fresh"):
        raise reauth_required()


def me(u: dict) -> dict:
    d = repo.user_detail(u["id"]) or u
    ids = [{"provider": i["provider"], "email": i["email"], "created_at": i["created_at"]}
           for i in repo.identities(u["id"])]
    return {"user": {**public_user(d), "has_password": bool(d["has_password"]), "identities": ids},
            "session": {"sid": u["sid"], "auth_fresh": bool(u["auth_fresh"]), "method": u["method"]}}


def logout(token: str | None, ctx: Ctx) -> None:
    if token and len(token) <= 200:
        uid = repo.delete_session(sec.token_hash(token))
        if uid:
            event("logout", ctx, user_id=uid)


def list_sessions(u: dict) -> dict:
    rows = repo.sessions(u["id"], S().auth_session_idle_days)
    return {"sessions": [{"sid": r["sid"], "current": r["sid"] == u["sid"], "method": r["method"],
                          "created_at": r["created_at"], "last_seen_at": r["last_seen_at"],
                          "ua_label": guard.ua_label(r["ua"]), "ip_prefix": r["ip_prefix"]} for r in rows]}


def revoke_session(u: dict, sid: str, ctx: Ctx) -> bool:
    """내 세션 하나 끝내기. 남의 sid 는 404. 지금 세션이면 True(쿠키도 지운다)."""
    if not re.fullmatch(r"[0-9a-f]{32}", sid or "") or not repo.delete_session_sid(u["id"], sid):
        raise NotFound("세션을 찾을 수 없습니다")
    event("session_revoke", ctx, user_id=u["id"])
    return sid == u["sid"]


def logout_others(u: dict, ctx: Ctx) -> int:
    _need_fresh(u)
    n = repo.delete_other_sessions(u["id"], u["sid"])
    event("logout_others", ctx, user_id=u["id"], detail=f"ended={n}")
    return n


# ── 가입·로그인·재인증 ─────────────────────────────────────

def signup(body: Signup, ctx: Ctx, old_token: str | None) -> tuple[dict, Session]:
    key = sec.key_hash("signup-ip", ctx.ip)
    if _blocked(key, 60, 5):
        event_once("signup_throttled", ctx, f"ip:{ctx.ip}", method="password", ok=False)
        raise TooMany("가입 시도가 많아요. 1시간 뒤에 다시 하거나 간편로그인을 써 주세요")
    repo.add_fails(key)                      # 성공도 센다(IP당 1시간 5회, F5 대량 확인 방지)
    if not (body.agree_privacy and body.age14):
        raise BadRequest(CONSENT_NEEDED)
    email = _email(body.email)
    name = _name(body.name)
    _check_new_password(body.password, ctx, uid=None, email=email, name=name)
    if repo.email_taken(email):
        raise BadRequest("이미 가입한 이메일이에요. 로그인해 주세요")
    try:
        u = repo.create_user(email, name, sec.hash_password(body.password), S().auth_consent_version)
    except psycopg.errors.UniqueViolation as e:
        raise BadRequest("이미 가입한 이메일이에요. 로그인해 주세요") from e
    sess = _open_session(u["id"], "password", ctx, old_token)
    event("signup", ctx, user_id=u["id"], method="password")
    return public_user(u), sess


def login(email_raw: str, password: str, ctx: Ctx, old_token: str | None) -> tuple[dict, Session]:
    """응답(상태·본문·시간)이 '없는 이메일 / 틀린 비밀번호 / 소셜 전용 / 형식 오류' 에서 같아야 한다(§3)."""
    email = _norm_email(email_raw)
    k_email, k_ip = sec.key_hash("email", email), sec.key_hash("ip", ctx.ip)
    _maybe_cleanup()
    ip_blocked = _blocked(k_ip, 15, 30)
    if ip_blocked or _blocked(k_email, 15, 10):
        # 막힌 뒤의 시도마다 남기지 않는다 — 막힌 키(IP 또는 이메일)마다 15분에 한 줄.
        event_once("login_throttled", ctx, f"ip:{ctx.ip}" if ip_blocked else f"email:{email}",
                   method="password", ok=False, email_hash=sec.email_hash(email))
        raise TooMany()
    u = repo.user_by_email(email) if _EMAIL.match(email) else None
    ok = rehash = False
    if u and u["pw_hash"]:
        ok, rehash = sec.verify_password(password, u["pw_hash"])
    else:
        sec.burn(password)                   # 시간 맞추기 — scrypt 는 늘 한 번 돈다(F4)
    if not ok:
        repo.add_fails(k_email, k_ip)        # 없는 이메일도 똑같이 센다
        event("login_fail", ctx, user_id=u["id"] if u else None, method="password", ok=False,
              email_hash=None if u else sec.email_hash(email))
        _stuffing_check(ctx)
        raise Unauthorized(LOGIN_FAIL)
    # 성공해도 이메일 키는 지우지 않는다(자기 계정으로 카운터를 되돌리지 못하게).
    if rehash:
        repo.update_hash(u["id"], sec.hash_password(password))
    sess = _open_session(u["id"], "password", ctx, old_token)
    event("login_ok", ctx, user_id=u["id"], method="password")
    return public_user(u), sess


def _user_throttle(uid: int) -> str:
    key = sec.key_hash("reauth-user", str(uid))
    if _blocked(key, 15, 5):
        raise TooMany("시도가 많아요. 15분 뒤에 다시 해 주세요")
    return key


def reauth_password(u: dict, token: str, password: str, ctx: Ctx) -> Session:
    key = _user_throttle(u["id"])
    h = repo.user_pw_hash(u["id"])
    ok = False
    if h:
        ok, _ = sec.verify_password(password, h)
    else:
        sec.burn(password)
    if not ok:
        repo.add_fails(key)
        event("reauth_fail", ctx, user_id=u["id"], method="password", ok=False)
        raise Unauthorized("비밀번호가 맞지 않습니다")
    sess = _rotate(token, mark_auth=True)
    event("reauth_ok", ctx, user_id=u["id"], method="password")
    return sess


def change_password(u: dict, token: str, b: PasswordIn, ctx: Ctx) -> Session:
    """변경(현재 비밀번호 필요) 또는 설정(소셜 전용 — 재인증 10분 안 + 이메일). 다른 세션은 모두 끝낸다."""
    uid = u["id"]
    h = repo.user_pw_hash(uid)
    new_email = None
    if h:
        key = _user_throttle(uid)
        ok, _ = sec.verify_password(b.current_password or "", h)
        if not ok:
            repo.add_fails(key)
            event("reauth_fail", ctx, user_id=uid, method="password", ok=False, detail="password_change")
            raise Unauthorized("현재 비밀번호가 맞지 않습니다")
        email = u["email"]
    else:
        _need_fresh(u)
        if u["email"]:
            raise BadRequest("이미 이메일이 있는 계정입니다")
        new_email = _email(b.email or "")
        if repo.email_taken(new_email):
            raise BadRequest("이미 다른 계정이 쓰는 이메일이에요")
        email = new_email
    _check_new_password(b.new_password, ctx, uid=uid, email=email, name=u["name"])
    try:
        if not repo.set_password(uid, sec.hash_password(b.new_password), new_email):
            raise BadRequest("비밀번호를 바꾸지 못했습니다")
    except psycopg.errors.UniqueViolation as e:
        raise BadRequest("이미 다른 계정이 쓰는 이메일이에요") from e
    repo.delete_other_sessions(uid, u["sid"])     # ASVS 7.4.3
    sess = _rotate(token, mark_auth=True)
    event("password_change" if h else "password_set", ctx, user_id=uid, method="password")
    return sess


def delete_account(u: dict, confirm: str, ctx: Ctx) -> None:
    _need_fresh(u)
    if confirm != "탈퇴":
        raise BadRequest("확인 칸에 '탈퇴'를 적어 주세요")
    for i in repo.identities(u["id"]):
        if i["provider"] == "kakao":
            oauth.kakao_unlink(i["subject"])   # Admin 키가 있을 때만. 실패해도 진행
    repo.delete_user(u["id"])
    event("account_delete", ctx)            # user_id 없이


# ── 간편로그인(§5) ─────────────────────────────────────────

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
    key = sec.key_hash("oauth-ip", ctx.ip)
    if _blocked(key, 10, 30):
        raise TooMany("시도가 많아요. 잠시 뒤에 다시 해 주세요")
    repo.add_fails(key)
    uid = None
    if intent in ("link", "reauth"):
        u = current_user(token)
        if intent == "link":
            _need_fresh(u)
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
            sess = _open_session(owner, p.name, ctx, session_token)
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
    sess = _rotate(session_token, mark_auth=True)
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
    name = _name(b.name)
    if not flow_cookie or len(flow_cookie) > 200:
        raise NotFound("간편로그인 시간이 지났어요. 다시 해 주세요")
    try:
        r = repo.create_social_user(sec.token_hash(flow_cookie), name, S().auth_consent_version)
    except psycopg.errors.UniqueViolation as e:
        raise BadRequest("이미 가입한 간편로그인 계정이에요. 다시 로그인해 주세요") from e
    if not r:
        raise NotFound("간편로그인 시간이 지났어요. 다시 해 주세요")
    u = r["user"]
    sess = _open_session(u["id"], r["provider"], ctx, old_token)
    event("signup", ctx, user_id=u["id"], method=r["provider"])
    event("oauth_ok", ctx, user_id=u["id"], method=r["provider"], detail="signup")
    return public_user(u), sess


def unlink_identity(u: dict, token: str, provider: str, ctx: Ctx) -> Session:
    _need_fresh(u)
    ids = repo.identities(u["id"])
    if provider not in {i["provider"] for i in ids}:
        raise NotFound("연결된 로그인 방법이 아닙니다")
    if not u["has_password"] and len(ids) <= 1:
        raise BadRequest("다른 로그인 방법을 먼저 만들어 주세요")
    repo.delete_identity(u["id"], provider)
    repo.delete_other_sessions(u["id"], u["sid"])
    sess = _rotate(token, mark_auth=False)
    event("identity_unlink", ctx, user_id=u["id"], method=provider)
    return sess


# ── 이력서 ───────────────────────────────────────────────

def add_resume(uid: int, b: ResumeIn) -> dict:
    return repo.create_resume(uid, b.title.strip(), _url(b.url), _txt(b.note))


def edit_resume(uid: int, rid: int, b: ResumeIn) -> dict:
    r = repo.update_resume(uid, rid, b.title.strip(), _url(b.url), _txt(b.note))
    if not r:
        raise NotFound("이력서를 찾을 수 없습니다")
    return r


def remove_resume(uid: int, rid: int) -> None:
    if not repo.delete_resume(uid, rid):
        raise NotFound("이력서를 찾을 수 없습니다")


def owned_resume(uid: int, rid: int) -> None:
    """내 이력서인지 — 남의 id 는 없는 id 와 같은 답(404). 다른 기능(resume_review)이 쓰는 공개 이름."""
    if not repo.resume_owned(uid, rid):
        raise NotFound("이력서를 찾을 수 없습니다")


def _check_resume(uid: int, rid: int | None) -> None:
    if rid is not None and not repo.resume_owned(uid, rid):
        raise NotFound("이력서를 찾을 수 없습니다")   # 남의 id 는 없는 id 와 같은 답(owned_resume 과 같다)


# ── 지원 기록 ─────────────────────────────────────────────

def add_application(uid: int, b: ApplicationIn) -> dict:
    _check_resume(uid, b.resume_id)
    ref_id = _txt(b.ref_id) if b.ref_kind != "manual" else None
    if ref_id and repo.application_by_ref(uid, b.ref_kind, ref_id):
        raise BadRequest("이미 내 지원 기록에 있습니다")
    d = {
        "ref_kind": b.ref_kind, "ref_id": ref_id, "title": b.title.strip(), "company": _txt(b.company),
        "url": _url(b.url), "resume_id": b.resume_id, "stage": b.stage,
        "reached": stages.next_reached("applied", b.stage), "note": _txt(b.note),
    }
    d["applied_on"] = b.applied_on or dt.date.today()
    try:
        return repo.create_application(uid, d)
    except psycopg.errors.UniqueViolation as e:
        raise BadRequest("이미 내 지원 기록에 있습니다") from e


def edit_application(uid: int, aid: int, b: ApplicationPatch) -> dict:
    cur = repo.application(uid, aid)
    if not cur:
        raise NotFound("지원 기록을 찾을 수 없습니다")
    f: dict = {}
    if b.title is not None:
        f["title"] = b.title.strip()
    if b.company is not None:
        f["company"] = _txt(b.company)
    if b.url is not None:
        f["url"] = _url(b.url)
    if b.note is not None:
        f["note"] = _txt(b.note)
    if b.applied_on is not None:
        f["applied_on"] = b.applied_on
    if b.clear_resume:
        f["resume_id"] = None
    elif b.resume_id is not None:
        _check_resume(uid, b.resume_id)
        f["resume_id"] = b.resume_id
    event = None
    if b.stage is not None and b.stage != cur["stage"]:
        f["stage"] = b.stage
        f["reached"] = stages.next_reached(cur["reached"], b.stage)
        event = {"stage": b.stage, "on_date": b.stage_on, "note": _txt(b.stage_note)}
    if not f:
        return cur
    return repo.update_application(uid, aid, f, event)


def remove_application(uid: int, aid: int) -> None:
    if not repo.delete_application(uid, aid):
        raise NotFound("지원 기록을 찾을 수 없습니다")


def my_page(uid: int) -> dict:
    """내 정보 한 장 — 지원 기록(단계 이력 포함)·이력서·집계."""
    apps = repo.applications(uid)
    res = repo.resumes(uid)
    evs: dict[int, list[dict]] = {}
    for e in repo.events(uid):
        evs.setdefault(e["application_id"], []).append(
            {"stage": e["stage"], "on_date": e["on_date"], "note": e["note"]})
    for a in apps:
        a["events"] = evs.get(a["id"], [])
    return {"applications": apps, "resumes": res, "summary": stages.summary(apps, res),
            "labels": stages.LABELS}


# ── 관심 분야(025) — 공고 화면들이 처음 필터로 쓴다 ─────────────────

PREF_ROLES = ("AI/ML", "백엔드", "프론트엔드", "DevOps/인프라", "데이터", "모바일", "펌웨어/임베디드",
              "풀스택", "보안", "QA", "게임")
PREF_CAREERS = ("신입/무관", "1-2년", "3-4년", "5-7년", "8년+")
PREF_REGIONS = ("서울", "경기", "인천", "부산", "대구", "광주", "대전", "울산", "세종", "강원", "충북", "충남",
                "전북", "전남", "경북", "경남", "제주", "해외·원격")
PREF_SIZES = ("대기업", "중견기업", "중소기업")
_STACK = re.compile(r"^[\w.+#/ -]{1,40}$")
EMPTY_PREF = {"roles": [], "careers": [], "regions": [], "sizes": [], "stacks": [], "apply_default": True, "updated_at": None}


def _pick(values: list[str], allowed: tuple[str, ...]) -> list[str]:
    """허용 목록에 있는 것만, 순서는 허용 목록 순서, 겹침 없이."""
    got = {v.strip() for v in values if isinstance(v, str)}
    return [a for a in allowed if a in got]


def clean_preferences(b: "PreferencesIn") -> dict:
    stacks = []
    for s in b.stacks:
        s = (s or "").strip()
        if s and _STACK.match(s) and s.lower() not in {x.lower() for x in stacks}:
            stacks.append(s)
    return {"roles": _pick(b.roles, PREF_ROLES), "careers": _pick(b.careers, PREF_CAREERS),
            "regions": _pick(b.regions, PREF_REGIONS), "sizes": _pick(b.sizes, PREF_SIZES),
            "stacks": stacks[:20], "apply_default": bool(b.apply_default)}


def preferences(uid: int) -> dict:
    return repo.preferences(uid) or dict(EMPTY_PREF)


def save_preferences(uid: int, b: "PreferencesIn") -> dict:
    return repo.save_preferences(uid, clean_preferences(b))
