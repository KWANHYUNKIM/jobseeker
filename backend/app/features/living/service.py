"""근무지 주변 생활 정보 — 채용 지도가 회사를 고르면 '여기 붙으면 어디서 얼마에 살 수 있나'를 지도 위에 그린다.

공공데이터포털(DATA_GO_KR_KEY) 두 출처를 그때그때 묻고 하루 들고 있는다(DB 에 쌓지 않는다 — 원본이 매일 갱신된다).
  · 소상공인시장진흥공단 상가(상권)정보 — 반경 안 업소(좌표·업종), 음식점 밀집으로 계산한 먹자골목, 배달 반경별 음식점 수
  · 국토교통부 실거래가 — 그 시군구의 최근 3개월 아파트·오피스텔 매매·전월세. 요약 중간값과, 주변 동의 단지별 시세(주소는 화면이 좌표로 바꾼다)
금액은 만원 단위 중간값. 아파트 매매 요약은 전용 84㎡ 로 환산(㎡당 중간값 × 84)해 단지 크기 차이를 지운다.
"""
from __future__ import annotations

import json
import math
import re
import statistics
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from functools import cache
from pathlib import Path

from fastapi import HTTPException

from app.core.config import settings
from app.features.geo import service as geo
from app.features.living import parking

_TTL = 24 * 3600
_cache: dict[str, tuple[float, bytes]] = {}
_HDR = {"User-Agent": "jobseeker-living"}
FOOD = "I2"
DELIVERY_RADII = (1000, 2000, 3000)


def _get(url: str) -> bytes:
    hit = _cache.get(url)
    if hit and time.time() - hit[0] < _TTL:
        return hit[1]
    for attempt in (1, 2):  # 공공데이터포털은 가끔 한 번씩 늦다 — 한 번만 더 묻는다
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=_HDR), timeout=25) as r:  # noqa: S310 — 고정 호스트
                body = r.read()
            break
        except OSError:
            if attempt == 2:
                raise
    _cache[url] = (time.time(), body)
    return body


def _key() -> str:
    if not settings.data_go_kr_key:
        raise HTTPException(503, {"error": "생활 정보 키(DATA_GO_KR_KEY)가 설정되지 않았습니다."})
    return urllib.parse.quote(settings.data_go_kr_key, safe="")


def _store_page(lat: float, lng: float, radius: int, page: int, rows: int = 1000, kind: str = "") -> dict:
    url = (f"https://apis.data.go.kr/B553077/api/open/sdsc2/storeListInRadius?serviceKey={_key()}"
           f"&radius={radius}&cx={lng:.6f}&cy={lat:.6f}&type=json&numOfRows={rows}&pageNo={page}"
           + (f"&indsLclsCd={kind}" if kind else ""))
    return json.loads(_get(url)).get("body") or {}


def _stores(lat: float, lng: float, radius: int, kind: str = "", max_pages: int = 8) -> list[dict]:
    out: list[dict] = []
    for page in range(1, max_pages + 1):
        try:
            body = _store_page(lat, lng, radius, page, kind=kind)
        except OSError as e:
            if page == 1:
                raise HTTPException(503, {"error": "상가정보(공공데이터포털) 응답이 늦습니다. 잠시 뒤 다시 시도하세요."}) from e
            print(f"[living] 상가정보 {page}쪽 건너뜀: {e}", flush=True)  # 뒤쪽 쪽만 빠지면 앞쪽으로 그린다
            break
        items = body.get("items") or []
        out += items
        if len(out) >= int(body.get("totalCount") or 0) or not items:
            break
    return out


def _count(lat: float, lng: float, radius: int, kind: str) -> int | None:
    try:
        return int(_store_page(lat, lng, radius, 1, rows=1, kind=kind).get("totalCount") or 0)
    except OSError:
        return None


# ── 먹자골목: 음식점이 몰린 칸(약 60 m)을 이어 붙인 묶음 ─────────────────────────────
CELL_M = 60
MIN_ALLEY = 18
KIND_NAME = {"비알코올": "카페", "기타 간이": "분식·간이", "주점": "주점", "한식": "한식", "중식": "중식", "일식": "일식", "서양식": "양식", "동남아시아": "아시아", "제과제빵떡케익": "베이커리"}


