"""공고 목록·상세 — 질의 파라미터를 SQL 파라미터로, 행을 응답으로."""
from __future__ import annotations

import hashlib
import re
from array import array

from app.core.exceptions import BadRequest, NotFound
from app.features.jobs import repository
from app.features.jobs.constants import (
    COMPANY_SIZES, HEAVY_FIELDS, JOB_SITES, MAX_QUERY_CHARS, REGION_OPTIONS, SEMANTIC_HITS,
    SEMANTIC_HITS_READING,
)
from app.features.jobs.mapping import row_to_job
from app.features.jobs.schemas import JobsQuery
from app.features.search import service as search_service
from app.utils.cache import cached
from app.utils.text import js_trim, like_pattern, split_multi


def to_job(r: dict) -> dict:
    job = row_to_job(r, 0)
    # 목록 화면이 브라우저에서 계산하던 값들을 실어 보낸다(본문 없이 그릴 수 있게).
    job["roles"] = list(r["f_roles"] or [])
    job["place"] = {"region": r["f_region"], "district": r["f_district"]}
    if r["f_company_size"]:
        job["company_size"] = r["f_company_size"]
    return job


def _slim(job: dict) -> dict:
    for k in HEAVY_FIELDS:
        job.pop(k, None)
    return job


def _counts(rows: list[dict], axis: str) -> list[dict]:
    items = [{"name": r["name"], "count": r["n"]} for r in rows if r["axis"] == axis]
    return sorted(items, key=lambda x: (-x["count"], x["name"]))


def list_jobs(q: JobsQuery) -> dict:
    return cached(("jobs", *q.cache_key()), lambda: _list_jobs(q))


def list_jobs_ordered(q: JobsQuery, order_ids: list[int]) -> dict:
    """맞춤순(features/fit). 검색어가 있으면 검색 순서가 이긴다.

    사람마다 순서가 달라서 예전엔 캐시하지 않았다 — 그래서 로그인한 사람은 칩·쪽을 누를 때마다 전부
    다시 계산했다. 결과는 (순서, 질의)만으로 정해지므로 순서 자체의 지문을 키에 넣는다: 순서가 같으면
    같은 답(누구의 순서인지는 키에도 값에도 없다), 이력서를 고쳐 순서가 바뀌면 지문이 달라져 새로 센다.
    """
    fp = hashlib.blake2b(array("q", order_ids).tobytes(), digest_size=16).hexdigest()
    return cached(("jobs-fit", fp, *q.cache_key()), lambda: _list_jobs(q, order_ids))


def _params(q: JobsQuery) -> dict:
    query = js_trim(q.q)[:MAX_QUERY_CHARS].lower()
    regions = split_multi(q.region)
    return {
        "sites": split_multi(q.site), "careers": split_multi(q.career), "roles": split_multi(q.role),
        "regions": regions, "districts": split_multi(q.district), "sizes": split_multi(q.size),
        "stacks": [s.lower() for s in split_multi(q.stack)],
        "q": query, "q_like": like_pattern(query),
        "closed": q.closed, "unverified_hide": q.unverified == "hide",
        "reading_only": q.reading == "only",
        # 시군구 칩은 지역을 딱 하나 골랐을 때만 뜻이 있다(Sidebar 와 같은 규칙).
        "one_region": regions[0] if len(regions) == 1 else None,
        "sem": False, "sem_ids": [],
        "limit": q.limit, "offset": (q.page - 1) * q.limit,
    }


