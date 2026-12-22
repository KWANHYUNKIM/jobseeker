"""상세 주소 없이 지도에 찍히는 회사의 근무지를 찾고, 찾은 주소를 믿을지 스스로 배운다 — `python -m app.features.geo.addr_llm`.

공고 원본의 근무지 칸(번지·좌표)과 기업정보 주소는 크롤 쪽 근무지 보수(catch_capture pipeline.backfill_location →
job.work_address·company_address, migrations/039)가 받고 지도가 그것을 먼저 쓴다. 여기는 그래도 빈 회사만 다룬다.

1) RAG(source='rag'): 같은 회사의 공고를 마감된 것·다른 사이트 것까지 DB 에서 모아 주소 단서가 있는 구절로 자르고(retrieve),
   bge-m3 임베딩으로 '근무지 주소' 질의와 가까운 구절 RAG_TOP 개를 골라 로컬 LLM(qwen3)이 그 구절에서만 주소를 옮겨 적는다
   (generate). 근거 구절이 원문에 그대로 있고 번지가 그 구절에 있고 공고의 시군구가 주소에 있어야 한다(`accept`).
2) 장소 검색(source='kakao' → 'vworld'): 회사명이 같고 공고의 시군구(없으면 시도)에 있는 등록 장소만 후보로 두고
   (`candidates`), LLM 이 업종·공고 제목·근무지 단서로 고른다. 지도에는 '회사 주소'로 보인다.
3) 머신러닝(geo.addr_model): `--learn N` 이 근무지 칸이 있는 회사(정답) N 곳에 1·2 를 정답을 보지 않고 돌려 맞았는지(NEAR_M
   안) 라벨을 쌓고 다시 학습한다. 검증을 통과한 모델이 있으면 문턱을 못 넘는 후보는 쓰지 않고, 쓴 것엔 신뢰도를 남긴다.
좌표가 있을 때만(카카오는 장소 좌표, 나머지는 브이월드 Geocoder) company_addr(migrations/038)에 둔다. 못 찾은 회사도 읽은
공고와 함께 남겨 새 공고가 생길 때만 다시 묻는다(`--retry` 는 못 찾은 회사를 전부 다시). 여러 번 돌려도 된다.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import re
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from app.core.config import settings
from app.db.session import cursor, fetch_all
from app.features.geo import addr_model
from app.features.geo.service import HOUSE, fill, flat, in_area, key, usable
from app.features.resume_review import llm
from app.features.search.embedding import embed_texts

ABROAD = "해외·원격"
# 주소가 있을 만한 곳 — 머리말 낱말이거나 '…로 12'·'…동 371' 처럼 이름 뒤에 번지가 붙은 자리
_HINT = re.compile(r"주소|근무\s*지|근무\s*장소|소재지|위치|본사|사옥|오시는|(?:로|길)\s*\d|[가-힣](?:동|가|리)\s*\d")
_KEYWORD = re.compile(r"주소|근무\s*지|소재지|위치|본사|사옥|오시는")
_ROAD = re.compile(r"(?:로|길)\s*\d")
_NUM = re.compile(r"\d+(?:-\d+)?")
# 회사명 비교에서 떼는 것 — 법인 표기·괄호(지점 이름 등)·채용 페이지 꼬리말·띄어쓰기·문장부호
_CORP = re.compile(r"\(주\)|㈜|주식회사|\(유\)|유한회사|사단법인|재단법인|\([^)]*\)|\[[^\]]*\]|careers?|[\s.,·&\-]", re.I)
# 같은 이름이라도 사무실이 아닌 등록 장소 — 버스정류장 '엔씨소프트'·회사 안 어린이집·은행 출장소
_NOT_OFFICE = re.compile(r"도로시설|진출입|교통시설|정류장|주차장|어린이집|보육시설|은행")
_CAT_OFFICE = re.compile(r"^회사|소프트웨어|정보|연구|개발|컨설팅|서비스업")
_CAT_BAD = re.compile(r"판매|제조|도매|소매|음식|창고|숙박|미용|주점|카페")
_AREAS = {"서울", "경기", "인천", "부산", "대구", "광주", "대전", "울산", "세종", "강원", "충북", "충남", "전북", "전남", "경북", "경남", "제주"}
QUERY = "회사 근무지 주소 위치 오시는 길 사무실 소재지"
WINDOW, MAX_CHARS, BATCH, MAX_CANDIDATES = 160, 3000, 24, 8
RAG_DOCS, RAG_PASSAGES, RAG_TOP, NEAR_M = 30, 80, 6, 300

SYSTEM_JD = """너는 한국 채용공고 글에서 근무지 주소를 옮겨 적는다. 글에 실제로 적힌 주소만 쓰고, 없으면 findings 를 빈 배열로 둔다.
- address: 주소 한 줄. '시도 시군구 도로명 건물번호' 또는 '시도 시군구 동 지번'. 층·호수·건물 이름·괄호는 뺀다.
- 글에서 시도·시군구가 빠지거나 잘렸으면 '공고 지역'으로만 채운다. 도로명·동·번지 숫자는 글에 있는 그대로 쓴다.
- quote: 그 주소가 적힌 글 구절을 한 글자도 고치지 않고 그대로(20~60자).
- 근무지와 본사가 다르면 근무지. 면접 장소·고객사·지점 목록·역 이름·우편번호는 주소가 아니다."""

SCHEMA_JD = {"type": "object", "required": ["findings"], "properties": {"findings": {
    "type": "array", "maxItems": 1, "items": {"type": "object", "required": ["address", "quote"],
                                              "properties": {"address": {"type": "string"}, "quote": {"type": "string"}}}}}}

SYSTEM_PICK = """너는 채용공고 회사의 근무지를 사업장 등록 목록에서 고른다. 후보는 모두 그 회사 이름으로 등록된 장소다.
- 공고 제목·근무지 단서(지역·건물·캠퍼스·연구소 이름)와 맞는 곳을 고른다. 단서가 없으면 그 직무가 일할 본사·연구소·사무실.
- 판매점·창고·저장소·카페·공장 부속시설보다 사무실·연구소. 업종이 이 회사·직무와 맞지 않으면(동명의 다른 회사,
  IT 회사인데 화학·사료 제조업 등) 후보가 하나뿐이어도 고르지 않는다.
