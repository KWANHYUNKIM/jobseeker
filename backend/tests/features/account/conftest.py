"""회원 테스트 준비 — 바깥 네트워크를 절대 부르지 않는다(HIBP·카카오·네이버·구글은 가짜로).

- 설정은 테스트마다 바꿔 끼운다(`config.settings` 를 dataclasses.replace 로). 간편로그인 셋을 가짜 키로 켜고,
  TestClient 의 연결 주소('testclient')를 신뢰 프록시로 둬서 X-Real-IP 로 방문자를 가른다.
- `acct` 클라이언트는 기본으로 Origin: AUTH_PUBLIC_ORIGIN 과 테스트마다 다른 X-Real-IP 를 붙인다
  (실패 제한 칸이 테스트끼리 섞이지 않게).
"""
from __future__ import annotations

import base64
import dataclasses
import json
import random
import time
import urllib.parse
import uuid

import pytest

from app.core import config
from app.features.account import oauth

ORIGIN = "http://localhost:5173"


@pytest.fixture(autouse=True)
def account_settings(monkeypatch):
    from app.features.account import passwords

    s = dataclasses.replace(
        config.settings,
        auth_public_origin=ORIGIN, auth_extra_origins=(), auth_cookie_secure_raw="0",
        auth_trusted_proxies=("127.0.0.1", "::1", "testclient"), auth_hibp=True,
        auth_kakao_client_id="kakao-test-id", auth_kakao_client_secret="kakao-test-secret",
        auth_kakao_admin_key="", auth_kakao_scopes="openid,profile_nickname", auth_kakao_pkce=True,
        auth_naver_client_id="naver-test-id", auth_naver_client_secret="naver-test-secret", auth_naver_oidc=True,
        auth_google_client_id="google-test-id", auth_google_client_secret="google-test-secret",
    )
    monkeypatch.setattr(config, "settings", s)

    def no_hibp(prefix: str) -> str:            # 기본: 유출 목록에 없음
        return ""

    def no_http(*a, **k):                        # noqa: ANN002, ANN003
        raise AssertionError("테스트에서 실제 제공자 HTTP 를 부르면 안 된다")

    monkeypatch.setattr(passwords, "_hibp_fetch", no_hibp)
    monkeypatch.setattr(oauth, "_http", no_http)
    return s


def new_ip() -> str:
    return f"10.{random.randint(0, 255)}.{random.randint(0, 255)}.{random.randint(1, 254)}"


@pytest.fixture
def make_client():
    from fastapi.testclient import TestClient
    from app.main import app

    made = []

    def _make(ip: str | None = None, **headers):
        c = TestClient(app, headers={"origin": ORIGIN, "x-real-ip": ip or new_ip(), **headers})
        made.append(c)
        return c

    yield _make
    for c in made:
        c.close()


@pytest.fixture
def acct(make_client):
    return make_client()


# ── DB 테스트 도우미(account·mypage 가 같이 쓴다) ─────────────────────

GOOD_PW = "봄비 내리는 오후에 커피 두 잔"        # 8자 이상


GOOD_PW2 = "고양이가 창문 밖 참새를 본다 2026"


# 6. id_token
def make_jwt(claims: dict) -> str:
    def b(d):
        return base64.urlsafe_b64encode(json.dumps(d).encode()).rstrip(b"=").decode()
    return f"{b({'alg': 'RS256'})}.{b(claims)}.sig"


def make_claims(**kw):
    now = int(time.time())
    return {"iss": "https://accounts.google.com", "aud": "google-test-id", "exp": now + 300, "iat": now,
            "nonce": "N1", "sub": "g-1", **kw}


def tables_ok() -> bool:
    try:
        from app.db.session import fetch_one
        return bool(fetch_one("SELECT to_regclass('app_application') IS NOT NULL "
                              "AND to_regclass('app_identity') IS NOT NULL "
                              "AND to_regclass('app_auth_event') IS NOT NULL AS ok")["ok"])
    except Exception:                                               # noqa: BLE001
        return False


@pytest.fixture
def db(request):
    if not tables_ok():
        pytest.skip("app_* 표 없음 — db/migrations/021 → 022 를 적용할 것")
    from app.db.session import connect
    made: list[int] = []
    yield made
    with connect() as conn:
        for uid in made:
            conn.execute("DELETE FROM app_auth_event WHERE user_id = %s", (uid,))
            conn.execute("DELETE FROM app_user WHERE id = %s", (uid,))


def run_sql(q: str, params=()):
    from app.db.session import connect
    with connect() as conn, conn.cursor() as cur:
        cur.execute(q, params)
        return cur.fetchall() if cur.description else None


def kakao_id() -> str:
    return str(uuid.uuid4().int % 10 ** 12)


def new_email() -> str:
    return f"t-{uuid.uuid4().hex[:10]}@example.test"


def signup_user(c, db, email=None, pw=GOOD_PW, name="테스트"):
    email = email or new_email()
    r = c.post("/api/account/signup", json={"email": email, "name": name, "password": pw,
                                            "agree_privacy": True, "age14": True})
    assert r.status_code == 200, r.text
    db.append(r.json()["user"]["id"])
    return email, r.json()["user"]["id"]


def cookie_of(c) -> str:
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
            tok = make_jwt({"iss": p.issuers[0], "aud": p.client_id, "exp": now + 300, "iat": now,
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


def social_signup(c, db, fp, name="소셜가입"):
    state, _ = fp.start(c)
    loc, _ = fp.callback(c, state)
    assert loc == "/signup/social"
    r = c.post("/api/account/oauth/complete", json={"name": name, "agree_privacy": True, "age14": True})
    assert r.status_code == 200, r.text
    db.append(r.json()["user"]["id"])
    return r.json()["user"]["id"]
