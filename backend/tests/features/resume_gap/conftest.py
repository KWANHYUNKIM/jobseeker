"""빈칸 화면 테스트 준비 — 이력서·맞는 회사 기능의 준비를 그대로 쓴다. DB 테스트는 029·030 표가 없으면 건너뛴다.

**시험 DB 지킴이(R5 QA M4)**: DB 테스트는 회원을 만들고 지우고 기록을 지운다. 그래서 `GAP_TEST_DB` 환경 변수에
시험 DB 이름을 적고, 지금 붙은 DB(`current_database()`)가 **그 이름과 같고** 개발·운영 DB(`jobseeker`)가 아닐 때만 돈다.
그 밖에는 DB 에 손대기 전에 건너뛴다(연결도 하지 않는다 — 변수가 없으면).

    JOBSEEKER_DSN=postgresql://…/jobseeker_test GAP_TEST_DB=jobseeker_test python -m pytest tests/features/resume_gap -m db
"""
from __future__ import annotations

import os

import pytest

from tests.features.account.conftest import account_settings, acct, make_client  # noqa: F401
from tests.features.resume_review.conftest import allow, db, member, review_settings  # noqa: F401

GUARD_ENV = "GAP_TEST_DB"
REAL_DBS = frozenset({"jobseeker"})


def guard_reason(want: str | None, current: str | None) -> str | None:
    """돌아도 되면 None, 아니면 건너뛰는 이유. 순수 함수(테스트가 따로 본다)."""
    if not want:
        return f"{GUARD_ENV} 가 없다 — 시험 DB 이름을 적어야 DB 테스트가 돈다(개발 DB 보호)"
    if want in REAL_DBS:
        return f"{GUARD_ENV}={want} 는 개발·운영 DB 다 — 시험 DB 를 따로 만들 것"
    if current != want:
        return f"붙은 DB({current}) 가 {GUARD_ENV}({want}) 와 다르다"
    return None


@pytest.fixture(autouse=True)
def _test_db_guard(request):
    """db 표시가 붙은 테스트는 지킴이를 먼저 지난다(다른 준비가 DB 에 쓰기 전에)."""
    if request.node.get_closest_marker("db") is None:
        return
    want = os.environ.get(GUARD_ENV, "").strip()
    current = None
    if want:
        try:
            from app.db.session import fetch_one
            current = fetch_one("SELECT current_database() AS d")["d"]
        except Exception:                                           # noqa: BLE001
            current = None
    why = guard_reason(want, current)
    if why:
        pytest.skip(why)


def _gap_tables() -> bool:
    try:
        from app.db.session import fetch_one
        return bool(fetch_one("SELECT to_regclass('app_gap_event') IS NOT NULL "
                              "AND to_regclass('app_gap_idea') IS NOT NULL "
                              "AND to_regclass('app_resume_profile') IS NOT NULL AS ok")["ok"])
    except Exception:                                               # noqa: BLE001
        return False


@pytest.fixture
def gap_db(db):                                                     # noqa: F811
    if not _gap_tables():
        pytest.skip("029·030 표 없음 — db/migrations/029_gap.sql, 030_gap_fix.sql 을 적용할 것")
    return db
