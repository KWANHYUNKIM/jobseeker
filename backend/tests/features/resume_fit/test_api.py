"""맞는 회사 카드 API — 문지기(404)·남의 id·판 없음·콜드 스타트·노출 기록·15분 같은 목록·반응·지원 연결·탈퇴.

DB 테스트다(028 이 없으면 건너뛴다). 임베딩은 가짜. 카드가 몇 장 나오는지는 DB 의 모집중 공고에 달려 있어서
카드 내용은 '있으면' 검사하고, 반응·지원 연결은 손으로 넣은 카드 줄로 검사한다.
"""
from __future__ import annotations

import re

import pytest

from tests.features.resume_review.conftest import CONTACT_MARKER, MARKER, save, sql

pytestmark = pytest.mark.db
A = "/api/account"
BANNED = re.compile(r"합격률|확률|점수|퍼센트|%")


def companies(c, rid: int):
    return c.post(A + "/fit/companies", json={"resume_id": rid})


def test_gate_off_404(acct):
    for path, payload in (("/fit/companies", {"resume_id": 1}),
                          ("/fit/events", {"list_id": 1, "position": 1, "action": "click"})):
        r = acct.post(A + path, json=payload)
        assert r.status_code == 404 and r.json()["detail"]["code"] == "not_found", path


def test_not_listed_member_404(member, fit_db):
    c, uid, rid = member(listed=False)
    member()                                    # 허용 목록이 비지 않게 다른 회원 하나
    assert companies(c, rid).status_code == 404


def test_other_members_resume_and_list_404(member, fit_db, fake_embed):
    a, _, rid_a = member()
    b, _, _ = member()
    save(a, rid_a)
    assert companies(b, rid_a).status_code == 404
    lid = companies(a, rid_a).json()["list_id"]
    r = b.post(A + "/fit/events", json={"list_id": lid, "position": 1, "action": "click"})
    assert r.status_code == 404


def test_no_version_yet(member, fit_db, fake_embed):
    c, _, rid = member()
    r = companies(c, rid)
    assert r.status_code == 200 and r.json()["status"] == "no_version" and r.json()["cards"] == []
    assert fake_embed.texts == []


def test_cold_start_says_why_and_logs_list(member, fit_db, fake_embed):
    c, uid, rid = member()
    save(c, rid, sections={"intro": "", "career": "회사 한 곳에서 일했습니다", "project": "", "skill": "", "edu": ""})
    j = companies(c, rid).json()
    assert j["status"] == "cold" and j["cards"] == [] and "few_stacks" in j["cold"]
    assert sql("SELECT status FROM app_fit_list WHERE user_id = %s", (uid,)) == [{"status": "cold"}]
    assert fake_embed.texts == []                    # 콜드면 벡터도 만들지 않는다


def test_list_logged_cached_and_clean(member, fit_db, fake_embed, capfd):
    c, uid, rid = member()
    v = save(c, rid)
    r = companies(c, rid)
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["status"] in ("ok", "empty") and j["version_id"] == v["id"] and len(j["cards"]) <= 5
    # 벡터 ≤5, 프로필 한 줄, 연락처는 어디에도 없다
    assert 1 <= len(fake_embed.texts) <= 5
    assert not any(CONTACT_MARKER in t or "010-1234-5678" in t or "gildong@" in t for t in fake_embed.texts)
    assert sql("SELECT count(*) AS n FROM app_resume_vector WHERE version_id = %s", (v["id"],))[0]["n"] == len(fake_embed.texts)
    prof = sql("SELECT years, stacks FROM app_resume_profile WHERE version_id = %s", (v["id"],))[0]
    assert prof["years"] is not None
    # 노출 기록: 목록 하나 + 카드 줄 = 카드 수, 자리 1..n
    lists = sql("SELECT id, status, n_candidates FROM app_fit_list WHERE user_id = %s", (uid,))
    assert len(lists) == 1 and lists[0]["id"] == j["list_id"]
    items = sql("SELECT position, rank_fused, band, reasons FROM app_fit_list_item WHERE list_id = %s ORDER BY position",
                (j["list_id"],))
    assert [i["position"] for i in items] == list(range(1, len(j["cards"]) + 1))
    for i in items:
        assert CONTACT_MARKER not in str(i["reasons"]) and MARKER not in str(i["reasons"])   # 이력서 글은 저장하지 않는다
    # 화면 카드: 점수·퍼센트 없음, 권유는 위 3곳 안
    body = r.text
    assert CONTACT_MARKER not in body and not BANNED.search(body.replace(j["compared"], ""))
    for card in j["cards"]:
        assert card["posting_path"].startswith("/jobs/") and card["band"] in ("high", "mid", "some")
        assert len(card["resume_lines"]) <= 3
        assert not card["nudge"] or card["position"] <= 3
        assert "score" not in card
    # 15분 안에 다시 = 같은 목록(새 노출 줄 없음), 벡터도 다시 만들지 않는다
    n_embed = len(fake_embed.texts)
    j2 = companies(c, rid).json()
    assert j2["list_id"] == j["list_id"] and j2["cached"] is True
    assert len(fake_embed.texts) == n_embed
    assert sql("SELECT count(*) AS n FROM app_fit_list WHERE user_id = %s", (uid,))[0]["n"] == 1
    out = capfd.readouterr()
    assert MARKER not in out.out + out.err and CONTACT_MARKER not in out.out + out.err


