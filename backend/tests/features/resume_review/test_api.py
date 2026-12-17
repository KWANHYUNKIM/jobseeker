"""이력서 본문·AI 점검 API — 문지기(404)·남의 id·저장 규칙·횟수·하나만 돌기·같은 입력 재사용·반응·동의·탈퇴.

DB 테스트다(026 이 없으면 건너뛴다). 모델은 부르지 않는다 — 워커 자리는 가짜 모델로 한 바퀴씩 손으로 돌린다.
"""
from __future__ import annotations

import threading
import uuid

import pytest

from app.features.resume_review import prompts, worker
from app.features.resume_review.service import CONSENT_TEXT
from tests.features.resume_review.conftest import (
    CAREER, CONTACT_MARKER, MARKER, FakeLLM, ack, body, finding, ready, save, sql,
)

pytestmark = pytest.mark.db
A = "/api/account"

ROUTES = [("GET", "/resumes/1", None), ("PUT", "/resumes/1/body", body()), ("POST", "/reviews", {"version_id": 1}),
          ("GET", "/reviews/1", None), ("GET", "/reviews?resume_id=1", None), ("POST", "/reviews/1/cancel", {}),
          ("POST", "/reviews/items/shown", {"item_ids": [1]}),
          ("POST", "/reviews/reactions", {"event_key": str(uuid.uuid4()), "item_id": 1, "action": "accepted"}),
          ("GET", "/consents", None), ("PUT", "/consents/resume_notice", {"version": CONSENT_TEXT["resume_notice"][0]}),
          ("DELETE", "/consents/improve", {})]


def call(c, method: str, path: str, payload):
    return c.request(method, A + path, json=payload) if payload is not None else c.request(method, A + path)


def script_two(section, text, n):
    if section == "career":
        return [finding(1, "career", "- 팀원들과 협업하여 정산 배치를 운영했습니다.", rubric="R-ROLE-01", action="rewrite",
                        rewrite="정산 배치 운영에서 [역할: 직접 맡은 부분]을 맡았습니다."),
                finding(2, "career", "- 이력서에 없는 문장을 지어냈습니다 정말.")]
    if section == "project":
        return [finding(1, "project", "- 여러 가지 기술을 사용하여 다양한 기능을 구현했습니다.", rubric="R-VAGUE-01")]
    return []


def start(c, wconn, rid, **over):
    """저장 → 안내 확인 → 워커 살아 있음 → 점검 요청. (판, 일감)"""
    v = save(c, rid, **over)
    ack(c)
    ready(wconn)
    r = c.post(A + "/reviews", json={"version_id": v["id"], "mode": "general"})
    assert r.status_code == 202, r.text
    return v, r.json()["job"]


# ── 문지기 ───────────────────────────────────────────────

def test_gate_off_every_route_404(acct):
    """REVIEW_ALLOWED_USER_IDS 가 비어 있으면(기본) 로그인 여부와 상관없이 전부 404."""
    for method, path, payload in ROUTES:
        r = call(acct, method, path, payload)
        assert r.status_code == 404 and r.json()["detail"]["code"] == "not_found", (method, path, r.status_code)


def test_not_listed_member_gets_404_everywhere(member):
    _, _, _ = member()                                            # 목록에 있는 회원이 하나 있어도
    c, _, rid = member(listed=False)
    for method, path, payload in ROUTES:
        r = call(c, method, path.replace("/resumes/1", f"/resumes/{rid}"), payload)
        assert r.status_code == 404, (method, path, r.status_code)
    assert c.get(A + "/my").status_code == 200                    # 있던 기능은 그대로


def test_listed_but_signed_out_is_401(member, make_client):
    member()
    assert make_client().get(A + "/consents").status_code == 401


# ── 저장 ─────────────────────────────────────────────────

