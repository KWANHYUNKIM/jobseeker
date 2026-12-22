#!/usr/bin/env python3
"""공고의 근무지(location)를 원본에서 다시 받아 채운다.

지역 필터를 붙이면서 드러난 것: 근무지 칸은 사이트마다 다른 이유로 비거나 엉뚱한
값이 들어와 있었다.

  wanted   — 검색 카드에서 근무지가 사라진 뒤 선택자가 그 자리의 경력 표기를
             긁고 있었다. location 칸에 "경력 3년 이상" 이 들어앉아 있었다.
  jobkorea — 일부 공고 레이아웃에서 위치 대신 공고 제목이 들어왔다
             ("[울산] 제조 시스템 개발자 모집" 이 근무지로 저장돼 있었다).

둘 다 회사 주소로 때우고 싶은 유혹이 있지만 그러면 안 된다. ㈜티맥스소프트의
"[TmaxsoftJapan] 일본법인근무" 공고는 회사가 성남에 있어도 근무지는 도쿄다.
회사 위치와 근무지는 다른 값이고, 필터가 대답해야 하는 건 근무지다. 그래서 여기서는
추정하지 않고 원본이 말하는 주소만 가져온다.

  wanted   — 공고 페이지(/wd/{id})의 JSON-LD(JobPosting.jobLocation.address.streetAddress)
             (상세 API /api/chaos/… 는 robots 가 막고 2026-12 부터 403 이다 — 403 을 '주소 없음'으로 굳히고 있었다)
  jobkorea — 공고 페이지의 JSON-LD(JobPosting.jobLocation.address.streetAddress)
  saramin  — 상세 view-ajax 의 근무지 위치 칸(data-address · 위경도). Referer 가 없으면 404 다.

지역(location)만 고치던 시절에는 번지까지 받아 놓고 '시도 시군구'로 접어 나머지를 버렸다. 지금은 같은 조회에서
근무지 칸 원문(work_address)·좌표(work_lat/lng)를 함께 남기고, 사람인 공고의 근무지에 번지가 없으면 그 회사의
기업정보 주소(company_address — robots 가 연 /zf_user/company-info/ 의 JSON-LD)를 남긴다. 회사 주소는
근무지가 아니므로(위 티맥스소프트 예) location 에는 쓰지 않고 따로 둔다 — 지도가 '회사 주소'로만 쓴다(DB 039).
근무지 칸은 비어 있지 않은 공고도 묻는다 — 회차마다 사이트당 WORKPLACE_PER_SITE 건, 최신 공고부터.

사용:
  python -m pipeline.backfill_location              # 근무지가 비었거나 깨진 것 + 근무지 칸 안 받은 것(사이트당 한도)
  python -m pipeline.backfill_location --refetch    # 캐시 무시하고 다시 조회
  python -m pipeline.backfill_location --site wanted
  python -m pipeline.backfill_location --per-site 3000   # 근무지 칸을 한 번에 더 많이(처음 채울 때)

캐시(screenshots/location_cache.json — 키→지역, workplace_cache.json — 키→근무지 칸·좌표·회사 주소)에
남겨 재실행이 싸다.
"""
from __future__ import annotations

import json
import re
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from html import unescape
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.paths import JD_VIEWER_DIR, ROOT_DIR, SCREENSHOTS_DIR  # noqa: E402

SCREENSHOTS = SCREENSHOTS_DIR
CACHE = SCREENSHOTS / "location_cache.json"
LEGACY_WANTED_CACHE = SCREENSHOTS / "wanted_location_cache.json"
ENRICHED = JD_VIEWER_DIR / "public" / "all_jobs_enriched.json"

WORKPLACE_CACHE = SCREENSHOTS / "workplace_cache.json"
WORKPLACE_PER_SITE = 300

UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/124.0 Safari/537.36"
WANTED_URL = "https://www.wanted.co.kr/wd/{pid}"
JOBKOREA_URL = "https://www.jobkorea.co.kr/Recruit/GI_Read/{rid}"
SARAMIN_AJAX = "https://www.saramin.co.kr/zf_user/jobs/relay/view-ajax"
SARAMIN_COMPANY = "https://www.saramin.co.kr/zf_user/company-info/view?csn={csn}"
INCRUIT_URL = "https://job.incruit.com/jobdb_info/jobpost.asp?job={no}"
SARAMIN_LOC = re.compile(r'jv_location"[^>]*?data-address="([^"]*)"[^>]*?data-latitude="([\d.]*)"[^>]*?data-longitude="([\d.]*)"')
SARAMIN_CSN = re.compile(r"company-info/view[^\"']*csn=([^\"'&]+)")
ORG_ADDRESS = re.compile(r'"address"\s*:\s*\{\s*"@type"\s*:\s*"PostalAddress"\s*,\s*"name"\s*:\s*"([^"]+)"')
POSTAL = re.compile(r"^\(\d{5}\)\s*")
# 번지까지 있는 주소인가 — '…로 12'·'…동 371'. 도로 이름에는 숫자가 들어간다('마곡중앍8로7길 5')
HOUSE_NUMBER = re.compile(r"(?:로|길)\s*\d|[가-힣](?:동|가|리)\s*\d")
# 시도 없이 시군구부터 적힌 국내 주소('서초구 사평대로 368') — 시도를 모르니 지역을 추정하지 않는다
NO_SIDO = re.compile(r"^[가-힣]+(?:시|군|구)\s")

# location 칸에 들어앉은 경력 표기를 골라내는 규칙. 이 꼴이면 지역이 아니라 경력이다.
CAREER_TEXT = re.compile(r"(경력|신입|무관|\d+\s*년)")

# 시도 17개. 뷰어의 lib/region.ts 와 같은 목록이다 — 여기서는 "국내 주소인가"를
# 가르는 데만 쓰고, 화면에 보일 접기는 뷰어가 한다.
SIDO = ("서울", "경기", "인천", "부산", "대구", "광주", "대전", "울산", "세종",
        "강원", "충북", "충남", "전북", "전남", "경북", "경남", "제주")
# JSON-LD 는 정식 명칭으로 온다("대한민국 서울특별시 강서구 …"). 약칭으로 접는다.
LONG_SIDO = {
    "서울특별시": "서울", "부산광역시": "부산", "대구광역시": "대구", "인천광역시": "인천",
    "광주광역시": "광주", "대전광역시": "대전", "울산광역시": "울산",
    "세종특별자치시": "세종", "경기도": "경기", "강원특별자치도": "강원", "강원도": "강원",
    "충청북도": "충북", "충청남도": "충남", "전라북도": "전북", "전북특별자치도": "전북",
    "전라남도": "전남", "경상북도": "경북", "경상남도": "경남",
    "제주특별자치도": "제주", "제주도": "제주",
}
DISTRICT = re.compile(r"^\s*([가-힣]+?(?:시|군|구))")
LD_SCRIPT = re.compile(r'<script[^>]+type="application/ld\+json"[^>]*>(.*?)</script>', re.S)
JOBKOREA_ID = re.compile(r"/GI_Read/(\d+)")


def looks_like_career(text: str) -> bool:
    return bool(CAREER_TEXT.search(text or ""))


def normalize_address(raw: str) -> str:
    """원본 주소 → "시도 시군구". 국내 주소가 아니면 "해외 <원문>" 으로 표시한다.

    해외를 별도 표기로 남기는 이유는, 도쿄·호치민 같은 도시 이름을 뷰어가 알아야
    할 이유가 없기 때문이다. 국내 시도로 접히지 않는다는 사실 자체가 정보다.
    """
    s = re.sub(r"\s+", " ", (raw or "").strip())
    if not s:
        return ""
    s = re.sub(r"^대한민국\s*", "", s)
    for long, short in LONG_SIDO.items():
        if s.startswith(long):
            s = short + s[len(long):]
            break
    for sido in SIDO:
        if s.startswith(sido):
            rest = s[len(sido):]
            m = DISTRICT.match(rest)
            return f"{sido} {m.group(1)}" if m else sido
    return f"해외 {s}"


_next_start: dict[str, float] = {}
_hosts_lock = threading.Lock()


def polite_get(url: str, data: bytes | None = None, headers: dict | None = None, encoding: str = "utf-8") -> str | None:
    """호스트마다 초당 한 번 시작(응답을 기다리는 동안은 잡지 않는다 — 느린 페이지가 간격을 늘리지 않게).
    내려간 공고(400·404·410)는 "" — 다시 물어도 같다. 못 받으면 None(다음에 다시)."""
    host = urllib.parse.urlsplit(url).netloc
    with _hosts_lock:
        start = max(time.monotonic(), _next_start.get(host, 0.0))
        _next_start[host] = start + 1.0
    time.sleep(max(0.0, start - time.monotonic()))
    try:
        req = urllib.request.Request(url, data=data, headers={"User-Agent": UA, "Accept-Language": "ko",
                                                              **(headers or {})})
        with urllib.request.urlopen(req, timeout=25) as resp:
            return resp.read().decode(encoding, "ignore")
    except urllib.error.HTTPError as e:
        return "" if e.code in (400, 404, 410) else None
    except Exception:
        return None


