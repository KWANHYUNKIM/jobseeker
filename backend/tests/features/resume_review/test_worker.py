"""워커 — 잡기(SKIP LOCKED)·빌린 시간·늦게 쓰는 워커·모델이 꺼졌을 때·거절·취소·로그에 본문 없음.

DB 테스트다. 진짜 모델은 부르지 않는다(FakeLLM). 대기열에 남의 일감이 있으면 건너뛴다(clean_queue).
"""
from __future__ import annotations

import logging

import pytest

from app.core import config
from app.features.resume_review import llm, worker
from app.features.resume_review import repository as repo
from tests.features.resume_review.conftest import CONTACT_MARKER, MARKER, FakeLLM, ack, finding, ready, save, sql

pytestmark = pytest.mark.db
A = "/api/account"


def enqueue(member, wconn, **over):
    c, uid, rid = member()
    v = save(c, rid, **over)
    ack(c)
    ready(wconn)
    r = c.post(A + "/reviews", json={"version_id": v["id"]})
    assert r.status_code == 202, r.text
    return c, uid, r.json()["job"]["id"]


def row(jid: int) -> dict:
    return sql("SELECT status, attempt, error_code, lease_until, summary, started_at FROM app_review_job WHERE id = %s",
               (jid,))[0]


def test_two_workers_claim_each_job_once(member, clean_queue, wconn):
    jids = [enqueue(member, wconn)[2] for _ in range(3)]
    other = repo.worker_connect(config.settings.dsn)
    try:
        got = [repo.claim(conn, 660) for conn in (wconn, other, wconn, other)]
    finally:
        other.close()
    assert sorted(j["id"] for j in got if j) == sorted(jids) and got[3] is None       # 한 번씩만, 넷째는 빈손
    assert all(j["attempt"] == 1 for j in got if j)
    assert all(row(j)["status"] == "running" and row(j)["lease_until"] is not None for j in jids)


def test_claim_statement_uses_skip_locked(wconn):
    """다른 트랜잭션이 줄을 잠그고 있어도 기다리지 않고 건너뛴다."""
    import inspect
    assert "FOR UPDATE SKIP LOCKED" in inspect.getsource(repo.claim)


def test_lease_expiry_reclaims_then_fails_and_late_writer_writes_nothing(member, clean_queue, wconn):
    c, uid, jid = enqueue(member, wconn)
    first = repo.claim(wconn, 660)
    assert first["id"] == jid and first["attempt"] == 1
    assert repo.claim(wconn, 660) is None                          # 빌린 시간이 남아 있으면 못 잡는다
    sql("UPDATE app_review_job SET lease_until = now() - interval '1 second' WHERE id = %s", (jid,))
    second = repo.claim(wconn, 660)                                # 죽은 워커의 일감을 다시 잡는다
    assert second["id"] == jid and second["attempt"] == 2
    # 첫 워커가 뒤늦게 결과를 쓰려 해도 0줄 — 항목도 안 남는다.
    out = worker.run_pipeline({"career": "가" * 400}, FakeLLM(), narrowed=False, limits=worker.Limits(), hmac_key="k" * 40)
    fields = {"model": "m", "model_digest": "d", "latency_ms": 1, "tokens_in": 1, "tokens_out": 1, "summary": {}}
    assert out["items"] and repo.finish(wconn, jid, 1, status="done", error_code=None, fields=fields, items=out["items"]) is False
    assert row(jid)["status"] == "running" and sql("SELECT count(*) AS n FROM app_review_item WHERE job_id = %s", (jid,))[0]["n"] == 0
    assert repo.progress(wconn, jid, 1, {"step": "reading"}) is False
    # 두 번째도 죽으면 더 잡지 않고 실패로 닫는다. 횟수는 돌려받는다.
    sql("UPDATE app_review_job SET lease_until = now() - interval '1 second' WHERE id = %s", (jid,))
    assert worker.tick(wconn, FakeLLM()) is None
    assert (row(jid)["status"], row(jid)["attempt"], row(jid)["error_code"]) == ("failed", 2, "model_timeout")
    assert c.get(f"{A}/reviews/{jid}").json()["job"]["error_code"] == "model_timeout"
    assert repo.quota(uid)["used"] == 0


