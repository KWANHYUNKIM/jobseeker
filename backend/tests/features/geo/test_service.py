"""주소 → 좌표 저장 키 — 같은 근무지가 하나의 키가 되어야 한 번만 묻는다 (DB·네트워크 없이)."""
from app.features.geo.service import key


def test_road_address_is_cut_at_building_number():
    assert key("경기 안양시 동안구 부림로170번길41-18,(주)네비웍스사옥") == "경기 안양시 동안구 부림로170번길41-18"
    assert key("서울 강남구 언주로81길 13, 5층") == "서울 강남구 언주로81길 13"
    assert key("경기 안양시 동안구 흥안대로 415 두산벤처다임 917호") == "경기 안양시 동안구 흥안대로 415"


def test_site_button_text_is_removed():
    assert key("서울 강남구 언주로81길13, 5층\n지도보기·\n주소복사") == "서울 강남구 언주로81길13"


def test_parcel_address_is_kept_whole():
    assert key("서울특별시 강남구 역삼동 719-24") == "서울특별시 강남구 역삼동 719-24"
