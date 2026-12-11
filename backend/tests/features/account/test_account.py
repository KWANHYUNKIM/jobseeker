"""회원·내 정보 — 순수 규칙(해시·비밀번호·next·IP·CSRF·id_token·PKCE)과 DB 흐름(AppSec spec_v1 §12).

DB 테스트는 021·022 표가 없으면 건너뛴다(마이그레이션은 사람이 적용한다).
제공자 HTTP·HIBP 는 conftest 가 가짜로 바꿔 끼운다 — 실제로 부르지 않는다.
"""
from __future__ import annotations

import base64
import hashlib
import json
import time
import urllib.parse
import uuid

import pytest

from app.features.account import guard, oauth, passwords, security, stages
from app.features.account.security import hash_password, verify_password
from tests.features.account.conftest import ORIGIN, new_ip

GOOD_PW = "봄비 내리는 오후에 커피 두 잔"        # 8자 이상
GOOD_PW2 = "고양이가 창문 밖 참새를 본다 2026"


# ═══ 순수 테스트(DB 없음) ═══════════════════════════════════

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
    from app.features.account import service
    monkeypatch.setattr(service, "_once", {})
    monkeypatch.setattr(service, "_cap", {})
    now = 1000.0
    assert service._first_time("csrf_reject", "k1", now)
    assert not service._first_time("csrf_reject", "k1", now + 1)                 # 같은 키는 창 안에서 한 번
    assert service._first_time("csrf_reject", "k1", now + 15 * 60 + 1)            # 창이 지나면 다시
    for i in range(service.NOISY_CAP):
        service._first_time("login_throttled", f"x{i}", now)
    assert not service._first_time("login_throttled", "fresh-key", now)          # 키를 바꿔도 종류별 상한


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


# 6. id_token
def _jwt(claims: dict) -> str:
    def b(d):
        return base64.urlsafe_b64encode(json.dumps(d).encode()).rstrip(b"=").decode()
    return f"{b({'alg': 'RS256'})}.{b(claims)}.sig"


def _claims(**kw):
    now = int(time.time())
    return {"iss": "https://accounts.google.com", "aud": "google-test-id", "exp": now + 300, "iat": now,
            "nonce": "N1", "sub": "g-1", **kw}


def test_id_token_checks():
    p = oauth.get("google")
    assert oauth.check_id_token(p, _jwt(_claims()), nonce="N1") == "g-1"
    assert oauth.check_id_token(p, _jwt(_claims(iss="accounts.google.com", aud=["x", "google-test-id"])),
                                nonce="N1") == "g-1"
    bad = [_claims(iss="https://evil"), _claims(aud="other"), _claims(exp=int(time.time()) - 120),
           _claims(nonce="N2"), _claims(iat=int(time.time()) - 3600), _claims(sub="")]
    for c in bad:
        with pytest.raises(oauth.OAuthFail):
            oauth.check_id_token(p, _jwt(c), nonce="N1")
    with pytest.raises(oauth.OAuthFail):
        oauth.check_id_token(p, None, nonce="N1")


def test_sub_mismatch_fails(monkeypatch):
    p = oauth.get("google")

    def http(method, url, data=None, headers=None):
        if url == p.token_url:
            return 200, json.dumps({"access_token": "AT", "id_token": _jwt(_claims(sub="g-1"))}).encode()
        return 200, json.dumps({"sub": "g-OTHER", "email": "a@b.c", "email_verified": True}).encode()
    monkeypatch.setattr(oauth, "_http", http)
    with pytest.raises(oauth.OAuthFail):
        oauth.fetch_identity(p, code="c", verifier="v", state="s", nonce="N1")


def test_authorize_url_params():
    p = oauth.get("kakao")
    q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(
        oauth.authorize_url(p, state="S", nonce="N", challenge="C", intent="reauth")).query))
    assert q["redirect_uri"] == f"{ORIGIN}/api/account/oauth/kakao/callback"
    assert q["code_challenge_method"] == "S256" and q["nonce"] == "N" and q["prompt"] == "login"
    assert q["scope"] == "openid,profile_nickname"


# 7. PKCE
def test_pkce_rfc7636_vector():
    assert security.pkce_challenge("dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk") == \
        "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM"


# 지원 단계(기존)
def test_reached_keeps_furthest_on_reject():
    assert stages.next_reached("interview", "rejected") == "interview"
    assert stages.next_reached("applied", "doc_pass") == "doc_pass"
    assert stages.next_reached("doc_pass", "withdrawn") == "doc_pass"