- 확신이 없으면 pick 을 -1 로 둔다. findings 에 {"pick": 후보 번호, "why": 짧은 이유} 하나."""

SCHEMA_PICK = {"type": "object", "required": ["findings"], "properties": {"findings": {
    "type": "array", "maxItems": 1, "items": {"type": "object", "required": ["pick", "why"],
                                              "properties": {"pick": {"type": "integer"}, "why": {"type": "string"}}}}}}


def core(name: str) -> str:
    return _CORP.sub("", name or "").lower()


def snippets(texts: list[str]) -> list[str]:
    """글마다 주소 단서 앞뒤만 — 모델에 넣는 글을 MAX_CHARS 안으로"""
    out: list[str] = []
    total = 0
    for t in texts:
        t = " ".join((t or "").split())
        spans: list[list[int]] = []
        for m in _HINT.finditer(t):
            a, b = max(0, m.start() - WINDOW), min(len(t), m.end() + WINDOW)
            if spans and a <= spans[-1][1]:
                spans[-1][1] = b
            else:
                spans.append([a, b])
        for a, b in spans:
            s = t[a:b]
            if s in out:
                continue
            out.append(s)
            total += len(s)
            if total >= MAX_CHARS:
                return out
    return out


def accept(address: str, quote: str, source: str, district: str | None, region: str = "") -> bool:
    """모델 답을 믿어도 되나 — 구절이 원문에 있고, 번지 숫자가 구절에 있고, 공고의 시군구가 주소에 있다.
    시군구를 모르는 공고는 시도라도 맞아야 한다 — 같은 회사 다른 공고의 판교 사무실을 세종 공장 공고에 주었다(77km, 3차 학습)."""
    q, a = flat(quote), flat(address)
    if not q or q not in flat(source) or not HOUSE.search(address):
        return False
    if any(n not in q for n in _NUM.findall(a)):
        return False
    if district:
        return flat(district.split()[0]) in a
    return region not in _AREAS or in_area(address, region, None)


def _same_company(title: str, category: str, want: set[str]) -> bool:
    """이름이 같거나, 카카오가 '회사'로 분류한 장소면 이름 뒤에 '본사'·'연구소' 등이 붙어도 같은 회사"""
    t = core(title)
    return t in want or (category.startswith("회사") and any(t.startswith(w) for w in want))


def candidates(company: str, region: str, district: str | None, places: list[dict]) -> list[dict]:
    """장소 검색 결과({title, category, address, at})에서 그 회사의 사무실일 수 있는 곳만 — 주소가 같으면 하나로"""
    want = {core(n) for n in re.split(r"\s*\|\s*", company)} - {""}
    out: dict[str, dict] = {}
    for p in places:
        addr, title, cat = p["address"], p["title"], p["category"]
        if (_same_company(title, cat, want) and not _NOT_OFFICE.search(cat + title) and HOUSE.search(addr)
                and in_area(addr, region, district) and addr not in out):
            out[addr] = p
    return list(out.values())[:MAX_CANDIDATES]


def _kakao_places(query: str) -> list[dict] | None:
    """카카오 로컬 키워드 검색(키가 있을 때만). 묻지 못했으면 None"""
    req = urllib.request.Request("https://dapi.kakao.com/v2/local/search/keyword.json?size=15&query=" + urllib.parse.quote(query),
                                 headers={"Authorization": "KakaoAK " + settings.kakao_rest_key})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:  # noqa: S310 — 고정 호스트
            docs = json.loads(r.read()).get("documents") or []
    except (OSError, ValueError):
        return None
    return [{"title": d.get("place_name") or "", "category": d.get("category_name") or "",
             "address": " ".join((d.get("road_address_name") or d.get("address_name") or "").split()),
             "at": (float(d["y"]), float(d["x"])) if d.get("x") and d.get("y") else None} for d in docs]


def _vworld_places(query: str) -> list[dict] | None:
    """브이월드 장소 검색. 묻지 못했으면 None"""
    url = ("https://api.vworld.kr/req/search?service=search&request=search&version=2.0&format=json&size=30&type=place"
           f"&query={urllib.parse.quote(query)}&key={urllib.parse.quote(settings.vworld_key)}"
           f"&domain={urllib.parse.quote(settings.vworld_domain)}")
    try:
        with urllib.request.urlopen(url, timeout=15) as r:  # noqa: S310 — 고정 호스트
            res = json.loads(r.read()).get("response") or {}
    except (OSError, ValueError):
        return None
    if res.get("status") == "ERROR":
        return None
    return [{"title": p.get("title") or "", "category": p.get("category") or "",
             "address": " ".join(((p.get("address") or {}).get("road") or (p.get("address") or {}).get("parcel") or "").split()),
             "at": None} for p in (res.get("result") or {}).get("items") or []]


def _place_candidates(c: dict) -> tuple[str, list[dict]] | str:
    """(출처, 후보) — 카카오(키가 있을 때, '회사명 시군구') 먼저, 후보가 없으면 브이월드. 검색 실패면 'error'"""
    names = {_CORP.sub(" ", n).strip() or n for n in re.split(r"\s*\|\s*", c["company"]) if core(n)}
    area = c["district"] or (c["region"] if c["region"] in _AREAS else "")
    searches = ([("kakao", _kakao_places, f"{n} {area}".strip()) for n in names] if settings.kakao_rest_key else []) \
        + [("vworld", _vworld_places, n) for n in names]
    for src in dict.fromkeys(s for s, _, _ in searches):
        places: list[dict] = []
        for s, search, query in searches:
            if s != src:
                continue
            got = search(query)
            if got is None:
                return "error"
            places += got
        if cands := candidates(c["company"], c["region"], c["district"], places):
            return src, cands
    return "", []


def _company_docs(c: dict) -> list[tuple[str, str]]:
    """RAG 의 검색 대상 — 같은 회사 공고 전부(마감·다른 사이트 포함, 최근 RAG_DOCS 건). (공고 키, 근무지 칸 + 본문)"""
    rows = fetch_all("SELECT j.site::text || '-' || j.pid AS k, j.location_text, j.full_jd FROM job j "
                     "JOIN company co ON co.id = j.company_id WHERE co.display_name = %s ORDER BY j.id DESC LIMIT %s",
                     (c["company"], RAG_DOCS))
    return [(r["k"], f"{r['location_text'] or ''}\n{r['full_jd'] or ''}") for r in rows]


def passages(docs: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """공고마다 주소 단서 구절 — 같은 구절은 한 번만(같은 회사 공고는 본문을 되풀이한다)"""
    out: list[tuple[str, str]] = []
    seen: set[str] = set()
    for k, text in docs:
        for s in snippets([text]):
            if s not in seen:
                seen.add(s)
                out.append((k, s))
    return out[:RAG_PASSAGES]


CURRENT_BONUS = 0.1  # 지도에 오른 지금 공고의 구절을 과거 공고보다 앞세운다 — 근무지가 여러 곳인 회사(3차 학습의 RAG 오답 대부분)


def _rank(items: list[str], boost: list[bool] | None = None) -> list[tuple[float, int]]:
    """질의와의 코사인 유사도 순(bge-m3, boost 인 구절은 CURRENT_BONUS 더한다). 임베딩을 못 하면 단서 순서(boost 먼저)"""
    boost = boost or [False] * len(items)
    vecs = embed_texts([QUERY, *items], timeout=60)
    if not vecs:
        return sorted(((float(b), i) for i, b in enumerate(boost)), key=lambda t: (-t[0], t[1]))
    q = vecs[0]
    return sorted(((sum(a * b for a, b in zip(q, v)) + CURRENT_BONUS * boost[i], i) for i, v in enumerate(vecs[1:])),
                  reverse=True)


def _rag(model: llm.Ollama, c: dict, ps: list[tuple[str, str]], docs: list[tuple[str, str]]) -> dict | None:
    ranked = _rank([p for _, p in ps], [k in c["keys"] for k, _ in ps])[:RAG_TOP]
    top = [ps[i][1] for _, i in ranked]
    user = f"회사: {c['company']}\n공고 지역: {c['region']} {c['district'] or ''}\n\n" + "\n---\n".join(top)
    for f in model.chat(SYSTEM_JD, user, SCHEMA_JD).findings:
        addr, quote = " ".join(str(f.get("address", "")).split()), str(f.get("quote", ""))
        if not accept(addr, quote, " ".join(top), c["district"], c["region"]):
            continue
        num = (_NUM.findall(addr) or [""])[-1]
        sim = max((s for s, i in ranked if flat(quote) in flat(ps[i][1])), default=0.0)
        return {"src": "rag", "addr": addr, "quote": quote, "at": None,
                "f": {"src_rag": 1, "road": int(bool(_ROAD.search(addr))), "sim": sim,
                      "n_support": min(5, sum(1 for _, t in docs if num and num in t)),
                      "keyword": int(bool(_KEYWORD.search(quote))), "district_known": int(bool(c["district"]))}}
    return None


def _places(model: llm.Ollama, c: dict, hint: str) -> dict | None | str:
    got = _place_candidates(c)
    if got == "error":
        return "error"
    src, cands = got
    if not cands:
        return None
    user = (f"회사: {c['company']}\n공고 지역: {c['region']} {c['district'] or ''}\n"
            f"공고 제목: {' / '.join(j[1] for j in c['jobs'])}\n근무지 단서: {hint[:600] or '없음'}\n\n후보:\n"
            + "\n".join(f"{i}. {p['title']} | {p['category']} | {p['address']}" for i, p in enumerate(cands)))
    found = model.chat(SYSTEM_PICK, user, SCHEMA_PICK).findings
    pick = found[0].get("pick", -1) if found else -1
    if not isinstance(pick, int) or not 0 <= pick < len(cands):
        return None
    p = cands[pick]
    want = {core(n) for n in re.split(r"\s*\|\s*", c["company"])}
    return {"src": src, "addr": p["address"], "quote": f"{p['title']} · {p['category']}", "at": p["at"],
            "f": {f"src_{src}": 1, "road": int(bool(_ROAD.search(p["address"]))), "n_candidates": len(cands),
                  "cat_office": int(bool(_CAT_OFFICE.search(p["category"]))), "cat_bad": int(bool(_CAT_BAD.search(p["category"]))),
                  "name_exact": int(core(p["title"]) in want), "district_known": int(bool(c["district"]))}}


def _find(model: llm.Ollama, c: dict, gate: dict | None, both: bool) -> list[dict] | str:
    """RAG → 장소 검색. both 면 둘 다(학습용), 아니면 모델 문턱(gate)을 넘는 첫 후보에서 멈춘다. 'error' = 검색 실패"""
    docs = _company_docs(c)
    ps = passages(docs)
    out: list[dict] = []
    try:
        if ps and (hit := _rag(model, c, ps, docs)):
            hit["p"] = addr_model.predict(gate, hit["f"]) if gate else None
            out.append(hit)
            if not both and (gate is None or addr_model.passes(gate, "rag", hit["p"])):
                return out
        hit = _places(model, c, " … ".join(p for _, p in ps[:3]))
    except (llm.BadOutput, llm.ModelTimeout):
        return out
    if hit == "error":
        return out or "error"
    if hit:
        hit["p"] = addr_model.predict(gate, hit["f"]) if gate else None
        out.append(hit)
    return out


def _all_companies() -> list[dict]:
    """지도에 오르는 국내 회사 전부 — {company, ck, region, district, jobs(최근 3), keys, gold(근무지 칸), gold_at}"""
    from app.features.company_facts.service import co_norm
    from app.features.jobs import repository
    from app.features.jobs.schemas import JobsQuery
    from app.features.jobs.service import MAP_MAX_JOBS, _params
    q = JobsQuery(site=[], career=[], stack=[], role=[], region=[], district=[], size=[], q="", semantic=False,
                  closed="hide", unverified="show", page=1, limit=20)
    groups: dict[str, dict] = {}
    for r in repository.map_rows(_params(q), MAP_MAX_JOBS):
        if r["region"] == ABROAD:
            continue
        ck = co_norm(r["company"]) or r["company"]
        g = groups.setdefault(ck, {"company": r["company"], "ck": ck, "region": r["region"], "district": r["district"],
                                   "jobs": [], "keys": []})
        if len(g["jobs"]) < 3:
            g["jobs"].append([f"{r['site']}-{r['pid']}", r["title"]])
            g["keys"].append(f"{r['site']}-{r['pid']}")
        if "gold" not in g and (w := usable(r["work_address"], r["region"], r["district"])):
            g["gold"], g["gold_at"] = w, (r["work_lat"], r["work_lng"]) if r["work_lat"] is not None else None
    return list(groups.values())


def _todo(limit: int | None, retry: bool = False) -> list[dict]:
    """지도에 상세 주소 없이 찍히는 국내 회사 중 아직 안 읽은 공고가 있는 곳(retry 면 전부) — 공고 많은 회사부터"""
    from app.features.company_facts.service import co_norm
    from app.features.jobs.schemas import JobsQuery
    from app.features.jobs.service import _map_points
    q = JobsQuery(site=[], career=[], stack=[], role=[], region=[], district=[], size=[], q="", semantic=False,
                  closed="hide", unverified="show", page=1, limit=20)
    cos = [{**c, "ck": co_norm(c["company"]) or c["company"], "keys": [j[0] for j in c["jobs"]]}
           for c in _map_points(q)["companies"] if not c["addr"] and c["region"] != ABROAD]
    seen = {r["company_key"]: set(r["seen"]) for r in
            fetch_all("SELECT company_key, seen FROM company_addr WHERE company_key = ANY(%s)", ([c["ck"] for c in cos],))}
    todo = cos if retry else [c for c in cos if not set(c["keys"]) <= seen.get(c["ck"], set())]
    return todo[:limit] if limit else todo


def _locate(points: list[tuple[str, tuple[float, float] | None, str]]) -> dict[str, tuple[float, float]]:
    """주소 → 좌표. 원본이 준 좌표(카카오 장소·근무지 칸)는 geo_point 에 먼저 두고, 나머지는 브이월드에 묻는다"""
    given = [(key(a), at[0], at[1], src) for a, at, src in points if at]
    if given:
        with cursor() as cur:
            cur.executemany("INSERT INTO geo_point (address, lat, lng, source) VALUES (%s, %s, %s, %s) "
                            "ON CONFLICT (address) DO UPDATE SET lat = EXCLUDED.lat, lng = EXCLUDED.lng, "
                            "source = EXCLUDED.source, updated_at = now() WHERE geo_point.lat IS NULL", given)
    keys = {a: key(a) for a, _, _ in points}
    have = {r["address"] for r in fetch_all("SELECT address FROM geo_point WHERE address = ANY(%s)", (list(set(keys.values())),))}
    fill(sorted({k for k in keys.values() if k not in have}))
    pts = {r["address"]: (r["lat"], r["lng"]) for r in fetch_all(
        "SELECT address, lat, lng FROM geo_point WHERE address = ANY(%s) AND lat IS NOT NULL", (list(set(keys.values())),))}
    return {a: pts[k] for a, k in keys.items() if k in pts}


def meters(a: tuple[float, float], b: tuple[float, float]) -> float:
    la1, lo1, la2, lo2 = map(math.radians, (*a, *b))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * 6371000 * math.asin(math.sqrt(h))


def learn(model: llm.Ollama, n: int, workers: int) -> dict:
    """정답(근무지 칸)이 있는 회사 n 곳에 RAG·장소 검색을 정답을 보지 않고 돌려 라벨을 쌓고 다시 학습한다"""
    done = {e["ck"] for e in addr_model.load_examples()}
    gold = [g for g in _all_companies() if "gold" in g and g["ck"] not in done][:n]
    print(f"[addr-llm] 학습 — 정답 회사 {len(gold)}곳에 돌려 본다(이미 라벨 {len(done)}곳)", flush=True)
    with ThreadPoolExecutor(workers) as pool:
        found = list(pool.map(lambda g: _find(model, g, None, both=True), gold))
    pts = _locate([(g["gold"], g["gold_at"], "posting") for g in gold]
                  + [(h["addr"], h["at"], h["src"]) for hits in found if hits != "error" for h in hits])
    now = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    rows = []
    for g, hits in zip(gold, found):
        if hits == "error" or g["gold"] not in pts:
            continue
        for h in hits:
            if h["addr"] in pts:
                d = meters(pts[g["gold"]], pts[h["addr"]])
                rows.append({"ck": g["ck"], "src": h["src"], "f": h["f"], "label": int(d <= NEAR_M), "m": round(d), "at": now,
                             "addr": h["addr"], "quote": h["quote"], "gold": g["gold"]})  # 틀린 까늭을 볼 수 있게
    addr_model.append_examples(rows)
    trained = addr_model.train(addr_model.load_examples())
    print(f"[addr-llm] 라벨 +{len(rows)} (맞음 {sum(r['label'] for r in rows)}) → 모델 "
          + json.dumps({k: trained.get(k) for k in ("n", "active", "threshold", "cv_precision", "cv_recall", "cv_auc",
                                                     "by_src", "reason")}, ensure_ascii=False), flush=True)
    return trained


def run(limit: int | None, workers: int, retry: bool = False, learn_n: int = 0) -> None:
    s = settings
    model = llm.Ollama(s.ollama_url, s.review_model, timeout=180, num_ctx=4096, num_predict=200)
    if model.digest() is None:
        raise SystemExit(f"[addr-llm] Ollama 에 {s.review_model} 이 없다 — {s.ollama_url}")
    if learn_n:
        learn(model, learn_n, workers)
    gate = addr_model.load()
    todo = _todo(limit, retry)
    print(f"[addr-llm] 상세 주소 없는 국내 회사 {len(todo)}곳 — 모델 {s.review_model}, "
          f"신뢰도 모델 {json.dumps(gate.get('thresholds'), ensure_ascii=False) if gate else '없음(규칙만)'}", flush=True)
    counts = {"rag": 0, "kakao": 0, "vworld": 0}
    for i in range(0, len(todo), BATCH):
        batch = todo[i:i + BATCH]
        with ThreadPoolExecutor(workers) as pool:
            found = list(pool.map(lambda c: _find(model, c, gate, both=False), batch))
        hits = [h for f in found if f != "error" for h in f]
        pts = _locate([(h["addr"], h["at"], h["src"]) for h in hits])
        rows = []
        for c, f in zip(batch, found):
            if f == "error":
                continue
            ok = next((h for h in f if h["addr"] in pts and (gate is None or addr_model.passes(gate, h["src"], h["p"]))), None)
            if ok:
                counts[ok["src"]] += 1
            rows.append((c["ck"], ok and ok["addr"], ok and ok["src"], ok and ok["quote"], ok and ok["p"], c["keys"],
                         s.review_model))
        with cursor() as cur:
            cur.executemany(
                "INSERT INTO company_addr (company_key, address, source, quote, confidence, seen, model) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s) ON CONFLICT (company_key) DO UPDATE SET "
                "address = COALESCE(EXCLUDED.address, company_addr.address), source = COALESCE(EXCLUDED.source, company_addr.source), "
                "quote = COALESCE(EXCLUDED.quote, company_addr.quote), confidence = COALESCE(EXCLUDED.confidence, company_addr.confidence), "
                "seen = ARRAY(SELECT DISTINCT unnest(company_addr.seen || EXCLUDED.seen)), "
                "model = EXCLUDED.model, updated_at = now()", rows)
        print(f"[addr-llm] {min(i + BATCH, len(todo))}/{len(todo)} 읽음 · RAG {counts['rag']} · 카카오 {counts['kakao']} "
              f"· 브이월드 {counts['vworld']}", flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--limit", type=int, help="앞에서 몇 곳만(시험용)")
    p.add_argument("--workers", type=int, default=2, help="동시에 묻는 수 — OLLAMA_NUM_PARALLEL 이하")
    p.add_argument("--retry", action="store_true", help="못 찾은 회사를 읽은 공고와 상관없이 다시 묻는다(출처를 더했을 때)")
    p.add_argument("--learn", type=int, default=0, metavar="N", help="먼저 정답 회사 N 곳으로 라벨을 늘리고 신뢰도 모델을 다시 학습")
    a = p.parse_args()
    run(a.limit, a.workers, a.retry, a.learn)
