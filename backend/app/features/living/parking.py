"""전국 공영·민영 주차장 — 채용 지도가 근무지 둘레 주차장을 🅿️ 로 그린다.

원본은 공공데이터포털 '전국주차장정보표준데이터'(XML 약 35 MB)다. 그대로 들고 다니지 않고, 새로 받을 때마다
`python -m app.features.living.parking <받은 xml>` 로 화면에 쓰는 칸만 parking.json 으로 줄여 둔다(역 정보 stations.json 과 같은 방식).
"""
from __future__ import annotations

import json
import re
import sys
import xml.etree.ElementTree as ET
from functools import cache
from pathlib import Path

_PATH = Path(__file__).with_name("parking.json")
COLS = ["name", "kind", "type", "slots", "fee", "base_min", "base_won", "add_min", "add_won", "day_won", "open", "close", "lat", "lng", "addr"]
_LAT, _LNG = COLS.index("lat"), COLS.index("lng")


def _int(s: str) -> int | None:
    try:
        return int(float(s))
    except ValueError:
        return None


def _korea(lat: float, lng: float) -> bool:
    return 33.0 <= lat <= 38.7 and 124.5 <= lng <= 132.0


def convert(xml_path: str) -> int:
    """표준데이터 XML → parking.json. 좌표가 없거나 나라 밖이면 버리고, 위도·경도를 바꿔 적은 행은 바로잡는다"""
    rows: list[list] = []
    for _, el in ET.iterparse(xml_path, events=("end",)):
        if el.tag != "record":
            continue
        def g(k: str) -> str:
            return (el.findtext(k) or "").strip()
        try:
            lat, lng = float(g("위도")), float(g("경도"))
        except ValueError:
            el.clear()
            continue
        if not _korea(lat, lng) and _korea(lng, lat):
            lat, lng = lng, lat
        if _korea(lat, lng):
            # 요금정보에는 보이지 않는 글자가 섞여 온다(' 무료') — 한글만 남긴다: 무료·유료·혼합
            rows.append([g("주차장명")[:30], g("주차장구분"), g("주차장유형"), _int(g("주차구획수")), re.sub(r"[^가-힣]", "", g("요금정보")),
                         _int(g("주차기본시간")), _int(g("주차기본요금")), _int(g("추가단위시간")), _int(g("추가단위요금")),
                         _int(g("_1일주차권요금")), g("평일운영시작시각"), g("평일운영종료시각"), round(lat, 6), round(lng, 6),
                         (g("소재지도로명주소") or g("소재지지번주소"))[:60]])
        el.clear()
    _PATH.write_text(json.dumps({"source": "공공데이터포털 전국주차장정보표준데이터", "cols": COLS, "rows": rows},
                                ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return len(rows)


@cache
def grid() -> dict[tuple[int, int], list[list]]:
    """0.01° 칸(약 1.1 km × 0.9 km)별 주차장 — 근처 칸만 훑게. parking.json 이 없으면 빈 칸"""
    rows = json.loads(_PATH.read_text(encoding="utf-8"))["rows"] if _PATH.exists() else []
    out: dict[tuple[int, int], list[list]] = {}
    for r in rows:
        out.setdefault((int(r[_LAT] * 100), int(r[_LNG] * 100)), []).append(r)
    return out


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("사용법: python -m app.features.living.parking <전국주차장정보표준데이터.xml>")
    print(f"주차장 {convert(sys.argv[1]):,}곳 → {_PATH}")