def test_summary_funnel_and_resume():
    apps = [
        {"ref_kind": "job", "resume_id": 1, "stage": "rejected", "reached": "interview"},
        {"ref_kind": "job", "resume_id": 1, "stage": "offer", "reached": "offer"},
        {"ref_kind": "alba", "resume_id": 2, "stage": "applied", "reached": "applied"},
        {"ref_kind": "contest", "resume_id": None, "stage": "rejected", "reached": "applied"},
    ]
    s = stages.summary(apps, [{"id": 1, "title": "백엔드 v2"}, {"id": 2, "title": "디자인"}])
    f = {x["stage"]: x["count"] for x in s["funnel"]}
    assert f == {"applied": 4, "doc_pass": 2, "test": 2, "interview": 2, "offer": 1}
    assert s["furthest"] == "offer" and s["active"] == 1
    top = s["by_resume"][0]
    assert top["title"] == "백엔드 v2" and top["doc_rate"] == 1.0 and top["offer"] == 1
    assert s["by_resume"][-1]["title"] == "이력서 미지정"


# ═══ DB 테스트 ═══════════════════════════════════════════════

def _tables_ok() -> bool:
    try:
        from app.db.session import fetch_one
        return bool(fetch_one("SELECT to_regclass('app_application') IS NOT NULL "
                              "AND to_regclass('app_identity') IS NOT NULL "
                              "AND to_regclass('app_auth_event') IS NOT NULL AS ok")["ok"])
    except Exception:                                               # noqa: BLE001
        return False


@pytest.fixture
def db(request):
    if not _tables_ok():
        pytest.skip("app_* 표 없음 — db/migrations/021 → 022 를 적용할 것")
    from app.db.session import connect
    made: list[int] = []
    yield made
    with connect() as conn:
        for uid in made:
            conn.execute("DELETE FROM app_auth_event WHERE user_id = %s", (uid,))
            conn.execute("DELETE FROM app_user WHERE id = %s", (uid,))


def _sql(q: str, params=()):
    from app.db.session import connect
    with connect() as conn, conn.cursor() as cur:
        cur.execute(q, params)
        return cur.fetchall() if cur.description else None


def _kid() -> str:
    return str(uuid.uuid4().int % 10 ** 12)


def _email() -> str:
    return f"t-{uuid.uuid4().hex[:10]}@example.test"


def _signup(c, db, email=None, pw=GOOD_PW, name="테스트"):
    email = email or _email()
    r = c.post("/api/account/signup", json={"email": email, "name": name, "password": pw,
                                            "agree_privacy": True, "age14": True})
    assert r.status_code == 200, r.text
    db.append(r.json()["user"]["id"])
    return email, r.json()["user"]["id"]


def _cookie(c) -> str:
    return c.cookies.get("dg_session")


class FakeProvider:
    """제공자 HTTP 를 흉내 — start 가 준 nonce 로 id_token 을 만든다."""

    def __init__(self, monkeypatch, name="google", subject=None, email=None, verified=True, nickname="소셜"):
        self.name, self.subject = name, subject or f"sub-{uuid.uuid4().hex[:8]}"
        self.email, self.verified, self.nickname, self.nonce = email, verified, nickname, None
        self.calls = []
        monkeypatch.setattr(oauth, "_http", self.http)

    def http(self, method, url, data=None, headers=None):
        p = oauth.get(self.name)
        self.calls.append(url)
        if url == p.token_url:
            assert data["code_verifier"] and data["redirect_uri"].startswith(ORIGIN)
            now = int(time.time())
            tok = _jwt({"iss": p.issuers[0], "aud": p.client_id, "exp": now + 300, "iat": now,
                        "nonce": self.nonce, "sub": self.subject})
            return 200, json.dumps({"access_token": "AT-secret-xyz", "id_token": tok}).encode()
        if self.name == "google":
            return 200, json.dumps({"sub": self.subject, "email": self.email, "email_verified": self.verified,
                                    "name": self.nickname}).encode()
        if self.name == "kakao":
            return 200, json.dumps({"id": int(self.subject) if self.subject.isdigit() else self.subject,
                                    "kakao_account": {"profile": {"nickname": self.nickname}}}).encode()
        return 200, json.dumps({"resultcode": "00", "response": {"id": self.subject, "name": self.nickname,
                                                                  "email": self.email}}).encode()

    def start(self, c, intent="login", next_=None):
        r = c.post(f"/api/account/oauth/{self.name}/start", json={"intent": intent, "next": next_})
        assert r.status_code == 200, r.text
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(r.json()["url"]).query))
        self.nonce = q["nonce"]
        return q["state"], r

    def callback(self, c, state, name=None, **extra):
        qs = urllib.parse.urlencode({"code": "CODE-secret-123", "state": state, **extra})
        r = c.get(f"/api/account/oauth/{name or self.name}/callback?{qs}", follow_redirects=False)
        assert r.status_code == 303
        loc = r.headers["location"]
        assert loc.startswith(ORIGIN + "/")
        return loc[len(ORIGIN):], r


