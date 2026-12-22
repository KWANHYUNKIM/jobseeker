"""모든 공고 판정(044)의 빠른 경로 — judge_fast 가 화면용 evaluate(line_guide·widen·면접 질문까지 도는 길)와 같은 판정
(등급·점수·첫 이유·빈칸)을 내는지. 공고는 posting_cases 의 실제 발췌, DB 가 필요한 별칭·시장·자료만 비운다(DB 없음).
실제 DB 공고 200건 대조는 verdicts 도입 때 따로 쟀다(불일치 0)."""
from __future__ import annotations

import pytest

from app.features.resume_fit import service as fit_service
from app.features.resume_gap import service as g

from .posting_cases import CASES

SECS = {"intro": "백엔드 개발자입니다.",
        "career": "주식회사 예시에서 Spring Boot 주문 API 를 개발하고 Redis 캐시로 응답 시간을 120ms 에서 40ms 로 줄였습니다. "
                  "리눅스 서버에서 쉘 스크립트로 배포를 자동화했습니다.",
        "project": "Docker 와 GitHub Actions 로 배포 자동화, PostgreSQL·MySQL 쿼리 튜닝, Python FastAPI 로 REST API 개발",
        "skill": "Java, Spring Boot, Python, MySQL, AWS, React", "edu": "컴퓨터공학 학사 3.6/4.5"}


def _row(i: int, key: str, quals: str, prefs: str) -> dict:
    site, _, pid = key.partition("-")
    return {"id": i, "site": site, "pid": pid, "title": "백엔드 개발자", "url": "https://example.com", "company_id": i,
            "company_name": f"회사{i}", "company_slug": f"c{i}", "company_norm": f"회사{i}", "qualifications": quals,
            "preferences": prefs, "career_min": None, "accepts_entry": None, "roles": ["백엔드"], "career_bucket": "신입/무관",
            "stacks": [], "status": "active", "deadline": None, "dday": None}


@pytest.fixture
def offline(monkeypatch):
    monkeypatch.setattr(g, "_names", lambda row: [])
    monkeypatch.setattr(g, "_market", lambda row, p, prefs: None)
    monkeypatch.setattr(g, "_docs", lambda row, names: dict(g.NO_DOCS))


def test_judge_fast_matches_evaluate(offline):
    p = fit_service.build_profile(SECS, None, [])
    rows = [_row(i, key, q, pr) for i, (_, key, q, pr, *_rest) in enumerate(CASES)]
    assert len(rows) >= 20
    bands = set()
    for row in rows:
        full = g.evaluate(row, p, SECS, None, [])
        fast = g.judge_fast(row, p, SECS)
        vd = full["verdict"]
        assert (fast["band"], fast["score"]) == (vd["band"], vd.get("score")), row["pid"]
        assert fast["reason"] == next((r["code"] for r in vd["reasons"]), None), row["pid"]
        assert sorted(x["hash"] for x in fast["gaps"]) == sorted(it["hash"] for it in full["lines"] if it.get("tier") in g.GAP_TIERS)
        bands.add(fast["band"])
    assert len(bands) >= 2                                              # 여러 등급이 섞여야 대조가 뜻이 있다
