"""내 정보 — 지원 단계 규칙(DB 없음), 지원 진행 기록, 남의 기록·메시지·푸시 구독을 건드릴 수 없는지(IDOR)."""
from __future__ import annotations

import uuid

import pytest

from app.features.mypage import stages
from tests.features.account.conftest import run_sql, signup_user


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


# 19. 기존 흐름(지원 기록) + CSRF 403
@pytest.mark.db
def test_signup_apply_progress(acct, db):
    signup_user(acct, db)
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
    _, ua = signup_user(a, db)
    signup_user(b, db)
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
    signup_user(a, db)
    signup_user(b, db)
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
    _, ua = signup_user(a, db)
    _, ub = signup_user(b, db)
    ep = f"https://push.example.test/{uuid.uuid4().hex}"
    sub = "/api/account/integrations/web_push/subscribe"
    assert a.post(sub, json={"endpoint": ep, "p256dh": "a-key", "auth": "a-auth"}).status_code == 200
    r = b.post(sub, json={"endpoint": ep, "p256dh": "b-key", "auth": "b-auth"})
    assert r.status_code == 200                                   # 같은 답 — 남의 주소인지 알려 주지 않는다
    rows = run_sql("SELECT user_id, p256dh, auth FROM app_push_subscription WHERE endpoint = %s", (ep,))
    assert [(x["user_id"], x["p256dh"], x["auth"]) for x in rows] == [(ua, "a-key", "a-auth")]
    # 내 기기면 키는 갱신된다
    assert a.post(sub, json={"endpoint": ep, "p256dh": "a-key2", "auth": "a-auth2"}).status_code == 200
    rows = run_sql("SELECT user_id, p256dh FROM app_push_subscription WHERE endpoint = %s", (ep,))
    assert [(x["user_id"], x["p256dh"]) for x in rows] == [(ua, "a-key2")]
    assert ub != ua