def _social_signup(c, db, fp, name="소셜가입"):
    state, _ = fp.start(c)
    loc, _ = fp.callback(c, state)
    assert loc == "/signup/social"
    r = c.post("/api/account/oauth/complete", json={"name": name, "agree_privacy": True, "age14": True})
    assert r.status_code == 200, r.text
    db.append(r.json()["user"]["id"])
    return r.json()["user"]["id"]


# P1-P1. 무인증 감사 이벤트 증폭
@pytest.mark.db
def test_bad_origin_spam_writes_at_most_one_event(make_client, db, monkeypatch):
    from app.features.account import service
    monkeypatch.setattr(service, "_once", {})          # 메모리 거르기를 비워 DB 거르기까지 시험한다
    ip = new_ip()
    c = make_client(ip=ip)
    pre = guard.ip_prefix(ip)
    before = _sql("SELECT count(*) AS n FROM app_auth_event WHERE kind = 'csrf_reject' AND ip_prefix = %s", (pre,))[0]["n"]
    for i in range(40):
        if i == 20:
            monkeypatch.setattr(service, "_once", {})  # 재시작 흉내 — DB 쪽 거르기가 막아야 한다
        assert c.post("/api/account/login", json={}, headers={"origin": "http://evil.com"}).status_code == 403
    after = _sql("SELECT count(*) AS n FROM app_auth_event WHERE kind = 'csrf_reject' AND ip_prefix = %s", (pre,))[0]["n"]
    assert after - before <= 1
    # 막힌 로그인도 시도마다 남기지 않는다
    ghost = _email()
    for _ in range(10):
        make_client().post("/api/account/login", json={"email": ghost, "password": "x"})
    eh = security.email_hash(ghost)
    for _ in range(15):
        assert make_client().post("/api/account/login", json={"email": ghost, "password": "x"}).status_code == 429
    n = _sql("SELECT count(*) AS n FROM app_auth_event WHERE kind = 'login_throttled' AND email_hash = %s", (eh,))[0]["n"]
    assert n <= 1
    # 시끄러운 종류는 30일, 나머지는 1년 보존
    from app.features.account import repository as repo
    _sql("INSERT INTO app_auth_event (kind, at, detail) VALUES ('csrf_reject', now() - interval '31 days', 'old-p1'), "
         "('login_ok', now() - interval '31 days', 'old-p1')")
    repo.cleanup_events(service.NOISY_KINDS, service.NOISY_DAYS)
    left = {r["kind"] for r in _sql("SELECT kind FROM app_auth_event WHERE detail = 'old-p1'")}
    assert left == {"login_ok"}
    _sql("DELETE FROM app_auth_event WHERE detail = 'old-p1'")


# 8. 가입 + 동의
@pytest.mark.db
def test_signup_records_consent(acct, db):
    email = _email()
    r = acct.post("/api/account/signup", json={"email": email, "name": "테스트", "password": GOOD_PW})
    assert r.status_code == 400
    r = acct.post("/api/account/signup", json={"email": email, "name": "테스트", "password": "short p",
                                               "agree_privacy": True, "age14": True})
    assert r.status_code == 400 and r.json()["detail"]["error"] == passwords.MESSAGE
    _, uid = _signup(acct, db, email)
    row = _sql("SELECT consent_version, consent_at, age14_at, pw_hash FROM app_user WHERE id = %s", (uid,))[0]
    assert row["consent_version"] == "2026-11-27" and row["consent_at"] and row["age14_at"]
    assert row["pw_hash"].startswith("scrypt$32768$8$3$")
    me = acct.get("/api/account/me").json()
    assert me["user"]["email"] == email and me["user"]["has_password"] and me["session"]["auth_fresh"]
    assert "token" not in json.dumps(me)


# 9. 로그인 실패는 하나의 모양 + scrypt 늘 한 번
@pytest.mark.db
def test_login_failures_look_the_same(make_client, db, monkeypatch):
    c = make_client()
    email, _ = _signup(c, db)
    fp = FakeProvider(monkeypatch, "google", email=None)
    s = make_client()
    _social_signup(s, db, fp)
    social_email = _email()
    _sql("UPDATE app_user SET email = %s WHERE id = %s", (social_email, db[-1]))   # 이메일은 있지만 비밀번호 없음

    real = security._scrypt
    calls = []
    monkeypatch.setattr(security, "_scrypt", lambda *a: calls.append(1) or real(*a))
    out = []
    for em, pw in [(_email(), GOOD_PW), (email, "wrong password here"), (social_email, GOOD_PW),
                   ("not-an-email", "x")]:
        calls.clear()
        t = time.perf_counter()
        r = make_client().post("/api/account/login", json={"email": em, "password": pw})
        out.append((r.status_code, r.json(), len(calls), time.perf_counter() - t))
    assert {(o[0], json.dumps(o[1])) for o in out} == {
        (401, json.dumps({"detail": {"error": "이메일 또는 비밀번호가 맞지 않습니다"}}))}
    assert [o[2] for o in out] == [1, 1, 1, 1]