def _hull(pts: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """볼록 껍질(모노톤 체인) — 먹자골목 영역 테두리"""
    pts = sorted(set(pts))
    if len(pts) < 3:
        return pts

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lo: list = []
    for p in pts:
        while len(lo) >= 2 and cross(lo[-2], lo[-1], p) <= 0:
            lo.pop()
        lo.append(p)
    up: list = []
    for p in reversed(pts):
        while len(up) >= 2 and cross(up[-2], up[-1], p) <= 0:
            up.pop()
        up.append(p)
    return lo[:-1] + up[:-1]


def _road(s: dict) -> str:
    """'인천광역시 연수구 송도국제대로' → '송도국제대로'"""
    return (s.get("rdnm") or "").split(" ")[-1]


def food_alleys(food: list[dict]) -> list[dict]:
    if not food:
        return []
    lat0 = statistics.mean(s["lat"] for s in food)
    dy = CELL_M / 111_320
    dx = CELL_M / (111_320 * math.cos(math.radians(lat0)))
    cells: dict[tuple[int, int], list[dict]] = {}
    for s in food:
        cells.setdefault((int(s["lat"] // dy), int(s["lon"] // dx)), []).append(s)
    # 기준을 그 동네 밀도에 맞춘다 — 강남역 같은 곳은 칸마다 음식점이 많아 고정 기준이면 1 km 가 한 덩어리가 된다
    sizes = sorted(len(v) for v in cells.values())
    seed_n = max(6, sizes[int(len(sizes) * 0.85)])
    grow_n = max(3, seed_n // 2)
    seen: set = set()
    alleys = []
    for c, members in sorted(cells.items(), key=lambda kv: -len(kv[1])):
        if c in seen or len(members) < seed_n:
            continue
        group, stack = [], [c]
        seen.add(c)
        while stack:
            cur = stack.pop()
            group += cells[cur]
            for d in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)):
                n = (cur[0] + d[0], cur[1] + d[1])
                if n not in seen and len(cells.get(n, ())) >= grow_n and len(group) < 400:
                    seen.add(n)
                    stack.append(n)
        if len(group) < MIN_ALLEY:
            continue
        road = Counter(_road(s) for s in group if _road(s)).most_common(1)
        dong = Counter(s.get("ldongNm") or "" for s in group).most_common(1)[0][0]
        # 사람들이 아는 이름 먼저 — 한 건물(트리플스트리트 같은)에 4분의 1 이상 몰려 있으면 그 건물, 아니면 길 이름
        bld = Counter((s.get("bldNm") or "").strip() for s in group if (s.get("bldNm") or "").strip()).most_common(1)
        place = bld[0][0] if bld and bld[0][1] >= max(6, len(group) // 4) else (road[0][0] if road else "")
        name = f"{dong} {place}" if place else dong
        kinds = Counter(KIND_NAME.get((s.get("indsMclsNm") or "").strip(), (s.get("indsMclsNm") or "기타").strip()) for s in group).most_common(4)
        alleys.append({
            "name": name,
            "n": len(group),
            "center": [round(statistics.mean(s["lat"] for s in group), 6), round(statistics.mean(s["lon"] for s in group), 6)],
            "hull": [[round(a, 6), round(b, 6)] for a, b in _hull([(s["lat"], s["lon"]) for s in group])],
            "kinds": [{"kind": k, "n": n} for k, n in kinds],
        })
    alleys.sort(key=lambda a: -a["n"])
    return alleys[:6]  # 같은 이름이 둘이면 화면이 근무지에서 본 방향을 붙여 가른다


# ── 실거래가 ─────────────────────────────────────────────────────────────────
def _months(n: int = 3) -> list[str]:
    """지난달부터 n 개월(이번 달은 신고가 덜 들어와 뺀다)"""
    y, m = date.today().year, date.today().month
    res = []
    for _ in range(n):
        m -= 1
        if m == 0:
            y, m = y - 1, 12
        res.append(f"{y}{m:02d}")
    return res


def _rtms_month(service: str, lawd: str, ym: str) -> list[dict]:
    url = (f"https://apis.data.go.kr/1613000/{service}/get{service}?serviceKey={_key()}"
           f"&LAWD_CD={lawd}&DEAL_YMD={ym}&numOfRows=1000&pageNo=1")
    try:
        root = ET.fromstring(_get(url))
    except (OSError, ET.ParseError) as e:  # 공공데이터포털이 늦거나 끊기면 그 달만 빼고 나머지로 중간값을 낸다(화면 전체를 500 으로 죽이지 않게)
        print(f"[living] 실거래가 {service} {lawd} {ym} 건너뜀: {e}", flush=True)
        return []
    return [{c.tag: (c.text or "").strip() for c in it} for it in root.iter("item")]


def _rtms(service: str, lawd: str) -> list[dict]:
    """서비스 하나의 최근 서너 달 — 달마다 따로 묻는 것을 동시에(하나씩 묻으면 달마다 1초씩 쌓인다)"""
    with ThreadPoolExecutor(3) as pool:
        return [r for rows in pool.map(lambda ym: _rtms_month(service, lawd, ym), _months()) for r in rows]


def _num(s: str | None) -> float | None:
    try:
        return float((s or "").replace(",", ""))
    except ValueError:
        return None


def _median(vals: list[float]) -> int | None:
    return round(statistics.median(vals)) if vals else None


def _stat(rows: list[dict], dong: str, pick) -> dict:
    """시군구 전체와 (3건 이상이면) 같은 법정동의 중간값 · 건수"""
    allv = [v for r in rows if (v := pick(r)) is not None]
    dv = [v for r in rows if r.get("umdNm") == dong and (v := pick(r)) is not None]
    return {"sgg": _median(allv), "sgg_n": len(allv), "dong": _median(dv) if len(dv) >= 3 else None, "dong_n": len(dv)}


def _per84(r: dict) -> float | None:
    a, area = _num(r.get("dealAmount")), _num(r.get("excluUseAr"))
    return a / area * 84 if a and area else None


def _is_jeonse(r: dict) -> bool:
    return _num(r.get("monthlyRent")) == 0


def _deal(r: dict, t: str) -> dict:
    """실거래 한 건 — 화면의 단지 거래 목록 한 줄. 금액은 만원"""
    y, m, d = r.get("dealYear", ""), r.get("dealMonth", ""), r.get("dealDay", "")
    return {"t": t, "date": f"{y}.{int(m):02d}.{int(d):02d}" if y and m and d else f"{y}.{m}",
            "area": _num(r.get("excluUseAr")), "floor": r.get("floor") or "",
            "amount": _num(r.get("dealAmount")) if t == "trade" else _num(r.get("deposit")),
            "rent": _num(r.get("monthlyRent")) if t == "monthly" else None}


# 음식점 세부 업종 → 지도에 짧게(스시·한식·카페…). 없는 것은 '/' 앞 낱말
FOOD_LABEL = {"일식 회/초밥": "초밥", "백반/한정식": "한식", "카페": "카페", "중국집": "중식", "김밥/만두/분식": "분식",
              "빵/도넛": "베이커리", "일식 카레/돈가스/덮밥": "돈가스", "일식 면 요리": "라멘·우동", "요리 주점": "술집",
              "경양식": "양식", "국수/칼국수": "국수", "족발/보쌈": "족발", "베트남식 전문": "베트남", "닭/오리고기 구이/찜": "닭요리",
              "돼지고기 구이/찜": "고기", "소고기 구이/찜": "소고기", "구내식당": "구내식당", "그 외 기타 간이 음식점": "간이식",
              "생맥주 전문": "호프", "일반 유흥 주점": "주점", "떡/한과": "떡", "아이스크림/빙수": "디저트", "곱창 전골/구이": "곱창",
              "해장국/감자탕": "해장국", "냉면/밀면": "냉면", "기타 한식 음식점": "한식", "기타 일식 음식점": "일식", "기타 서양식 음식점": "양식",
              "파스타/스테이크": "파스타", "기타 동남아식 음식점": "동남아", "태국식 전문": "태국", "인도/중동식 전문": "인도"}
FOOD_GROUP = {"한식": "korean", "중식": "chinese", "일식": "japanese", "서양식": "western", "동남아시아": "asian",
              "기타 간이": "snack", "주점": "bar", "비알코올": "cafe", "제과제빵떡케익": "cafe", "구내식당·뷔페": "korean"}


def _short_label(s: dict) -> str:
    scls = (s.get("indsSclsNm") or "").strip()
    return FOOD_LABEL.get(scls) or scls.split("/")[0].replace(" 전문", "").replace(" 소매업", "").strip() or (s.get("indsMclsNm") or "").strip()


def _label_no(labels: list[str], s: dict) -> int:
    lab = _short_label(s)
    if lab not in labels:
        labels.append(lab)
    return labels.index(lab)


def _food_points(stores: list[dict]) -> list[list]:
    """반경 안 음식점 — [위도, 경도, 상호, 짧은 종류, 묶음]. 화면이 확대했을 때 가게마다 종류 표시로 찍는다"""
    out = []
    for s in stores:
        if s.get("indsLclsCd") != FOOD:
            continue
        mcls = (s.get("indsMclsNm") or "").strip()
        label = _short_label(s)
        out.append([round(s["lat"], 6), round(s["lon"], 6), (s.get("bizesNm") or "").strip(), label, FOOD_GROUP.get(mcls, "snack")])
    return out


_NAME_KEY = {"apt": "aptNm", "offi": "offiNm", "villa": "mhouseNm"}


def _complexes(kind: str, trades: list[dict], rents: list[dict], dongs: set[str], sido: str, sgg: str, bjd: dict[str, str] | None = None) -> list[dict]:
    name_key = _NAME_KEY[kind]
    groups: dict[tuple[str, str], dict] = {}
    for src, rows in (("trade", trades), ("rent", rents)):
        for r in rows:
            if r.get("umdNm") not in dongs or not r.get("jibun"):
                continue
            g = groups.setdefault((r["umdNm"], r["jibun"]), {"name": r.get(name_key, ""), "trade": [], "rent": [], "year": r.get("buildYear", "")})
            g[src].append(r)
    out = []
    for (dong, jibun), g in groups.items():
        rent = g["rent"]
        monthly = [r for r in rent if not _is_jeonse(r)]
        jeonse = [_num(r.get("deposit")) for r in rent if _is_jeonse(r)]
        deals = [_deal(r, "trade") for r in g["trade"]] + [_deal(r, "jeonse" if _is_jeonse(r) else "monthly") for r in rent]
        deals.sort(key=lambda d: d["date"], reverse=True)
        out.append({
            "kind": kind, "name": g["name"], "dong": dong, "address": f"{sido} {sgg} {dong} {jibun}", "year": g["year"],
            "deals": deals[:300],
            "jibun": jibun, "bjd": (bjd or {}).get(dong, ""), "sgg": (rent or g["trade"])[0].get("sggCd", "") if (rent or g["trade"]) else "",
            "area": _median([a for r in g["trade"] + rent if (a := _num(r.get("excluUseAr")))]),
            "trade": _median([a for r in g["trade"] if (a := _num(r.get("dealAmount")))]),
            "jeonse": _median([v for v in jeonse if v]),
            "deposit": _median([v for r in monthly if (v := _num(r.get("deposit"))) is not None]),
            "rent": _median([v for r in monthly if (v := _num(r.get("monthlyRent")))]),
            "n": len(g["trade"]) + len(rent),
        })
    out.sort(key=lambda c: -c["n"])
    return out[:40]


@cache
def _station_rows() -> list[list]:
    """전국 도시·광역철도 역(국가철도공단 역사정보, 공공데이터포털 15093755) — [역 이름, 위도, 경도, 노선]. 환승역은 한 줄"""
    return json.loads((Path(__file__).with_name("stations.json")).read_text(encoding="utf-8"))["rows"]


def stations_near(lat: float, lng: float, within: int = 1500, n: int = 3) -> list[dict]:
    out = []
    for name, slat, slng, lines in _station_rows():
        d = _dist(lat, lng, slat, slng)
        if d <= within:
            out.append({"name": name, "lines": lines, "at": [slat, slng], "dist": round(d)})
    return sorted(out, key=lambda s: s["dist"])[:n]


def parking_near(lat: float, lng: float, within: int = 1000, n: int = 80) -> list[dict]:
    """근무지 둘레 주차장(가까운 순) — 요금은 원, 시간은 분. 기본·추가 요금이 없으면 None"""
    g = parking.grid()
    di = math.ceil(within / 1113)
    dj = math.ceil(within / (1113 * math.cos(math.radians(lat))))
    ci, cj = int(lat * 100), int(lng * 100)
    out = []
    for i in range(ci - di, ci + di + 1):
        for j in range(cj - dj, cj + dj + 1):
            for r in g.get((i, j), ()):
                lot = dict(zip(parking.COLS, r))
                at = [lot.pop("lat"), lot.pop("lng")]
                d = _dist(lat, lng, *at)
                if d <= within:
                    out.append({**lot, "at": at, "dist": round(d)})
    out = sorted(out, key=lambda p: p["dist"])[:n]
    # 노상 주차장은 점이 아니라 도로 위 구간이다 — 가까운 40곳만 도로선을 붙인다(브이월드 호출이 한 곳에 0.1초 남짓이라 나눠서 동시에)
    street = [p for p in out if p["type"] == "노상"][:40]
    with ThreadPoolExecutor(8) as pool:
        for p, line in zip(street, pool.map(_street_line, street)):
            if line:
                p["line"] = line
    return out


def _roads_near(lat: float, lng: float, m: int = 60) -> list[tuple[str, list[list[list[float]]]]]:
    """둘레 m 안의 도로 구간 — 브이월드 도로명주소 도로(LT_L_SPRD). [(도로명, [[[경도, 위도], …], …])]. 키가 없거나 실패하면 빈 목록"""
    if not settings.vworld_key:
        return []
    dl, dg = m / 110540, m / (111320 * math.cos(math.radians(lat)))
    url = ("https://api.vworld.kr/req/data?service=data&request=GetFeature&format=json&geometry=true&attribute=true"
           f"&crs=EPSG:4326&data=LT_L_SPRD&size=50&columns=rn,ag_geom"
           f"&geomFilter=BOX({lng - dg:.6f},{lat - dl:.6f},{lng + dg:.6f},{lat + dl:.6f})"
           f"&key={urllib.parse.quote(settings.vworld_key)}&domain={urllib.parse.quote(settings.vworld_domain)}")
    try:
        res = json.loads(_get(url)).get("response") or {}
    except (OSError, ValueError):
        return []
    feats = ((res.get("result") or {}).get("featureCollection") or {}).get("features") or []
    return [(f["properties"].get("rn") or "", f["geometry"]["coordinates"]) for f in feats if f.get("geometry", {}).get("type") == "MultiLineString"]


_ROAD_IN_ADDR = re.compile(r"([가-힣0-9]+(?:대로|로|길))\s*\d")
_NOT_ROAD_HINT = {"공영주차장", "주차장", "공영", "노상"}


def _walk(start: tuple[float, float], pts, left: float) -> list[tuple[float, float]]:
    """start 에서 pts 를 따라 left m 만큼 걸은 자취(마지막 점은 선 위에서 자른다)"""
    out, cur = [], start
    for p in pts:
        seg = math.hypot(p[0] - cur[0], p[1] - cur[1])
        if seg >= left:
            t = left / seg if seg else 0
            out.append((cur[0] + (p[0] - cur[0]) * t, cur[1] + (p[1] - cur[1]) * t))
            return out
        out.append(p)
        left -= seg
        cur = p
    return out


def _street_line(lot: dict) -> list[list[float]] | None:
    """노상 주차장이 그어질 도로 구간 [[위도, 경도], …]. 이름·주소에 든 도로명(예: '청계1(북)' → 청계천로, '세종대로22길 12')과 맞는
    도로를 먼저 고르고(50 m 가산), 없으면 가장 가까운 도로. 그 도로 위 주차장 자리에서 앞뒤로 면 수 × 6 m(30~300 m) 를 따라 자른다"""
    lat, lng = lot["at"]
    ky, kx = 110540, 111320 * math.cos(math.radians(lat))
    hints = set(_ROAD_IN_ADDR.findall(lot.get("addr") or "")) | {t for t in re.findall(r"[가-힣]{2,}", lot.get("name") or "") if t not in _NOT_ROAD_HINT}

    def hinted(rn: str) -> bool:
        return any(rn == h or rn.startswith(h) or h.startswith(rn.rstrip("로길") or rn) for h in hints)
    best = None
    for rn, lines in _roads_near(lat, lng):
        bonus = 50 if hinted(rn) else 0
        for line in lines:
            xy = [((p[0] - lng) * kx, (p[1] - lat) * ky) for p in line]
            for k, (a, b) in enumerate(zip(xy, xy[1:])):
                dx, dy = b[0] - a[0], b[1] - a[1]
                t = max(0.0, min(1.0, -(a[0] * dx + a[1] * dy) / (dx * dx + dy * dy or 1e-9)))
                proj = (a[0] + t * dx, a[1] + t * dy)
                d = math.hypot(*proj)
                if best is None or d - bonus < best[0]:
                    best = (d - bonus, d, xy, k, proj)
    if best is None or best[1] > 60:
        return None
    _, _, xy, k, proj = best
    half = min(max((lot.get("slots") or 5) * 6, 30), 300) / 2
    pts = list(reversed(_walk(proj, reversed(xy[:k + 1]), half))) + [proj] + _walk(proj, xy[k + 1:], half)
    return [[round(lat + y / ky, 6), round(lng + x / kx, 6)] for x, y in pts]


def _dist(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = math.pi / 180
    h = math.sin((lat2 - lat1) * r / 2) ** 2 + math.cos(lat1 * r) * math.cos(lat2 * r) * math.sin((lng2 - lng1) * r / 2) ** 2
    return 2 * 6_371_000 * math.asin(math.sqrt(h))


RTMS = ("RTMSDataSvcAptTrade", "RTMSDataSvcAptRent", "RTMSDataSvcOffiTrade", "RTMSDataSvcOffiRent", "RTMSDataSvcRHTrade", "RTMSDataSvcRHRent")


def living(lat: float, lng: float, radius: int = 500) -> dict:
    # 공공데이터포털은 요청마다 1초 안팎이라, 서로 기다릴 필요 없는 것은 동시에 묻는다(차례로 묻으면 처음 여는 데 12초가 넘었다).
    # 실거래가는 시군구 코드가 있어야 해서 상가 목록을 받은 뒤에 한꺼번에 던진다.
    with ThreadPoolExecutor(10) as pool:
        food_f = pool.submit(_stores, lat, lng, max(radius, 1000), FOOD)
        park_f = pool.submit(parking_near, lat, lng, max(radius, 1000))  # 도로선(브이월드)까지 붙이므로 다른 것과 동시에
        stores = _stores(lat, lng, radius)
        if not stores:
            return {"radius": radius, "stores": {"total": 0, "by_kind": [], "points": []}, "alleys": [], "delivery": [], "housing": None,
                    "stations": stations_near(lat, lng), "parking": park_f.result()}
        first = min(stores, key=lambda s: (s["lat"] - lat) ** 2 + (s["lon"] - lng) ** 2)
        rt = {s: pool.submit(_rtms, s, first.get("signguCd", "")) for s in RTMS}
        counts = {r: pool.submit(_count, lat, lng, r, FOOD) for r in DELIVERY_RADII if not (r == max(radius, 1000) and r == 1000)}
        food = food_f.result()
        apt_trade, apt_rent, offi_trade, offi_rent, villa_trade, villa_rent = (rt[s].result() for s in RTMS)
        delivery = [{"radius": r, "food": len(food) if r not in counts else counts[r].result()} for r in DELIVERY_RADII]
    by = Counter(s.get("indsLclsNm") or "기타" for s in stores)
    labels: list[str] = []
    order = {k: i for i, (k, _) in enumerate(by.most_common())}
    lawd, sido, sgg, dong = first.get("signguCd", ""), first.get("ctprvnNm", ""), first.get("signguNm", ""), first.get("ldongNm", "")

    near_dongs = {s.get("ldongNm") for s in food} | {s.get("ldongNm") for s in stores} | {dong}
    # 법정동 이름 → 건축물대장 조회용 5자리 코드(상가정보의 10자리 법정동코드 뒤 5자리)
    bjd = {s.get("ldongNm"): str(s.get("ldongCd") or "")[5:] for s in food + stores if s.get("ldongCd")}


    def monthly(field: str):
        return lambda r: _num(r.get(field)) if not _is_jeonse(r) else None

    complexes = (_complexes("offi", offi_trade, offi_rent, near_dongs, sido, sgg, bjd) + _complexes("apt", apt_trade, apt_rent, near_dongs, sido, sgg, bjd)
                 + _complexes("villa", villa_trade, villa_rent, near_dongs, sido, sgg, bjd))
    # 단지 좌표(저장해 둔 것) — 있으면 화면이 단지 120곳을 다시 Geocoding 하지 않는다. 없는 것은 뒤에서 채운다
    pts = geo.lookup([c["address"] for c in complexes])
    for c in complexes:
        c["at"] = list(pts[c["address"]]) if c["address"] in pts else None

    return {
        "radius": radius,
        "place": {"sido": sido, "sgg": sgg, "dong": dong, "lawd": lawd},
        "stations": stations_near(lat, lng),
        "parking": park_f.result(),
        "stores": {
            "total": len(stores),
            "by_kind": [{"kind": k, "n": n} for k, n in by.most_common()],
            # 지도 점 — kinds 의 번호와 [위도, 경도, 번호]. 상호는 싣지 않는다(강남역 500 m 는 6천 곳이 넘는다)
            "kinds": [k for k, _ in by.most_common()],
            # [위도, 경도, 대분류 번호, 세부 종류 번호, 상호] — 화면이 크게 확대하면 종류별 아이콘과 상호를 붙인다
            "points": [[round(s["lat"], 5), round(s["lon"], 5), order[s.get("indsLclsNm") or "기타"], _label_no(labels, s),
                        (s.get("bizesNm") or "").strip()[:14]] for s in stores],
            "labels": labels,
        },
        "alleys": food_alleys(food),
        "food": _food_points(stores),
        "delivery": [d for d in delivery if d["food"] is not None],
        "housing": {
            "months": _months(),
            "apt_trade_84": _stat(apt_trade, dong, _per84),
            "apt_jeonse": _stat(apt_rent, dong, lambda r: _num(r.get("deposit")) if _is_jeonse(r) else None),
            "apt_monthly_rent": _stat(apt_rent, dong, monthly("monthlyRent")),
            "apt_monthly_deposit": _stat(apt_rent, dong, monthly("deposit")),
            "offi_trade": _stat(offi_trade, dong, lambda r: _num(r.get("dealAmount"))),
            "offi_jeonse": _stat(offi_rent, dong, lambda r: _num(r.get("deposit")) if _is_jeonse(r) else None),
            "offi_monthly_rent": _stat(offi_rent, dong, monthly("monthlyRent")),
            "offi_monthly_deposit": _stat(offi_rent, dong, monthly("deposit")),
            "complexes": complexes,
        },
        "sources": [
            {"title": "소상공인시장진흥공단 상가(상권)정보", "url": "https://www.data.go.kr/data/15012005/openapi.do"},
            {"title": "국토교통부 아파트·오피스텔·연립다세대 실거래가", "url": "https://www.data.go.kr/data/15126469/openapi.do"},
        ],
    }


# ── 단지 건물(3D) — 건축물대장(국토교통부 건축HUB, 공공데이터포털) 표제부·전유공용면적 ──────────────────────
_BLD = "https://apis.data.go.kr/1613000/BldRgstHubService/"


def _bld(op: str, sgg: str, bjd: str, bun: str, ji: str, page: int = 1, rows: int = 1000) -> tuple[list[dict], int]:
    url = (f"{_BLD}{op}?serviceKey={_key()}&sigunguCd={sgg}&bjdongCd={bjd}&bun={bun}&ji={ji}"
           f"&numOfRows={rows}&pageNo={page}&_type=json")
    body = (json.loads(_get(url)).get("response") or {}).get("body") or {}
    items = (body.get("items") or {}) if isinstance(body.get("items"), dict) else {}
    it = items.get("item") or []
    return (it if isinstance(it, list) else [it]), int(body.get("totalCount") or 0)


def _safe_bld(sgg: str, bjd: str, bun: str, ji: str, page: int) -> list[dict]:
    try:
        return _bld("getBrExposPubuseAreaInfo", sgg, bjd, bun, ji, page, 100)[0]
    except OSError:
        return []  # 한 쪽이 실패하면 그 쪽 세대만 빠진다


def complex_buildings(sgg: str, bjd: str, jibun: str) -> dict:
    """단지 하나의 동별 층수·높이·면적과 호별 층·전용면적. 사진·평면도가 아니라 숫자만 — 화면이 3D 로 쌓는다"""
    main, _, sub = jibun.partition("-")
    bun, ji = f"{int(main):04d}", f"{int(sub or 0):04d}"
    titles, _ = _bld("getBrTitleInfo", sgg, bjd, bun, ji)
    dongs = []
    for t in titles:
        if not t.get("grndFlrCnt"):
            continue
        dongs.append({"name": (t.get("dongNm") or t.get("bldNm") or "").strip() or "본동",
                      "floors": int(t.get("grndFlrCnt") or 0), "under": int(t.get("ugrndFlrCnt") or 0),
                      "height": float(t.get("heit") or 0), "arch": float(t.get("archArea") or 0),
                      "households": int(t.get("hhldCnt") or 0) + int(t.get("hoCnt") or 0), "use": t.get("mainPurpsCdNm") or "",
                      "approved": t.get("useAprDay") or "", "structure": t.get("strctCdNm") or ""})
    units: dict[tuple[str, str], dict] = {}
    # 한 쪽에 100행까지만 준다 — 첫 쪽으로 전체 수를 알고 나머지를 8갈래로 나눠 받는다(대단지 8천 행이 3초 안팎)
    first, total = _bld("getBrExposPubuseAreaInfo", sgg, bjd, bun, ji, 1, 100)
    pages = range(2, min(120, (total + 99) // 100) + 1)
    with ThreadPoolExecutor(8) as pool:
        rest = list(pool.map(lambda p: _safe_bld(sgg, bjd, bun, ji, p), pages))
    for rows in [first, *rest]:
        for r in rows:
            if r.get("exposPubuseGbCdNm") != "전유":
                continue
            key = ((r.get("dongNm") or "").strip(), (r.get("hoNm") or "").strip())
            u = units.setdefault(key, {"dong": key[0], "ho": key[1], "floor": int(r.get("flrNo") or 0), "area": 0.0})
            u["area"] += float(r.get("area") or 0)
    out_units = [[u["dong"], u["ho"], u["floor"], round(u["area"], 1)] for u in units.values() if u["area"] > 0]
    return {"dongs": dongs, "units": out_units, "footprints": _footprints(sgg, bjd, bun, ji),
            "source": "건축물대장(국토교통부 건축HUB) 표제부·전유공용면적, 브이월드 도로명주소 건물 도형"}


def _footprints(sgg: str, bjd: str, bun: str, ji: str) -> list[dict]:
    """동별 실제 외곽선 — 브이월드 도로명주소 건물(LT_C_SPBD). 건물관리번호 앞 19자리 = 시군구·법정동·대지(1)·본번·부번.
    [{dong, floors, ring: [[경도, 위도], …]}]. 키가 없거나 실패하면 빈 목록 — 화면이 배치를 추정한다"""
    if not settings.vworld_key:
        return []
    url = ("https://api.vworld.kr/req/data?service=data&request=GetFeature&format=json&geometry=true&attribute=true"
           f"&crs=EPSG:4326&data=LT_C_SPBD&size=300&attrFilter=bd_mgt_sn:like:{sgg}{bjd}1{bun}{ji}"
           f"&key={urllib.parse.quote(settings.vworld_key)}&domain={urllib.parse.quote(settings.vworld_domain)}")
    try:
        res = json.loads(_get(url)).get("response") or {}
    except (OSError, ValueError):
        return []
    out = []
    for f in ((res.get("result") or {}).get("featureCollection") or {}).get("features") or []:
        p, g = f.get("properties") or {}, f.get("geometry") or {}
        polys = g.get("coordinates") or []
        if g.get("type") == "Polygon":
            polys = [polys]
        for poly in polys:
            if poly and len(poly[0]) >= 4:
                out.append({"dong": (p.get("buld_nm_dc") or p.get("buld_nm") or "").strip(),
                            "floors": int(p.get("gro_flo_co") or 0),
                            "ring": [[round(x, 7), round(y, 7)] for x, y in poly[0]]})
    return out



def around_buildings(lat: float, lng: float, radius: int = 450) -> dict:
    """조망용 주변 건물 — 반경 안 건물 외곽선과 지상 층수(브이월드 도로명주소 건물). 화면이 층수 × 3 m 로 세운다"""
    if not settings.vworld_key:
        return {"buildings": []}
    dl, dg = radius / 110540, radius / (111320 * math.cos(math.radians(lat)))
    out: list[dict] = []
    for page in (1, 2, 3):
        url = ("https://api.vworld.kr/req/data?service=data&request=GetFeature&format=json&geometry=true&attribute=true"
               f"&crs=EPSG:4326&data=LT_C_SPBD&size=1000&page={page}&columns=gro_flo_co,buld_nm,buld_nm_dc,ag_geom"
               f"&geomFilter=BOX({lng - dg:.6f},{lat - dl:.6f},{lng + dg:.6f},{lat + dl:.6f})"
               f"&key={urllib.parse.quote(settings.vworld_key)}&domain={urllib.parse.quote(settings.vworld_domain)}")
        try:
            res = json.loads(_get(url)).get("response") or {}
        except (OSError, ValueError):
            break
        for f in ((res.get("result") or {}).get("featureCollection") or {}).get("features") or []:
            p, g = f.get("properties") or {}, f.get("geometry") or {}
            polys = g.get("coordinates") or []
            if g.get("type") == "Polygon":
                polys = [polys]
            for poly in polys:
                if poly and len(poly[0]) >= 4:
                    out.append({"name": (p.get("buld_nm_dc") or p.get("buld_nm") or "").strip(), "floors": int(p.get("gro_flo_co") or 1),
                                "ring": [[round(x, 6), round(y, 6)] for x, y in poly[0]]})
        if int(((res.get("page") or {}).get("total")) or 1) <= page:
            break
    return {"buildings": out, "source": "브이월드 도로명주소 건물 도형(지상 층수)"}