def test_save_versions_identical_and_conflict(member):
    c, uid, rid = member()
    got = c.get(f"{A}/resumes/{rid}").json()
    assert got["version"] is None and got["versions"] == [] and got["consents"]["resume_notice"]["active"] is False
    r = c.put(f"{A}/resumes/{rid}/body", json=body(base_seq=0))
    assert r.status_code == 200 and r.json()["created"] is True and r.json()["version"]["seq"] == 1
    assert "sections" not in r.json()["version"]
    again = c.put(f"{A}/resumes/{rid}/body", json=body())
    assert again.json() == {"version": r.json()["version"], "created": False}     # 같은 글 = 같은 판
    v2 = c.put(f"{A}/resumes/{rid}/body", json=body(sections={"intro": "새 소개입니다."}, base_seq=1)).json()["version"]
    assert v2["seq"] == 2 and v2["parent_version_id"] == r.json()["version"]["id"]
    stale = c.put(f"{A}/resumes/{rid}/body", json=body(sections={"intro": "낡은 창에서 저장"}, base_seq=1))
    assert stale.status_code == 409 and stale.json()["detail"]["code"] == "conflict"
    assert stale.json()["detail"]["current"]["seq"] == 2 and MARKER not in stale.text
    got = c.get(f"{A}/resumes/{rid}").json()
    assert got["version"]["seq"] == 2 and got["version"]["sections"]["career"] == CAREER.strip("\n")
    assert CONTACT_MARKER in got["version"]["contact"] and [v["seq"] for v in got["versions"]] == [2, 1]
    assert all("sections" not in v and "contact" not in v for v in got["versions"])
    row = sql("SELECT body_sha256, char_count FROM app_resume_version WHERE id = %s", (v2["id"],))[0]
    assert len(row["body_sha256"]) == 64 and row["char_count"] == v2["char_count"]
    import hashlib                                                # 맨 해시가 아니다(키가 있어야 같은 값이 나온다)
    assert row["body_sha256"] != hashlib.sha256(got["version"]["sections"]["career"].encode()).hexdigest()


def test_save_rejects_size_rrn_empty_without_echo(member, capsys):
    c, _, rid = member()
    big = c.put(f"{A}/resumes/{rid}/body", json=body(sections={"career": MARKER + "가" * 20001}))
    assert big.status_code == 400 and big.json()["detail"]["code"] == "too_long" and MARKER not in big.text
    rrn = c.put(f"{A}/resumes/{rid}/body", json=body(contact=f"{MARKER} 900101-1234567"))
    assert rrn.status_code == 400 and rrn.json()["detail"]["code"] == "rrn" and "900101" not in rrn.text
    rrn2 = c.put(f"{A}/resumes/{rid}/body", json=body(sections={"edu": "주민번호 0012314123456"}))
    assert rrn2.status_code == 400 and rrn2.json()["detail"]["code"] == "rrn"
    empty = c.put(f"{A}/resumes/{rid}/body", json=body(sections={"career": "", "project": ""}))
    assert empty.status_code == 400 and empty.json()["detail"]["code"] == "empty"
    long_contact = c.put(f"{A}/resumes/{rid}/body", json=body(contact="가" * 1001))
    assert long_contact.status_code == 400 and long_contact.json()["detail"]["code"] == "contact_too_long"
    assert sql("SELECT count(*) AS n FROM app_resume_version WHERE resume_id = %s", (rid,))[0]["n"] == 0
    out = capsys.readouterr()
    assert MARKER not in out.out + out.err and "900101" not in out.out + out.err


def test_db_constraint_error_does_not_leak_the_row(member, allow, capsys):
    """설정이 DB 의 CHECK 보다 느슨해도(20,000 초과 허용) 오류 문구에 실린 본문이 응답·로그로 나가지 않는다."""
    c, uid, rid = member()
    allow(uid, review_body_max=50000)
    r = c.put(f"{A}/resumes/{rid}/body", json=body(sections={"career": MARKER + "가" * 20500}))
    assert r.status_code == 400 and r.json()["detail"]["code"] == "bad_request" and MARKER not in r.text
    out = capsys.readouterr()
    assert MARKER not in out.out + out.err


