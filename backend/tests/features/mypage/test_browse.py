"""③ 보기 설정(browse) — 판정 칩 개수는 거르기 전 기준, 묶음 순서·묶음별 앞쪽만, 펼치기(only·offset), 이미 낸 공고 빼기."""
from __future__ import annotations

import datetime as dt

import pytest

from app.features.mypage import browse


def _row(i: int, band: str, company: int, score: float, dday: int | None = None) -> dict:
    return {"key": f"saramin-{i}", "title": f"공고{i}", "url": f"https://www.saramin.co.kr/zf_user/jobs/view?rec_idx={i}",
            "company_id": company, "company": f"회사{company}", "company_slug": f"c{company}", "logo": None, "size": "대기업",
            "always_open": False, "roles": ["백엔드"], "region": "서울", "district": None, "career_bucket": "신입/무관",
            "status": "active", "deadline": None, "dday": dday, "posted_on": None,
            "first_seen_at": dt.datetime(2026, 12, 1) + dt.timedelta(days=i),
            "v_band": band, "v_score": score, "v_reason": "req", "v_gap_count": 1,
            "v_gaps": [{"hash": "h", "tier": "core", "stacks": ["AWS"]}], "v_size": "대기업"}


@pytest.fixture
def rows(monkeypatch):
    data = ([_row(i, "high", 1, 80 - i) for i in range(3)] + [_row(10 + i, "mid", 2 + i % 2, 60 - i, dday=i) for i in range(8)]
            + [_row(30 + i, "low", 9, 20) for i in range(4)])
    monkeypatch.setattr(browse.repo, "verdict_rows", lambda uid, size: [dict(r) for r in data])
    monkeypatch.setattr(browse.repo, "applications", lambda uid: [{"ref_kind": "job", "ref_id": "saramin-30"}])
    monkeypatch.setattr(browse.repo, "verdict_run", lambda uid: {"judged_at_s": 5, "version_seq": 9, "status": "done"})
    monkeypatch.setattr(browse.job_stars, "read", lambda uid: {"keys": ["saramin-11"]})
    return data


def test_counts_before_band_filter_and_applied_removed(rows):
    out = browse.browse(1)
    assert out["counts"] == {"high": 3, "mid": 8, "low": 3, "none": 0}
    assert out["shown"] == 11 and [g["key"] for g in out["groups"]] == ["high", "mid"]
    assert [len(g["items"]) for g in out["groups"]] == [3, browse.PER_GROUP]
    first = out["groups"][0]["items"][0]
    assert first["verdict"]["band"] == "high" and first["verdict"]["gaps"] == ["AWS"] and first["apply"]["group"] == "saramin"


def test_company_groups_best_band_first(rows):
    out = browse.browse(1, group="company")
    assert [g["label"] for g in out["groups"]] == ["회사1", "회사2", "회사3"]
    assert out["groups"][0]["bands"]["high"] == 3


def test_deadline_sort_and_star_scope(rows):
    out = browse.browse(1, sort="deadline", group="none", bands=("mid",))
    assert [j["dday"] for j in out["groups"][0]["items"]] == [0, 1, 2, 3, 4]
    star = browse.browse(1, scope="star", group="none", bands=("high", "mid", "low"))
    assert [j["key"] for j in star["groups"][0]["items"]] == ["saramin-11"] and star["groups"][0]["items"][0]["starred"]


def test_only_pages_one_group(rows):
    out = browse.browse(1, only="mid", offset=5, limit=20)
    assert len(out["groups"]) == 1 and len(out["groups"][0]["items"]) == 3
