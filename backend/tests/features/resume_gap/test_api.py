"""빈칸 화면 API — 문지기(404)·남의 id·판 없음·공고 줄 판정·목표 저장·표시(상한·주소 검사)·기록·line_flip·지우기·탈퇴.

DB 테스트다(029·030 이 없거나 시험 DB 지킴이를 못 지나면 건너뛴다 — conftest). 공고는 가짜 한 건을 끼운다
(repo.job_by_key) — 정본 job 표에 쓰지 않는다. 엔진 자료(viewer_doc)도 끼운다(content.load_doc·guide_index·role_index).
모델은 부르지 않는다. 지우기(cleanup)는 테스트가 만든 회원 것만(user_ids).
"""
from __future__ import annotations

import re
import threading

import pytest

from tests.features.resume_review.conftest import CAREER, CONTACT_MARKER, MARKER, save, sql

pytestmark = pytest.mark.db
A = "/api/account/gap"
KEY = "wanted-990001"
BANNED = re.compile(r"합격률|확률|점수|퍼센트|%|부족|모자라|미달|탈락")

JOB = {"id": 990001, "site": "wanted", "pid": "990001", "title": "서버 개발자(테스트)", "url": "https://example.test/wd/990001",
       "company_id": 1, "company_name": "테스트회사", "company_slug": "test-co", "company_norm": "테스트회사",
       "qualifications": "- Java, Spring Boot 기반 API 개발 경험\n- Kafka 메시지 처리 경험\n- Terraform 으로 인프라 관리 경험\n- 경력 3년 이상",
       "preferences": "- Kubernetes 운영 경험", "career_min": 3, "accepts_entry": False, "roles": ["백엔드"],
       "career_bucket": "3-4년", "stacks": ["Java", "Spring Boot", "Kafka", "Terraform", "Kubernetes"],
       "status": "active", "deadline": None, "dday": 10}
VOCAB = ["Java", "Spring Boot", "Spring", "Kafka", "MySQL", "Redis", "Terraform", "Kubernetes", "Docker"]
# ○→✓(line_flip)는 경력 문장으로 보이게 됐을 때만 센다 — 기술 칸에만 있으면 '근거 약함(ev)'이다.
TERRA_CAREER = CAREER + "- Terraform 으로 AWS 인프라를 코드로 관리하는 모듈을 만들었습니다.\n"


@pytest.fixture
def fake_job(monkeypatch):
    from app.features.resume_fit import repository as fit_repo
    from app.features.resume_gap import content
    from app.features.resume_gap import repository as repo
    monkeypatch.setattr(repo, "job_by_key", lambda site, pid: dict(JOB) if f"{site}-{pid}" == KEY else None)
    monkeypatch.setattr(repo, "company_aliases", lambda cid: [])
    monkeypatch.setattr(content, "load_doc", lambda key: None)
    monkeypatch.setattr(content, "guide_index", lambda: {})
    monkeypatch.setattr(content, "role_index", lambda: {})
    monkeypatch.setattr(fit_repo, "stack_vocab", lambda: VOCAB)
    return JOB


def view(c, rid: int, key: str = KEY):
    return c.post(A + "/view", json={"resume_id": rid, "target": f"job:{key}"})


def improve_on(c) -> None:
    from app.features.resume_review.service import CONSENT_TEXT
    r = c.put("/api/account/consents/improve", json={"version": CONSENT_TEXT["improve"][0]})
    assert r.status_code == 200, r.text


def test_gate_off_404(acct):
    for method, path, payload in (("get", "/entry", None), ("post", "/view", {"resume_id": 1, "target": f"job:{KEY}"}),
                                  ("post", "/role", {"resume_id": 1, "role": "백엔드", "career": "1-2년"}),
                                  ("get", "/targets", None)):
        r = getattr(acct, method)(A + path, **({"json": payload} if payload else {}))
        assert r.status_code == 404, path