def test_malformed_body_is_400_without_echo(member):
    c, _, rid = member()
    bad = c.put(f"{A}/resumes/{rid}/body", json={"sections": {"career": [MARKER]}, "contact": {"x": MARKER}})
    assert bad.status_code == 400 and bad.json() == {"detail": {"code": "bad_request", "error": "요청 형식이 올바르지 않습니다"}}
    huge = c.put(f"{A}/resumes/{rid}/body", json=body(sections={"career": MARKER * 6000}))
    assert huge.status_code == 400 and MARKER not in huge.text
    assert c.post(A + "/reviews", json={"version_id": MARKER}).status_code == 400
    assert c.post(A + "/reviews", json={"version_id": 1, "mode": "posting"}).status_code == 400
    other = c.post(A + "/applications", json={"title": ""})       # 다른 경로의 422 는 예전 그대로
    assert other.status_code == 422


def test_multipart_and_missing_origin_are_403(member, make_client):
    c, _, rid = member()
    r = c.put(f"{A}/resumes/{rid}/body", files={"file": ("resume.txt", MARKER.encode(), "text/plain")})
    assert r.status_code == 403 and MARKER not in r.text
    from fastapi.testclient import TestClient
    from app.main import app
    bare = TestClient(app)
    bare.cookies.set("dg_session", c.cookies.get("dg_session"))
    assert bare.put(f"{A}/resumes/{rid}/body", json=body()).status_code == 403
    bare.close()


def test_version_cap_drops_oldest_unreferenced(member, allow, wconn):
    c, uid, rid = member()
    allow(uid, review_versions_max=3)
    v1, job = start(c, wconn, rid)                                # v1 은 점검이 물고 있다
    ids = [v1["id"]] + [save(c, rid, sections={"intro": f"소개 {i}"})["id"] for i in range(3)]
    left = [r["id"] for r in sql("SELECT id FROM app_resume_version WHERE resume_id = %s ORDER BY seq", (rid,))]
    assert left == [ids[0], ids[2], ids[3]]                       # 점검이 가리키는 v1 은 남고 v2 가 빠졌다
    assert c.get(f"{A}/resumes/{rid}").json()["version"]["seq"] == 4


# ── 남의 id ──────────────────────────────────────────────

def test_foreign_ids_answer_like_missing(member, clean_queue, wconn):
    a, a_uid, a_rid = member()
    b, b_uid, b_rid = member()
    v, job = start(a, wconn, a_rid)
    assert worker.tick(wconn, FakeLLM(script_two)) == "done"
    item = a.get(f"{A}/reviews/{job['id']}").json()["job"]["items"][0]
    ack(b)
    checks_ = [
        b.get(f"{A}/resumes/{a_rid}"), b.put(f"{A}/resumes/{a_rid}/body", json=body()),
        b.post(A + "/reviews", json={"version_id": v["id"]}), b.get(f"{A}/reviews/{job['id']}"),
        b.get(f"{A}/reviews?resume_id={a_rid}"), b.post(f"{A}/reviews/{job['id']}/cancel", json={}),
        b.post(A + "/reviews/items/shown", json={"item_ids": [item["id"]]}),
        b.post(A + "/reviews/reactions", json={"event_key": str(uuid.uuid4()), "item_id": item["id"], "action": "accepted"}),
        b.post(A + "/reviews/reactions", json={"event_key": str(uuid.uuid4()), "job_id": job["id"], "action": "thumb_up"}),
        b.get(f"{A}/resumes/999999999"), b.get(f"{A}/reviews/999999999"),
    ]
    for r in checks_:
        assert r.status_code == 404 and r.json()["detail"]["code"] == "not_found", r.request.url
        assert MARKER not in r.text
    assert sql("SELECT count(*) AS n FROM app_review_reaction WHERE job_id = %s", (job["id"],))[0]["n"] == 0
    assert sql("SELECT shown_at FROM app_review_item WHERE id = %s", (item["id"],))[0]["shown_at"] is None
    # B 가 저장할 때 A 의 점검·항목을 from_review_id / applied 로 대도 붙지 않는다.
    vb = save(b, b_rid, from_review_id=job["id"], applied=[{"item_id": item["id"], "span_start": 0, "span_end": 5}])
    assert vb["from_review_id"] is None


# ── 점검 요청 ─────────────────────────────────────────────