# 10. 실패 제한(DB)
@pytest.mark.db
def test_login_throttle_per_email_and_real_ip(make_client, db):
    ghost = _email()
    for _ in range(10):
        assert make_client().post("/api/account/login", json={"email": ghost, "password": "x"}).status_code == 401
    r = make_client().post("/api/account/login", json={"email": ghost, "password": "x"})
    assert r.status_code == 429 and "간편로그인" in r.json()["detail"]["error"]
    other, _ = _signup(make_client(), db)
    assert make_client().post("/api/account/login", json={"email": other, "password": GOOD_PW}).status_code == 200
    # 같은 프록시(testclient)를 거쳐도 X-Real-IP 가 다르면 서로 막지 않는다.
    a, b = make_client(ip=new_ip()), make_client(ip=new_ip())
    for _ in range(30):
        a.post("/api/account/login", json={"email": _email(), "password": "x"})
    assert a.post("/api/account/login", json={"email": other, "password": GOOD_PW}).status_code == 429
    assert b.post("/api/account/login", json={"email": other, "password": GOOD_PW}).status_code == 200


# 11. 세션 만료·회전·개수
@pytest.mark.db
def test_session_idle_absolute_rotation_and_cap(make_client, db):
    c = make_client()
    email, uid = _signup(c, db)
    first = _cookie(c)
    r = c.post("/api/account/login", json={"email": email, "password": GOOD_PW})
    assert r.status_code == 200 and _cookie(c) != first
    th = hashlib.sha256(first.encode()).hexdigest()
    assert not _sql("SELECT 1 FROM app_session WHERE token_hash = %s", (th,))     # 옛 세션은 지워졌다
    cur = hashlib.sha256(_cookie(c).encode()).hexdigest()
    _sql("UPDATE app_session SET last_seen_at = now() - interval '8 days' WHERE token_hash = %s", (cur,))
    assert c.get("/api/account/me").status_code == 401
    c.post("/api/account/login", json={"email": email, "password": GOOD_PW})
    cur = hashlib.sha256(_cookie(c).encode()).hexdigest()
    _sql("UPDATE app_session SET expires_at = now() - interval '1 second' WHERE token_hash = %s", (cur,))
    assert c.get("/api/account/me").status_code == 401
    clients = []
    for i in range(11):
        k = make_client()
        assert k.post("/api/account/login", json={"email": email, "password": GOOD_PW}).status_code == 200
        _sql("UPDATE app_session SET last_seen_at = now() - make_interval(mins => %s) WHERE token_hash = %s",
             (100 - i, hashlib.sha256(_cookie(k).encode()).hexdigest()))
        clients.append(k)
    n = _sql("SELECT count(*) AS n FROM app_session WHERE user_id = %s", (uid,))[0]["n"]
    assert n <= 10
    assert clients[0].get("/api/account/me").status_code == 401     # 가장 오래 안 쓴 것이 밀려났다
    assert clients[-1].get("/api/account/me").status_code == 200
    set_cookie = r.headers["set-cookie"].lower()
    assert "httponly" in set_cookie and "samesite=lax" in set_cookie and "path=/" in set_cookie


# 12. 비밀번호 변경
@pytest.mark.db
def test_password_change_ends_other_sessions(make_client, db):
    a = make_client()
    email, _ = _signup(a, db)
    b = make_client()
    b.post("/api/account/login", json={"email": email, "password": GOOD_PW})
    before = _cookie(a)
    r = a.post("/api/account/password", json={"current_password": "wrong one entirely", "new_password": GOOD_PW2})
    assert r.status_code == 401
    assert a.get("/api/account/me").status_code == 200                # 401 이어도 세션은 그대로
    r = a.post("/api/account/password", json={"current_password": GOOD_PW, "new_password": GOOD_PW2})
    assert r.status_code == 200, r.text
    assert _cookie(a) != before and a.get("/api/account/me").status_code == 200
    assert b.get("/api/account/me").status_code == 401
    assert make_client().post("/api/account/login", json={"email": email, "password": GOOD_PW2}).status_code == 200


