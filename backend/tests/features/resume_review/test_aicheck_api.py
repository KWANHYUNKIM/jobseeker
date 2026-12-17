"""AI 글 검사 API — 문지기(404)·남의 이력서·최근 판·저장 전 글은 아무 표에도 남지 않는다·형식 오류가 글을 되돌려 주지 않는다.

DB 테스트다(026 이 없으면 건너뛴다). 모델을 부르지 않는다.

**시험 DB 지킴이**(resume_gap 과 같은 방식): 회원을 만들고 지우므로 `AICHECK_TEST_DB` 에 시험 DB 이름을 적고, 붙은 DB 가
그 이름이고 개발·운영 DB(`jobseeker`)가 아닐 때만 돈다. 그 밖에는 DB 에 쓰기 전에 건너뛴다.

    JOBSEEKER_DSN=postgresql://…/jobseeker_test AICHECK_TEST_DB=jobseeker_test python -m pytest tests/features/resume_review/test_aicheck_api.py
"""
from __future__ import annotations

import os

import pytest

from tests.features.resume_review.conftest import MARKER, body, save, sql

pytestmark = pytest.mark.db
A = "/api/account"
GUARD_ENV = "AICHECK_TEST_DB"


@pytest.fixture(autouse=True)
def _test_db_guard():
    want = os.environ.get(GUARD_ENV, "").strip()
    if not want:
        pytest.skip(f"{GUARD_ENV} 가 없다 — 시험 DB 이름을 적어야 돈다(개발 DB 보호)")
    if want == "jobseeker":
        pytest.skip(f"{GUARD_ENV}=jobseeker 는 개발·운영 DB 다")
    try:
        from app.db.session import fetch_one
        current = fetch_one("SELECT current_database() AS d")["d"]
    except Exception:                                               # noqa: BLE001
        current = None
    if current != want:
        pytest.skip(f"붙은 DB({current}) 가 {GUARD_ENV}({want}) 와 다르다")


AI_INTRO = ("저는 사용자 경험을 중요하게 생각하는 백엔드 개발자입니다.\n또한, 대규모 트래픽 환경에서 시스템의 안정성과 확장성, "
            "효율성을 높였습니다.\n앞으로도 끊임없이 성장하는 개발자가 되겠습니다.")


def test_gate_off_404(acct):
    for path, payload in ((f"{A}/resumes/1/ai-check", {}), (f"{A}/ai-check/text", {"sections": {"intro": "글"}})):
        r = acct.post(path, json=payload)
        assert r.status_code == 404 and r.json()["detail"]["code"] == "not_found"


def test_resume_check_latest_version(member):
    c, _uid, rid = member()
    v = save(c, rid, sections={"intro": AI_INTRO})
    r = c.post(f"{A}/resumes/{rid}/ai-check", json={})
    assert r.status_code == 200, r.text
    chk = r.json()["check"]
    assert chk["version_id"] == v["id"] and chk["version_seq"] == v["seq"]
    assert any(f["rule"] == "opener" and f["section"] == "intro" for f in chk["findings"])
    assert r.headers.get("cache-control", "").startswith("no-store")


def test_resume_check_other_members_resume_404(member):
    c1, _u1, rid1 = member()
    save(c1, rid1)
    c2, _u2, _rid2 = member()
    r = c2.post(f"{A}/resumes/{rid1}/ai-check", json={})
    assert r.status_code == 404


def test_resume_check_without_body_400(member):
    c, _uid, rid = member()
    r = c.post(f"{A}/resumes/{rid}/ai-check", json={})
    assert r.status_code == 400 and r.json()["detail"]["code"] == "empty"


def test_text_check_stores_nothing(member):
    c, _uid, _rid = member()
    tables = ("app_resume_version", "app_review_job", "app_resume_draft")
    before = [sql(f"SELECT count(*) AS n FROM {t}")[0]["n"] for t in tables]
    r = c.post(f"{A}/ai-check/text", json={"sections": {**body()["sections"], "intro": AI_INTRO}})
    assert r.status_code == 200, r.text
    assert r.json()["check"]["findings"]
    assert [sql(f"SELECT count(*) AS n FROM {t}")[0]["n"] for t in tables] == before


def test_text_check_bad_shape_does_not_echo(member):
    c, _uid, _rid = member()
    r = c.post(f"{A}/ai-check/text", json={"sections": {"intro": ["x", MARKER]}})
    assert r.status_code == 400 and MARKER not in r.text


def test_text_check_too_long(member, allow):
    c, _uid, _rid = member()
    allow(uid, review_body_max=50)
    r = c.post(f"{A}/ai-check/text", json={"sections": {"career": MARKER * 10}})
    assert r.status_code == 400 and r.json()["detail"]["code"] == "too_long" and MARKER not in r.text