def ld_street(html: str) -> str:
    """공고 페이지 JSON-LD(JobPosting)의 근무지 주소 원문.

    화면 마크업(선택자)이 아니라 구조화 데이터를 보는 이유는, 애초에 이 칸이 빈
    원인이 선택자가 레이아웃에 따라 다른 요소를 잡았기 때문이다. JSON-LD 는
    사이트가 검색엔진에 내보내는 값이라 레이아웃과 무관하다.
    """
    for m in LD_SCRIPT.finditer(html):
        try:
            data = json.loads(m.group(1))
        except Exception:
            continue
        for node in (data if isinstance(data, list) else [data]):
            if not isinstance(node, dict) or node.get("@type") != "JobPosting":
                continue
            loc = node.get("jobLocation")
            for entry in (loc if isinstance(loc, list) else [loc]):
                if not isinstance(entry, dict):
                    continue
                addr = entry.get("address") or {}
                value = (addr.get("streetAddress") or addr.get("addressLocality") or "").strip()
                if value:
                    return value
    return ""


def clean_street(raw: str) -> str:
    return re.sub(r"\s+", " ", POSTAL.sub("", (raw or "").strip()))


def _found(street: str, lat: str = "", lng: str = "", company: str = "") -> dict:
    """한 번의 조회 결과 — location(지역, 기존 캐시)와 근무지 칸(workplace 캐시)을 같이 담는다"""
    street = clean_street(street)
    with_sido = street.startswith(SIDO) or street.startswith(tuple(LONG_SIDO))   # '서울특별시'도 '…시'로 끝난다
    location = "" if NO_SIDO.match(street) and not with_sido else normalize_address(street)
    return {"location": location, "addr": street,
            "lat": float(lat) if lat else None, "lng": float(lng) if lng else None, "company": clean_street(company)}


def fetch_page_ld(url: str) -> dict | None:
    """원티드·잡코리아 — 공고 페이지 JSON-LD. None = 조회 실패(다음에 재시도), addr "" = 주소 없는 공고."""
    html = polite_get(url)
    return None if html is None else _found(ld_street(html))


def fetch_wanted(pid: str) -> dict | None:
    return fetch_page_ld(WANTED_URL.format(pid=pid))


def fetch_jobkorea(rid: str) -> dict | None:
    return fetch_page_ld(JOBKOREA_URL.format(rid=rid))


def fetch_saramin(rec_idx: str) -> dict | None:
    """사람인 — 상세 view-ajax 의 근무지 위치 칸. 근무지에 번지가 없으면 그 회사의 기업정보 주소도."""
    html = polite_get(SARAMIN_AJAX, urllib.parse.urlencode({"rec_idx": rec_idx, "rec_seq": "0"}).encode(),
                      {"X-Requested-With": "XMLHttpRequest", "Referer": "https://www.saramin.co.kr/",
                       "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8"})
    if html is None:
        return None
    m = SARAMIN_LOC.search(html)
    street, lat, lng = (unescape(m.group(1)), m.group(2), m.group(3)) if m else ("", "", "")
    company = ""
    csn = SARAMIN_CSN.search(html)
    if csn and not HOUSE_NUMBER.search(street):
        page = polite_get(SARAMIN_COMPANY.format(csn=urllib.parse.quote(csn.group(1))))
        if page is None:
            return None
        hit = ORG_ADDRESS.search(page)
        company = unescape(hit.group(1)) if hit else ""
    return _found(street, lat, lng, company)


def incruit_address(html: str) -> str:
    """인크루트 공고 페이지의 '주소' 칸(JSON-LD 가 없다) — 태그를 줄바꿈으로 바꾸면 '주소' 다음 줄이 근무지"""
    lines = [ln.strip() for ln in unescape(re.sub(r"<[^>]+>", "\n", html)).splitlines() if ln.strip()]
    for i, ln in enumerate(lines[:-1]):
        if ln == "주소" and HOUSE_NUMBER.search(lines[i + 1]):
            return lines[i + 1]
    return ""


