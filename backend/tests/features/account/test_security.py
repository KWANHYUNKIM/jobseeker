"""회원 규칙(DB 없음) — 해시·비밀번호·next·진짜 IP·CSRF·쿠키 이름·감사 이벤트 상한, 응답 헤더(spec_v1 §12 1~5)."""
from __future__ import annotations

import hashlib

import pytest

from app.features.account import guard, passwords, security
from app.features.account.security import hash_password, verify_password
from tests.features.account.conftest import ORIGIN


# 1. 해시
def test_hash_roundtrip_and_format():
    h = hash_password("correct horse battery")
    assert h.startswith("scrypt$32768$8$3$") and "correct horse" not in h
    assert verify_password("correct horse battery", h) == (True, False)
    assert verify_password("wrong", h) == (False, False)
    assert verify_password("x", "garbage") == (False, False)
    assert verify_password("x", "scrypt$abc$8$1$00$11") == (False, False)


def test_hash_nfkc():
    h = hash_password("ＡＢＣ１２３ｘｙｚ")              # 전각
    assert verify_password("ABC123xyz", h)[0]          # 반각으로도 맞다


def test_old_params_need_rehash():
    salt = bytes(16)
    dk = hashlib.scrypt(b"old password here", salt=salt, n=2 ** 14, r=8, p=1, dklen=32)
    old = f"scrypt${2 ** 14}$8$1${salt.hex()}${dk.hex()}"
    assert verify_password("old password here", old) == (True, True)
    assert verify_password("nope", old) == (False, False)


def test_huge_n_rejected_without_hashing(monkeypatch):
    calls = []
    monkeypatch.setattr(security, "_scrypt", lambda *a: calls.append(a) or b"")
    evil = f"scrypt${2 ** 20}$8$1${'00' * 16}${'11' * 32}"
    assert verify_password("x", evil) == (False, False)
    assert calls == []


def test_param_caps_p3(monkeypatch):
    calls = []
    monkeypatch.setattr(security, "_scrypt", lambda *a: calls.append(a) or bytes(32))
    for n, r, p in [(2 ** 17, 8, 1), (2 ** 16, 17, 1), (2 ** 15, 8, 17)]:          # 상한 넘음 → 돌리지 않는다
        assert verify_password("x", f"scrypt${n}${r}${p}${'00' * 16}${'11' * 32}") == (False, False)
    assert calls == []
    verify_password("x", f"scrypt${2 ** 16}$8$1${'00' * 16}${'11' * 32}")              # 2^16 까지는 믿는다
    assert calls and security._SEM._initial_value == 2
    assert security.SCRYPT == dict(n=2 ** 15, r=8, p=3, dklen=32)


def test_scrypt_errors_are_not_swallowed(monkeypatch):
    def boom(*a):
        raise ValueError("memory limit exceeded")
    monkeypatch.setattr(security, "_scrypt", boom)
    with pytest.raises(ValueError):
        verify_password("x", f"scrypt$32768$8$3${'00' * 16}${'11' * 32}")


# 2. 비밀번호 규칙
def test_password_length_rules():
    assert passwords.problem("kiwi4su")                            # 7자
    assert not passwords.problem("kiwi4sun")                       # 8자 — 최소 길이(2026-11-29 15→8)
    assert not passwords.problem("river stone moon")               # 16자, 소문자만 — 조합 규칙 없음
    assert passwords.problem("abcdefgh")                           # 8자여도 단순 연속은 막는다
    assert passwords.problem("12341234")                           # 8자여도 짧은 마디 반복은 막는다
    assert passwords.problem("가" + "나다라마바사아자차카타파하" * 10)  # 129자 초과
    assert passwords.problem("😀" * 129)


def test_password_blocklist_context_and_patterns():
    assert passwords.problem("1q2w3e4r5t6y7u8i")                   # 블록리스트(한국형)
    assert passwords.problem("PasswordPassword")                   # 블록리스트(대소문자 무시)
    assert passwords.problem("hello minsu.kim world", email="minsu.kim@example.com")
    assert passwords.problem("my jobseeker account")
    assert passwords.problem("aaaaaaaaaaaaaaa")
    assert passwords.problem("123456789012345")
    assert passwords.problem("abcabcabcabcabc")
    assert not passwords.problem("hello minsu world 99", email="kim@example.com", name="이")