def test_new_version_new_list(member, fit_db, fake_embed):
    c, uid, rid = member()
    save(c, rid)
    l1 = companies(c, rid).json()["list_id"]
    v2 = save(c, rid, sections={"intro": "다른 소개 문장으로 새 판을 만듭니다. 백엔드 개발자입니다."})
    j = companies(c, rid).json()
    assert j["list_id"] != l1 and j["version_id"] == v2["id"]


def test_embedding_off_still_answers(member, fit_db, monkeypatch):
    from tests.features.resume_fit.conftest import FakeEmbed
    from app.features.resume_fit import service
    monkeypatch.setattr(service, "embed_query", FakeEmbed(fail=True))
    c, uid, rid = member()
    save(c, rid)
    j = companies(c, rid).json()
    assert j["status"] in ("ok", "empty") and j["embedded"] is False


def _hand_list(uid: int, rid: int, vid: int, job_id: int, company_id: int) -> int:
    lid = sql("INSERT INTO app_fit_list (user_id, resume_id, version_id, status, recipe_ver) "
              "VALUES (%s, %s, %s, 'ok', 'test') RETURNING id", (uid, rid, vid))[0]["id"]
    sql("INSERT INTO app_fit_list_item (list_id, user_id, position, company_id, job_id, rank_fused, band) "
        "VALUES (%s, %s, 1, %s, %s, 1, 'mid')", (lid, uid, company_id, job_id))
    return lid


def test_events_click_dismiss_apply(member, fit_db, fake_embed):
    job = sql("SELECT id, company_id, site::text AS site, pid FROM job ORDER BY id LIMIT 1")
    if not job:
        pytest.skip("job 표가 비었다")
    job = job[0]
    c, uid, rid = member()
    v = save(c, rid)
    lid = _hand_list(uid, rid, v["id"], job["id"], job["company_id"])
    ev = lambda action, pos=1: c.post(A + "/fit/events", json={"list_id": lid, "position": pos, "action": action})  # noqa: E731
    assert ev("click").status_code == 200
    assert ev("click", pos=2).status_code == 404
    assert ev("nope").status_code in (400, 422)
    r = ev("apply")
    assert r.status_code == 200 and r.json()["created"] is True
    aid = r.json()["application_id"]
    a = sql("SELECT ref_id, from_list_id, from_position, resume_id, resume_version_id FROM app_application WHERE id = %s",
            (aid,))[0]
    assert a == {"ref_id": f"{job['site']}-{job['pid']}", "from_list_id": lid, "from_position": 1, "resume_id": rid,
                 "resume_version_id": v["id"]}
    r2 = ev("apply")
    assert r2.json()["application_id"] == aid and r2.json()["created"] is False
    it = sql("SELECT clicked_at, applied_at, application_id FROM app_fit_list_item WHERE list_id = %s", (lid,))[0]
    assert it["clicked_at"] and it["applied_at"] and it["application_id"] == aid
    assert ev("dismiss").status_code == 200
    from app.features.resume_fit import repository as repo
    assert job["company_id"] in repo.dismissed_companies(uid)
    # 다음 목록(캐시 밖)에는 그 회사와 지원한 공고가 없다
    sql("UPDATE app_fit_list SET shown_at = now() - interval '1 hour' WHERE user_id = %s", (uid,))
    j = companies(c, rid).json()
    assert all(card["company"]["id"] != job["company_id"] for card in j["cards"])


def test_withdrawal_cascades(member, fit_db, fake_embed):
    c, uid, rid = member()
    save(c, rid)
    companies(c, rid)
    sql("DELETE FROM app_user WHERE id = %s", (uid,))
    for t in ("app_resume_profile", "app_resume_vector", "app_fit_list", "app_fit_list_item"):
        assert sql(f"SELECT count(*) AS n FROM {t} WHERE user_id = %s", (uid,))[0]["n"] == 0, t


def test_retention_cleanup(member, fit_db, fake_embed):
    from app.features.resume_fit import service
    c, uid, rid = member()
    save(c, rid)
    lid = companies(c, rid).json()["list_id"]
    sql("UPDATE app_fit_list SET shown_at = now() - interval '366 days' WHERE id = %s", (lid,))
    assert service.cleanup() >= 1
    assert sql("SELECT count(*) AS n FROM app_fit_list WHERE id = %s", (lid,))[0]["n"] == 0
