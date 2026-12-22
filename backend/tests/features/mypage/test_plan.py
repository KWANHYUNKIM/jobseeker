"""홈 플랜 — 빈칸 모으기·프로젝트 고르기·무응답·합격률 비교·지원 큐(DB 없음)와 /plan 응답(DB)."""
from __future__ import annotations

import datetime as dt

import pytest

from app.features.mypage import plan
from tests.features.account.conftest import signup_user

D = dt.date


def _gap(h, stacks, tier="req", gist="g", project=None):
    return {"hash": h, "tier": tier, "kind": "required", "gist": gist, "stacks": stacks, "project": project}


def _job(key, company, gaps, projects=()):
    return {"key": key, "company": company, "band": "mid", "label": "", "reason": None, "gaps": gaps,
            "projects": list(projects)}


def test_fix_items_counts_jobs_not_lines():
    jobs = [
        _job("a-1", "토스", [_gap("h1", ["Docker"]), _gap("h2", ["docker"], tier="pref"), _gap("h3", ["Redis"], tier="pref")]),
        _job("b-2", "당근", [_gap("h4", ["Docker"])]),
        _job("c-3", "카카오", [_gap("h5", [], gist="대용량 트래픽 경험")]),
    ]
    fx = plan.fix_items(jobs)
    assert [f["name"] for f in fx][0] == "Docker"
    assert fx[0]["count"] == 2 and [j["company"] for j in fx[0]["jobs"]] == ["토스", "당근"]
    assert {f["name"] for f in fx[1:]} == {"Redis", "대용량 트래픽 경험"}


def test_fix_items_keeps_evidence_apart_from_missing():
    fx = plan.fix_items([_job("a-1", "토스", [_gap("h1", ["Redis"], tier="evidence"), _gap("h2", ["Redis"])])])
    assert sorted(f["kind"] for f in fx) == ["evidence", "missing"]


def test_best_project_prefers_card_covering_more_jobs():
    docker = {"id": "t:docker", "source": "template", "title": "Docker 배포", "build": ["b"], "done_when": "d",
              "stacks": ["Docker"], "covers": ["h1"]}
    redis = {"id": "t:redis", "source": "template", "title": "Redis 캐시", "build": ["b"], "done_when": "d",
             "stacks": ["Redis"], "covers": ["h3"]}
    jobs = [
        _job("a-1", "토스", [_gap("h1", ["Docker"]), _gap("h3", ["Redis"])], [docker, redis]),
        _job("b-2", "당근", [_gap("h1", ["Docker"])], [docker]),
    ]
    p = plan.best_project(jobs, plan.fix_items(jobs))
    assert p["id"] == "t:docker" and p["jobs_covered"] == 2
    assert p["covers"][0] == {"name": "Docker", "count": 2, "companies": ["토스", "당근"]}


def test_progress_counts_only_jobs_judged_by_both_versions():
    jobs = [
        {**_job("a-1", "토스", [_gap("h1", ["Kotlin"])]), "band": "high",
         "prev": {"band": "mid", "gaps": [_gap("h1", ["Kotlin"]), _gap("h2", ["Docker"])]}},
        {**_job("b-2", "당근", []), "band": "high", "prev": {"band": "high", "gaps": [_gap("h3", ["Redis"])]}},
        {**_job("c-3", "카카오", [_gap("h4", ["Go"])]), "band": "low", "prev": None},
    ]
    p = plan.progress(jobs, 8)
    assert p == {"prev_version": 8, "jobs": 2, "high_before": 1, "high_after": 2, "gaps_before": 3, "gaps_after": 1,
                 "filled": ["Docker", "Redis"]}
    assert plan.progress(jobs, None) is None


def test_peer_advice_prefers_missing_common_cert_then_low_gpa():
    peers = {"certs": [["정보처리기사", 40, 48], ["SQLD", 10, 12]], "mine": {"certs": [], "gpa_above": 20}}
    assert plan.peer_advice(peers, None)["key"] == "cert"
    peers["mine"]["certs"] = ["정보처리기사"]
    gpa = plan.peer_advice(peers, {"id": "p"})
    assert gpa["key"] == "gpa" and gpa["action"] == "project"
    peers["mine"]["gpa_above"] = 70
    rest = plan.peer_advice(peers, None)
    assert rest["key"] == "project" and rest["action"] is None
    assert plan.peer_advice(None, None) is None


def test_best_project_none_without_cards():
    assert plan.best_project([_job("a-1", "토스", [_gap("h1", ["Docker"])])], []) is None


def _app(i, applied_on, stage="applied", reached="applied", kind="job", ref=None, rid=None):
    return {"id": i, "ref_kind": kind, "ref_id": ref, "title": f"t{i}", "company": "c", "stage": stage,
            "reached": reached, "applied_on": applied_on, "resume_id": rid}


def test_no_reply_uses_last_stage_change_and_kind():
    today = D(2026, 12, 22)
    apps = [_app(1, D(2026, 12, 10)), _app(2, D(2026, 12, 10)), _app(3, D(2026, 12, 18), kind="alba"),
            _app(4, D(2026, 12, 1), stage="doc_pass", reached="doc_pass")]
    events = {2: [{"stage": "applied", "on_date": D(2026, 12, 20)}]}
    got = plan.no_reply(apps, events, today)
    assert [x["id"] for x in got] == [1, 3] and got[0]["days"] == 12