def test_hibp(monkeypatch):
    pw = "correct horse battery staple"
    sha = hashlib.sha1(pw.encode()).hexdigest().upper()
    seen = []

    def hit(prefix):
        seen.append(prefix)
        return f"0000000000000000000000000000000000A:0\r\n{sha[5:]}:42\r\n"
    monkeypatch.setattr(passwords, "_hibp_fetch", hit)
    assert passwords.check(pw) == (False, False)
    assert seen == [sha[:5]]                                       # 앞 5글자만 보낸다

    monkeypatch.setattr(passwords, "_hibp_fetch", lambda p: f"{sha[5:]}:0\r\n")   # 패딩 줄(0)은 무시
    assert passwords.check(pw) == (True, False)

    def down(prefix):
        raise TimeoutError
    monkeypatch.setattr(passwords, "_hibp_fetch", down)
    assert passwords.check(pw) == (True, True)                     # fail-open + 이벤트 신호


# 3. next
@pytest.mark.parametrize("v", ["/\\evil.com", "//evil.com", "/login", "https://x", "/api/x", "/signup/social",
                               "/me\\x", "", None, "/" + "a" * 301, "/a b", "javascript:alert(1)"])
def test_safe_next_rejects(v):
    assert guard.safe_next(v) == "/me"


def test_safe_next_keeps_inner_path():
    assert guard.safe_next("/jobs/1?x=2") == "/jobs/1?x=2"
    assert guard.safe_next("/me?tab=account") == "/me?tab=account"


# 4. 진짜 IP
def test_client_ip_default_and_secret_p2(account_settings, monkeypatch):
    import dataclasses
    from app.core import config
    s = dataclasses.replace(account_settings, auth_trusted_proxies=("127.0.0.1",), auth_proxy_secret="")
    monkeypatch.setattr(config, "settings", s)
    assert guard.client_ip("::1", {"x-real-ip": "203.0.113.9"}) == "::1"              # ::1 은 기본에서 뺐다
    monkeypatch.setattr(config, "settings", dataclasses.replace(s, auth_proxy_secret="s3cret-proxy"))
    assert guard.client_ip("127.0.0.1", {"x-real-ip": "203.0.113.9"}) == "127.0.0.1"   # 비밀 없음 → 안 믿는다
    assert guard.client_ip("127.0.0.1", {"x-real-ip": "203.0.113.9", "x-proxy-secret": "wrong"}) == "127.0.0.1"
    assert guard.client_ip("127.0.0.1", {"x-real-ip": "203.0.113.9", "x-proxy-secret": "s3cret-proxy"}) == "203.0.113.9"
    monkeypatch.delenv("AUTH_TRUSTED_PROXIES", raising=False)
    assert config.Settings().auth_trusted_proxies == ("127.0.0.1",)


def test_noisy_event_memory_cap_p1(monkeypatch):
    from app.features.account import audit
    monkeypatch.setattr(audit, "_once", {})
    monkeypatch.setattr(audit, "_cap", {})
    now = 1000.0
    assert audit._first_time("csrf_reject", "k1", now)
    assert not audit._first_time("csrf_reject", "k1", now + 1)                 # 같은 키는 창 안에서 한 번
    assert audit._first_time("csrf_reject", "k1", now + 15 * 60 + 1)            # 창이 지나면 다시
    for i in range(audit.NOISY_CAP):
        audit._first_time("login_throttled", f"x{i}", now)
    assert not audit._first_time("login_throttled", "fresh-key", now)          # 키를 바꿔도 종류별 상한


