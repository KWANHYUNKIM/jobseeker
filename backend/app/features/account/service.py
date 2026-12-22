"""가입·로그인·재인증·비밀번호·탈퇴(AppSec spec_v1 §2·§3·§6). 세션은 `sessions`, 간편로그인은 `social`."""
from __future__ import annotations

import re
import sys

import psycopg

from app.core import config
from app.core.exceptions import BadRequest
from app.features.account import oauth, passwords
from app.features.account import repository as repo
from app.features.account import security as sec
from app.features.account.audit import Ctx, event, event_once, maybe_cleanup
from app.features.account.exceptions import TooMany, Unauthorized
from app.features.account.schemas import PasswordIn, Signup
from app.features.account.sessions import Session, need_fresh, open_session, rotate

_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
LOGIN_FAIL = "이메일 또는 비밀번호가 맞지 않습니다"
CONSENT_NEEDED = "필수 항목(만 14세 이상, 개인정보 수집·이용)에 동의해 주세요"


# ── 입력 다듬기 ───────────────────────────────────────────

def _norm_email(v: str | None) -> str:
    return (v or "").strip().lower()


def _email(v: str) -> str:
    e = _norm_email(v)
    if len(e) > 254 or not _EMAIL.match(e):
        raise BadRequest("이메일 형식이 아닙니다")
    return e


def clean_name(v: str) -> str:
    n = (v or "").strip()
    if not (1 <= len(n) <= 40):
        raise BadRequest("이름은 1~40자로 적어 주세요")
    return n


def _check_new_password(pw: str, ctx: Ctx, *, uid: int | None, email: str | None, name: str | None) -> None:
    ok, hibp_down = passwords.check(pw, email=email, name=name)
    if hibp_down:
        event_once("hibp_unavailable", ctx, "global", user_id=uid, ok=False)
    if not ok:
        raise BadRequest(passwords.MESSAGE)


def public_user(u: dict) -> dict:
    return {"id": u["id"], "email": u["email"], "name": u["name"], "created_at": u["created_at"]}


def _stuffing_check(ctx: Ctx) -> None:
    n = repo.event_count("login_fail", 15)
    if n == 501 or (n > 501 and n % 250 == 1):
        print(f"[account] 경고: 15분에 로그인 실패 {n}회 — 자격 증명 대입 의심", file=sys.stderr, flush=True)
        event_once("stuffing_alert", ctx, "global", ok=False, detail=f"fails15m={n}")


def me(u: dict) -> dict:
    d = repo.user_detail(u["id"]) or u
    ids = [{"provider": i["provider"], "email": i["email"], "created_at": i["created_at"]}
           for i in repo.identities(u["id"])]
    return {"user": {**public_user(d), "has_password": bool(d["has_password"]), "identities": ids},
            "session": {"sid": u["sid"], "auth_fresh": bool(u["auth_fresh"]), "method": u["method"]}}


# ── 가입·로그인·재인증 ─────────────────────────────────────

def signup(body: Signup, ctx: Ctx, old_token: str | None) -> tuple[dict, Session]:
    # 성공도 센다(IP당 1시간 5회, F5 대량 확인 방지) — 그래서 적은 표시를 되돌리지 않는다.
    _, over = repo.reserve_attempts(((sec.key_hash("signup-ip", ctx.ip), 60, 5),))
    if over:
        event_once("signup_throttled", ctx, f"ip:{ctx.ip}", method="password", ok=False)
        raise TooMany("가입 시도가 많아요. 1시간 뒤에 다시 하거나 간편로그인을 써 주세요")
    if not (body.agree_privacy and body.age14):
        raise BadRequest(CONSENT_NEEDED)
    email = _email(body.email)
    name = clean_name(body.name)
    _check_new_password(body.password, ctx, uid=None, email=email, name=name)
    if repo.email_taken(email):
        raise BadRequest("이미 가입한 이메일이에요. 로그인해 주세요")
    try:
        u = repo.create_user(email, name, sec.hash_password(body.password), config.settings.auth_consent_version)
    except psycopg.errors.UniqueViolation as e:
        raise BadRequest("이미 가입한 이메일이에요. 로그인해 주세요") from e
    sess = open_session(u["id"], "password", ctx, old_token)
    event("signup", ctx, user_id=u["id"], method="password")
    return public_user(u), sess