def test_review_needs_notice_then_ready_then_202(member, wconn, allow):
    c, uid, rid = member()
    from app.core import config
    key0 = config.settings.review_hmac_key
    v = save(c, rid)
    sql("DELETE FROM app_worker_beat")
    r = c.post(A + "/reviews", json={"version_id": v["id"]})
    assert r.status_code == 503 and r.json()["detail"]["code"] == "not_ready"       # 워커가 안 보인다
    ready(wconn)
    r = c.post(A + "/reviews", json={"version_id": v["id"]})
    assert r.status_code == 403 and r.json()["detail"] == {
        "code": "consent_required", "error": "AI 점검 안내를 먼저 확인해 주세요.", "kind": "resume_notice",
        "current_version": CONSENT_TEXT["resume_notice"][0]}
    ack(c)
    allow(uid, review_provider="off")
    assert c.post(A + "/reviews", json={"version_id": v["id"]}).json()["detail"]["code"] == "not_ready"
    allow(uid, review_hmac_key="short")
    assert c.post(A + "/reviews", json={"version_id": v["id"]}).status_code == 503
    allow(uid, review_provider="ollama", review_hmac_key=key0)
    r = c.post(A + "/reviews", json={"version_id": v["id"], "mode": "general"})
    assert r.status_code == 202
    job = r.json()["job"]
    assert job["status"] == "queued" and job["ahead"] is not None and job["model_ok"] is True
    assert job["poll_after_s"] == 3 and job["step"] is None and "items" not in job
    row = sql("SELECT input_sha256, prompt_ver, rubric_ver, validator_ver, model, summary FROM app_review_job "
              "WHERE id = %s", (job["id"],))[0]
    assert len(row["input_sha256"]) == 64 and row["prompt_ver"] == prompts.PROMPT_VER_FULL and row["rubric_ver"] == prompts.RUBRIC_VER
    wconn.execute("UPDATE app_worker_beat SET model_ok = false")
    waiting = c.get(f"{A}/reviews/{job['id']}").json()["job"]
    assert waiting["waiting_model"] is True and waiting["model_ok"] is False and waiting["status"] == "queued"


def test_one_active_two_threads_same_job(member, wconn, make_client):
    c, uid, rid = member()
    v = save(c, rid)
    ack(c)
    ready(wconn)
    clients = [c, make_client()]
    clients[1].cookies.set("dg_session", c.cookies.get("dg_session"))
    out: list = []
    gate = threading.Barrier(2)

    def go(cl):
        gate.wait()
        out.append(cl.post(A + "/reviews", json={"version_id": v["id"]}))

    ts = [threading.Thread(target=go, args=(cl,)) for cl in clients]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert sorted(r.status_code for r in out) == [200, 202]
    assert len({r.json()["job"]["id"] for r in out}) == 1
    assert sql("SELECT count(*) AS n FROM app_review_job WHERE user_id = %s", (uid,))[0]["n"] == 1
    # 다른 판으로 또 걸어도 돌고 있는 그 줄이 나온다(회원당 하나).
    v2 = save(c, rid, sections={"intro": "다른 소개"})
    r = c.post(A + "/reviews", json={"version_id": v2["id"]})
    assert r.status_code == 200 and r.json()["job"]["id"] == out[0].json()["job"]["id"]