def test_other_members_resume_and_target_404(member, gap_db, fake_job):
    a, _, rid_a = member()
    b, _, _ = member()
    save(a, rid_a)
    assert view(b, rid_a).status_code == 404
    assert b.post(A + "/role", json={"resume_id": rid_a, "role": "백엔드", "career": "1-2년"}).status_code == 404
    tid = view(a, rid_a).json()["target_id"]
    m = {"target_id": tid, "line_hash": "a" * 16, "line_kind": "required", "item_kind": "line", "item_ref": "line",
         "status": "doing"}
    assert b.put(A + "/marks", json=m).status_code == 404
    assert b.post(A + "/events", json={"target_id": tid, "event": "link_click"}).status_code == 404
    assert b.put(A + "/ideas/grade", json={"target_id": tid, "idea_id": f"ai:{'0' * 32}:0", "verdict": "good"}).status_code == 404
    assert b.request("DELETE", A + f"/targets/{tid}", json={}).status_code == 404
    assert b.get(A + "/targets").json()["targets"] == []                     # 목록도 남의 것은 안 보인다


def test_no_version_then_lines(member, gap_db, fake_job, capfd):
    c, uid, rid = member()
    j = view(c, rid).json()
    assert j["status"] == "no_version" and j["target_id"] and j["lines"] == []
    v = save(c, rid)                       # Java·Spring Boot·Kafka 는 있고 Terraform·Kubernetes 는 없다
    r = view(c, rid)
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["version"]["id"] == v["id"] and j["status"] in ("ok", "cold")
    by = {ln["text"]: ln for ln in j["lines"]}
    assert by["Java, Spring Boot 기반 API 개발 경험"]["status"] == "met"
    assert by["Kafka 메시지 처리 경험"]["status"] == "met"
    terra = by["Terraform 으로 인프라 관리 경험"]
    assert terra["status"] == "missing"
    # 공고에 묶인 자료가 없어도 공식 문서로 넓혀 '아직 연결된 자료가 없어요'가 되지 않는다
    assert any(x["kind"] == "docs" for x in terra["learn"]) and terra["no_material"] is False
    assert any(c_["kind"] == "years" for c_ in j["conditions"])
    assert 1 <= len(j["projects"]) <= 3
    assert j["ideas"]["label"] == "AI 초안 · 검토 전"
    body = r.text
    assert CONTACT_MARKER not in body and "010-1234-5678" not in body
    # 서류 판정 카드·면접 질문은 '부족·탈락 가능성' 같은 판정 말을 일부러 쓴다(screen.LABELS) — 금지 낱말은 그 밖의 말에만
    rest = {k: v for k, v in j.items() if k not in ("verdict", "interview", "compared")}
    assert not BANNED.search(str(rest))
    # 기록: shown 한 줄(줄 해시·상태만), 15분 안에 다시 보면 새 줄 없음
    rows = sql("SELECT event, lines FROM app_gap_event WHERE user_id = %s AND event = 'shown'", (uid,))
    assert len(rows) == 1 and MARKER not in str(rows[0]["lines"]) and "Terraform" not in str(rows[0]["lines"])
    view(c, rid)
    assert sql("SELECT count(*) AS n FROM app_gap_event WHERE user_id = %s AND event = 'shown'", (uid,))[0]["n"] == 1
    out = capfd.readouterr()
    assert MARKER not in out.out + out.err and CONTACT_MARKER not in out.out + out.err


def test_applied_snapshots_verdict_once_and_feeds_passrate(member, gap_db, fake_job):
    from ai_check_learn import passrate
    c, uid, rid = member()
    assert view(c, rid).json()["application"] is None
    r = c.post(A + "/applied", json={"resume_id": rid, "target": f"job:{KEY}"})
    assert r.status_code == 400 and r.json()["detail"]["code"] == "no_version"        # 판이 없으면 결과와 잇지 못한다
    v = save(c, rid)
    first = c.post(A + "/applied", json={"resume_id": rid, "target": f"job:{KEY}"}).json()
    app = first["application"]
    assert first["created"] is True and app["stage"] == "applied" and app["fit_band"] in ("high", "mid", "low", "none")
    row = sql("SELECT resume_version_id, fit_score, fit_ver, fit_at, company FROM app_application WHERE id = %s", (app["id"],))[0]
    assert row["resume_version_id"] == v["id"] and "/" in row["fit_ver"] and row["company"] == "테스트회사"
    save(c, rid, sections={"intro": "소개를 고쳤습니다."})                                   # 새 판을 저장해도
    again = c.post(A + "/applied", json={"resume_id": rid, "target": f"job:{KEY}"}).json()
    assert again["created"] is False and again["application"]["id"] == app["id"]
    assert sql("SELECT resume_version_id, fit_at FROM app_application WHERE id = %s", (app["id"],))[0] == {
        "resume_version_id": v["id"], "fit_at": row["fit_at"]}                         # 첫 사진(지원할 때 낸 판)이 남는다
    assert view(c, rid).json()["application"]["id"] == app["id"]
    other, _, _ = member()
    assert other.post(A + "/applied", json={"resume_id": rid, "target": f"job:{KEY}"}).status_code == 404
    # 동의 + 서류 결과가 나면 passrate 의 짝이 된다(동의 없으면 안 된다)
    assert row["fit_score"] is not None and row["fit_ver"] == passrate.current_ver()
    sql("UPDATE app_application SET stage = 'rejected' WHERE id = %s", (app["id"],))
    mine = lambda: [x for x in passrate.rows() if x["company"] == "테스트회사"]  # noqa: E731
    assert mine() == []
    improve_on(c)
    assert mine() == [{"score": float(row["fit_score"]), "y": 0, "company": "테스트회사", "ver": row["fit_ver"]}]
    assert [x for x in passrate.rows("old/ver") if x["company"] == "테스트회사"] == []    # 다른 판은 섞지 않는다


