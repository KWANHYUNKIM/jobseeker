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
    assert d["groups"] and d["totals"]["scope"] in ("dated", "all")
    tops = [g for g in d["groups"] if g["parent"] is None]
    assert d["default_key"] in {g["key"] for g in tops} and d["default_key"] != "startup"
    assert d["totals"]["companies"] == sum(g["total"] for g in tops)          # 머리말 합계 = 칩 숫자의 합
    for g in d["groups"]:
        assert {"key", "parent", "title", "lead", "total", "jobs", "companies"} <= set(g)
        assert len(g["companies"]) <= 4 and g["total"] >= len(g["companies"])
        for c in g["companies"]:                                                # 카드에 쓰는 것만
            assert set(c) == {"name", "slug", "logo", "size", "active", "new_7d", "soonest_dday", "title"}
    one = client.get(f"/api/home/sectors/{d['default_key']}?offset=0&limit=30").json()
    assert one["key"] == d["default_key"] and len(one["companies"]) <= 30
    assert client.get("/api/home/sectors/si").json()["key"] == "si-consulting"   # 예전 key 도 받는다
    assert client.get("/api/home/sectors/nope").status_code == 404


def test_sector_keys_are_stable():
    """key 는 주소(?sector=)에 남는다 — 바꾸지 않는다(바꾸려면 새 key + KEY_ALIASES)."""
    from app.features.home.sectors import DOMAINS, OFF_ROW, SECTORS, SUBS, TYPES, _SUB_OF, _TYPE_OF
    assert [k for k, *_ in TYPES] == ["si-consulting", "maker", "game-media", "health", "platform-commerce", "edu",
                                      "finance", "defense-public", "mobility", "foreign", "startup"]
    assert [k for k, *_ in SUBS][-1] == "d-etc"
    assert {k for k, *_ in SECTORS if not k.startswith("d-")} <= set(_TYPE_OF)     # 잘게 가른 구역은 모두 어딘가에
    assert set(DOMAINS) | {"etc"} <= set(_SUB_OF)
    assert not {k for k, *_ in TYPES} & {k for k, *_ in SUBS} and OFF_ROW


def test_universities_go_public_but_private_labs_do_not():
    assert sector_of("서울대학교산학협력단", "공공·기관", []) == "public"
    assert sector_of("한국항공대학교", "공공·기관", []) == "public"
    assert sector_of("모두의연구소", "공공·기관", []) == "etc"


def test_company_key_merges():
    from app.features.home.service import _bracket_aliases, company_key
    assert company_key("한화시스템/방산") == company_key("한화시스템/ICT") == company_key("한화시스템")   # M1
    got = _bracket_aliases({"오픈에이아이(OpenAI)", "OpenAI", "비바리퍼블리카(토스)", "토스", "에스케이그룹 (SK)", "SK(주)"})
    assert got == {"오픈에이아이": "openai"}                                       # M2 — 그룹·브랜드 괄호는 안 합친다
    assert company_key("넷마블컴퍼니") != company_key("넷마블")                        # M3 은 손으로 적은 것만


def test_acronyms_match_on_latin_boundaries():
    from app.features.home.sectors import domain_of
    assert domain_of(["PG 결제 연동 백엔드", "PG사 정산 시스템"]) == "d-fintech"
    assert domain_of(["MMORPG 서버 개발", "FPGA 로직 설계"]) != "d-fintech"
    assert domain_of(["ERP 개발자", "사내 ERP 운영"]) == "d-biz"


def test_domain_from_tasks():
    from app.features.home.sectors import domain_of
    assert domain_of(["쇼핑몰 주문 관리 백엔드 개발", "물류 배송 시스템 운영"]) == "d-commerce"
    assert domain_of(["자율주행 인지 소프트웨어", "LLM 기반 서비스"]) == "d-mobility"   # 구체 도메인이 AI 보다 먼저
    assert domain_of(["LLM 에이전트 개발", "딥러닝 모델 서빙"]) == "d-ai"
    assert domain_of(["백엔드 개발자", "프론트엔드 개발자"]) == "etc"
    assert domain_of([]) == "etc"