def test_model_down_does_not_claim_or_spend_attempt(member, clean_queue, wconn):
    c, uid, jid = enqueue(member, wconn)
    assert worker.tick(wconn, FakeLLM(digest=None)) == "model_down"            # /api/tags 에 모델이 없다
    assert (row(jid)["status"], row(jid)["attempt"]) == ("queued", 0)
    job = c.get(f"{A}/reviews/{jid}").json()["job"]
    assert job["waiting_model"] is True and job["model_ok"] is False
    # 도는 중에 꺼지면 시도를 세지 않고 대기열로 돌아간다.
    assert worker.tick(wconn, FakeLLM(lambda s, t, n: llm.ModelDown("refused"))) == "requeued"
    r = row(jid)
    assert (r["status"], r["attempt"], r["lease_until"], r["summary"]) == ("queued", 0, None, {})
    assert c.get(f"{A}/reviews/{jid}").json()["job"]["waiting_model"] is True
    assert worker.tick(wconn, FakeLLM()) == "done" and row(jid)["attempt"] == 1


def test_timeout_retries_once_then_fails_and_partial_is_done(member, clean_queue, wconn):
    c, uid, jid = enqueue(member, wconn)
    always = FakeLLM(lambda s, t, n: llm.ModelTimeout())
    assert worker.tick(wconn, always) == "requeued" and (row(jid)["status"], row(jid)["attempt"]) == ("queued", 1)
    assert worker.tick(wconn, always) == "failed"
    assert (row(jid)["status"], row(jid)["attempt"], row(jid)["error_code"]) == ("failed", 2, "model_timeout")
    c2, uid2, jid2 = enqueue(member, wconn)
    assert worker.tick(wconn, FakeLLM(lambda s, t, n: [] if n == 1 else llm.ModelTimeout())) == "done"
    job = c2.get(f"{A}/reviews/{jid2}").json()["job"]
    assert job["status"] == "done" and job["partial"] is True and job["sections_done"] == 1 and job["sections_total"] == 5


def test_invalid_json_fails_schema_invalid_without_retry(member, clean_queue, wconn):
    c, uid, jid = enqueue(member, wconn)
    assert worker.tick(wconn, FakeLLM(lambda s, t, n: llm.BadOutput("content"))) == "failed"
    assert (row(jid)["status"], row(jid)["attempt"], row(jid)["error_code"]) == ("failed", 1, "schema_invalid")
    assert c.get(f"{A}/reviews/{jid}").json()["job"].get("items") is None
    assert repo.quota(uid)["used"] == 0


def test_progress_steps_are_visible_while_running(member, clean_queue, wconn):
    c, uid, jid = enqueue(member, wconn)
    seen: list[dict] = []

    def script(section, text, n):
        seen.append(c.get(f"{A}/reviews/{jid}").json()["job"])
        return []

    assert worker.tick(wconn, FakeLLM(script)) == "done"
    assert [j["status"] for j in seen] == ["running"] * 5 and [j["step"] for j in seen] == ["reading"] * 5
    assert [j["sections_done"] for j in seen] == [0, 1, 2, 3, 4] and all(j["sections_total"] == 5 for j in seen)
    assert all("percent" not in str(j) and "eta" not in str(j).lower() for j in seen)
    assert c.get(f"{A}/reviews/{jid}").json()["job"]["step"] is None


def test_short_resume_and_rrn_are_refused_without_quota(member, clean_queue, wconn):
    c, uid, jid = enqueue(member, wconn, sections={"intro": "", "career": "짧은 경력입니다.", "project": "", "skill": "", "edu": ""})
    fake = FakeLLM()
    assert worker.tick(wconn, fake) == "refused" and fake.calls == []
    job = c.get(f"{A}/reviews/{jid}").json()["job"]
    assert (job["status"], job["error_code"]) == ("refused", "refused_input") and repo.quota(uid)["used"] == 0
    # 저장 때의 검사를 비켜 간 주민등록번호(옛 판 등) — 워커가 모델을 부르기 전에 한 번 더 본다.
    c2, uid2, jid2 = enqueue(member, wconn)
    sql("UPDATE app_resume_version SET sec_edu = sec_edu || ' 900101-1234567' WHERE user_id = %s", (uid2,))
    assert worker.tick(wconn, fake) == "refused" and fake.calls == []


def test_member_removed_from_list_is_cancelled_at_claim(member, clean_queue, wconn, allow):
    c, uid, jid = enqueue(member, wconn)
    allow(uid + 10_000_000)                                        # 목록에서 빠졌다
    fake = FakeLLM()
    assert worker.tick(wconn, fake) == "cancelled" and fake.calls == [] and row(jid)["status"] == "cancelled"


