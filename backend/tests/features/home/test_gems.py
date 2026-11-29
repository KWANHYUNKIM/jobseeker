"""숨은 알짜 회사 — 규칙(DB 없이)과 API 모양(DB)."""
from __future__ import annotations

import pytest

from app.features.home import gems


def test_band_of():
    assert gems.band_of(4) is None
    assert gems.band_of(76) == "30~99인"
    assert gems.band_of(250) == "100~299인"
    assert gems.band_of(None) is None


def test_group_same_joins_alternate_spellings():
    rows = [{"name": "버즈빌(buzzvil)"}, {"name": "Buzzvil"}, {"name": "핀다"}, {"name": "핀다(FINDA)"}, {"name": "키즈노트"}]
    groups = sorted(sorted(r["name"] for r in g) for g in gems.group_same(rows))
    assert groups == [["Buzzvil", "버즈빌(buzzvil)"], ["키즈노트"], ["핀다", "핀다(FINDA)"]]


def test_company_pay_prefers_nps_and_drops_generic_wanted():
    generic = {6032}
    assert gems.company_pay({"nps_annual_est": 6403, "wanted_avg_pay": 5932}, generic) == (6403, "국민연금 추정")
    assert gems.company_pay({"nps_annual_est": None, "wanted_avg_pay": 6032}, generic) == (None, None)
    assert gems.company_pay({"nps_annual_est": None, "wanted_avg_pay": 4927}, generic) == (4927, "원티드")
    assert gems.company_pay(None, generic) == (None, None)


@pytest.mark.db
def test_gems_api(client):
    d = client.get("/api/home/gems?limit=8").json()
    assert {"wage_year", "rule", "total", "companies"} <= set(d)
    for c in d["companies"]:
        assert c["size"] in ("중소기업", "중견기업")
        assert len(c["culture"]) >= d["rule"]["culture"] and len(c["trend"]) >= min(d["rule"]["trend"], 6)
        assert c["pay"]["ratio"] >= d["rule"]["pay_ratio"]
        assert not c["employees"] or c["employees"] <= d["rule"]["employees"]
    scores = [c["score"] for c in d["companies"]]
    assert scores == sorted(scores, reverse=True)