# 13. 재인증
@pytest.mark.db
def test_reauth_required_after_10_minutes(make_client, db, monkeypatch):
    c = make_client()
    _, uid = _signup(c, db)
    FakeProvider(monkeypatch, "google")
    _sql("UPDATE app_session SET auth_at = now() - interval '11 minutes' WHERE user_id = %s", (uid,))
    assert c.get("/api/account/me").json()["session"]["auth_fresh"] is False
    for method, path, body in [("post", "/api/account/delete", {"confirm": "탈퇴"}),
                               ("post", "/api/account/oauth/google/start", {"intent": "link"}),
                               ("post", "/api/account/sessions/logout-others", {})]:
        r = c.request(method, path, json=body)
        assert r.status_code == 403 and r.json()["detail"]["error"] == "reauth_required", path
    assert c.post("/api/account/reauth", json={"password": "wrong password!!"}).status_code == 401
    old = _cookie(c)
    assert c.post("/api/account/reauth", json={"password": GOOD_PW}).status_code == 200
    assert _cookie(c) != old
    assert c.post("/api/account/sessions/logout-others", json={}).json() == {"ok": True, "ended": 0}


# 14. 기기 목록
@pytest.mark.db
def test_sessions_list_and_idor(make_client, db):
    a, b = make_client(), make_client()
    email_a, _ = _signup(a, db)
    _signup(b, db)
    a2 = make_client(**{"user-agent": "Mozilla/5.0 (Windows NT 10.0) Chrome/130.0"})
    a2.post("/api/account/login", json={"email": email_a, "password": GOOD_PW})
    ss = a.get("/api/account/sessions").json()["sessions"]
    assert len(ss) == 2 and sum(s["current"] for s in ss) == 1
    assert "token" not in json.dumps(ss) and all(len(s["sid"]) == 32 for s in ss)
    b_sid = b.get("/api/account/me").json()["session"]["sid"]
    assert a.request("DELETE", f"/api/account/sessions/{b_sid}", json={}).status_code == 404
    assert b.get("/api/account/me").status_code == 200
    other = next(s["sid"] for s in ss if not s["current"])
    assert a.request("DELETE", f"/api/account/sessions/{other}", json={}).status_code == 200
    assert a2.get("/api/account/me").status_code == 401


# 15. OAuth
@pytest.mark.db
def test_oauth_signup_then_login(make_client, db, monkeypatch):
    fp = FakeProvider(monkeypatch, "google", email="Social@Example.test", verified=True)
    c = make_client()
    state, r = fp.start(c, next_="/jobs/1?x=2")
    assert r.headers["referrer-policy"] == "no-referrer"
    assert "dg_oauth" in r.headers["set-cookie"] and "max-age=600" in r.headers["set-cookie"].lower()
    loc, _ = fp.callback(c, state)
    assert loc == "/signup/social"
    p = c.get("/api/account/oauth/pending").json()
    assert p == {"provider": "google", "name": "소셜", "email": "social@example.test", "email_verified": True,
                 "hint_existing": False}
    assert c.post("/api/account/oauth/complete", json={"name": "소셜"}).status_code == 400   # 동의 없음
    r = c.post("/api/account/oauth/complete", json={"name": "소셜", "agree_privacy": True, "age14": True})
    assert r.status_code == 200, r.text
    uid = r.json()["user"]["id"]
    db.append(uid)
    assert r.json()["user"]["email"] is None                                   # D9: app_user.email 은 비운다
    me = c.get("/api/account/me").json()["user"]
    assert me["has_password"] is False and me["identities"][0]["provider"] == "google"
    assert c.get("/api/account/oauth/pending").status_code == 404              # flow 는 1회용
    # 다른 브라우저에서 같은 신원 → 바로 로그인, next 로
    d = make_client()
    state, _ = fp.start(d, next_="/jobs/1?x=2")
    loc, r = fp.callback(d, state)
    assert loc == "/jobs/1?x=2" and d.get("/api/account/me").json()["user"]["id"] == uid
    assert r.headers["referrer-policy"] == "no-referrer" and r.headers["cache-control"] == "no-store"