def test_flow_done_items_and_dropped_never_returned(member, clean_queue, wconn):
    c, uid, rid = member()
    v, job = start(c, wconn, rid)
    fake = FakeLLM(script_two)
    assert worker.tick(wconn, fake) == "done"
    done = c.get(f"{A}/reviews/{job['id']}").json()["job"]
    assert done["status"] == "done" and done["poll_after_s"] is None and done["partial"] is False
    assert done["sections_done"] == done["sections_total"] == 5 and done["stale"] is False
    kinds = [(i["rubric_item"], i["kind"]) for i in done["items"]]
    assert kinds == [("R-ROLE-01", "rewrite"), ("T0-NONUM-01", "check"), ("R-VAGUE-01", "ask_fact")]
    assert [i["rank_shown"] for i in done["items"]] == [1, 2, 3] and done["counts"] == {"high": 1, "medium": 2, "low": 0}
    secs = c.get(f"{A}/resumes/{rid}").json()["version"]["sections"]
    for i in done["items"]:
        assert i["quote"] == secs[i["section"]][i["span_start"]:i["span_end"]] and i["quote"]
        assert set(i) == {"id", "section", "rubric_item", "kind", "severity", "span_start", "span_end", "quote",
                          "suggestion", "reason", "rank_shown", "shown_at", "reaction"}
    assert "지어냈습니다" not in str(done)
    rows = sql("SELECT drop_reason, shown_at, grounded, quote, features_json, rank_model, rank_shown, policy, score, "
               "scorer_ver, suggestion_sha256 FROM app_review_item WHERE job_id = %s ORDER BY seq", (job["id"],))
    dropped = [r for r in rows if r["drop_reason"]]
    assert len(rows) == 4 and [r["drop_reason"] for r in dropped] == ["g1"]          # 걸러진 것도 줄로 남는다
    assert dropped[0]["shown_at"] is None and dropped[0]["rank_shown"] is None and dropped[0]["grounded"] is False
    for r in rows:
        assert r["features_json"]["rubric_id"] and r["rank_model"] is not None and r["policy"] == "rule"
        assert r["score"] is None and r["scorer_ver"] is None
        if not r["drop_reason"]:
            assert r["rank_shown"] and r["grounded"] is True
    jrow = sql("SELECT model, model_digest, latency_ms, tokens_in, tokens_out, summary, attempt, finished_at "
               "FROM app_review_job WHERE id = %s", (job["id"],))[0]
    assert jrow["model_digest"] == "fakedigest01" and jrow["tokens_in"] == 500 and jrow["tokens_out"] == 250
    sm = jrow["summary"]
    assert sm["n_model"] == 3 and sm["n_dropped_g1"] == 1 and sm["n_t0"] == 1 and sm["exemplar_ids"] == []
    assert sm["exemplar_ver"] is None and sm["partial"] is False and sm["narrowed"] is False
    assert all(not isinstance(x, str) or len(x) < 20 for x in sm.values())            # 요약에 글이 없다
    # 목록에는 항목이 없다. 판이 바뀌면 stale.
    save(c, rid, sections={"intro": "소개를 고쳤습니다."})
    lst = c.get(f"{A}/reviews?resume_id={rid}").json()
    assert lst["jobs"][0]["id"] == job["id"] and "items" not in lst["jobs"][0] and lst["jobs"][0]["stale"] is True
    assert lst["quota"] == {"limit": 3, "used": 1, "left": 2, "retry_after_s": 0} and lst["ready"] is True


def test_identical_input_reuses_result_without_quota(member, clean_queue, wconn):
    c, uid, rid = member()
    v, job = start(c, wconn, rid)
    fake = FakeLLM(script_two)
    assert worker.tick(wconn, fake) == "done"
    again = c.post(A + "/reviews", json={"version_id": v["id"]})
    assert again.status_code == 200 and again.json()["reused"] is True and again.json()["job"]["id"] == job["id"]
    assert len(again.json()["job"]["items"]) == 3
    v2 = save(c, rid, contact="연락처만 바꿨다")                    # 다섯 칸이 같으면 같은 입력이다
    assert v2["id"] != v["id"]
    r = c.post(A + "/reviews", json={"version_id": v2["id"]})
    assert r.status_code == 200 and r.json()["job"]["id"] == job["id"]
    assert sql("SELECT count(*) AS n FROM app_review_job WHERE user_id = %s", (uid,))[0]["n"] == 1
    assert c.get(f"{A}/reviews?resume_id={rid}").json()["quota"]["used"] == 1
    assert len(fake.calls) == 5                                    # 모델을 다시 부르지 않았다