def login(email_raw: str, password: str, ctx: Ctx, old_token: str | None) -> tuple[dict, Session]:
    """응답(상태·본문·시간)이 '없는 이메일 / 틀린 비밀번호 / 소셜 전용 / 형식 오류' 에서 같아야 한다(§3)."""
    email = _norm_email(email_raw)
    k_email, k_ip = sec.key_hash("email", email), sec.key_hash("ip", ctx.ip)
    maybe_cleanup()
    # 세기와 적기를 한 번에 — 동시에 온 요청도 한도를 넘어 비밀번호 확인까지 가지 못한다(H04c).
    marks, over = repo.reserve_attempts(((k_ip, 15, 30), (k_email, 15, 10)))
    if over:
        # 막힌 뒤의 시도마다 남기지 않는다 — 막힌 키(IP 또는 이메일)마다 15분에 한 줄.
        event_once("login_throttled", ctx, f"ip:{ctx.ip}" if over == k_ip else f"email:{email}",
                   method="password", ok=False, email_hash=sec.email_hash(email))
        raise TooMany()
    u = repo.user_by_email(email) if _EMAIL.match(email) else None
    ok = rehash = False
    if u and u["pw_hash"]:
        ok, rehash = sec.verify_password(password, u["pw_hash"])
    else:
        sec.burn(password)                   # 시간 맞추기 — scrypt 는 늘 한 번 돈다(F4)
    if not ok:                               # 없는 이메일도 똑같이 센다(적은 표시를 그대로 둔다)
        event("login_fail", ctx, user_id=u["id"] if u else None, method="password", ok=False,
              email_hash=None if u else sec.email_hash(email))
        _stuffing_check(ctx)
        raise Unauthorized(LOGIN_FAIL)
    # 이번 시도의 표시만 거둔다. 지난 실패는 지우지 않는다(자기 계정으로 카운터를 되돌리지 못하게).
    repo.release_attempts(marks)
    if rehash:
        repo.update_hash(u["id"], sec.hash_password(password))
    sess = open_session(u["id"], "password", ctx, old_token)
    event("login_ok", ctx, user_id=u["id"], method="password")
    return public_user(u), sess


def _user_throttle(uid: int) -> list:
    """재인증·비밀번호 변경 — 회원당 15분 5회. 적은 표시를 돌려주고, 성공하면 부른 쪽이 거둔다."""
    marks, over = repo.reserve_attempts(((sec.key_hash("reauth-user", str(uid)), 15, 5),))
    if over:
        raise TooMany("시도가 많아요. 15분 뒤에 다시 해 주세요")
    return marks


def reauth_password(u: dict, token: str, password: str, ctx: Ctx) -> Session:
    marks = _user_throttle(u["id"])
    h = repo.user_pw_hash(u["id"])
    ok = False
    if h:
        ok, _ = sec.verify_password(password, h)
    else:
        sec.burn(password)
    if not ok:
        event("reauth_fail", ctx, user_id=u["id"], method="password", ok=False)
        raise Unauthorized("비밀번호가 맞지 않습니다")
    repo.release_attempts(marks)
    sess = rotate(token, mark_auth=True)
    event("reauth_ok", ctx, user_id=u["id"], method="password")
    return sess


def change_password(u: dict, token: str, b: PasswordIn, ctx: Ctx) -> Session:
    """변경(현재 비밀번호 필요) 또는 설정(소셜 전용 — 재인증 10분 안 + 이메일). 다른 세션은 모두 끝낸다."""
    uid = u["id"]
    h = repo.user_pw_hash(uid)
    new_email = None
    if h:
        marks = _user_throttle(uid)
        ok, _ = sec.verify_password(b.current_password or "", h)
        if ok:
            repo.release_attempts(marks)
        else:
            event("reauth_fail", ctx, user_id=uid, method="password", ok=False, detail="password_change")
            raise Unauthorized("현재 비밀번호가 맞지 않습니다")
        email = u["email"]
    else:
        need_fresh(u)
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
    sess = rotate(token, mark_auth=True)
    event("password_change" if h else "password_set", ctx, user_id=uid, method="password")
    return sess


def delete_account(u: dict, confirm: str, ctx: Ctx) -> None:
    need_fresh(u)
    if confirm != "탈퇴":
        raise BadRequest("확인 칸에 '탈퇴'를 적어 주세요")
    for i in repo.identities(u["id"]):
        if i["provider"] == "kakao":
            oauth.kakao_unlink(i["subject"])   # Admin 키가 있을 때만. 실패해도 진행
    repo.delete_user(u["id"])
    event("account_delete", ctx)            # user_id 없이