@pytest.mark.db
def test_oauth_rejections(make_client, db, monkeypatch):
    fp = FakeProvider(monkeypatch, "google")
    c = make_client()
    state, _ = fp.start(c)
    assert fp.callback(c, "wrong-state")[0] == "/login?error=failed"
    assert fp.callback(c, state)[0] == "/login?error=expired"                  # 재사용(이미 지워짐)
    state, _ = fp.start(c)
    nc = make_client()                                                         # 쿠키 없는 다른 브라우저
    assert fp.callback(nc, state)[0] == "/login?error=expired"
    state, _ = fp.start(c)
    assert fp.callback(c, state, name="kakao")[0] == "/login?error=failed"     # mix-up
    state, _ = fp.start(c)
    _sql("UPDATE app_oauth_flow SET expires_at = now() - interval '1 second' WHERE state = %s", (state,))
    assert fp.callback(c, state)[0] == "/login?error=expired"
    state, _ = fp.start(c)
    assert fp.callback(c, state, error="access_denied")[0] == "/login?error=cancelled"
    assert c.get("/api/account/me").status_code == 401
    # 피해자 이메일로 먼저 가입해 둬도 소셜 로그인은 합쳐지지 않는다(pre-hijacking, D8).
    victim = _email()
    _signup(make_client(), db, victim)
    fp2 = FakeProvider(monkeypatch, "google", email=victim, verified=True)
    v = make_client()
    state, _ = fp2.start(v)
    assert fp2.callback(v, state)[0] == "/signup/social"
    assert v.get("/api/account/oauth/pending").json()["hint_existing"] is True
    assert v.get("/api/account/me").status_code == 401
    fp3 = FakeProvider(monkeypatch, "naver", email=victim)                     # 네이버는 인증 신호가 없다
    n = make_client()
    state, _ = fp3.start(n)
    fp3.callback(n, state)
    assert n.get("/api/account/oauth/pending").json()["hint_existing"] is False


@pytest.mark.db
def test_oauth_link_and_reauth_policy(make_client, db, monkeypatch):
    a = make_client()
    _signup(a, db)
    fp_b = FakeProvider(monkeypatch, "google")
    b = make_client()
    _social_signup(b, db, fp_b)                                                # b 의 구글 신원
    # a 가 b 의 구글 신원을 연결하려 하면 already_linked
    state, _ = fp_b.start(a, intent="link")
    assert fp_b.callback(a, state)[0] == "/me?tab=account&error=already_linked"
    # a 가 b 의 신원으로 재인증하려 하면 not_linked
    state, _ = fp_b.start(a, intent="reauth")
    assert fp_b.callback(a, state)[0] == "/me?tab=account&error=not_linked"
    # 자기 카카오 연결 → 연결됨, 같은 제공자 두 번째는 already_linked
    fk = FakeProvider(monkeypatch, "kakao", subject=_kid())
    state, _ = fk.start(a, intent="link")
    assert fk.callback(a, state)[0] == "/me?tab=account&linked=kakao"
    fk2 = FakeProvider(monkeypatch, "kakao", subject=_kid())
    state, _ = fk2.start(a, intent="link")
    assert fk2.callback(a, state)[0] == "/me?tab=account&error=already_linked"
    # 연결한 카카오로 재인증 → 토큰 회전, next 로
    monkeypatch.setattr(oauth, "_http", fk.http)
    _sql("UPDATE app_session SET auth_at = now() - interval '1 hour'")
    old = _cookie(a)
    state, _ = fk.start(a, intent="reauth", next_="/me?tab=account&reauth=1")
    assert fk.callback(a, state)[0] == "/me?tab=account&reauth=1"
    assert _cookie(a) != old and a.get("/api/account/me").json()["session"]["auth_fresh"] is True
    # 시작한 사람과 콜백의 세션이 다르면 실패(로그인 CSRF·세션 바꿔치기)
    state, _ = fk.start(a, intent="reauth")
    _sql("DELETE FROM app_session WHERE token_hash = %s", (hashlib.sha256(_cookie(a).encode()).hexdigest(),))
    assert fk.callback(a, state)[0] == "/me?tab=account&error=failed"


# 16. 마지막 로그인 수단
@pytest.mark.db
def test_cannot_unlink_last_method(make_client, db, monkeypatch):
    fp = FakeProvider(monkeypatch, "google")
    c = make_client()
    _social_signup(c, db, fp)
    assert c.delete("/api/account/identities/google").status_code == 403     # JSON 아닌 쓰기는 CSRF 로 거절
    r = c.request("DELETE", "/api/account/identities/google", json={})
    assert r.status_code == 400 and r.json()["detail"]["error"] == "다른 로그인 방법을 먼저 만들어 주세요"
    # 비밀번호를 만들면(재인증 10분 안 + 이메일) 해제할 수 있다
    email = _email()
    r = c.post("/api/account/password", json={"new_password": GOOD_PW, "email": email})
    assert r.status_code == 200, r.text
    assert c.request("DELETE", "/api/account/identities/google", json={}).status_code == 200
    assert make_client().post("/api/account/login", json={"email": email, "password": GOOD_PW}).status_code == 200


