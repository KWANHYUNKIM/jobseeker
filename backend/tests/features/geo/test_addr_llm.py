"""LLM 이 찾은 근무지 주소를 믿는 기준 — 원문에 없는 주소는 지도에 오르지 않는다 (DB·모델 없이)."""
from app.features.geo.addr_llm import accept, candidates, passages, snippets

BODY = "ㆍ서류전형 > 1차면접 >시 금천구 가산동 371-28, 우림라이온스밸리 제에이-13층 1311호"


def test_parcel_address_backed_by_body_is_accepted():
    assert accept("서울 금천구 가산동 371-28", "금천구 가산동 371-28", BODY, "금천구")


def test_quote_not_in_body_is_rejected():
    assert not accept("서울 금천구 가산동 371-28", "금천구 가산디지털1로 168", BODY, "금천구")


def test_number_not_in_quote_is_rejected():
    assert not accept("서울 금천구 가산동 372-1", "금천구 가산동 371-28", BODY, "금천구")


def test_other_district_is_rejected():
    assert not accept("서울 구로구 가산동 371-28", "가산동 371-28", BODY, "금천구")


def test_unknown_district_still_needs_the_province():
    body = "근무지: 경기도 성남시 분당구 판교로255번길 35"
    assert not accept("경기도 성남시 분당구 판교로255번길 35", "성남시 분당구 판교로255번길 35", body, None, "세종")
    assert accept("경기도 성남시 분당구 판교로255번길 35", "성남시 분당구 판교로255번길 35", body, None, "경기")


def test_address_without_house_number_is_rejected():
    assert not accept("서울 금천구", "금천구", BODY, "금천구")


def _place(title, category, road):
    return {"title": title, "category": category, "address": road, "at": None}


PLACES = [
    _place("(주)엔씨소프트", "소프트웨어개발및공급업", "경기도 성남시 분당구 대왕판교로644번길 12"),
    _place("(주)엔씨소프트(판교알앤디센터지점)", "토목건설업", "경기도 성남시 분당구 대왕판교로644번길 12"),
    _place("(주)엔씨소프트", "게임물배급업", "서울특별시 강남구 삼성로 401-2"),
    _place("엔씨소프트", "도로시설 > 버스터미널/정류장", "경기도 성남시 분당구 대왕판교로 660"),
    _place("엔씨소프트앱스", "소프트웨어개발", "경기도 성남시 분당구 판교로 1"),
]


def test_candidates_keep_same_name_offices_in_job_district_once():
    got = candidates("(주)엔씨소프트", "경기", "성남시", PLACES)
    assert [c["address"] for c in got] == ["경기도 성남시 분당구 대왕판교로644번길 12"]


def test_candidates_use_province_when_district_is_unknown():
    got = candidates("엔씨소프트 | NCSOFT", "서울", None, PLACES)
    assert [c["address"] for c in got] == ["서울특별시 강남구 삼성로 401-2"]


def test_kakao_company_place_with_suffix_counts_as_same_company():
    places = [_place("크래프톤 본사", "회사 > 게임제작", "서울 강남구 테헤란로 231"),
              _place("크래프톤카페", "음식점 > 카페", "서울 강남구 역삼로 1")]
    got = candidates("(주)크래프톤", "서울", "강남구", places)
    assert [c["address"] for c in got] == ["서울 강남구 테헤란로 231"]


def test_road_name_with_digits_counts_as_house_number():
    body = "근무지 : 서울 강서구 마곡중앙 8로7길 5"
    assert accept("서울 강서구 마곡중앙 8로7길 5", "강서구 마곡중앙 8로7길 5", body, "강서구")


def test_passages_drop_repeated_text_across_postings():
    same = "복지 " * 50 + "근무지: 서울 강남구 테헤란로 152"
    got = passages([("saramin-1", same), ("jobkorea-2", same), ("wanted-3", "주소 경기 성남시 판교로 1")])
    assert [k for k, _ in got] == ["saramin-1", "wanted-3"]


def test_snippets_keep_only_text_around_address_hints():
    out = snippets(["복지 " * 400 + "근무지: 서울 강남구 테헤란로 152" + " 우대" * 400])
    assert len(out) == 1 and "테헤란로 152" in out[0] and len(out[0]) < 400
