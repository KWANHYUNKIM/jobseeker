"""가입·로그인·실패 제한·세션·재인증·탈퇴·비밀 미기록(spec_v1 §12 8~14·17·18). 021·022 표가 없으면 건너뛴다."""
from __future__ import annotations

import hashlib
import json
import time

import pytest

from app.features.account import guard, passwords, security
from tests.features.account.conftest import (
    GOOD_PW, GOOD_PW2, FakeProvider, cookie_of, kakao_id, new_email, new_ip, run_sql, signup_user, social_signup,
)


# P1-P1. 무인증 감사 이벤트 증폭
@pytest.mark.db
def test_bad_origin_spam_writes_at_most_one_event(make_client, db, monkeypatch):
    from app.features.account import audit
    monkeypatch.setattr(audit, "_once", {})          # 메모리 거르기를 비워 DB 거르기까지 시험한다
    ip = new_ip()
    c = make_client(ip=ip)
    pre = guard.ip_prefix(ip)
    before = run_sql("SELECT count(*) AS n FROM app_auth_event WHERE kind = 'csrf_reject' AND ip_prefix = %s", (pre,))[0]["n"]
    for i in range(40):
        if i == 20:
            monkeypatch.setattr(audit, "_once", {})  # 재시작 흉내 — DB 쪽 거르기가 막아야 한다
        assert c.post("/api/account/login", json={}, headers={"origin": "http://evil.com"}).status_code == 403
    after = run_sql("SELECT count(*) AS n FROM app_auth_event WHERE kind = 'csrf_reject' AND ip_prefix = %s", (pre,))[0]["n"]
    assert after - before <= 1
    # 막힌 로그인도 시도마다 남기지 않는다
    ghost = new_email()
    for _ in range(10):
        make_client().post("/api/account/login", json={"email": ghost, "password": "x"})
    eh = security.email_hash(ghost)
    for _ in range(15):
        assert make_client().post("/api/account/login", json={"email": ghost, "password": "x"}).status_code == 429
    n = run_sql("SELECT count(*) AS n FROM app_auth_event WHERE kind = 'login_throttled' AND email_hash = %s", (eh,))[0]["n"]
    assert n <= 1
    # 시끄러운 종류는 30일, 나머지는 1년 보존
    from app.features.account import repository as repo
    run_sql("INSERT INTO app_auth_event (kind, at, detail) VALUES ('csrf_reject', now() - interval '31 days', 'old-p1'), "
         "('login_ok', now() - interval '31 days', 'old-p1')")
    repo.cleanup_events(audit.NOISY_KINDS, audit.NOISY_DAYS)
    left = {r["kind"] for r in run_sql("SELECT kind FROM app_auth_event WHERE detail = 'old-p1'")}
    assert left == {"login_ok"}
    run_sql("DELETE FROM app_auth_event WHERE detail = 'old-p1'")


# 8. 가입 + 동의
@pytest.mark.db
def test_signup_records_consent(acct, db):
    email = new_email()
    r = acct.post("/api/account/signup", json={"email": email, "name": "테스트", "password": GOOD_PW})
    assert r.status_code == 400
    r = acct.post("/api/account/signup", json={"email": email, "name": "테스트", "password": "short p",
                                               "agree_privacy": True, "age14": True})
    assert r.status_code == 400 and r.json()["detail"]["error"] == passwords.MESSAGE
    _, uid = signup_user(acct, db, email)
    row = run_sql("SELECT consent_version, consent_at, age14_at, pw_hash FROM app_user WHERE id = %s", (uid,))[0]
    assert row["consent_version"] == "2026-11-27" and row["consent_at"] and row["age14_at"]
    assert row["pw_hash"].startswith("scrypt$32768$8$3$")
    me = acct.get("/api/account/me").json()
    assert me["user"]["email"] == email and me["user"]["has_password"] and me["session"]["auth_fresh"]
    assert "token" not in json.dumps(me)


