"""간편로그인 제공자(카카오·네이버·구글) — 인가 주소, 토큰 교환, id_token 대조, userinfo (spec_v1 §5.1·§5.2).

- Authorization Code + PKCE(S256) + state + nonce. 신원(subject)은 TLS 로 직접 받은 **userinfo** 가 기준이고
  id_token 은 iss·aud·exp·iat·nonce·sub 대조에만 쓴다. 서명은 검증하지 않는다(OIDC Core 3.1.3.7-6 —
  토큰 엔드포인트에서 직접 받은 값). 그래서 id_token 을 저장하거나 다른 곳에 넘기지 않는다.
- HTTP 는 urllib, 기본 TLS 검증, 5초, 응답 64KB 상한, **고정 URL 만**(요청값으로 URL 을 만들지 않는다).
  리다이렉트는 따라가지 않는다. 테스트는 `_http` 를 바꿔 끼운다(실제 제공자를 부르지 않는다).
- 제공자 access/refresh 토큰은 프로필을 받으면 버린다(D10).
"""
from __future__ import annotations

import base64
import hmac
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field

from app.core import config

PROVIDERS = ("kakao", "naver", "google")
LABELS = {"kakao": "카카오", "naver": "네이버", "google": "Google"}
TIMEOUT = 5
MAX_BODY = 64 * 1024


class OAuthFail(Exception):
    """정해진 사유 코드(cancelled|expired|failed|already_linked|not_linked|throttled)와 짧은 내부 사유."""

    def __init__(self, reason: str, detail: str = ""):
        super().__init__(reason)
        self.reason = reason
        self.detail = detail[:100]


@dataclass(frozen=True)
class Provider:
    name: str
    client_id: str
    client_secret: str
    authorize_url: str
    token_url: str
    userinfo_url: str
    issuers: tuple[str, ...]
    scope: str
    pkce: bool
    oidc: bool                     # nonce·id_token 을 쓰나
    reauth: dict = field(default_factory=dict)
    legacy: bool = False           # 네이버 옛 경로(state 만)


def get(name: str) -> Provider | None:
    """구성된 제공자만 돌려준다(CLIENT_ID 나 SECRET 이 비면 None → 404, 버튼 숨김)."""
    s = config.settings
    if name == "kakao" and s.auth_kakao_client_id and s.auth_kakao_client_secret:
        scope = s.auth_kakao_scopes or "openid,profile_nickname"
        return Provider("kakao", s.auth_kakao_client_id, s.auth_kakao_client_secret,
                        "https://kauth.kakao.com/oauth/authorize", "https://kauth.kakao.com/oauth/token",
                        "https://kapi.kakao.com/v2/user/me", ("https://kauth.kakao.com",),
                        scope, s.auth_kakao_pkce, "openid" in scope.split(","), {"prompt": "login"})
    if name == "naver" and s.auth_naver_client_id and s.auth_naver_client_secret:
        if s.auth_naver_oidc:
            return Provider("naver", s.auth_naver_client_id, s.auth_naver_client_secret,
                            "https://nid.naver.com/oauth2/authorize", "https://nid.naver.com/oauth2/token",
                            "https://openapi.naver.com/v1/nid/me", ("https://nid.naver.com",),
                            "openid", True, True, {"auth_type": "reauthenticate"})
        return Provider("naver", s.auth_naver_client_id, s.auth_naver_client_secret,
                        "https://nid.naver.com/oauth2.0/authorize", "https://nid.naver.com/oauth2.0/token",
                        "https://openapi.naver.com/v1/nid/me", (), "", False, False,
                        {"auth_type": "reauthenticate"}, legacy=True)
    if name == "google" and s.auth_google_client_id and s.auth_google_client_secret:
        return Provider("google", s.auth_google_client_id, s.auth_google_client_secret,
                        "https://accounts.google.com/o/oauth2/v2/auth", "https://oauth2.googleapis.com/token",
                        "https://openidconnect.googleapis.com/v1/userinfo",
                        ("https://accounts.google.com", "accounts.google.com"),
                        "openid email profile", True, True, {"prompt": "select_account"})
    return None