# 17. 탈퇴
@pytest.mark.db
def test_delete_account_cascades(make_client, db, monkeypatch):
    c = make_client()
    email, uid = _signup(c, db)
    rid = c.post("/api/account/resumes", json={"title": "백엔드 v1"}).json()["id"]
    c.post("/api/account/applications", json={"ref_kind": "job", "ref_id": "wanted-1", "title": "백엔드",
                                              "resume_id": rid})
    fk = FakeProvider(monkeypatch, "kakao", subject=_kid())
    state, _ = fk.start(c, intent="link")
    fk.callback(c, state)
    assert c.post("/api/account/delete", json={"confirm": "아니"}).status_code == 400
    r = c.post("/api/account/delete", json={"confirm": "탈퇴"})
    assert r.status_code == 200
    assert r.headers["clear-site-data"] == '"cookies"'
    assert "dg_session=" in r.headers["set-cookie"] and "max-age=0" in r.headers["set-cookie"].lower()
    for t in ("app_resume", "app_application", "app_session", "app_identity", "app_user"):
        col = "id" if t == "app_user" else "user_id"
        assert _sql(f"SELECT count(*) AS n FROM {t} WHERE {col} = %s", (uid,))[0]["n"] == 0, t
    assert _sql("SELECT count(*) AS n FROM app_auth_event WHERE user_id = %s", (uid,))[0]["n"] == 0
    assert c.get("/api/account/me").status_code == 401
    assert make_client().post("/api/account/login", json={"email": email, "password": GOOD_PW}).status_code == 401


# 18. 비밀이 로그·이벤트에 없다
@pytest.mark.db
def test_no_secrets_in_events_or_output(make_client, db, monkeypatch, capfd):
    fp = FakeProvider(monkeypatch, "google")
    c = make_client()
    email, uid = _signup(c, db)
    c.post("/api/account/login", json={"email": email, "password": "Wrong-Password-Value-1"})
    state, _ = fp.start(c, intent="link")
    fp.callback(c, state)
    tok = _cookie(c)
    rows = _sql("SELECT * FROM app_auth_event WHERE user_id = %s OR at > now() - interval '1 minute'", (uid,))
    blob = json.dumps(rows, default=str) + capfd.readouterr().out + capfd.readouterr().err
    for secret in (GOOD_PW, "Wrong-Password-Value-1", tok, state, fp.nonce, "CODE-secret-123", "AT-secret-xyz",
                   "google-test-secret", email):
        assert secret not in blob, secret[:6]
    kinds = {r["kind"] for r in rows if r["user_id"] == uid}
    assert {"signup", "login_fail", "oauth_start", "identity_link"} <= kinds


# 19. 기존 흐름(지원 기록) + CSRF 403
@pytest.mark.db
def test_signup_apply_progress(acct, db):
    _signup(acct, db)
    bad = acct.post("/api/account/resumes", json={"title": "x"}, headers={"origin": "https://evil.example"})
    assert bad.status_code == 403
    rid = acct.post("/api/account/resumes", json={"title": "백엔드 v1"}).json()["id"]
    a = acct.post("/api/account/applications", json={
        "ref_kind": "job", "ref_id": "wanted-1", "title": "백엔드 개발자", "company": "테스트회사",
        "url": "https://example.test/j/1", "resume_id": rid}).json()
    assert acct.post("/api/account/applications", json={
        "ref_kind": "job", "ref_id": "wanted-1", "title": "중복"}).status_code == 400
    assert acct.post("/api/account/applications", json={
        "title": "나쁜 링크", "url": "javascript:alert(1)"}).status_code == 400
    acct.patch(f"/api/account/applications/{a['id']}", json={"stage": "interview"})
    r = acct.patch(f"/api/account/applications/{a['id']}", json={"stage": "rejected"}).json()
    assert r["stage"] == "rejected" and r["reached"] == "interview"
    my = acct.get("/api/account/my").json()
    assert [e["stage"] for e in my["applications"][0]["events"]] == ["applied", "interview", "rejected"]
    assert my["summary"]["by_resume"][0]["interview"] == 1
    r = acct.post("/api/account/logout", json={})
    assert r.headers["clear-site-data"] == '"cookies"'
    assert acct.get("/api/account/my").status_code == 401