def fetch_boards(pid: str) -> dict | None:
    """국내 기타 보드 — 인크루트만(다른 보드는 근무지 칸이 구까지이거나 robots 가 상세를 막는다 — 캐치)."""
    html = polite_get(INCRUIT_URL.format(no=pid.rsplit(":", 1)[-1]), encoding="cp949")
    return None if html is None else _found(incruit_address(html))


def job_key(job: dict, site: str | None = None) -> tuple[str, str] | None:
    """(site, 캐시 키). 사이트마다 원본을 다시 찾아갈 수 있는 식별자가 다르다.

    크롤러 누적 폴더의 기록에는 site 칸이 없다 — 폴더 이름(site_of)으로 넘긴다. 예전에는 없으면 wanted 로
    보아서 잡코리아 누적 기록을 원티드 번호로 물었다.
    """
    site = job.get("site") or site or "wanted"
    if site == "wanted":
        pid = str(job.get("pid") or job.get("position_id") or "").strip()
        return ("wanted", pid) if pid else None
    if site == "jobkorea":
        m = JOBKOREA_ID.search(job.get("url") or "")
        return ("jobkorea", m.group(1)) if m else None
    if site == "saramin":
        rid = str(job.get("rec_idx") or job.get("pid") or "").strip()
        return ("saramin", rid) if rid else None
    if site == "boards":
        pid = str(job.get("pid") or "").strip()
        return ("boards", pid) if pid.startswith("incruit:") else None
    return None


def repair_location(job: dict) -> bool:
    """2026-12-17 잠깐 crawl_wanted 가 이 모듈의 조회 결과(dict)를 지역 칸에 그대로 넣었다 — 글자로 되돌리고
    그 안의 근무지 칸은 제자리로 옮긴다. 고쳤으면 True."""
    loc = job.get("location")
    if not isinstance(loc, dict):
        return False
    job["location"] = loc.get("location") or ""
    if loc.get("addr") and not job.get("work_address"):
        job.update(work_address=loc["addr"], work_lat=loc.get("lat"), work_lng=loc.get("lng"))
    return True


def needs_location(job: dict) -> bool:
    """근무지가 비었거나, 근무지가 아닌 값(경력·제목)이 들어앉았는가."""
    repair_location(job)
    loc = (job.get("location") or "").strip()
    if not loc or looks_like_career(loc):
        return True
    if loc.startswith(SIDO) or loc.startswith("해외"):
        return False
    return True  # 시도로 시작하지 않으면 근무지 표기가 아니다


FETCHERS = {"wanted": fetch_wanted, "jobkorea": fetch_jobkorea, "saramin": fetch_saramin, "boards": fetch_boards}


def load_workplace() -> dict[str, dict[str, dict]]:
    """사이트 → 키 → {addr, lat, lng, company}. addr "" = 원본에 근무지 칸이 없다(다시 안 묻는다)."""
    return json.loads(WORKPLACE_CACHE.read_text(encoding="utf-8")) if WORKPLACE_CACHE.exists() else {}


def save_workplace(workplace: dict[str, dict[str, dict]]) -> None:
    WORKPLACE_CACHE.write_text(json.dumps(workplace, ensure_ascii=False), encoding="utf-8")


def load_cache() -> dict[str, dict[str, str]]:
    cache: dict[str, dict[str, str]] = {site: {} for site in FETCHERS}
    if CACHE.exists():
        cache.update(json.loads(CACHE.read_text(encoding="utf-8")))
    elif LEGACY_WANTED_CACHE.exists():
        # 이전 wanted 전용 캐시를 그대로 이어받는다(3천 건을 다시 조회할 이유가 없다).
        cache["wanted"] = json.loads(LEGACY_WANTED_CACHE.read_text(encoding="utf-8"))
    cache.setdefault("wanted", {})
    cache.setdefault("jobkorea", {})
    return cache


def save_cache(cache: dict[str, dict[str, str]]) -> None:
    CACHE.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")