def test_quota_three_per_day_and_failed_returns_it(member, clean_queue, wconn):
    c, uid, rid = member()
    ack(c)
    ready(wconn)
    jobs = []
    for i in range(3):
        v = save(c, rid, sections={"intro": f"소개 문장 {i} 번입니다."})
        r = c.post(A + "/reviews", json={"version_id": v["id"]})
        assert r.status_code == 202, r.text
        jobs.append(r.json()["job"]["id"])
        assert worker.tick(wconn, FakeLLM()) == "done"
    v4 = save(c, rid, sections={"intro": "네 번째 소개입니다."})
    r = c.post(A + "/reviews", json={"version_id": v4["id"]})
    assert r.status_code == 429 and r.json()["detail"]["code"] == "rate_limited"
    assert 0 < int(r.headers["retry-after"]) <= 86400 and r.json()["detail"]["retry_after_s"] == int(r.headers["retry-after"])
    assert c.get(f"{A}/reviews?resume_id={rid}").json()["quota"]["left"] == 0
    # 횟수는 DB 가 센다 — 프로세스가 다시 떠도(메모리가 비어도) 그대로다. 실패한 점검은 돌려받는다.
    sql("UPDATE app_review_job SET status = 'failed', error_code = 'schema_invalid' WHERE id = %s", (jobs[0],))
    r = c.post(A + "/reviews", json={"version_id": v4["id"]})
    assert r.status_code == 202
    sql("UPDATE app_review_job SET created_at = now() - interval '25 hours' WHERE id = %s", (jobs[1],))
    assert c.get(f"{A}/reviews?resume_id={rid}").json()["quota"]["used"] == 2       # 24시간이 지난 것은 빠진다


def test_cancel_queued_returns_quota_and_running_is_409(member, clean_queue, wconn):
    c, uid, rid = member()
    v, job = start(c, wconn, rid)
    r = c.post(f"{A}/reviews/{job['id']}/cancel", json={})
    assert r.status_code == 200 and r.json()["job"]["status"] == "cancelled"
    assert c.post(f"{A}/reviews/{job['id']}/cancel", json={}).status_code == 200      # 두 번 눌러도 같다
    assert c.get(f"{A}/reviews?resume_id={rid}").json()["quota"]["used"] == 0
    r = c.post(A + "/reviews", json={"version_id": v["id"]})
    assert r.status_code == 202 and r.json()["job"]["id"] != job["id"]
    from app.features.resume_review import repository as repo
    assert repo.claim(wconn, 660)["id"] == r.json()["job"]["id"]
    running = c.get(f"{A}/reviews/{r.json()['job']['id']}").json()["job"]
    assert running["status"] == "running" and running["ahead"] is None
    bad = c.post(f"{A}/reviews/{r.json()['job']['id']}/cancel", json={})
    assert bad.status_code == 409 and bad.json()["detail"]["code"] == "conflict"


# ── 보임·반응 ─────────────────────────────────────────────

