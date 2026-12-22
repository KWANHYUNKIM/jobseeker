"""자동 지원(043) — 어댑터 고르기·문항 열쇠·자동 채우기 규칙(DB 없음)과 도우미 토큰·대기열 흐름(DB)."""
from __future__ import annotations

import datetime as dt

import pytest

from app.core.exceptions import BadRequest
from app.features.auto_apply import adapters, service
from tests.features.account.conftest import signup_user


@pytest.mark.parametrize(("url", "text", "want"), [
    ("https://boards.greenhouse.io/toss/jobs/123", None, "greenhouse"),
    ("https://job-boards.greenhouse.io/x/jobs/1", None, "greenhouse"),
    ("https://jobs.lever.co/acme/abc", None, "lever"),
    ("https://jobs.ashbyhq.com/acme/abc", None, "ashby"),
    ("https://www.wanted.co.kr/wd/123", None, "wanted"),
    ("https://www.saramin.co.kr/zf_user/jobs/view?rec_idx=1", None, "saramin"),
    ("https://jumpit.saramin.co.kr/position/1", None, "portal"),
    ("https://www.jobkorea.co.kr/Recruit/GI_Read/1", None, "jobkorea"),
    ("https://careers.example.com/1", "지원 방법: 이메일 접수 (recruit@example.com)", "email"),
    ("https://careers.example.com/1", "문의: help@example.com", "portal"),
    ("not a url", None, "portal"),
])
def test_adapter_of(url, text, want):
    assert adapters.adapter_of(url, text) == want


def test_wanted_is_high_risk_and_off_by_default():
    assert adapters.RISK["wanted"] == "high"
    assert service.DEFAULT["sites"]["wanted"] is False


def test_q_key_ignores_case_marks_and_spaces():
    assert service.q_key("Phone *") == service.q_key(" phone") == "phone"
    assert service.q_key("희망 연봉(만원)") == "희망연봉만원"


def test_clean_settings_rejects_bad_hours_and_unknown_sites():
    base = {"mode": "auto", "sites": {"ats": True, "evil": True}, "min_band": "high", "daily_max": 5,
            "company_gap_days": 30, "hour_from": 9, "hour_to": 21, "paused": False}
    assert set(service.clean_settings(base)["sites"]) == set(adapters.GROUPS)
    with pytest.raises(BadRequest):
        service.clean_settings({**base, "hour_from": 22, "hour_to": 9})


def _q(key, band, company, url="https://boards.greenhouse.io/x/jobs/1"):
    return {"key": key, "company": company, "url": url, "verdict": {"band": band} if band else None}


def test_pick_applies_band_site_company_gap_and_room():
    s = {**service.DEFAULT, "sites": {**service.DEFAULT["sites"], "ats": True}, "min_band": "high"}
    queue = [_q("a-1", "high", "토스"), _q("a-2", "high", "토스"), _q("a-3", "mid", "당근"),
             _q("a-4", "high", "카카오", url="https://www.wanted.co.kr/wd/1"), _q("a-5", "high", "라인"),
             _q("a-6", "high", "네이버"), _q("a-7", None, "쿠팡")]
    got = service.pick(queue, s, room=5, taken={"a-6"}, recent={"라인"})
    assert [q["key"] for q in got] == ["a-1"]
    mid = service.pick(queue, {**s, "min_band": "mid"}, room=1, taken=set(), recent=set())
    assert [q["key"] for q in mid] == ["a-1"]


def test_in_hours():
    s = {"hour_from": 9, "hour_to": 21}
    assert service.in_hours(s, dt.datetime(2026, 12, 22, 9, 0))
    assert not service.in_hours(s, dt.datetime(2026, 12, 22, 21, 0))


@pytest.mark.db
def test_agent_token_claim_and_isolation(acct, db, client):
    signup_user(acct, db)
    ov = acct.get("/api/account/auto-apply").json()
    assert ov["settings"]["sites"]["wanted"] is False and ov["jobs"] == []
    tok = acct.post("/api/account/auto-apply/agents", json={"name": "테스트 PC"}).json()
    assert tok["token"].startswith("jsa_")
    hdr = {"Authorization": "Bearer " + tok["token"]}
    assert client.post("/api/auto-apply/agent/claim", headers=hdr).json()["job"] is None
    assert client.post("/api/auto-apply/agent/claim", headers={"Authorization": "Bearer jsa_wrong"}).status_code == 404
    assert client.post("/api/auto-apply/agent/jobs/999999/report", headers=hdr,
                       json={"status": "submitted"}).status_code == 404
    assert acct.request("DELETE", f"/api/account/auto-apply/agents/{tok['agent']['id']}", json={}).status_code == 200
    assert client.post("/api/auto-apply/agent/claim", headers=hdr).status_code == 404


@pytest.mark.db
def test_settings_roundtrip_and_paused_claim(acct, db, client):
    signup_user(acct, db)
    body = {"mode": "auto", "sites": {"ats": True, "wanted": False}, "min_band": "mid", "daily_max": 3,
            "company_gap_days": 14, "hour_from": 0, "hour_to": 24, "paused": True}
    got = acct.put("/api/account/auto-apply/settings", json=body).json()
    assert got["mode"] == "auto" and got["paused"] is True and got["sites"]["ats"] is True
    tok = acct.post("/api/account/auto-apply/agents", json={}).json()["token"]
    assert client.post("/api/auto-apply/agent/claim", headers={"Authorization": "Bearer " + tok}).json() == \
        {"job": None, "paused": True}


@pytest.mark.db
def test_auto_apply_requires_login(client):
    assert client.get("/api/account/auto-apply").status_code == 401