# 9. 로그인 실패는 하나의 모양 + scrypt 늘 한 번
@pytest.mark.db
def test_login_failures_look_the_same(make_client, db, monkeypatch):
    c = make_client()
    email, _ = signup_user(c, db)
    fp = FakeProvider(monkeypatch, "google", email=None)
    s = make_client()
    social_signup(s, db, fp)
    social_email = new_email()
    run_sql("UPDATE app_user SET email = %s WHERE id = %s", (social_email, db[-1]))   # 이메일은 있지만 비밀번호 없음

    real = security._scrypt
    calls = []
    monkeypatch.setattr(security, "_scrypt", lambda *a: calls.append(1) or real(*a))
    out = []
    for em, pw in [(new_email(), GOOD_PW), (email, "wrong password here"), (social_email, GOOD_PW),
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
    ghost = new_email()
    for _ in range(10):
        assert make_client().post("/api/account/login", json={"email": ghost, "password": "x"}).status_code == 401
    r = make_client().post("/api/account/login", json={"email": ghost, "password": "x"})
    assert r.status_code == 429 and "간편로그인" in r.json()["detail"]["error"]
    other, _ = signup_user(make_client(), db)
    assert make_client().post("/api/account/login", json={"email": other, "password": GOOD_PW}).status_code == 200
    # 같은 프록시(testclient)를 거쳐도 X-Real-IP 가 다르면 서로 막지 않는다.
    a, b = make_client(ip=new_ip()), make_client(ip=new_ip())
    for _ in range(30):
        a.post("/api/account/login", json={"email": new_email(), "password": "x"})
    assert a.post("/api/account/login", json={"email": other, "password": GOOD_PW}).status_code == 429
    assert b.post("/api/account/login", json={"email": other, "password": GOOD_PW}).status_code == 200


# 10-1. 동시에 온 실패도 한도를 넘어 비밀번호 확인까지 가지 못한다(펜테스트 H04c)
@pytest.mark.db
def test_concurrent_failures_cannot_pass_the_limit(make_client, db, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    email, uid = signup_user(make_client(), db)
    clients = [make_client() for _ in range(20)]
    gate = Barrier(len(clients))
    real = security.verify_password
    verified = []

    def counting(pw, stored):  # noqa: ANN001, ANN202
        verified.append(1)
        return real(pw, stored)
    monkeypatch.setattr(security, "verify_password", counting)

    def attempt(c):  # noqa: ANN001, ANN202
        gate.wait(timeout=10)
        return c.post("/api/account/login", json={"email": email, "password": "wrong password!!"}).status_code
    with ThreadPoolExecutor(len(clients)) as ex:
        codes = list(ex.map(attempt, clients))
    assert codes.count(401) == 10 and codes.count(429) == 10, codes
    assert len(verified) == 10
    n = run_sql("SELECT count(*) AS n FROM app_auth_event WHERE kind = 'login_fail' AND user_id = %s", (uid,))[0]["n"]
    assert n == 10


# 10-2. 성공한 시도는 세지 않는다 — 미리 적은 이번 시도 표시만 거둔다
@pytest.mark.db
def test_success_does_not_count_toward_the_limit(make_client, db):
    email, _ = signup_user(make_client(), db)
    for _ in range(9):
        assert make_client().post("/api/account/login", json={"email": email, "password": "x"}).status_code == 401
    for _ in range(3):
        assert make_client().post("/api/account/login", json={"email": email, "password": GOOD_PW}).status_code == 200
    assert make_client().post("/api/account/login", json={"email": email, "password": "x"}).status_code == 401
    assert make_client().post("/api/account/login", json={"email": email, "password": GOOD_PW}).status_code == 429


# 11. 세션 만료·회전·개수
@pytest.mark.db
def test_session_idle_absolute_rotation_and_cap(make_client, db):
    c = make_client()
    email, uid = signup_user(c, db)
    first = cookie_of(c)
    r = c.post("/api/account/login", json={"email": email, "password": GOOD_PW})
    assert r.status_code == 200 and cookie_of(c) != first
    th = hashlib.sha256(first.encode()).hexdigest()
    assert not run_sql("SELECT 1 FROM app_session WHERE token_hash = %s", (th,))     # 옛 세션은 지워졌다
    cur = hashlib.sha256(cookie_of(c).encode()).hexdigest()
    run_sql("UPDATE app_session SET last_seen_at = now() - interval '8 days' WHERE token_hash = %s", (cur,))
    assert c.get("/api/account/me").status_code == 401
    c.post("/api/account/login", json={"email": email, "password": GOOD_PW})
    cur = hashlib.sha256(cookie_of(c).encode()).hexdigest()
    run_sql("UPDATE app_session SET expires_at = now() - interval '1 second' WHERE token_hash = %s", (cur,))
    assert c.get("/api/account/me").status_code == 401
    clients = []
    for i in range(11):
        k = make_client()
        assert k.post("/api/account/login", json={"email": email, "password": GOOD_PW}).status_code == 200
        run_sql("UPDATE app_session SET last_seen_at = now() - make_interval(mins => %s) WHERE token_hash = %s",
             (100 - i, hashlib.sha256(cookie_of(k).encode()).hexdigest()))
        clients.append(k)
    n = run_sql("SELECT count(*) AS n FROM app_session WHERE user_id = %s", (uid,))[0]["n"]
    assert n <= 10
    assert clients[0].get("/api/account/me").status_code == 401     # 가장 오래 안 쓴 것이 밀려났다
    assert clients[-1].get("/api/account/me").status_code == 200
    set_cookie = r.headers["set-cookie"].lower()
    assert "httponly" in set_cookie and "samesite=lax" in set_cookie and "path=/" in set_cookie


# 12. 비밀번호 변경
@pytest.mark.db
def test_password_change_ends_other_sessions(make_client, db):
    a = make_client()
    email, _ = signup_user(a, db)
    b = make_client()
    b.post("/api/account/login", json={"email": email, "password": GOOD_PW})
    before = cookie_of(a)
    r = a.post("/api/account/password", json={"current_password": "wrong one entirely", "new_password": GOOD_PW2})
    assert r.status_code == 401
    assert a.get("/api/account/me").status_code == 200                # 401 이어도 세션은 그대로
    r = a.post("/api/account/password", json={"current_password": GOOD_PW, "new_password": GOOD_PW2})
    assert r.status_code == 200, r.text
    assert cookie_of(a) != before and a.get("/api/account/me").status_code == 200
    assert b.get("/api/account/me").status_code == 401
    assert make_client().post("/api/account/login", json={"email": email, "password": GOOD_PW2}).status_code == 200


# 13. 재인증
@pytest.mark.db
def test_reauth_required_after_10_minutes(make_client, db, monkeypatch):
    c = make_client()
    _, uid = signup_user(c, db)
    FakeProvider(monkeypatch, "google")
    run_sql("UPDATE app_session SET auth_at = now() - interval '11 minutes' WHERE user_id = %s", (uid,))
    assert c.get("/api/account/me").json()["session"]["auth_fresh"] is False
    for method, path, body in [("post", "/api/account/delete", {"confirm": "탈퇴"}),
                               ("post", "/api/account/oauth/google/start", {"intent": "link"}),
                               ("post", "/api/account/sessions/logout-others", {})]:
        r = c.request(method, path, json=body)
        assert r.status_code == 403 and r.json()["detail"]["error"] == "reauth_required", path
    assert c.post("/api/account/reauth", json={"password": "wrong password!!"}).status_code == 401
    old = cookie_of(c)
    assert c.post("/api/account/reauth", json={"password": GOOD_PW}).status_code == 200
    assert cookie_of(c) != old
    assert c.post("/api/account/sessions/logout-others", json={}).json() == {"ok": True, "ended": 0}


# 14. 기기 목록
@pytest.mark.db
def test_sessions_list_and_idor(make_client, db):
    a, b = make_client(), make_client()
    email_a, _ = signup_user(a, db)
    signup_user(b, db)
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


# 17. 탈퇴
@pytest.mark.db
def test_delete_account_cascades(make_client, db, monkeypatch):
    c = make_client()
    email, uid = signup_user(c, db)
    rid = c.post("/api/account/resumes", json={"title": "백엔드 v1"}).json()["id"]
    c.post("/api/account/applications", json={"ref_kind": "job", "ref_id": "wanted-1", "title": "백엔드",
                                              "resume_id": rid})
    fk = FakeProvider(monkeypatch, "kakao", subject=kakao_id())
    state, _ = fk.start(c, intent="link")
    fk.callback(c, state)
    assert c.post("/api/account/delete", json={"confirm": "아니"}).status_code == 400
    r = c.post("/api/account/delete", json={"confirm": "탈퇴"})
    assert r.status_code == 200
    assert r.headers["clear-site-data"] == '"cookies"'
    assert "dg_session=" in r.headers["set-cookie"] and "max-age=0" in r.headers["set-cookie"].lower()
    for t in ("app_resume", "app_application", "app_session", "app_identity", "app_user"):
        col = "id" if t == "app_user" else "user_id"
        assert run_sql(f"SELECT count(*) AS n FROM {t} WHERE {col} = %s", (uid,))[0]["n"] == 0, t
    assert run_sql("SELECT count(*) AS n FROM app_auth_event WHERE user_id = %s", (uid,))[0]["n"] == 0
    assert c.get("/api/account/me").status_code == 401
    assert make_client().post("/api/account/login", json={"email": email, "password": GOOD_PW}).status_code == 401


# 18. 비밀이 로그·이벤트에 없다
@pytest.mark.db
def test_no_secrets_in_events_or_output(make_client, db, monkeypatch, capfd):
    fp = FakeProvider(monkeypatch, "google")
    c = make_client()
    email, uid = signup_user(c, db)
    c.post("/api/account/login", json={"email": email, "password": "Wrong-Password-Value-1"})
    state, _ = fp.start(c, intent="link")
    fp.callback(c, state)
    tok = cookie_of(c)
    rows = run_sql("SELECT * FROM app_auth_event WHERE user_id = %s OR at > now() - interval '1 minute'", (uid,))
    blob = json.dumps(rows, default=str) + capfd.readouterr().out + capfd.readouterr().err
    for secret in (GOOD_PW, "Wrong-Password-Value-1", tok, state, fp.nonce, "CODE-secret-123", "AT-secret-xyz",
                   "google-test-secret", email):
        assert secret not in blob, secret[:6]
    kinds = {r["kind"] for r in rows if r["user_id"] == uid}
    assert {"signup", "login_fail", "oauth_start", "identity_link"} <= kinds
