"""세션(spec_v1 §4) — 발급·회전·확인·재인증 신선도, 내 기기 목록과 로그아웃.

토큰 원문은 쿠키로만 나간다. DB 에는 sha256 만, 화면에는 공개 sid 만.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from app.core import config
from app.core.exceptions import NotFound
from app.features.account import guard
from app.features.account import repository as repo
from app.features.account import security as sec
from app.features.account.audit import NOISY_DAYS, NOISY_KINDS, Ctx, event
from app.features.account.exceptions import Unauthorized, reauth_required

MAX_SESSIONS = 10


@dataclass
class Session:
    """새로 발급하거나 회전한 세션 — 라우터가 쿠키로 굽는다. 토큰 원문은 응답 본문에 싣지 않는다."""
    token: str
    ttl: int


def open_session(uid: int, method: str, ctx: Ctx, old_token: str | None) -> Session:
    """새 세션. 요청에 이미 있던 세션은 지운다(ASVS 7.2.4, F14)."""
    if old_token:
        repo.delete_session(sec.token_hash(old_token))
    tok = sec.new_token()
    row = repo.create_session(sec.token_hash(tok), sec.new_sid(), uid, days=config.settings.auth_session_absolute_days,
                              idle_days=config.settings.auth_session_idle_days, method=method, ua=ctx.ua200,
                              ip_prefix=ctx.ip_prefix, max_sessions=MAX_SESSIONS)
    repo.touch_login(uid)
    repo.cleanup_events(NOISY_KINDS, NOISY_DAYS)
    return Session(tok, int(row["ttl"]))


def rotate(old_token: str, *, mark_auth: bool) -> Session:
    tok = sec.new_token()
    row = repo.rotate_session(sec.token_hash(old_token), sec.token_hash(tok), mark_auth=mark_auth)
    if not row:
        raise Unauthorized("로그인이 만료되었습니다")
    return Session(tok, int(row["ttl"]))


def session_of(token: str | None) -> dict | None:
    if not token or len(token) > 200:
        return None
    s = config.settings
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


def need_fresh(u: dict) -> None:
    if not u.get("auth_fresh"):
        raise reauth_required()


def logout(token: str | None, ctx: Ctx) -> None:
    if token and len(token) <= 200:
        uid = repo.delete_session(sec.token_hash(token))
        if uid:
            event("logout", ctx, user_id=uid)


def list_sessions(u: dict) -> dict:
    rows = repo.sessions(u["id"], config.settings.auth_session_idle_days)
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
    need_fresh(u)
    n = repo.delete_other_sessions(u["id"], u["sid"])
    event("logout_others", ctx, user_id=u["id"], detail=f"ended={n}")
    return n