def _list_jobs(q: JobsQuery, order_ids: list[int] | None = None) -> dict:
    params = _params(q)
    query = params["q"]
    engines = None
    if q.semantic and query:
        # 의미 검색은 관련도 순서가 결과의 핵심이다. 후보를 먼저 뽑고 그 안에서 모든 축을 건다.
        hits = search_service.search(js_trim(q.q)[:MAX_QUERY_CHARS],
                                     limit=SEMANTIC_HITS_READING if q.reading == "only" else SEMANTIC_HITS,
                                     include_closed=q.closed != "hide")
        params.update(sem=True, sem_ids=[int(h["id"]) for h in hits["results"]])
        engines = hits["engines"]
    elif order_ids and not query:
        # 맞춤순: 모집중 공고 전부를 순서대로 넘긴다(빠지는 공고 없음 — 순서만 바뀐다)
        params.update(sem=True, sem_ids=order_ids)

    facet_rows, ids, rows, present, readings = repository.list_page(params)

    total = next((r["n"] for r in facet_rows if r["axis"] == "total"), 0)
    region_count = {r["name"]: r["n"] for r in facet_rows if r["axis"] == "regions"}
    size_count = {r["name"]: r["n"] for r in facet_rows if r["axis"] == "sizes"}
    present_regions = set(present["regions"] or [])
    present_sizes = set(present["sizes"] or [])

    return {
        "total": total,                       # 필터를 건 결과 건수
        "all_total": present["all_total"],    # 전체 공고 수(모집중+마감, 중복 제외)
        "page": q.page,
        "limit": q.limit,
        "items": [{**_slim(to_job(rows[i])), "reading": readings.get(i)} for i in ids if i in rows],
        "engines": engines,
        "facets": {
            "siteCount": {r["name"]: r["n"] for r in facet_rows if r["axis"] == "sites"},
            "careerCount": {r["name"]: r["n"] for r in facet_rows if r["axis"] == "careers"},
            "regions": [{"name": n, "count": region_count.get(n, 0)}
                        for n in REGION_OPTIONS if n in present_regions],
            "districts": _counts(facet_rows, "districts"),
            "sizes": [{"name": n, "count": size_count.get(n, 0)}
                      for n in COMPANY_SIZES if n in present_sizes],
            "roles": _counts(facet_rows, "roles"),
            "stacks": _counts(facet_rows, "stacks"),
            # '직무 풀이만'을 켜면 나올 건수(현재 조건 안). 의미 검색 중에는 켜는 순간 후보를 더 넓게
            # 뽑으므로(SEMANTIC_HITS_READING) 지금 후보로 센 수는 틀린 약속이 된다 — 숫자 없이(None) 보낸다.
            "readingCount": (None if params["sem"] and q.semantic and q.reading != "only"
                             else next((r["n"] for r in facet_rows if r["axis"] == "reading"), 0)),
        },
    }


def split_key(key: str) -> tuple[str, str]:
    """뷰어 주소의 `/jobs/<사이트>-<번호>`. ats 의 번호에는 쌍점이 들어간다."""
    site, sep, pid = key.partition("-")
    if not sep or not pid:
        raise BadRequest("key 는 <사이트>-<번호>")
    return site, pid


def get_job(key: str) -> dict:
    site, pid = split_key(key)
    # 없는 사이트는 DB 에 묻지 않는다. 없는 공고(None)는 캐시에 담지 않는다 — 아무 키나 찍어
    # 캐시를 채워 쓸모 있는 항목을 밀어내지 못하게(AppSec SEC-09). 응답에 key 를 되싣지 않는다.
    if site not in JOB_SITES:
        raise NotFound("공고를 찾지 못했습니다")
    r = cached(("job", site, pid), lambda: repository.find_by_key(site, pid), keep=bool)
    if not r:
        raise NotFound("공고를 찾지 못했습니다")
    return to_job(r)


def lookup(url: str) -> dict:
    r = repository.find_key_by_url(url)
    if not r:
        raise NotFound("없는 공고")
    return {"key": f"{r['site']}-{r['pid']}", "site": r["site"], "pid": r["pid"]}


def fingerprint() -> str:
    """전량이 바뀌었는지의 지문 — /api/jobs/all 의 ETag."""
    return repository.fingerprint()


def all_jobs() -> list[dict]:
    """공고 전량(본문 포함·중복 제외·최신순) — all_jobs_enriched.json 과 같은 모양."""
    return [row_to_job(r, i) for i, r in enumerate(repository.all_rows(), start=1)]


# ── 채용 지도 — 목록과 같은 조건의 공고 **전부**를 회사별로 묶어 지도에 찍는다 ─────────────────
_ROAD = re.compile(r"(?:로|길|대로)\s*\d+(?:-\d+)?(?:\s|,|$)")
# 사이트 화면의 버튼 글자가 근무지 칸에 같이 긁힌다 — '…사옥\n지도보기·\n주소복사'. 주소를 좌표로 바꿀 때 방해가 된다
_UI_JUNK = re.compile(r"\s*(?:지도보기|주소복사|지도 보기|주소 복사)[·\s]*")
MAP_MAX_JOBS = 20000  # 전국 모집중 전부(약 1만 6천)가 들어간다 — 0.3초 안팎


