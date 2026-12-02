"""회사 유형별 구역 — 이름·제목 규칙(DB 없이)과 API 모양(DB)."""
from __future__ import annotations

import pytest

from app.features.home.sectors import sector_of


@pytest.mark.parametrize("name, want", [
    ("엘아이지넥스원", "defense"), ("한화시스템", "defense"), ("국방과학연구소", "defense"),
    ("삼일회계법인", "accounting"), ("딜로이트(Deloitte)", "accounting"),
    ("토스뱅크", "bank"), ("대신저축은행", "bank"),
    ("토스증권", "finance"), ("한화생명", "finance"), ("KB국민카드", "finance"),
    ("신세계I&C", "si"), ("LG CNS", "si"), ("현대오토에버", "si"),
    ("한국수자원공사", "public"), ("국립암센터", "public"),
])
def test_sector_by_name(name, want):
    assert sector_of(name, "", []) == want


@pytest.mark.parametrize("name", ["뱅크샐러드", "피플뱅크코리아", "영풍산전", "목암생명과학연구소", "한국정보보안기술원", "휴먼컨설팅그룹"])
def test_lookalikes_stay_out_of_kinds(name):
    assert sector_of(name, "", ["백엔드 개발자"]) == "etc"


def test_fallback_industry_foreign_and_size():
    assert sector_of("넷마블", "게임", []) == "game"
    assert sector_of("넷마블", "게임", [], "해외 기업") == "game"          # 업종이 분명하면 업종
    assert sector_of("OpenAI", "IT·소프트웨어", [], "해외 기업") == "foreign"
    assert sector_of("업스테이지", "IT·소프트웨어", [], "중소기업") == "software"
    assert sector_of("삼성물산", "기타", [], "대기업") == "etc-big"
    assert sector_of("어느회사", "기타", [], "중소기업") == "etc"


def test_si_by_titles_and_agency_excluded():
    titles = ["SI 프로젝트 자바 개발자", "공공 SM 운영 유지보수", "프론트엔드 개발자"]
    assert sector_of("어느회사", "", titles) == "si"
    assert sector_of("어느회사", "", titles[:1]) == "etc"             # 공고 하나로는 부르지 않는다
    assert sector_of("어느서치", "채용대행·헤드헌팅", titles) is None


@pytest.mark.db
def test_sectors_api(client):
    d = client.get("/api/home/sectors?limit=4").json()
    assert d["groups"]
    for g in d["groups"]:
        assert {"key", "band", "title", "lead", "total", "jobs", "companies"} <= set(g)
        assert len(g["companies"]) <= 4 and g["total"] >= len(g["companies"])


def test_domain_from_tasks():
    from app.features.home.sectors import domain_of
    assert domain_of(["쇼핑몰 주문 관리 백엔드 개발", "물류 배송 시스템 운영"]) == "d-commerce"
    assert domain_of(["자율주행 인지 소프트웨어", "LLM 기반 서비스"]) == "d-mobility"   # 구체 도메인이 AI 보다 먼저
    assert domain_of(["LLM 에이전트 개발", "딥러닝 모델 서빙"]) == "d-ai"
    assert domain_of(["백엔드 개발자", "프론트엔드 개발자"]) == "etc"
    assert domain_of([]) == "etc"
