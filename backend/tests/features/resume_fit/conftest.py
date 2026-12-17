"""맞는 회사 카드 테스트 준비 — 이력서 기능의 준비(설정·허용 목록·회원·DB 청소)를 그대로 쓴다.

임베딩은 가짜다(받은 글을 적어 두고 정해진 단위 벡터를 준다) — Ollama 를 부르지 않는다.
DB 테스트는 028 표가 없으면 건너뛴다(마이그레이션은 사람이 적용한다).
"""
from __future__ import annotations

import pytest

from tests.features.account.conftest import account_settings, acct, make_client  # noqa: F401
from tests.features.resume_review.conftest import allow, db, member, review_settings  # noqa: F401


def _fit_tables() -> bool:
    try:
        from app.db.session import fetch_one
        return bool(fetch_one("SELECT to_regclass('app_fit_list_item') IS NOT NULL "
                              "AND to_regclass('app_resume_vector') IS NOT NULL AS ok")["ok"])
    except Exception:                                               # noqa: BLE001
        return False


@pytest.fixture
def fit_db(db):                                                     # noqa: F811
    if not _fit_tables():
        pytest.skip("028 표 없음 — db/migrations/028_resume_fit.sql 을 적용할 것")
    return db


class FakeEmbed:
    def __init__(self, dim: int = 1024, fail: bool = False):
        self.texts: list[str] = []
        self.dim, self.fail = dim, fail

    def __call__(self, text: str):
        self.texts.append(text)
        if self.fail:
            return None
        v = [0.0] * self.dim
        v[len(self.texts) % self.dim] = 1.0
        return v


@pytest.fixture
def fake_embed(monkeypatch):
    from app.features.resume_fit import service
    f = FakeEmbed()
    monkeypatch.setattr(service, "embed_query", f)
    return f