def test_resume_deleted_mid_run_discards_output(member, clean_queue, wconn):
    c, uid, jid = enqueue(member, wconn)
    rid = sql("SELECT v.resume_id FROM app_review_job j JOIN app_resume_version v ON v.id = j.version_id WHERE j.id = %s",
              (jid,))[0]["resume_id"]

    def script(section, text, n):
        if n == 2:
            assert c.request("DELETE", f"{A}/resumes/{rid}", json={}).status_code == 200
        return [finding(1, section, "- 팀원들과 협업하여 정산 배치를 운영했습니다.")] if section == "career" else []

    assert worker.tick(wconn, FakeLLM(script)) == "lost"
    assert sql("SELECT count(*) AS n FROM app_review_job WHERE id = %s", (jid,))[0]["n"] == 0
    assert sql("SELECT count(*) AS n FROM app_review_item WHERE user_id = %s", (uid,))[0]["n"] == 0


def test_narrowed_mode_job_has_only_checks_and_questions(member, clean_queue, wconn, allow):
    c, uid, rid = member()
    allow(uid, review_mode="narrowed")
    v = save(c, rid)
    ack(c)
    ready(wconn)
    jid = c.post(A + "/reviews", json={"version_id": v["id"]}).json()["job"]["id"]
    fake = FakeLLM(lambda s, t, n: [finding(1, s, "- 팀원들과 협업하여 정산 배치를 운영했습니다.", rubric="R-ROLE-01",
                                              action="rewrite", rewrite="정산 배치를 맡았습니다.")] if s == "career" else [])
    assert worker.tick(wconn, fake) == "done"
    job = c.get(f"{A}/reviews/{jid}").json()["job"]
    assert job["narrowed"] is True and {i["kind"] for i in job["items"]} == {"check", "ask_fact"}
    assert "맡았습니다" not in str(job) and "rewrite" not in fake.calls[0]["schema"]["properties"]["findings"]["items"]["properties"]
    assert c.get(f"{A}/resumes/{rid}").json()["review_mode"] == "narrowed"


def test_cleanup_expires_stuck_rows(member, clean_queue, wconn):
    c, uid, jid = enqueue(member, wconn)
    assert repo.expire_stuck(wconn) == 0
    sql("UPDATE app_review_job SET created_at = now() - interval '25 hours' WHERE id = %s", (jid,))
    assert repo.expire_stuck(wconn) == 1
    assert (row(jid)["status"], row(jid)["error_code"]) == ("failed", "expired")


def test_no_resume_text_in_logs_or_output(member, clean_queue, wconn, capsys, caplog):
    """본문·연락처의 표시 문자열이 stdout·stderr·로그 기록 어디에도 없다(워커 한 바퀴 + 실패 경로)."""
    caplog.set_level(logging.DEBUG)
    c, uid, jid = enqueue(member, wconn)

    def script(section, text, n):
        assert MARKER in text or section != "project"
        return [finding(1, section, f"- {MARKER} 문장은 테스트가 로그에서 찾는 표시입니다.", rubric="R-IRREL-01")] \
            if section == "project" else llm.BadOutput("content") if section == "skill" else []

    fake = FakeLLM(script)
    assert worker.tick(wconn, fake) == "done"
    shown = c.get(f"{A}/reviews/{jid}").json()["job"]["items"]
    assert any(MARKER in i["quote"] for i in shown)                # 회원 본인에게는 인용이 보인다
    assert all(CONTACT_MARKER not in call["user"] for call in fake.calls)
    c2, uid2, jid2 = enqueue(member, wconn)

    class Boom(FakeLLM):
        def chat(self, system, user, schema, timeout=None):
            raise RuntimeError(f"요청을 통째로 담은 예외: {user}")

    with pytest.raises(RuntimeError):
        worker.tick(wconn, Boom())
    out = capsys.readouterr()
    logged = out.out + out.err + "\n".join(r.getMessage() for r in caplog.records)
    assert f"job={jid}" in out.out and "status=done" in out.out
    assert MARKER not in logged and CONTACT_MARKER not in logged and "가나다소프트" not in logged
    import pathlib
    var = pathlib.Path(__file__).resolve().parents[3] / "var"
    if var.exists():
        for p in var.rglob("*"):
            if p.is_file() and p.stat().st_size < 5_000_000:
                assert MARKER.encode() not in p.read_bytes(), p


def test_worker_main_refuses_without_provider_or_key(monkeypatch, allow, capsys):
    allow(1, review_provider="off")
    assert worker.main(["--once"]) == 2
    allow(1, review_provider="ollama", review_hmac_key="")
    assert worker.main(["--once"]) == 2
    assert "REVIEW_HMAC_KEY" in capsys.readouterr().err