def sync_db(workplace: dict[str, dict[str, dict]]) -> int:
    """받은 근무지 칸을 정본 DB 에도 바로 쓴다(store.db.upsert.set_workplace) — 회차 밖에서 돌려도 지도가 맞춰진다.
    회차 안에서는 통합 적재(store.ingest.crawl)가 같은 값을 또 쓴다. DB 에 못 붙으면 0 — 보수는 그대로 끝난다."""
    try:
        from store.db.conn import cursor
        from store.db.upsert import set_workplace
        n = 0
        with cursor() as cur:
            for site, rows in workplace.items():
                for pid, w in rows.items():
                    if not (w.get("addr") or w.get("company")):
                        continue
                    cur.execute("SELECT id FROM job WHERE site::text = %s AND pid = %s", (site, pid))
                    hit = cur.fetchone()
                    if hit:
                        set_workplace(cur, hit["id"], {"work_address": w.get("addr"), "work_lat": w.get("lat"),
                                                       "work_lng": w.get("lng"), "company_address": w.get("company")})
                        n += 1
        return n
    except Exception as e:  # noqa: BLE001 — DB 는 부가 쓰기다, 누적 파일은 이미 고쳤다
        print(f"[!] 근무지 칸 DB 쓰기 건너뜀({type(e).__name__})", flush=True)
        return 0


def site_of(path: Path) -> str | None:
    """누적 폴더 '<사이트>_<키워드>/jobs.json' 의 사이트. 스냅샷·뷰어 산출물은 기록에 site 가 있다."""
    head = path.parent.name.split("_", 1)[0]
    return head if head in FETCHERS else None


def open_keys() -> set[tuple[str, str]]:
    """모집중 공고 (site, pid) — 먼저 묻는다. DB 에 못 붙으면 빈 집합(파일의 최신 순서대로)."""
    try:
        from store.db.conn import cursor
        with cursor(autocommit=True) as cur:
            cur.execute("SELECT j.site::text AS site, j.pid FROM job j JOIN job_state s ON s.job_id = j.id "
                        "WHERE s.status = 'active' AND j.site::text = ANY(%s)", (list(FETCHERS),))
            return {(r["site"], str(r["pid"])) for r in cur.fetchall()}
    except Exception as e:  # noqa: BLE001 — 순서만 못 정할 뿐 보수는 계속한다
        print(f"[!] 모집중 목록을 못 읽었다({type(e).__name__}) — 파일의 최신 순서로 묻는다", flush=True)
        return set()


def cumulative() -> list[Path]:
    """근무지를 받아 올 수 있는 사이트의 누적 폴더(크롤러가 쓰는 원본)."""
    return [p for site in FETCHERS for p in sorted(SCREENSHOTS.glob(f"{site}_*/jobs.json"))]


def targets() -> list[Path]:
    """누적 폴더 → 스냅샷 → 뷰어 산출물. 앞을 안 고치면 다음 재빌드가 되돌린다."""
    out = cumulative()
    latest = SCREENSHOTS / "all_개발자_latest"
    for name in ("all_jobs.json", "all_jobs_closed.json"):
        if (latest / name).exists():
            out.append(latest / name)
    if ENRICHED.exists():
        out.append(ENRICHED)
    return out


def patch_records(records: list[dict], cache: dict[str, dict[str, str]],
                  workplace: dict[str, dict[str, dict]] | None = None, site: str | None = None) -> int:
    n = 0
    for j in records:
        n += repair_location(j)
        key = job_key(j, site)
        if not key:
            continue
        site, kid = key
        loc = (j.get("location") or "").strip()
        # wanted 는 경력 표기가 location 칸에 실려 왔다 — 있어야 할 자리로 옮긴다.
        if site == "wanted" and looks_like_career(loc):
            if not (j.get("career") or "").strip():
                j["career"] = loc
            j["location"] = ""
            n += 1
        found = cache.get(site, {}).get(kid)
        if found and j.get("location") != found:
            j["location"] = found
            n += 1
        w = (workplace or {}).get(site, {}).get(kid) or {}
        for field, value in (("work_address", w.get("addr") or None), ("work_lat", w.get("lat")),
                             ("work_lng", w.get("lng")), ("company_address", w.get("company") or None)):
            if value is not None and j.get(field) != value:
                j[field] = value
                n += 1
    return n


