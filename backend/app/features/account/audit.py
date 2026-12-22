"""요청 맥락(진짜 IP·기기), 감사 이벤트(spec_v1 §8.2), 실패 제한 카운터(§3).

이벤트에는 남길 것만 남긴다 — 비밀번호·토큰·code·state·쿠키·이메일 원문은 여기로 오지 않는다.
"""
from __future__ import annotations

import random
import sys
import threading
import time
from dataclasses import dataclass

import psycopg

from app.features.account import guard
from app.features.account import repository as repo
from app.features.account import security as sec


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
    maybe_cleanup()


def csrf_rejected(ctx: Ctx, detail: str) -> None:
    """미들웨어가 CSRF 로 거절했을 때 — IP 마다 15분에 한 줄."""
    event_once("csrf_reject", ctx, f"ip:{ctx.ip}", ok=False, detail=detail)


# ── 실패 제한(DB, §3) ─────────────────────────────────────

def maybe_cleanup() -> None:
    """로그인 시도·시끄러운 이벤트 경로에서 1% 확률로 — 성공한 로그인이 없어도 정리가 돈다."""
    if random.random() < 0.01:
        try:
            repo.cleanup_fails()
            repo.cleanup_events(NOISY_KINDS, NOISY_DAYS)
        except psycopg.Error as e:
            print(f"[account] 정리 실패: {type(e).__name__}", file=sys.stderr, flush=True)
