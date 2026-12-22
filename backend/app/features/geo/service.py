"""주소 → 좌표 — 한 번 물어 DB(geo_point, migrations/037)에 두고 다시 묻지 않는다.

채용 지도의 회사 근무지(/api/jobs/map)와 실거래 단지(/api/living)가 좌표를 같이 내려주려고 쓴다.
없는 주소는 응답을 막지 않고 뒤에서(스레드 하나) 브이월드 Geocoder 에 물어 채운다 — 그 사이 화면은
브라우저의 네이버 Geocoding 으로 메운다. 한꺼번에 미리 채우려면 `python -m app.features.geo.fill`.
"""
from __future__ import annotations

import json
import re
import threading
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from app.core.config import settings
from app.db.session import cursor, fetch_all

_UI_JUNK = re.compile(r"\s*(?:지도\s?보기|주소\s?복사)[·\s]*")
# 건물 번호까지 — '부림로170번길41-18'·'언주로81길 13' 의 '170번'·'81' 은 도로 이름의 일부라 뒤에 '번'·'길'·숫자·'-' 가 오면 더 간다
_ROAD_TO_NUMBER = re.compile(r"^(.*?(?:로|길)\s*\d+(?:-\d+)?)(?![\d\-번길])")
_ERROR = "error"  # 네트워크·한도 오류 — 저장하지 않고 다음에 다시 묻는다


def key(address: str) -> str:
    """같은 곳을 하나로 — 화면 버튼 글자를 지우고, 도로명 주소는 건물 번호까지만('…사옥', '5층' 을 뗀다)"""
    a = _UI_JUNK.sub(" ", address).split("|")[0].split(",")[0]
    m = _ROAD_TO_NUMBER.match(a)
    return " ".join((m.group(1) if m else a).split())


# 번지까지 있는 주소인가 — '…로 12'·'…동 371'. 도로 이름에는 숫자가 들어간다('마곡중앙 8로7길 5' — 띄어쓰기 없이도)
HOUSE = re.compile(r"(?:로|길)\s*\d|[가-힣](?:동|가|리)\s*\d")
_POSTAL = re.compile(r"^\(\d{5}\)\s*")
_SIDO = {"충남": ("충청남", "충남"), "충북": ("충청북", "충북"), "전남": ("전라남", "전남"), "전북": ("전라북", "전북"),
         "경남": ("경상남", "경남"), "경북": ("경상북", "경북")}


def flat(s: str) -> str:
    return re.sub(r"\s+", "", s or "")


def in_area(address: str, region: str, district: str | None) -> bool:
    """공고의 시군구(없으면 시도)에 있는 주소인가"""
    a = flat(address)
    if district:
        return flat(district.split()[0]) in a
    r = flat(region)
    return bool(r) and a.startswith(_SIDO.get(r, (r,)))


def usable(raw: str, region: str, district: str | None) -> str | None:
    """정확 핀으로 쓸 수 있는 주소 — 번지가 있고 공고의 시군구에 있다(시군구를 모르는 공고는 번지만).
    헤드헌팅·파견 공고처럼 회사 주소가 근무 지역과 다르면 쓰지 않는다 — 핀이 엉뚱한 곳에 찍힌다."""
    addr = " ".join(_POSTAL.sub("", (raw or "").strip()).split())
    return addr if HOUSE.search(addr) and (not district or in_area(addr, region, district)) else None


def lookup(addresses: list[str]) -> dict[str, tuple[float, float]]:
    """주소 → (위도, 경도). 아는 것만 돌려주고, 처음 보는 주소는 뒤에서 채우도록 넘긴다"""
    keys = {a: key(a) for a in addresses if a}
    if not keys:
        return {}
    rows = fetch_all("SELECT address, lat, lng FROM geo_point WHERE address = ANY(%s)", (list(set(keys.values())),))
    known = {r["address"]: r for r in rows}
    _enqueue([k for k in set(keys.values()) if k not in known])
    return {a: (known[k]["lat"], known[k]["lng"]) for a, k in keys.items() if k in known and known[k]["lat"] is not None}


def _vworld(address: str) -> tuple[float, float] | None | str:
    """도로명으로 먼저, 안 되면 지번으로. 못 찾으면 None, 묻지 못했으면 _ERROR"""
    for kind in ("road", "parcel"):
        url = ("https://api.vworld.kr/req/address?service=address&request=getcoord&version=2.0&crs=epsg:4326"
               f"&refine=true&simple=true&format=json&type={kind}&address={urllib.parse.quote(address)}"
               f"&key={urllib.parse.quote(settings.vworld_key)}&domain={urllib.parse.quote(settings.vworld_domain)}")
        try:
            with urllib.request.urlopen(url, timeout=15) as r:  # noqa: S310 — 고정 호스트
                res = json.loads(r.read()).get("response") or {}
        except (OSError, ValueError):
            return _ERROR
        if res.get("status") == "OK":
            p = (res.get("result") or {}).get("point") or {}
            return float(p["y"]), float(p["x"])
        if res.get("status") == "ERROR":
            return _ERROR
    return None


def fill(keys: list[str], workers: int = 4) -> int:
    """다듬은 주소들을 브이월드에 물어 geo_point 에 쓴다. 쓴 줄 수"""
    if not keys or not settings.vworld_key:
        return 0
    with ThreadPoolExecutor(workers) as pool:
        points = list(pool.map(_vworld, keys))
    rows = [(k, p[0] if p else None, p[1] if p else None) for k, p in zip(keys, points) if p != _ERROR]
    if rows:
        with cursor() as cur:
            cur.executemany("INSERT INTO geo_point (address, lat, lng) VALUES (%s, %s, %s) "
                            "ON CONFLICT (address) DO UPDATE SET lat = EXCLUDED.lat, lng = EXCLUDED.lng, updated_at = now()", rows)
    return len(rows)


# ── 뒤에서 채우기 — 응답을 기다리게 하지 않는다. 스레드는 하나, 할 일이 없으면 끝난다 ──────────────────────
_pending: set[str] = set()
_lock = threading.Lock()
_worker: threading.Thread | None = None


def _enqueue(keys: list[str]) -> None:
    global _worker
    if not keys or not settings.vworld_key:
        return
    with _lock:
        _pending.update(keys)
        if _worker is None:
            _worker = threading.Thread(target=_drain, name="geo-fill", daemon=True)
            _worker.start()


def _drain() -> None:
    global _worker
    while True:
        with _lock:
            batch = [_pending.pop() for _ in range(min(len(_pending), 40))]
            if not batch:
                _worker = None
                return
        try:
            fill(batch)
        except Exception as e:  # noqa: BLE001 — DB 가 잠깐 끊겨도 스레드는 다음 묶음을 계속한다
            print(f"[geo] 좌표 채우기 실패({len(batch)}곳): {e}", flush=True)