def enabled() -> list[str]:
    return [p for p in PROVIDERS if get(p)]


def redirect_uri(name: str) -> str:
    """콜백 주소 — 공개 주소 + 고정 경로. 요청 Host 로 만들지 않는다."""
    return f"{config.settings.auth_public_origin}/api/account/oauth/{name}/callback"


def authorize_url(p: Provider, *, state: str, nonce: str, challenge: str, intent: str) -> str:
    q = {"response_type": "code", "client_id": p.client_id, "redirect_uri": redirect_uri(p.name), "state": state}
    if p.scope:
        q["scope"] = p.scope
    if p.oidc:
        q["nonce"] = nonce
    if p.pkce:
        q["code_challenge"] = challenge
        q["code_challenge_method"] = "S256"
    if intent == "reauth":
        q.update(p.reauth)
    return p.authorize_url + "?" + urllib.parse.urlencode(q)


# ── HTTP ───────────────────────────────────────────────────

class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):                            # noqa: ANN002, ANN003
        return None


_OPENER = urllib.request.build_opener(_NoRedirect)


def _http(method: str, url: str, *, data: dict | None = None, headers: dict | None = None) -> tuple[int, bytes]:
    """고정 URL 로 한 번. (상태, 본문 앞 64KB). 네트워크 오류는 OAuthFail('failed')."""
    body = urllib.parse.urlencode(data).encode() if data is not None else None
    h = {"Accept": "application/json", "User-Agent": "jobseeker-account"}
    if body is not None:
        h["Content-Type"] = "application/x-www-form-urlencoded;charset=utf-8"
    h.update(headers or {})
    req = urllib.request.Request(url, data=body, headers=h, method=method)
    try:
        with _OPENER.open(req, timeout=TIMEOUT) as r:
            return r.status, r.read(MAX_BODY + 1)[:MAX_BODY]
    except urllib.error.HTTPError as e:
        return e.code, e.read(MAX_BODY)
    except Exception as e:                                          # noqa: BLE001
        raise OAuthFail("failed", f"http:{type(e).__name__}") from None


def _json(status: int, raw: bytes, what: str) -> dict:
    try:
        d = json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        raise OAuthFail("failed", f"{what}:not_json:{status}") from None
    if status != 200 or not isinstance(d, dict):
        code = d.get("error") if isinstance(d, dict) else ""
        raise OAuthFail("failed", f"{what}:{status}:{str(code)[:40]}")
    return d


def exchange(p: Provider, *, code: str, verifier: str, state: str) -> dict:
    data = {"grant_type": "authorization_code", "client_id": p.client_id, "client_secret": p.client_secret,
            "redirect_uri": redirect_uri(p.name), "code": code}
    if p.pkce:
        data["code_verifier"] = verifier
    if p.name == "naver":
        data["state"] = state
    tok = _json(*_http("POST", p.token_url, data=data), "token")
    if not tok.get("access_token"):
        raise OAuthFail("failed", "token:no_access_token")
    return tok


# ── id_token 대조 ──────────────────────────────────────────

def _payload(id_token: str) -> dict:
    try:
        part = id_token.split(".")[1]
        part += "=" * (-len(part) % 4)
        d = json.loads(base64.urlsafe_b64decode(part.encode("ascii")))
    except (IndexError, ValueError, UnicodeError):
        raise OAuthFail("failed", "id_token:parse") from None
    if not isinstance(d, dict):
        raise OAuthFail("failed", "id_token:parse")
    return d