# 20. 남의 것 건드리기(IDOR) — B 가 A 의 id 로 고치거나 지워도 A 의 것은 그대로, 답은 없는 id 와 같은 404
@pytest.mark.db
def test_idor_resume_and_application(make_client, db):
    a, b = make_client(), make_client()
    _, ua = _signup(a, db)
    _signup(b, db)
    rid = a.post("/api/account/resumes", json={"title": "A 이력서"}).json()["id"]
    aid = a.post("/api/account/applications", json={"title": "A 지원", "resume_id": rid}).json()["id"]
    missing = 2_000_000_000

    assert b.put(f"/api/account/resumes/{rid}", json={"title": "pwn"}).status_code == 404
    assert b.put(f"/api/account/resumes/{missing}", json={"title": "pwn"}).status_code == 404
    assert b.request("DELETE", f"/api/account/resumes/{rid}", json={}).status_code == 404
    assert b.patch(f"/api/account/applications/{aid}", json={"title": "pwn"}).status_code == 404
    assert b.request("DELETE", f"/api/account/applications/{aid}", json={}).status_code == 404
    # 남의 이력서 id 를 몸에 실어도 — 없는 id 와 같은 404
    assert b.post("/api/account/applications", json={"title": "x", "resume_id": rid}).status_code == 404
    assert b.post("/api/account/applications", json={"title": "x", "resume_id": missing}).status_code == 404
    own = b.post("/api/account/applications", json={"title": "B 지원"}).json()["id"]
    assert b.patch(f"/api/account/applications/{own}", json={"resume_id": rid}).status_code == 404
    # 몸에 user_id 를 실어도 내 것으로만 들어간다
    b.post("/api/account/applications", json={"title": "mass", "user_id": ua})
    my_a = a.get("/api/account/my").json()
    assert not any(x.get("title") == "mass" for x in my_a["applications"])
    assert [x["title"] for x in my_a["resumes"]] == ["A 이력서"]
    assert [x["title"] for x in my_a["applications"]] == ["A 지원"]


@pytest.mark.db
def test_idor_messages(make_client, db):
    a, b = make_client(), make_client()
    _signup(a, db)
    _signup(b, db)
    aid = a.post("/api/account/applications", json={"title": "A 지원"}).json()["id"]
    inbox = a.post("/api/account/messages", json={"text": "면접 안내드립니다 테스트", "application_id": aid}).json()
    mid = inbox["items"][0]["id"]
    # B 가 A 의 지원에 붙여 넣거나 그 지원으로 거르면
    assert b.post("/api/account/messages", json={"text": "x 테스트 문구", "application_id": aid}).status_code == 404
    assert b.get("/api/account/messages", params={"application_id": aid}).json()["items"] == []
    # B 가 A 의 메시지를 잇기·지우기·읽음 처리하면
    assert b.put(f"/api/account/messages/{mid}/link", json={"application_id": None}).status_code == 404
    assert b.request("DELETE", f"/api/account/messages/{mid}", json={}).status_code == 404
    b.post("/api/account/messages/read", json={"ids": [mid]})
    b_aid = b.post("/api/account/applications", json={"title": "B 지원"}).json()["id"]
    b_mid = b.post("/api/account/messages", json={"text": "B 의 메시지 테스트"}).json()["items"][0]["id"]
    assert b.put(f"/api/account/messages/{b_mid}/link", json={"application_id": aid}).status_code == 404
    assert b.put(f"/api/account/messages/{b_mid}/link", json={"application_id": b_aid}).status_code == 200
    mine = a.get("/api/account/messages").json()
    assert [m["id"] for m in mine["items"]] == [mid] and mine["items"][0]["application_id"] == aid
    assert a.get("/api/account/messages/unread").json()["unread"] == 1


@pytest.mark.db
def test_push_endpoint_cannot_be_taken_over(make_client, db):
    a, b = make_client(), make_client()
    _, ua = _signup(a, db)
    _, ub = _signup(b, db)
    ep = f"https://push.example.test/{uuid.uuid4().hex}"
    sub = "/api/account/integrations/web_push/subscribe"
    assert a.post(sub, json={"endpoint": ep, "p256dh": "a-key", "auth": "a-auth"}).status_code == 200
    r = b.post(sub, json={"endpoint": ep, "p256dh": "b-key", "auth": "b-auth"})
    assert r.status_code == 200                                   # 같은 답 — 남의 주소인지 알려 주지 않는다
    rows = _sql("SELECT user_id, p256dh, auth FROM app_push_subscription WHERE endpoint = %s", (ep,))
    assert [(x["user_id"], x["p256dh"], x["auth"]) for x in rows] == [(ua, "a-key", "a-auth")]
    # 내 기기면 키는 갱신된다
    assert a.post(sub, json={"endpoint": ep, "p256dh": "a-key2", "auth": "a-auth2"}).status_code == 200
    rows = _sql("SELECT user_id, p256dh FROM app_push_subscription WHERE endpoint = %s", (ep,))
    assert [(x["user_id"], x["p256dh"]) for x in rows] == [(ua, "a-key2")]
    assert ub != ua
