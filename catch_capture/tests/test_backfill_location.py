"""근무지 보수 — 원본의 근무지 칸을 버리지 않고, 누적 폴더의 사이트를 폴더 이름으로 안다 (네트워크 없이)."""
from pathlib import Path

from pipeline import backfill_location as bl


def test_job_location_street_is_read_from_json_ld():
    page = ('<script type="application/ld+json">{"@type":"Organization"}</script>'
            '<script type="application/ld+json">{"@type":"JobPosting","jobLocation":{"@type":"Place",'
            '"address":{"streetAddress":"서울 서초구 사평대로55길 33 (반포동) 4층"}}}</script>')
    assert bl.ld_street(page) == "서울 서초구 사평대로55길 33 (반포동) 4층"
    assert bl.ld_street('<script type="application/ld+json">{"@type":"JobPosting"}</script>') == ""


def test_saramin_location_block_gives_address_and_coordinates():
    html = ('<div class="jv_cont jv_location" data-company-name="(주)이투마스" data-address="(07806) 서울 강서구 공항대로 212 '
            'A동 403호" data-latitude="37.5588" data-longitude="126.8310" data-hide_fl="n">')
    m = bl.SARAMIN_LOC.search(html)
    found = bl._found(m.group(1), m.group(2), m.group(3))
    assert found["addr"] == "서울 강서구 공항대로 212 A동 403호" and found["location"] == "서울 강서구"
    assert (found["lat"], found["lng"]) == (37.5588, 126.831)


def test_street_without_province_does_not_become_overseas():
    assert bl._found("서초구 사평대로 368 11층")["location"] == ""
    assert bl._found("서울특별시 중구 중림로 49 (중림동)")["location"] == "서울 중구"
    assert bl._found("세종특별자치시 아름서1길 13-5")["location"] == "세종"
    assert bl._found("Tokyo Shibuya 1-2")["location"].startswith("해외")


def test_house_number_allows_digits_inside_road_name():
    assert bl.HOUSE_NUMBER.search("서울 강서구 마곡중앙8로7길 5")
    assert not bl.HOUSE_NUMBER.search("서울 강남구")


def test_cumulative_records_take_site_from_folder_name():
    assert bl.site_of(Path("screenshots/saramin_AI/jobs.json")) == "saramin"
    assert bl.site_of(Path("screenshots/all_개발자_latest/all_jobs.json")) is None
    assert bl.job_key({"pid": "55593478"}, "saramin") == ("saramin", "55593478")
    assert bl.job_key({"url": "https://www.jobkorea.co.kr/Recruit/GI_Read/50556025?x=1"}, "jobkorea") == ("jobkorea", "50556025")


def test_incruit_address_line_follows_its_label():
    html = ('<dt>근무지역</dt><dd>충북 &gt; 진천군</dd><dt>주소</dt>'
            '<dd>(27867) 충청북도 진천군 문백면 농다리로 255-2 (문백면,서영정밀(주) 지원시설)<button>지도</button></dd>')
    assert bl._found(bl.incruit_address(html))["addr"] == "충청북도 진천군 문백면 농다리로 255-2 (문백면,서영정밀(주) 지원시설)"
    assert bl.incruit_address('<a onclick="x">주소복사</a>') == ""
    assert bl.job_key({"pid": "incruit:it:2611230000651"}, "boards") == ("boards", "incruit:it:2611230000651")
    assert bl.job_key({"pid": "jobalio:123"}, "boards") is None


def test_lookup_result_written_into_region_is_repaired():
    records = [{"pid": "403860", "location": {"location": "경기 성남시", "addr": "경기 성남시 분당구 판교역로 152",
                                                "lat": None, "lng": None, "company": ""}}]
    assert bl.patch_records(records, {}, {}, "wanted") >= 1
    assert records[0]["location"] == "경기 성남시"
    assert records[0]["work_address"] == "경기 성남시 분당구 판교역로 152"


def test_patch_records_keeps_workplace_next_to_region():
    records = [{"pid": "1", "location": "서울 강서구"}]
    workplace = {"saramin": {"1": {"addr": "서울 강서구 공항대로 212", "lat": 37.5, "lng": 126.8, "company": ""}}}
    assert bl.patch_records(records, {}, workplace, "saramin") == 3
    assert records[0] == {"pid": "1", "location": "서울 강서구", "work_address": "서울 강서구 공항대로 212",
                          "work_lat": 37.5, "work_lng": 126.8}
