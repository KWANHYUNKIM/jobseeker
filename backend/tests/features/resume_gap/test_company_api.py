"""회사 화면 API — 문지기(404)·남의 이력서(404)·없는 회사(404)·모르는 직군(400)·합친 줄과 'N건 중 k건'·직군 칩·목표 열쇠·표시·
회사 고르기. DB 테스트다(029·030·031 이 없거나 시험 DB 지킴이를 못 지나면 건너뛴다 — conftest).

회사·공고는 가짜를 끼운다(repo.company_info·company_rows·search_companies) — 정본 job·company 표에 쓰지 않는다.
"""
from __future__ import annotations

import re

import pytest

from tests.features.resume_review.conftest import save, sql

pytestmark = pytest.mark.db
A = "/api/account/gap"
CID = 990077
BANNED = re.compile(r"합격률|확률|점수|퍼센트|부족|모자라|미달|탈락")
VOCAB = ["Java", "Spring Boot", "Spring", "Kafka", "MySQL", "Redis", "Terraform", "Kubernetes", "Go"]


def job(i: int, roles: list[str], quals: str, prefs: str = "", stacks=("Java", "Kafka"), dday=10) -> dict:
    return {"id": 990100 + i, "site": "wanted", "pid": str(990100 + i), "title": f"서버 개발자 {i}(테스트)",
            "url": f"https://example.test/wd/{990100 + i}", "company_id": CID, "company_name": "가짜회사",
            "company_slug": "fake-co", "company_norm": "가짜회사", "qualifications": quals, "preferences": prefs,
            "career_min": None, "accepts_entry": True, "roles": roles, "career_bucket": "신입/무관",
            "stacks": list(stacks), "status": "active", "deadline": None, "dday": dday}


ROWS = [job(1, ["백엔드"], "- Java, Spring Boot 기반 API 개발 경험\n- Kafka 메시지 처리 경험", "- Kubernetes 운영 경험"),
        job(2, ["백엔드"], "- Kafka 메시지 처리 경험\n- Go 서비스 운영 경험", dday=3),
        job(3, ["백엔드", "데이터"], "- Kafka 메시지 처리 경험", dday=None),
        job(4, ["데이터"], "- Java, Spring Boot 기반 API 개발 경험"),
        job(5, ["경영지원"], "- 엑셀")]


def _widened() -> bool:
    r = sql("SELECT pg_get_constraintdef(oid) AS d FROM pg_constraint WHERE conname = 'app_gap_target_kind_check'")
    return bool(r) and "company" in r[0]["d"]


@pytest.fixture
def fake_company(gap_db, monkeypatch):
    if not _widened():
        pytest.skip("031 없음 — db/migrations/031_gap_company.sql 을 적용할 것")
    from app.features.resume_fit import repository as fit_repo
    from app.features.resume_gap import content, service
    from app.features.resume_gap import repository as repo
    monkeypatch.setattr(repo, "company_info", lambda cid: {"id": CID, "name": "가짜회사", "slug": "fake-co",
                                                           "norm": "가짜회사"} if cid == CID else None)
    monkeypatch.setattr(repo, "company_rows", lambda cid, limit: [dict(r) for r in ROWS] if cid == CID else [])
    monkeypatch.setattr(repo, "company_aliases", lambda cid: [])
    monkeypatch.setattr(content, "load_doc", lambda key: None)
    monkeypatch.setattr(content, "guide_index", lambda: {})
    monkeypatch.setattr(content, "role_index", lambda: {})
    monkeypatch.setattr(fit_repo, "stack_vocab", lambda: VOCAB)
    service._company_cache.clear()                                               # noqa: SLF001
    return CID


def company(c, rid: int, role: str | None = "백엔드", cid: int = CID):
    return c.post(A + "/company", json={"resume_id": rid, "company_id": cid, **({"role": role} if role else {})})


def test_gate_and_owner(acct, member, fake_company):
    assert acct.post(A + "/company", json={"resume_id": 1, "company_id": CID}).status_code == 404
    assert acct.get(A + "/companies?q=가짜").status_code == 404
    c1, _, rid1 = member()
    c2, _, _ = member()
    assert company(c2, rid1).status_code == 404                                        # 남의 이력서
    assert company(c1, rid1, cid=CID + 1).status_code == 404                           # 없는 회사
    assert company(c1, rid1, role="요리사").status_code == 400
    assert c1.post(A + "/company", data="x", headers={"Content-Type": "text/plain"}).status_code in (400, 403, 415, 422)


def test_company_view_merges_and_counts(member, fake_company):
    c, _, rid = member()
    nv = company(c, rid).json()
    assert nv["status"] == "no_version" and nv["n"] == 3 and nv["lines"] == []
    assert [g["role"] for g in nv["roles"]] == ["백엔드", "데이터"]                    # 개발 직군만, 많은 순
    save(c, rid, sections={"skill": "Java, Spring Boot, MySQL",
                           "project": "주문 API 를 Java·Spring Boot 로 다시 만들어 응답을 820ms 에서 190ms 로 줄였습니다."})
    r = company(c, rid)
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["kind"] == "company" and j["company"]["name"] == "가짜회사" and j["role"] == "백엔드"
    assert j["n"] == 3 and [p["key"] for p in j["postings"]][0] == "wanted-990102"     # 마감 가까운 것부터
    kafka = next(it for it in j["lines"] if it["text"].startswith("Kafka 메시지"))
    assert kafka["k"] == 3 and kafka["status"] == "missing" and len(kafka["postings"]) == 3
    assert j["gaps"][0]["hash"] == kafka["hash"]                                        # 자격요건 + 가장 많이 적은 줄이 먼저
    assert j["ideas"]["status"] == "off" and BANNED.search(r.text) is None
    sk = {s["key"]: s for s in j["skills"]}
    assert sk["kafka"]["k"] == 3 and sk["kafka"]["share"] is None and sk["java"]["mine"] is True
    assert re.fullmatch(r"[0-9a-f]{16}", sk["kafka"]["hash"]) and "learn" in sk["kafka"]
    t = next(x for x in c.get(A + "/targets").json()["targets"] if x["id"] == j["target_id"])
    assert (t["kind"], t["ref"]) == ("company", f"{CID}|백엔드")
    m = {"target_id": j["target_id"], "line_hash": kafka["hash"], "line_kind": "required", "item_kind": "line",
         "item_ref": "write", "status": "doing"}
    assert c.put(A + "/marks", json=m).status_code == 200
    assert [x["line_hash"] for x in company(c, rid).json()["marks"]] == [kafka["hash"]]
    allj = company(c, rid, role=None).json()
    assert allj["n"] == 4 and allj["target_id"] != j["target_id"]                      # 직군 전체 = 개발 공고 4건


def test_company_search(member, fake_company, monkeypatch):
    from app.features.resume_gap import repository as repo
    seen = {}

    def fake(**kw):
        seen.update(kw)
        return [{"id": CID, "name": "가짜회사", "slug": "fake-co", "norm": "가짜회사", "open": 4}]
    monkeypatch.setattr(repo, "search_companies", fake)
    c, _, _ = member()
    assert c.get(A + "/companies").json() == {"companies": []}
    j = c.get(A + "/companies?q=가짜").json()
    assert j["companies"][0]["id"] == CID and seen["q"] == "가짜" and "백엔드" in seen["roles"]
    assert c.get(A + "/companies?norm=가짜회사").json()["companies"][0]["open"] == 4
    assert c.get(A + "/companies?q=" + "가" * 41).status_code in (400, 422)