def test_next_event_picks_nearest_future_interview():
    today = D(2026, 12, 22)
    apps = [_app(1, D(2026, 12, 1)), _app(2, D(2026, 12, 1))]
    events = {1: [{"stage": "interview", "on_date": D(2026, 12, 30)}],
              2: [{"stage": "test", "on_date": D(2026, 12, 26)}, {"stage": "interview", "on_date": D(2026, 12, 20)}]}
    ev = plan.next_event(apps, events, today)
    assert ev["application_id"] == 2 and ev["stage"] == "test"
    assert plan.next_event(apps, {}, today) is None


def test_compare_needs_min_sample_per_group():
    few = plan.compare("{top}>{low}", [("A", [_app(1, D(2026, 1, 1))]), ("B", [_app(2, D(2026, 1, 1))])],
                       key="k", action=None, basis="b")
    assert few["enough"] is False
    a = [_app(i, D(2026, 1, 1), reached="doc_pass") for i in range(3)]
    b = [_app(i, D(2026, 1, 1)) for i in range(3, 7)]
    ok = plan.compare("{top}>{low}", [("A", a), ("B", b)], key="k", action=None, basis="b")
    assert ok["enough"] and ok["title"] == "A>B" and ok["bars"] == [{"label": "A", "n": 3, "k": 3}, {"label": "B", "n": 4, "k": 0}]


def test_tips_timing_splits_on_posted_date():
    briefs = {f"wanted-{i}": {"posted_on": D(2026, 12, 1), "size": "중견기업"} for i in range(6)}
    apps = [_app(i, D(2026, 12, 2) if i < 3 else D(2026, 12, 10), reached="doc_pass" if i < 3 else "applied",
                 ref=f"wanted-{i}") for i in range(6)]
    t = {x["key"]: x for x in plan.tips(apps, [], briefs)}
    assert t["timing"]["enough"] and t["timing"]["best"] == "3일 안에"
    assert t["resume"]["enough"] is False and t["size"]["enough"] is False


def _brief(key, dday, status="active", always=False, company_id=1):
    return {"key": key, "title": key, "company": "c", "company_id": company_id, "status": status, "dday": dday,
            "always_open": always, "url": f"https://boards.greenhouse.io/x/jobs/{key}"}


def test_queue_starred_by_deadline_then_fit_by_rank_one_per_company():
    briefs = {k: _brief(k, d, **kw) for k, d, kw in [
        ("s-1", 9, {}), ("s-2", 1, {}), ("s-3", None, {"always": True}), ("s-4", 2, {"status": "closed"}),
        ("f-1", 30, {"company_id": 7}), ("f-2", 0, {"company_id": 7}), ("f-3", 3, {"company_id": 8}),
        ("f-4", 0, {"company_id": 9})]}
    fit = [{"key": "f-1", "why": ["백엔드"]}, {"key": "s-1", "why": []}, {"key": "f-2", "why": []},
           {"key": "f-3", "why": []}, {"key": "f-4", "why": []}]
    q = plan.queue_items(["s-1", "s-2", "s-3", "s-4"], fit, {"f-3"}, briefs)
    assert [x["key"] for x in q] == ["s-2", "s-1", "s-3", "f-1", "f-4"]
    assert q[3]["starred"] is False and q[3]["why"] == ["백엔드"] and q[3]["fit_rank"] == 0
    assert q[3]["apply"] == {"adapter": "greenhouse", "group": "ats", "risk": "low", "label": "회사 채용 페이지(Greenhouse·Lever·Ashby)"}
    assert q[1]["starred"] is True


def test_companies_news_groups_and_dedupes_titles():
    rows = [{"key": f"w-{i}", "title": t, "company_id": cid, "company": f"co{cid}", "company_slug": f"s{cid}", "logo": None}
            for i, (cid, t) in enumerate([(1, "백엔드"), (1, "백엔드 "), (1, "프론트"), (2, "데이터"), (2, "앱")])]
    out = plan.companies_news(rows + [{**rows[0], "key": "w-9", "title": "지원함"}], {1: "applied"}, {"w-9"})
    assert [(c["company"], c["count"], c["source"]) for c in out] == [("co1", 2, "applied"), ("co2", 2, "star")]


@pytest.mark.db
def test_plan_endpoint_empty_account(acct, db):
    signup_user(acct, db)
    r = acct.get("/api/account/plan")
    assert r.status_code == 200
    body = r.json()
    assert body["week"]["goal"] == plan.WEEK_GOAL and body["badge"] == 0
    assert body["queue"] == [] and body["fixes"] == [] and body["project"] is None
    assert body["onboarding"] == {"prefs": False, "resume": False, "stars": 0}
    assert [t["key"] for t in body["tips"]] == ["resume", "timing", "size"]


@pytest.mark.db
def test_plan_requires_login(client):
    assert client.get("/api/account/plan").status_code == 401