def test_applied_after_result_takes_no_snapshot_and_double_click_is_one_row(member, gap_db, fake_job):
    c, uid, rid = member()
    save(c, rid)
    # 다른 길(카드·손 입력)로 만든 기록이 이미 탈락이면, 지금 누른 판정은 결과를 알고 낸 것이라 남기지 않는다
    sql("INSERT INTO app_application (user_id, ref_kind, ref_id, title, stage, reached) VALUES (%s, 'job', %s, 't', 'rejected', 'applied')",
        (uid, KEY))
    out = c.post(A + "/applied", json={"resume_id": rid, "target": f"job:{KEY}"}).json()
    assert out["created"] is False and out["application"]["fit_band"] is None and out["application"]["fit_at"] is None
    # 기록이 없는 공고를 동시에 두 번 눌러도 500 없이 한 줄
    sql("DELETE FROM app_application WHERE user_id = %s", (uid,))
    codes: list[int] = []
    ts = [threading.Thread(target=lambda: codes.append(
        c.post(A + "/applied", json={"resume_id": rid, "target": f"job:{KEY}"}).status_code)) for _ in range(2)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    assert codes == [200, 200]
    assert sql("SELECT count(*) AS n FROM app_application WHERE user_id = %s", (uid,))[0]["n"] == 1


def test_marks_last_write_wins_url_check_and_limit(member, gap_db, fake_job, monkeypatch):
    c, uid, rid = member()
    save(c, rid)
    j = view(c, rid).json()
    tid = j["target_id"]
    miss = next(ln for ln in j["lines"] if ln["status"] == "missing")
    m = {"target_id": tid, "line_hash": miss["hash"], "line_kind": miss["kind"], "item_kind": "project",
         "item_ref": j["projects"][0]["id"], "status": "doing"}
    assert c.put(A + "/marks", json=m).status_code == 200
    r = c.put(A + "/marks", json={**m, "status": "done", "evidence_url": "https://blog.example.test/p/1", "note": "메모"})
    assert r.status_code == 200 and r.json()["mark"]["status"] == "done"
    assert c.put(A + "/marks", json={**m, "evidence_url": "javascript:alert(1)"}).status_code == 400
    assert c.put(A + "/marks", json={**m, "evidence_url": "https://blog.example.test/\u0000x"}).status_code == 400  # NUL → 400
    assert c.put(A + "/marks", json={**m, "reason": "too_big"}).status_code == 400        # 이유는 '안 함'에만
    assert c.put(A + "/marks", json={**m, "status": "dropped", "reason": "too_big"}).status_code == 200
    rows = sql("SELECT status, reason FROM app_gap_mark WHERE target_id = %s", (tid,))
    assert rows == [{"status": "dropped", "reason": "too_big"}]
    assert sql("SELECT count(*) AS n FROM app_gap_event WHERE target_id = %s AND event = 'mark'", (tid,))[0]["n"] == 3
    # 표시는 그대로여도 줄은 ✓ 가 되지 않는다(끝냄 ≠ 맞음)
    again = view(c, rid).json()
    assert next(ln for ln in again["lines"] if ln["hash"] == miss["hash"])["status"] == "missing"
    from app.features.resume_gap import service
    monkeypatch.setattr(service, "MARKS_MAX", 1)
    r = c.put(A + "/marks", json={**m, "item_kind": "line", "item_ref": "line"})
    assert r.status_code == 400 and r.json()["detail"]["code"] == "mark_limit"
    assert c.put(A + "/marks", json={**m, "status": "doing", "reason": None}).status_code == 200   # 있던 표시는 바뀐다


def test_line_flip_needs_improve_consent_and_goes_on_withdrawal(member, gap_db, fake_job):
    c, uid, rid = member()
    save(c, rid)
    terra = next(ln for ln in view(c, rid).json()["lines"] if ln["text"].startswith("Terraform"))
    assert terra["status"] == "missing"
    save(c, rid, sections={"career": TERRA_CAREER})
    assert next(ln for ln in view(c, rid).json()["lines"] if ln["hash"] == terra["hash"])["status"] == "met"
    assert sql("SELECT count(*) AS n FROM app_gap_event WHERE user_id = %s AND event = 'line_flip'", (uid,))[0]["n"] == 0
    # 동의를 켜면 다음 판부터 센다
    improve_on(c)
    save(c, rid, sections={"skill": "Java, Spring Boot, Kafka, Redis"})                     # Terraform 이 다시 빠진다
    view(c, rid)
    v4 = save(c, rid, sections={"career": TERRA_CAREER, "skill": "Java, Spring Boot, Kafka, Redis"})
    view(c, rid)
    flips = sql("SELECT line_hash, version_id FROM app_gap_event WHERE user_id = %s AND event = 'line_flip'", (uid,))
    assert flips == [{"line_hash": terra["hash"], "version_id": v4["id"]}]
    # 동의를 끄면 바로 지워진다(030 트리거)
    assert c.request("DELETE", "/api/account/consents/improve", json={}).status_code == 200
    assert sql("SELECT count(*) AS n FROM app_gap_event WHERE user_id = %s AND event = 'line_flip'", (uid,))[0]["n"] == 0


def test_concurrent_views_write_one_shown_and_one_flip(member, gap_db, fake_job):
    from app.features.resume_gap import service
    c, uid, rid = member()
    improve_on(c)
    save(c, rid)
    view(c, rid)
    save(c, rid, sections={"career": TERRA_CAREER})
    errs: list[Exception] = []

    def go() -> None:
        try:
            service.view(uid, rid, f"job:{KEY}")
        except Exception as e:                                       # noqa: BLE001
            errs.append(e)
    ts = [threading.Thread(target=go) for _ in range(4)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    assert not errs
    n = sql("SELECT event, count(*) AS n FROM app_gap_event WHERE user_id = %s AND event IN ('shown', 'line_flip') "
            "GROUP BY event ORDER BY event", (uid,))
    assert n == [{"event": "line_flip", "n": 1}, {"event": "shown", "n": 2}]          # 앞 판 1 + 새 판 1


def test_events_targets_rate_limit_and_delete(member, gap_db, fake_job, monkeypatch):
    from app.features.resume_gap import service
    c, uid, rid = member()
    save(c, rid)
    tid = view(c, rid).json()["target_id"]
    assert c.post(A + "/events", json={"target_id": tid, "event": "insert_to_resume", "item_kind": "line",
                                       "item_ref": "line", "line_hash": "a" * 16}).status_code == 200
    assert c.post(A + "/events", json={"target_id": tid, "event": "shown"}).status_code in (400, 422)
    monkeypatch.setattr(service, "EVENTS_PER_MIN", 2)
    service._ev_hits.clear()                                                        # noqa: SLF001
    codes = [c.post(A + "/events", json={"target_id": tid, "event": "link_click"}).status_code for _ in range(3)]
    assert codes == [200, 200, 429]
    ts = c.get(A + "/targets").json()
    assert [t["id"] for t in ts["targets"]] == [tid] and ts["max"] == service.TARGETS_MAX
    assert c.request("DELETE", A + f"/targets/{tid}", json={}).status_code == 200
    assert sql("SELECT count(*) AS n FROM app_gap_event WHERE target_id = %s", (tid,))[0]["n"] == 0


def test_target_cap_keeps_marked_targets(member, gap_db, fake_job, monkeypatch):
    from app.features.resume_gap import service
    monkeypatch.setattr(service, "TARGETS_MAX", 2)
    c, uid, rid = member()
    save(c, rid)
    j = view(c, rid).json()
    miss = next(ln for ln in j["lines"] if ln["status"] == "missing")
    assert c.put(A + "/marks", json={"target_id": j["target_id"], "line_hash": miss["hash"], "line_kind": miss["kind"],
                                     "item_kind": "line", "item_ref": "line", "status": "doing"}).status_code == 200
    for career in ("1-2년", "3-4년", "5-7년"):
        assert c.post(A + "/role", json={"resume_id": rid, "role": "백엔드", "career": career}).status_code == 200
    refs = sorted(r["ref"] for r in sql("SELECT ref FROM app_gap_target WHERE user_id = %s", (uid,)))
    assert refs == [KEY, "백엔드|5-7년"]                                 # 표시 있는 목표 + 방금 본 것


def test_gone_posting_keeps_marks(member, gap_db, fake_job, monkeypatch):
    c, uid, rid = member()
    save(c, rid)
    j = view(c, rid).json()
    miss = next(ln for ln in j["lines"] if ln["status"] == "missing")
    ref = miss["learn"][0]["ref"]
    assert c.put(A + "/marks", json={"target_id": j["target_id"], "line_hash": miss["hash"], "line_kind": miss["kind"],
                                     "item_kind": "learn", "item_ref": ref, "status": "doing"}).status_code == 200
    from app.features.resume_gap import repository as repo
    monkeypatch.setattr(repo, "job_by_key", lambda site, pid: None)                # 공고가 내려갔다
    g = view(c, rid).json()
    assert g["status"] == "gone" and g["target_id"] == j["target_id"]
    assert [(m["item_kind"], m["item_ref"]) for m in g["marks"]] == [("learn", ref)]


def test_entry_and_role_view(member, gap_db, monkeypatch):
    from app.features.resume_gap import content
    from app.features.resume_gap import repository as repo
    rows = [{"id": i, "company_id": i % 7, "stacks": ["Java", "Kafka"], "qualifications": "- Spring Boot 경험",
             "preferences": ""} for i in range(35)]
    monkeypatch.setattr(repo, "role_rows", lambda role, bucket: rows)
    monkeypatch.setattr(repo, "role_unknown_career", lambda role: 3)
    monkeypatch.setattr(content, "load_doc", lambda key: None)
    monkeypatch.setattr(content, "guide_index", lambda: {})
    monkeypatch.setattr(content, "role_index", lambda: {})
    from app.features.resume_gap import service
    service._role_cache.clear()                                                     # noqa: SLF001
    c, uid, rid = member()
    assert c.get(A + "/entry").json()["resume_id"] is None
    # 공용 이력서의 프로젝트 칸은 Kafka 를 쓴다(R5 D6 이후 이력서 어디에 있든 내 기술) — 이 시험은 Kafka 가 없는 이력서로.
    save(c, rid, sections={"skill": "Java, Spring Boot, MySQL, Redis",
                           "project": "주문 조회 API 를 Java·Spring Boot 로 다시 만들고 Redis 캐시로 응답을 820ms 에서 190ms 로 줄였습니다."})
    assert c.get(A + "/entry").json()["resume_id"] == rid
    r = c.post(A + "/role", json={"resume_id": rid, "role": "백엔드", "career": "3-4년"})
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["status"] == "ok" and j["n"] == 35 and j["n_unknown_career"] == 3
    java = next(s for s in j["skills"] if s["key"] == "java")
    assert java["share"] == 100 and java["companies"] == 7 and java["mine"] is True and "learn" not in java
    kafka = next(s for s in j["skills"] if s["key"] == "kafka")
    assert kafka["mine"] is False and re.fullmatch(r"[0-9a-f]{16}", kafka["hash"])
    assert kafka["project"]["covers"] == [kafka["hash"]] and any(x["kind"] == "docs" for x in kafka["learn"])
    assert j["my_career"] in ("신입/무관", "1-2년", "3-4년", "5-7년", "8년+") and j["marks"] == []
    m = {"target_id": j["target_id"], "line_hash": kafka["hash"], "line_kind": "required", "item_kind": "project",
         "item_ref": kafka["project"]["id"], "status": "doing"}
    assert c.put(A + "/marks", json=m).status_code == 200
    again = c.post(A + "/role", json={"resume_id": rid, "role": "백엔드", "career": "3-4년"}).json()
    assert [x["item_ref"] for x in again["marks"]] == [kafka["project"]["id"]]
    assert c.post(A + "/role", json={"resume_id": rid, "role": "요리사", "career": "3-4년"}).status_code == 400


def test_idea_grade(member, gap_db, fake_job):
    c, uid, rid = member()
    save(c, rid)
    tid = view(c, rid).json()["target_id"]
    h = "f" * 32
    idea = {"idx": 0, "title": "Terraform 으로 VPC 만들기", "covers": [1], "build": ["a", "b"], "evidence": ["README"],
            "done_when": "끝 [측정값]", "uses_stacks": ["Terraform"], "size_days": 2}
    sql("DELETE FROM app_gap_idea WHERE set_hash = %s", (h,))
    sql("INSERT INTO app_gap_idea (set_hash, job_key, lines, status, ideas, prompt_ver) VALUES "
        "(%s, %s, '[]'::jsonb, 'done', %s::jsonb, 'i1')", (h, KEY, __import__("json").dumps([idea])))
    try:
        g = {"target_id": tid, "idea_id": f"ai:{h}:0"}
        assert c.put(A + "/ideas/grade", json={**g, "verdict": "good", "reason": "vague"}).status_code == 400
        assert c.put(A + "/ideas/grade", json={**g, "idea_id": f"ai:{h}:1", "verdict": "good"}).status_code == 404
        r = c.put(A + "/ideas/grade", json={**g, "verdict": "bad", "reason": "vague"})
        assert r.status_code == 200 and r.json()["grade"] == {"verdict": "bad", "reason": "vague"}
        row = sql("SELECT verdict, reason, idea FROM app_gap_idea_grade WHERE user_id = %s", (uid,))
        assert row[0]["verdict"] == "bad" and row[0]["idea"]["title"] == idea["title"]
        assert c.put(A + "/ideas/grade", json={**g, "verdict": None}).json()["grade"] is None
        assert sql("SELECT count(*) AS n FROM app_gap_idea_grade WHERE user_id = %s", (uid,))[0]["n"] == 0
    finally:
        sql("DELETE FROM app_gap_idea WHERE set_hash = %s", (h,))


def test_resume_delete_removes_judgements_and_withdrawal_cascades(member, gap_db, fake_job):
    c, uid, rid = member()
    save(c, rid)
    tid = view(c, rid).json()["target_id"]
    assert sql("SELECT count(*) AS n FROM app_gap_event WHERE user_id = %s AND event = 'shown'", (uid,))[0]["n"] == 1
    assert c.request("DELETE", f"/api/account/resumes/{rid}", json={}).status_code in (200, 204)
    assert sql("SELECT resume_id FROM app_gap_target WHERE id = %s", (tid,)) == [{"resume_id": None}]
    assert sql("SELECT count(*) AS n FROM app_gap_event WHERE user_id = %s AND event IN ('shown', 'line_flip', "
               "'no_material')", (uid,))[0]["n"] == 0                       # 그 판으로 견준 기록은 같이 간다(030)
    sql("DELETE FROM app_user WHERE id = %s", (uid,))
    for t in ("app_gap_target", "app_gap_mark", "app_gap_event", "app_gap_idea_grade"):
        assert sql(f"SELECT count(*) AS n FROM {t} WHERE user_id = %s", (uid,))[0]["n"] == 0, t


def test_retention_cleanup_only_touches_given_members(member, gap_db, fake_job):
    from app.features.resume_gap import service
    c, uid, rid = member()
    save(c, rid)
    tid = view(c, rid).json()["target_id"]
    sql("UPDATE app_gap_event SET created_at = now() - interval '366 days' WHERE target_id = %s", (tid,))
    sql("UPDATE app_gap_target SET last_viewed_at = now() - interval '181 days' WHERE id = %s", (tid,))
    out = service.cleanup(user_ids=[uid])
    assert out["events"] >= 1 and out["targets"] == 1 and "ideas" not in out
    assert sql("SELECT count(*) AS n FROM app_gap_event WHERE target_id = %s", (tid,))[0]["n"] == 0