def test_shown_and_reactions_append_only_idempotent(member, clean_queue, wconn):
    c, uid, rid = member()
    v, job = start(c, wconn, rid)
    assert worker.tick(wconn, FakeLLM(script_two)) == "done"
    items = c.get(f"{A}/reviews/{job['id']}").json()["job"]["items"]
    rewrite, check, ask = items
    dropped_id = sql("SELECT id FROM app_review_item WHERE job_id = %s AND drop_reason IS NOT NULL", (job["id"],))[0]["id"]
    r = c.post(A + "/reviews/items/shown", json={"item_ids": [rewrite["id"], check["id"], dropped_id]})
    assert r.json() == {"ok": True, "updated": 2}
    assert c.post(A + "/reviews/items/shown", json={"item_ids": [rewrite["id"]]}).json()["updated"] == 0
    assert c.post(A + "/reviews/items/shown", json={"item_ids": [dropped_id]}).status_code == 404
    assert sql("SELECT shown_at FROM app_review_item WHERE id = %s", (dropped_id,))[0]["shown_at"] is None
    key = str(uuid.uuid4())
    first = c.post(A + "/reviews/reactions", json={"event_key": key, "item_id": rewrite["id"], "action": "accepted"})
    assert first.json() == {"ok": True, "recorded": True}
    dup = c.post(A + "/reviews/reactions", json={"event_key": key, "item_id": rewrite["id"], "action": "rejected"})
    assert dup.json() == {"ok": True, "recorded": False}             # 같은 누름은 한 줄
    c.post(A + "/reviews/reactions", json={"event_key": str(uuid.uuid4()), "item_id": rewrite["id"], "action": "edited"})
    c.post(A + "/reviews/reactions", json={"event_key": str(uuid.uuid4()), "item_id": ask["id"], "action": "rejected",
                                           "reason_code": "too_generic"})
    c.post(A + "/reviews/reactions", json={"event_key": str(uuid.uuid4()), "job_id": job["id"], "action": "thumb_up"})
    bad = [{"event_key": str(uuid.uuid4()), "item_id": ask["id"], "action": "edited"},            # 질문은 고쳐 쓸 것이 없다
           {"event_key": str(uuid.uuid4()), "item_id": ask["id"], "action": "accepted", "reason_code": "other"},
           {"event_key": str(uuid.uuid4()), "job_id": job["id"], "action": "accepted"},
           {"event_key": str(uuid.uuid4()), "item_id": ask["id"], "action": "thumb_up"},
           {"event_key": "not-a-uuid", "item_id": ask["id"], "action": "accepted"},
           {"event_key": str(uuid.uuid4()), "item_id": ask["id"], "action": "rejected", "reason_code": MARKER}]
    for p in bad:
        r = c.post(A + "/reviews/reactions", json=p)
        assert r.status_code == 400 and MARKER not in r.text, p
    assert c.post(A + "/reviews/reactions", json={"event_key": str(uuid.uuid4()), "item_id": dropped_id,
                                                  "action": "accepted"}).status_code == 404
    got = c.get(f"{A}/reviews/{job['id']}").json()["job"]
    assert got["items"][0]["reaction"]["action"] == "edited" and got["items"][0]["shown_at"]
    assert got["items"][2]["reaction"] == {"action": "rejected", "reason_code": "too_generic", "at": got["items"][2]["reaction"]["at"]}
    assert got["items"][1]["reaction"] is None and got["thumb"] == "thumb_up"
    assert sql("SELECT count(*) AS n FROM app_review_reaction WHERE job_id = %s", (job["id"],))[0]["n"] == 4
    # 새 판으로 저장하면서 반영한 자리를 남긴다 — 반응 표에는 줄이 하나 더 붙는다(고치지 않는다).
    new_career = CAREER.replace("- 팀원들과 협업하여 정산 배치를 운영했습니다.", "- 정산 배치의 재처리 도구를 직접 만들어 운영했습니다.")
    start_at = new_career.index("- 정산 배치의 재처리")
    v2 = save(c, rid, sections={"career": new_career}, base_seq=1, from_review_id=job["id"],
              applied=[{"item_id": rewrite["id"], "span_start": start_at, "span_end": start_at + 29},
                       {"item_id": ask["id"], "span_start": 0, "span_end": 3}])       # 넘긴 항목은 무시된다
    assert v2["from_review_id"] == job["id"] and v2["seq"] == 2
    rows = sql("SELECT item_id, action, applied_version_id, applied_span_start, applied_span_end FROM "
               "app_review_reaction WHERE job_id = %s ORDER BY id", (job["id"],))
    assert len(rows) == 5 and rows[-1] == {"item_id": rewrite["id"], "action": "edited", "applied_version_id": v2["id"],
                                           "applied_span_start": start_at, "applied_span_end": start_at + 29}
    assert all(r["applied_version_id"] is None for r in rows[:-1])


# ── 동의 ─────────────────────────────────────────────────

def test_consents_default_off_ack_and_withdraw(member):
    c, uid, _ = member()
    got = c.get(A + "/consents").json()["consents"]
    assert set(got) == {"resume_notice", "improve", "gold_text"} and not any(v["active"] for v in got.values())
    assert all(v["wording"] and v["current_version"] for v in got.values())
    assert c.put(A + "/consents/improve", json={"version": "1999-01-01"}).status_code == 400
    assert c.put(A + "/consents/nope", json={"version": "2026-12-09"}).status_code == 404
    on = c.put(A + "/consents/improve", json={"version": CONSENT_TEXT["improve"][0]}).json()["consents"]
    assert on["improve"]["active"] is True and on["gold_text"]["active"] is False and on["resume_notice"]["active"] is False
    row = sql("SELECT version, wording_sha256, withdrawn_at FROM app_consent WHERE user_id = %s AND kind = 'improve'", (uid,))[0]
    assert len(row["wording_sha256"]) == 64 and row["withdrawn_at"] is None
    off = c.request("DELETE", A + "/consents/improve", json={}).json()["consents"]
    assert off["improve"]["active"] is False and off["improve"]["withdrawn_at"]
    assert c.request("DELETE", A + "/consents/gold_text", json={}).status_code == 200      # 없던 것을 꺼도 괜찮다