def check_id_token(p: Provider, id_token: str | None, *, nonce: str, now: float | None = None) -> str:
    """iss·aud·exp·iat·nonce 를 대조하고 sub 를 돌려준다. 서명은 보지 않는다(모듈 설명)."""
    if not id_token:
        raise OAuthFail("failed", "id_token:missing")
    c = _payload(id_token)
    now = time.time() if now is None else now
    if c.get("iss") not in p.issuers:
        raise OAuthFail("failed", "id_token:iss")
    aud = c.get("aud")
    auds = aud if isinstance(aud, list) else [aud]
    if p.client_id not in auds:
        raise OAuthFail("failed", "id_token:aud")
    exp, iat = c.get("exp"), c.get("iat")
    if not isinstance(exp, (int, float)) or exp <= now - 60:
        raise OAuthFail("failed", "id_token:exp")
    if not isinstance(iat, (int, float)) or iat < now - 600 or iat > now + 60:
        raise OAuthFail("failed", "id_token:iat")
    got = c.get("nonce")
    if not isinstance(got, str) or not hmac.compare_digest(got.encode(), nonce.encode()):
        raise OAuthFail("failed", "id_token:nonce")
    sub = c.get("sub")
    if not isinstance(sub, str) or not sub:
        raise OAuthFail("failed", "id_token:sub")
    return sub


# ── userinfo ───────────────────────────────────────────────

def _s(v) -> str | None:                                            # noqa: ANN001
    return v.strip()[:254] if isinstance(v, str) and v.strip() else None


def profile(p: Provider, access_token: str) -> dict:
    """{subject, email, email_verified, name} — 제공자별 모양을 하나로."""
    d = _json(*_http("GET", p.userinfo_url, headers={"Authorization": f"Bearer {access_token}"}), "userinfo")
    if p.name == "kakao":
        acc = d.get("kakao_account") if isinstance(d.get("kakao_account"), dict) else {}
        prof = acc.get("profile") if isinstance(acc.get("profile"), dict) else {}
        sid = d.get("id")
        subject = str(sid) if isinstance(sid, int) and not isinstance(sid, bool) else _s(sid)
        email = _s(acc.get("email"))
        verified = bool(acc.get("is_email_verified") is True and acc.get("is_email_valid") is True)
        name = _s(prof.get("nickname"))
    elif p.name == "naver":
        if d.get("resultcode") != "00" or not isinstance(d.get("response"), dict):
            raise OAuthFail("failed", "userinfo:naver_resultcode")
        r = d["response"]
        subject, email, verified = _s(r.get("id")), _s(r.get("email")), False   # 네이버는 인증 신호가 없다
        name = _s(r.get("name")) or _s(r.get("nickname"))
    else:
        subject, email = _s(d.get("sub")), _s(d.get("email"))
        verified = d.get("email_verified") is True
        name = _s(d.get("name"))
    if not subject:
        raise OAuthFail("failed", "userinfo:no_subject")
    return {"subject": subject, "email": email.lower() if email else None,
            "email_verified": bool(verified and email), "name": (name or "")[:40]}


def fetch_identity(p: Provider, *, code: str, verifier: str, state: str, nonce: str) -> dict:
    """토큰 교환 → id_token 대조 → userinfo → sub 일치 확인. 제공자 토큰은 여기서 버린다."""
    tok = exchange(p, code=code, verifier=verifier, state=state)
    sub = check_id_token(p, tok.get("id_token"), nonce=nonce) if p.oidc else None
    prof = profile(p, tok["access_token"])
    if sub is not None and not hmac.compare_digest(sub.encode(), prof["subject"].encode()):
        raise OAuthFail("failed", "sub_mismatch")
    return prof


def kakao_unlink(subject: str) -> bool:
    """탈퇴 때 카카오 연결 끊기(Admin 키가 있을 때만). 실패해도 탈퇴는 진행한다."""
    key = config.settings.auth_kakao_admin_key
    if not key:
        return False
    try:
        st, _ = _http("POST", "https://kapi.kakao.com/v1/user/unlink",
                      data={"target_id_type": "user_id", "target_id": subject},
                      headers={"Authorization": f"KakaoAK {key}"})
    except OAuthFail:
        return False
    return st == 200
