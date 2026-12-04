"""요청 경계의 규칙 — 진짜 IP·CSRF(Origin)·next 경로·쿠키 이름·기기 표시(spec_v1 §4.3·§4.4·§5.4·§7.2).

X-Forwarded-For·X-Forwarded-Host·X-Forwarded-Proto 는 여기서 **읽지 않는다**(D12). 공개 주소는
AUTH_PUBLIC_ORIGIN, IP 는 신뢰 프록시에서 온 X-Real-IP 만 믿는다.
모두 순수 함수다(DB 없음) — 미들웨어·라우터·테스트가 같이 쓴다.
"""
from __future__ import annotations

import hmac
import ipaddress
import re

from app.core import config

SAFE_METHODS = ("GET", "HEAD", "OPTIONS")
_NEXT = re.compile(r"^/[A-Za-z0-9\-._~/%?=&]*$")


def S():  # noqa: N802 — 지금 설정(테스트가 바꿔 끼울 수 있게 매번 읽는다)
    return config.settings


# ── 쿠키 ───────────────────────────────────────────────────

def session_cookie() -> str:
    return "__Host-dg_session" if S().auth_cookie_secure else "dg_session"


def oauth_cookie() -> str:
    return "__Host-dg_oauth" if S().auth_cookie_secure else "dg_oauth"


# ── IP ─────────────────────────────────────────────────────

def _valid_ip(v: str) -> str | None:
    try:
        return str(ipaddress.ip_address(v.strip()))
    except ValueError:
        return None


def _proxy_vouched(headers) -> bool:
    """AUTH_PROXY_SECRET 이 있으면 프록시가 붙인 X-Proxy-Secret 이 같아야 한다(없으면 주소만으로 믿는다)."""
    secret = S().auth_proxy_secret
    if not secret:
        return True
    got = headers.get("x-proxy-secret") or ""
    return hmac.compare_digest(got.encode(), secret.encode())


def client_ip(peer: str | None, headers) -> str:
    """신뢰 프록시(AUTH_TRUSTED_PROXIES, +AUTH_PROXY_SECRET)에서 온 연결이면 X-Real-IP, 아니면 연결 주소."""
    peer = peer or "?"
    if peer in S().auth_trusted_proxies and _proxy_vouched(headers):
        real = headers.get("x-real-ip")
        if real:
            ip = _valid_ip(real)
            if ip:
                return ip
    return peer


def ip_prefix(ip: str) -> str | None:
    """이벤트·기기 목록에 남기는 대략의 위치 — IPv4 /24, IPv6 /48."""
    try:
        a = ipaddress.ip_address(ip)
    except ValueError:
        return None
    net = ipaddress.ip_network(f"{a}/{24 if a.version == 4 else 48}", strict=False)
    return str(net)


# ── CSRF ───────────────────────────────────────────────────

def allowed_origins() -> set[str]:
    s = S()
    return {o.rstrip("/").lower() for o in (s.auth_public_origin, *s.auth_extra_origins) if o}


def csrf_ok(method: str, headers) -> bool:
    """쓰기 요청: Origin 정확 일치(없으면 Sec-Fetch-Site=same-origin) + Content-Type application/json."""
    if method.upper() in SAFE_METHODS:
        return True
    origin = headers.get("origin")
    if origin is not None:
        if origin.strip().lower() == "null" or origin.strip().rstrip("/").lower() not in allowed_origins():
            return False
    elif (headers.get("sec-fetch-site") or "").strip().lower() != "same-origin":
        return False
    ctype = (headers.get("content-type") or "").strip().lower()
    return ctype.startswith("application/json")


# ── next 경로 ──────────────────────────────────────────────

def safe_next(v: str | None, default: str = "/me") -> str:
    """우리 사이트 안의 경로만. 뷰어 utils/next.ts 와 같은 규칙(§5.4)."""
    if not v or len(v) > 300 or not _NEXT.match(v):
        return default
    if v.startswith("//") or v.startswith("/\\") or "\\" in v:
        return default
    if v.startswith(("/login", "/signup", "/api/")) or v == "/api":
        return default
    return v


# ── 기기 표시 ──────────────────────────────────────────────

def ua_label(ua: str | None) -> str:
    """'Chrome · Windows' 같은 대략의 이름. 정확할 필요 없다(내 기기 목록에서 알아보기용)."""
    u = (ua or "").lower()
    if not u:
        return "알 수 없는 기기"
    browser = ("Edge" if "edg/" in u else "Samsung Internet" if "samsungbrowser" in u
               else "Whale" if "whale" in u
               else "KakaoTalk" if "kakaotalk" in u else "Firefox" if "firefox" in u
               else "Chrome" if "chrome" in u or "crios" in u else "Safari" if "safari" in u else "브라우저")
    os_ = ("iPhone" if "iphone" in u else "iPad" if "ipad" in u else "Android" if "android" in u
           else "Windows" if "windows" in u else "Mac" if "mac os" in u or "macintosh" in u
           else "Linux" if "linux" in u else "")
    return f"{browser} · {os_}" if os_ else browser