def map_points(q: JobsQuery) -> dict:
    """회사 하나 = 점 하나. 주소는 먼저 공고 쪽 — 원본의 근무지 칸(job.work_address, 근무지 보수가 받은 번지·좌표),
    근무지 칸 글의 도로명, 본문에 적힌 주소(정규식 → LLM 이 같은 회사 공고에서 찾아 검증한 것, geo.addr_llm) —
    그다음 회사 쪽 — 회사 사실(원티드·국민연금), 원본의 기업정보 주소(job.company_address), LLM 이 장소 검색에서 고른
    곳. 모두 번지가 있고 공고의 시군구와 맞을 때만(geo.service.usable). basis 가 'job' 이면 공고에서 온 주소라
    뷰어(JobMapPage.officeOf)가 근무지로 그대로 쓴다. 좌표는 원본이 준 것(사람인) → geo_point(브이월드) 순."""
    from app.features.geo.service import lookup
    ck = q.cache_key()
    # 쪽·limit 는 지도와 상관없다. 만드는 데 1초 가까이(본문 주소 정규식) 걸려 TTL 이 지나도 묵은 값을 바로 주고 뒤에서 새로 만든다
    data = cached(("jobs-map", *ck[:-3], ck[-1]), lambda: _map_points(q), stale=True)
    # 좌표는 캐시 밖에서 붙인다 — 뒤에서 채운 좌표가 캐시가 끝날 때까지 기다리지 않고 다음 요청부터 나간다
    pts = lookup([c["addr"] for c in data["companies"] if c["addr"] and not c["wat"]])
    return {**data, "companies": [{k: v for k, v in c.items() if k != "wat"} |
                                   {"at": c["wat"] or (list(pts[c["addr"]]) if c["addr"] in pts else None)}
                                   for c in data["companies"]]}


def _map_points(q: JobsQuery) -> dict:
    from app.features.company_facts.service import co_norm
    from app.features.geo.service import usable
    params = _params(q)
    rows = repository.map_rows(params, MAP_MAX_JOBS)
    groups: dict[str, dict] = {}
    for r in rows:
        key = co_norm(r["company"]) or r["company"]
        g = groups.get(key)
        if g is None:
            g = groups[key] = {"company": r["company"], "region": r["region"], "district": r["district"],
                               "road": "", "n": 0, "jobs": [], "ck": key, "size": None}
        g["n"] += 1
        g["size"] = g["size"] or r["size"]  # 대기업·중견기업·중소기업 — 지도가 규모별로 모양을 달리 그린다
        if len(g["jobs"]) < 3:
            # 키만 싣는다 — 제목까지 실으면 전국 응답이 gzip 430 KB → 290 KB 로 줄지 않는다(제목은 회사를 누른 뒤 목록이 받는다)
            g["jobs"].append(f"{r['site']}-{r['pid']}")
        loc = _UI_JUNK.sub(" ", (r["location"] or "").split("|")[0]).strip()
        if not g["road"] and _ROAD.search(loc) and not re.search(r"재택|원격|remote", loc, re.I):
            g["road"] = loc
        body = r.get("body_addr")
        if not g["road"] and not g.get("body") and body and (not g["district"] or g["district"].split()[0] in body):
            g["body"] = body
        if not g.get("work") and (w := usable(r["work_address"], r["region"], r["district"])):
            g["work"] = (w, [r["work_lat"], r["work_lng"]] if r["work_lat"] is not None else None)
        if not g.get("company_page"):
            g["company_page"] = usable(r["company_address"], r["region"], r["district"])
    facts = repository.company_facts_brief(list({g["ck"] for g in groups.values()} |
                                                {re.sub(r"\([^)]*\)|\[[^\]]*\]", "", g["ck"]) for g in groups.values()}))
    found = repository.company_addrs([g["ck"] for g in groups.values()])
    out = []
    for g in groups.values():
        f = facts.get(g["ck"]) or facts.get(re.sub(r"\([^)]*\)|\[[^\]]*\]", "", g["ck"]))
        llm = found.get(g["ck"]) or {}
        addr, wat = g.get("work") or ("", None)
        addr = addr or g["road"] or g.get("body", "") or (llm["address"] if llm.get("source") in ("jd", "rag") else "")
        basis = "job" if addr else ""
        if not addr and f and f.get("address"):
            a = f["address"].split(",")[0].strip()
            if _ROAD.search(a) and (not g["district"] or g["district"] in a):
                addr, basis = a, "company"
        if not addr and g.get("company_page"):
            addr, basis = g["company_page"], "company"
        if not addr and llm.get("source") in ("kakao", "vworld"):
            addr, basis = llm["address"], "company"
        pay = f.get("wanted_avg_pay") or f.get("nps_annual_est") if f else None
        out.append({"company": g["company"], "region": g["region"], "district": g["district"], "n": g["n"],
                    "jobs": g["jobs"], "addr": addr, "basis": basis, "pay": pay, "size": g["size"], "wat": wat})
    out.sort(key=lambda x: -x["n"])
    return {"total": len(rows), "truncated": len(rows) >= MAP_MAX_JOBS, "companies": out}
