"""간편로그인 — id_token 대조·PKCE·인가 주소(DB 없음)와 콜백·가입·연결·재인증 흐름(spec_v1 §5, §12 6·7·15·16).

제공자 HTTP 는 FakeProvider 가 흉내 낸다 — 실제로 부르지 않는다.
"""
from __future__ import annotations

import hashlib
import json
import time
import urllib.parse

import pytest

from app.features.account import oauth, security
from tests.features.account.conftest import (
    GOOD_PW, ORIGIN, FakeProvider, cookie_of, kakao_id, make_claims, make_jwt, new_email, run_sql, signup_user,
    social_signup,
)


def test_id_token_checks():
    p = oauth.get("google")
    assert oauth.check_id_token(p, make_jwt(make_claims()), nonce="N1") == "g-1"
    assert oauth.check_id_token(p, make_jwt(make_claims(iss="accounts.google.com", aud=["x", "google-test-id"])),
                                nonce="N1") == "g-1"
    bad = [make_claims(iss="https://evil"), make_claims(aud="other"), make_claims(exp=int(time.time()) - 120),
           make_claims(nonce="N2"), make_claims(iat=int(time.time()) - 3600), make_claims(sub="")]
    for c in bad:
        with pytest.raises(oauth.OAuthFail):
            oauth.check_id_token(p, make_jwt(c), nonce="N1")
    with pytest.raises(oauth.OAuthFail):
        oauth.check_id_token(p, None, nonce="N1")


def test_sub_mismatch_fails(monkeypatch):
    p = oauth.get("google")

    def http(method, url, data=None, headers=None):
        if url == p.token_url:
            return 200, json.dumps({"access_token": "AT", "id_token": make_jwt(make_claims(sub="g-1"))}).encode()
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
    run_sql("UPDATE app_oauth_flow SET expires_at = now() - interval '1 second' WHERE state = %s", (state,))
    assert fp.callback(c, state)[0] == "/login?error=expired"
    state, _ = fp.start(c)
    assert fp.callback(c, state, error="access_denied")[0] == "/login?error=cancelled"
    assert c.get("/api/account/me").status_code == 401
    # 피해자 이메일로 먼저 가입해 둬도 소셜 로그인은 합쳐지지 않는다(pre-hijacking, D8).
    victim = new_email()
    signup_user(make_client(), db, victim)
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
    signup_user(a, db)
    fp_b = FakeProvider(monkeypatch, "google")
    b = make_client()
    social_signup(b, db, fp_b)                                                # b 의 구글 신원
    # a 가 b 의 구글 신원을 연결하려 하면 already_linked
    state, _ = fp_b.start(a, intent="link")
    assert fp_b.callback(a, state)[0] == "/me?tab=account&error=already_linked"
    # a 가 b 의 신원으로 재인증하려 하면 not_linked
    state, _ = fp_b.start(a, intent="reauth")
    assert fp_b.callback(a, state)[0] == "/me?tab=account&error=not_linked"
    # 자기 카카오 연결 → 연결됨, 같은 제공자 두 번째는 already_linked
    fk = FakeProvider(monkeypatch, "kakao", subject=kakao_id())
    state, _ = fk.start(a, intent="link")
    assert fk.callback(a, state)[0] == "/me?tab=account&linked=kakao"
    fk2 = FakeProvider(monkeypatch, "kakao", subject=kakao_id())
    state, _ = fk2.start(a, intent="link")
    assert fk2.callback(a, state)[0] == "/me?tab=account&error=already_linked"
    # 연결한 카카오로 재인증 → 토큰 회전, next 로
    monkeypatch.setattr(oauth, "_http", fk.http)
    run_sql("UPDATE app_session SET auth_at = now() - interval '1 hour'")
    old = cookie_of(a)
    state, _ = fk.start(a, intent="reauth", next_="/me?tab=account&reauth=1")
    assert fk.callback(a, state)[0] == "/me?tab=account&reauth=1"
    assert cookie_of(a) != old and a.get("/api/account/me").json()["session"]["auth_fresh"] is True
    # 시작한 사람과 콜백의 세션이 다르면 실패(로그인 CSRF·세션 바꿔치기)
    state, _ = fk.start(a, intent="reauth")
    run_sql("DELETE FROM app_session WHERE token_hash = %s", (hashlib.sha256(cookie_of(a).encode()).hexdigest(),))
    assert fk.callback(a, state)[0] == "/me?tab=account&error=failed"


# 16. 마지막 로그인 수단
@pytest.mark.db
def test_cannot_unlink_last_method(make_client, db, monkeypatch):
    fp = FakeProvider(monkeypatch, "google")
    c = make_client()
    social_signup(c, db, fp)
    assert c.delete("/api/account/identities/google").status_code == 403     # JSON 아닌 쓰기는 CSRF 로 거절
    r = c.request("DELETE", "/api/account/identities/google", json={})
    assert r.status_code == 400 and r.json()["detail"]["error"] == "다른 로그인 방법을 먼저 만들어 주세요"
    # 비밀번호를 만들면(재인증 10분 안 + 이메일) 해제할 수 있다
    email = new_email()
    r = c.post("/api/account/password", json={"new_password": GOOD_PW, "email": email})
    assert r.status_code == 200, r.text
    assert c.request("DELETE", "/api/account/identities/google", json={}).status_code == 200
    assert make_client().post("/api/account/login", json={"email": email, "password": GOOD_PW}).status_code == 200