def main() -> None:
    argv = sys.argv[1:]
    refetch = "--refetch" in argv
    only = None
    if "--site" in argv:
        only = argv[argv.index("--site") + 1]

    per_site = int(argv[argv.index("--per-site") + 1]) if "--per-site" in argv else WORKPLACE_PER_SITE

    cache = {} if refetch else load_cache()
    if refetch:
        cache = {site: {} for site in FETCHERS}
    workplace = {} if refetch else load_workplace()

    # 대상은 누적 폴더(크롤 원본)에서 고른다. 크롤 사이클은 이걸 aggregate **전에** 돌려
    # (crawl_all.fix_locations) 고친 값이 그 회차의 정본 DB 적재에 바로 실린다 — 예전에는
    # 뷰어 산출물(enriched)에서 골라 고쳤고, 그 파일은 곧바로 DB 내보내기가 덮어썼다.
    # 근무지 칸은 비어 있지 않은 공고도 묻는다. 사이트당 per_site 건 — 모집중 먼저, 그다음은 누적 폴더의 뒤쪽(최신)부터.
    jobs = [(site_of(path), j) for path in cumulative() for j in json.loads(path.read_text(encoding="utf-8"))]
    loc_need: set[tuple[str, str]] = set()
    need: dict[str, list[tuple[str, str]]] = {}          # 사이트 → 물을 키(최신 순서)
    seen: set[tuple[str, str]] = set()
    for folder_site, j in reversed(jobs):
        key = job_key(j, folder_site)
        if not key or key in seen:
            continue
        seen.add(key)
        site, kid = key
        if only and site != only:
            continue
        lacks_location = needs_location(j) and kid not in cache.get(site, {})
        if lacks_location:
            loc_need.add(key)
        if lacks_location or kid not in workplace.get(site, {}):
            need.setdefault(site, []).append(key)
    active = open_keys()
    queues = [sorted(keys, key=lambda k: k not in active)[:per_site] for keys in need.values()]  # 안정 정렬
    # 사이트를 번갈아 세운다 — 호스트마다 초당 한 번이라, 한 사이트만 줄지어 있으면 스레드가 다 그 호스트에서 기다린다
    todo = [q[i] for i in range(max(map(len, queues), default=0)) for q in queues if i < len(q)]

    by_site: dict[str, int] = {}
    for site, _ in todo:
        by_site[site] = by_site.get(site, 0) + 1
    print(f"[*] 근무지 조회 대상 {len(todo):,}건 {by_site or ''} — 남은 것 {sum(map(len, need.values())):,}"
          f"(지역 빈 것 {len(loc_need):,}), 사이트당 {per_site:,}·모집중 먼저", flush=True)

    lock = threading.Lock()
    done = 0

    def work(key: tuple[str, str]) -> None:
        nonlocal done
        site, kid = key
        res = FETCHERS[site](kid)
        with lock:
            done += 1
            if res is not None:
                # 예전 원티드 API 가 403 을 '주소 없음'("")으로 굳혀 둔 것도 여기서 바로잡힌다
                if key in loc_need or (res["location"] and cache.get(site, {}).get(kid) == ""):
                    cache.setdefault(site, {})[kid] = res["location"]
                workplace.setdefault(site, {})[kid] = {k: res[k] for k in ("addr", "lat", "lng", "company")}
            if done % 50 == 0:
                print(f"    {done:,}/{len(todo):,} 조회", flush=True)
                save_cache(cache)
                save_workplace(workplace)

    if todo:
        # 호스트마다 초당 한 번 시작(polite_get) — 응답이 2~3초 걸려도 그 간격을 지킬 만큼만 겠친다
        with ThreadPoolExecutor(max_workers=len(FETCHERS) * 4) as pool:
            list(pool.map(work, todo))
    save_cache(cache)
    save_workplace(workplace)
    print(f"[*] 근무지 칸 DB 반영 {sync_db(workplace):,}건", flush=True)

    for site in FETCHERS:
        vals = cache.get(site, {})
        filled = sum(1 for v in vals.values() if v)
        places = workplace.get(site, {})
        street = sum(1 for v in places.values() if HOUSE_NUMBER.search(v.get("addr") or ""))
        company = sum(1 for v in places.values() if v.get("company"))
        print(f"[*] {site}: 지역 확보 {filled:,} / 주소 없음 {len(vals) - filled:,} · 근무지 칸 확인 {len(places):,}"
              f"(번지까지 {street:,}, 회사 주소 {company:,})", flush=True)

    for path in targets():
        records = json.loads(path.read_text(encoding="utf-8"))
        n = patch_records(records, cache, workplace, site_of(path))
        if n:
            # 임시 파일에 쓰고 바꿔치기 — 도중에 죽어도 누적본이 반쯤 쓰인 채 남지 않는다.
            tmp = path.with_suffix(path.suffix + ".tmp")
            tmp.write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")
            tmp.replace(path)
        print(f"    {path.relative_to(ROOT_DIR)} — {n:,}건 반영", flush=True)


if __name__ == "__main__":
    main()