def test_client_ip():
    assert guard.client_ip("127.0.0.1", {"x-real-ip": "203.0.113.9"}) == "203.0.113.9"
    assert guard.client_ip("198.51.100.7", {"x-real-ip": "203.0.113.9"}) == "198.51.100.7"
    assert guard.client_ip("127.0.0.1", {"x-forwarded-for": "203.0.113.9"}) == "127.0.0.1"
    assert guard.client_ip("127.0.0.1", {"x-real-ip": "not-an-ip"}) == "127.0.0.1"
    assert guard.ip_prefix("203.0.113.9") == "203.0.113.0/24"
    assert guard.ip_prefix("2001:db8:1234:5678::1") == "2001:db8:1234::/48"


# 5. Origin
def test_csrf_rules():
    j = {"content-type": "application/json"}
    assert guard.csrf_ok("POST", {"origin": ORIGIN, **j})
    assert not guard.csrf_ok("POST", {"origin": "http://localhost:5174", **j})
    assert not guard.csrf_ok("POST", {"origin": "https://localhost:5173", **j})
    assert not guard.csrf_ok("POST", {"origin": "null", **j})
    assert guard.csrf_ok("POST", {"sec-fetch-site": "same-origin", **j})
    assert not guard.csrf_ok("POST", {"sec-fetch-site": "cross-site", **j})
    assert not guard.csrf_ok("POST", j)
    assert not guard.csrf_ok("POST", {"origin": ORIGIN, "content-type": "text/plain"})
    assert not guard.csrf_ok("DELETE", {"origin": ORIGIN})
    assert guard.csrf_ok("GET", {})


@pytest.mark.parametrize("path,method", [("/api/account/login", "post"), ("/api/account/logout", "post"),
                                         ("/api/account/resumes/1", "delete"), ("/api/account/delete", "post")])
def test_csrf_middleware_403(make_client, path, method):
    c = make_client()
    bad = [{"origin": "https://evil.example"}, {"origin": "null"}, {"origin": "http://localhost:5174"}]
    for h in bad:
        r = c.request(method, path, json={}, headers=h)
        assert r.status_code == 403 and r.json()["detail"]["error"] == "다른 사이트에서 온 요청은 받지 않습니다"
    r = c.request(method, path, content=b"{}", headers={"content-type": "text/plain"})
    assert r.status_code == 403
    r = c.request(method, path, content=b"a=1", headers={"content-type": "application/x-www-form-urlencoded"})
    assert r.status_code == 403
    from fastapi.testclient import TestClient
    from app.main import app
    with TestClient(app) as bare:                                   # Origin·Sec-Fetch-Site 둘 다 없음
        assert bare.request(method, path, json={}).status_code == 403


def test_account_headers_and_providers(acct, account_settings, monkeypatch):
    r = acct.get("/api/account/providers")
    assert r.status_code == 200 and r.json() == {"providers": ["kakao", "naver", "google"]}
    assert r.headers["cache-control"] == "no-store" and r.headers["pragma"] == "no-cache"
    assert r.headers["x-content-type-options"] == "nosniff"
    import dataclasses
    from app.core import config
    monkeypatch.setattr(config, "settings", dataclasses.replace(account_settings, auth_naver_client_secret=""))
    assert acct.get("/api/account/providers").json() == {"providers": ["kakao", "google"]}
    assert acct.post("/api/account/oauth/naver/start", json={"intent": "login"}).status_code == 404
    assert acct.get("/api/account/oauth/naver/callback?code=x&state=y", follow_redirects=False).status_code == 404


def test_me_without_cookie_is_401(acct):
    r = acct.get("/api/account/me")
    assert r.status_code == 401 and r.headers["cache-control"] == "no-store"


def test_cookie_names(account_settings, monkeypatch):
    import dataclasses
    from app.core import config
    assert guard.session_cookie() == "dg_session"
    monkeypatch.setattr(config, "settings", dataclasses.replace(account_settings, auth_cookie_secure_raw="",
                                                                auth_public_origin="https://jobs.example"))
    assert config.settings.auth_cookie_secure
    assert guard.session_cookie() == "__Host-dg_session" and guard.oauth_cookie() == "__Host-dg_oauth"