# ── 지우기·탈퇴 ───────────────────────────────────────────

NEW_TABLES = ("app_resume_version", "app_review_job", "app_review_item", "app_review_reaction", "app_consent")


def counts(uid: int) -> dict:
    return {t: sql(f"SELECT count(*) AS n FROM {t} WHERE user_id = %s", (uid,))[0]["n"] for t in NEW_TABLES}


def test_resume_delete_and_withdrawal_leave_no_rows(member, clean_queue, wconn):
    c, uid, rid = member()
    v, job = start(c, wconn, rid)
    assert worker.tick(wconn, FakeLLM(script_two)) == "done"
    item = c.get(f"{A}/reviews/{job['id']}").json()["job"]["items"][0]
    c.post(A + "/reviews/reactions", json={"event_key": str(uuid.uuid4()), "item_id": item["id"], "action": "accepted"})
    c.put(A + "/consents/improve", json={"version": CONSENT_TEXT["improve"][0]})
    aid = c.post(A + "/applications", json={"title": "가나다 백엔드", "resume_id": rid}).json()["id"]
    sql("UPDATE app_application SET resume_version_id = %s, resume_version_seq = 1, resume_body_sha256 = 'k' WHERE id = %s",
        (v["id"], aid))
    before = counts(uid)
    assert all(before[t] >= 1 for t in NEW_TABLES) and before["app_review_item"] == 4
    my = c.get(A + "/my")
    assert MARKER not in my.text and "sections" not in my.text and "sec_career" not in my.text    # /my 에는 본문이 없다
    # 이력서를 지우면 판·점검·항목·반응이 같이 간다. 지원 기록은 남고 판 번호·키 있는 해시만 쥔다.
    assert c.request("DELETE", f"{A}/resumes/{rid}", json={}).status_code == 200
    after = counts(uid)
    assert {t: after[t] for t in NEW_TABLES[:4]} == dict.fromkeys(NEW_TABLES[:4], 0) and after["app_consent"] == 2
    app = sql("SELECT resume_id, resume_version_id, resume_version_seq, resume_body_sha256 FROM app_application "
              "WHERE id = %s", (aid,))[0]
    assert app == {"resume_id": None, "resume_version_id": None, "resume_version_seq": 1, "resume_body_sha256": "k"}
    # 다시 만들고 탈퇴 — 새 표 전부 0줄.
    rid2 = c.post(A + "/resumes", json={"title": "v2"}).json()["id"]
    v2, job2 = start(c, wconn, rid2)
    assert worker.tick(wconn, FakeLLM(script_two)) == "done"
    assert all(n >= 1 for t, n in counts(uid).items() if t != "app_review_reaction")
    from app.features.account import repository as account_repo
    account_repo.delete_user(uid)
    assert counts(uid) == dict.fromkeys(NEW_TABLES, 0)
    assert sql("SELECT count(*) AS n FROM app_application WHERE user_id = %s", (uid,))[0]["n"] == 0


def test_every_table_with_user_data_is_covered_by_the_cascade_test(db):
    rows = sql("SELECT c.relname FROM pg_constraint k JOIN pg_class c ON c.oid = k.conrelid "
               "JOIN pg_class p ON p.oid = k.confrelid WHERE k.contype = 'f' AND p.relname = 'app_user' "
               "AND k.confdeltype = 'c' AND c.relname = ANY(%s)", (list(NEW_TABLES),))
    assert {r["relname"] for r in rows} == set(NEW_TABLES)
    cols = sql("SELECT table_name FROM information_schema.columns WHERE column_name = 'user_id' "
               "AND table_name IN ('app_resume_version', 'app_review_job', 'app_review_item', 'app_review_reaction', "
               "'app_consent', 'app_worker_beat')")
    assert {r["table_name"] for r in cols} == set(NEW_TABLES)        # beat 에는 회원 칸이 없다
