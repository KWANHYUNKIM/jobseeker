"""배울 것 — 우리 엔진 산출물(guide·roles·lectures·book)을 공고 줄에 잇는다. 모델을 부르지 않는다(코드 조인).

엔진 산출물은 파이프라인 `store.ingest.docs` 가 viewer_doc(kind='file')에 옮겨 둔 것을 읽는다(backend 는 catch_capture 를
import 하지 않는다). 키는 public 기준 경로('guide/index.json', 'roles/items/<id>.json' …). 읽기는 `load_doc` 하나 —
테스트는 이 함수를 바꿔 끼운다.

이음 규칙(R4_gap_llm §1):
- guide: 회사 이름(표기·별칭) → guide 회사 파일 → `postings[].url == 공고 url`(duplicate_of 면 그 공고) → `study[].quote` 가
  공고 줄과 **앞부분이 같거나 한쪽이 다른 쪽을 품으면** 같은 줄(공고 줄은 '…' 로 잘려 있을 수 있다).
- roles: `index.json.jobs[공고 키]` → 풀이 → `lines[].quote` 를 같은 규칙으로. 짧은 풀이·어디까지·그 줄의 자료(id → resources).
- lectures: 공고 줄의 빠진 기술 열쇠 == 강의 tags 의 열쇠. 입문 먼저, ≤1.
- book: 기술 열쇠 → 책 id 표(templates.BOOKS), 책장(book/index.json)에 있는 것만.
주소는 우리 자료의 것만(guide resources·roles resources 의 http(s), templates.OFFICIAL_DOCS 의 공식 문서) — 지어낸 주소는 없다.

기술로 넓히기(대표 2026-12-09 "배울 것이 비어 있다"): 위 넷은 **이 공고**에 묶여 있어서, 엔진이 아직 안 읽은 공고는 거의
비었다. 그래서 빠진 기술 열쇠 하나로 **모든 회사**의 자료를 찾는다 — `stack_items`:
- guide `study[]`(회사 160곳·약 4.6천 항목) 중 그 기술이 주제(topic)나 인용 줄에 있는 것(주제에 있으면 먼저, core·high 먼저).
- roles 풀이 줄 중 그 기술을 말하는 줄(다른 회사의 비슷한 줄 — "쉽게 말하면 · 어디까지").
- 공식 문서 짧은 목록(templates.OFFICIAL_DOCS — 손으로 고른 공식 사이트 주소만).
색인은 viewer_doc 를 한 번에 읽어 한 시간 들고 있는다(한 번에 한 요청만 다시 만들고, 그동안은 옛 색인을 쓴다).
"""
from __future__ import annotations

import re
import threading
import time
import unicodedata

from app.db.docs import get_doc
from app.features.resume_fit import techcanon
from app.features.resume_gap import templates

DOC_TTL_S = 600
_cache: dict[str, tuple[float, object]] = {}
_lock = threading.Lock()


def load_doc(key: str):                                                # noqa: ANN201
    """viewer_doc(kind='file') 의 문서 하나(없으면 None). 10분 들고 있는다."""
    now = time.time()
    with _lock:
        hit = _cache.get(key)
        if hit and now - hit[0] < DOC_TTL_S:
            return hit[1]
    try:
        d = get_doc("file", key)
    except Exception:                                                   # noqa: BLE001 — 자료가 없으면 '아직 없음'
        d = None
    payload = d["payload"] if d else None
    with _lock:
        _cache[key] = (now, payload)
    return payload


# ── 줄 맞추기 ─────────────────────────────────────────────

_LEAD = re.compile(r"^[\s\-•·*▪○◦●■□▶>※✓✔]+")
MIN_MATCH = 8
CONTAIN_MIN_RATIO = 0.6
CONTAIN_MIN_CHARS = 40


def line_norm(s: str) -> str:
    t = unicodedata.normalize("NFKC", s or "")
    t = _LEAD.sub("", t).strip().rstrip("…").rstrip(".").strip()
    return re.sub(r"\s+", " ", t).lower()


def same_line(a: str, b: str) -> bool:
    """공고 줄 a 와 엔진 인용 b 가 같은 줄인가 — 앞부분 일치 또는 한쪽이 다른 쪽을 품음(짧은 쪽 8자 이상).

    품음은 **짧은 쪽이 긴 쪽의 60% 이상이거나 40자 이상**일 때만(R5 D14): '커뮤니케이션 능력' 같은 짧은 흔한 인용이
    '원활한 커뮤니케이션 능력과 협업 능력을 갖추신 분' 에 붙지 않게. 40자 이상은 160자에서 잘린 긴 줄(…)을 위해 둔다."""
    x, y = line_norm(a), line_norm(b)
    if not x or not y:
        return False
    short, long_ = (x, y) if len(x) <= len(y) else (y, x)
    if len(short) < MIN_MATCH:
        return x == y
    if len(short) < CONTAIN_MIN_CHARS and len(short) < CONTAIN_MIN_RATIO * len(long_):
        return False
    return long_.startswith(short) or short in long_


_SAFE_URL = re.compile(r"^https?://[^\s<>\"']{3,400}$")


def _links(resources, limit: int = 3) -> list[dict]:                  # noqa: ANN001
    out = []
    for r in resources or []:
        if not isinstance(r, dict):
            continue
        url = str(r.get("url") or "")
        if not _SAFE_URL.match(url) or not r.get("title"):
            continue
        out.append({"title": str(r["title"])[:120], "url": url, "kind": str(r.get("kind") or "")[:20]})
        if len(out) >= limit:
            break
    return out


# ── guide ────────────────────────────────────────────────

_CO = re.compile(r"\(주\)|주식회사|\(유\)|㈜|\s")


def company_norm(s: str) -> str:
    return _CO.sub("", unicodedata.normalize("NFKC", s or "")).lower()


def guide_posting(index, files: callable, names: list[str], url: str) -> tuple[str, dict] | None:  # noqa: ANN001
    """(회사 slug, 그 공고의 guide 항목) 또는 None. files(slug) → 회사 파일."""
    if not isinstance(index, dict) or not url:
        return None
    want = {company_norm(n) for n in names if n}
    for c in index.get("companies") or []:
        al = {company_norm(a) for a in (c.get("aliases") or [])} | {company_norm(c.get("name") or "")}
        if not (al & want):
            continue
        doc = files(c.get("slug") or "")
        if not isinstance(doc, dict):
            continue
        posts = [p for p in doc.get("postings") or [] if isinstance(p, dict)]
        hit = next((p for p in posts if p.get("url") == url), None)
        if hit and hit.get("duplicate_of"):
            hit = next((p for p in posts if p.get("url") == hit["duplicate_of"]), hit)
        if hit:
            return c.get("slug") or "", hit
    return None


def guide_items(slug: str, posting: dict, line: str) -> list[dict]:
    out = []
    for i, s in enumerate(posting.get("study") or []):
        if not isinstance(s, dict) or s.get("from") == "task":
            continue
        if not same_line(line, s.get("quote") or ""):
            continue
        out.append({"ref": f"guide:{slug}#{i}", "kind": "guide", "title": str(s.get("topic") or "")[:160],
                    "check": str(s.get("gap_check") or "")[:400], "drill": str(s.get("drill") or "")[:600],
                    "hours": s.get("hours") if isinstance(s.get("hours"), (int, float)) else None,
                    "links": _links(s.get("resources"))})
    return out


# ── roles ────────────────────────────────────────────────

def role_item(index, items: callable, job_key: str):                   # noqa: ANN001, ANN201
    if not isinstance(index, dict):
        return None
    rid = (index.get("jobs") or {}).get(job_key)
    return (rid, items(rid)) if rid else None


def role_items(rid: str, item, line: str, job_key: str) -> list[dict]:  # noqa: ANN001
    if not isinstance(item, dict):
        return []
    res = {r.get("id"): r for r in item.get("resources") or [] if isinstance(r, dict)}
    out = []
    for i, ln in enumerate(item.get("lines") or []):
        if not isinstance(ln, dict) or ln.get("section") == "task" or not same_line(line, ln.get("quote") or ""):
            continue
        short = re.sub(r"\[\d+\]|\{추론\}|\*\*", "", str(ln.get("short") or "")).strip()
        far = re.sub(r"\[\d+\]|\{추론\}|\*\*", "", str(ln.get("how_far") or "")).strip()
        out.append({"ref": f"roles:{rid}#{i}", "kind": "roles", "title": short[:200], "check": far[:300],
                    "path": f"/jobs/{job_key}", "links": _links([res[s] for s in ln.get("study") or [] if s in res], 2)})
        break
    return out


# ── lectures · book ──────────────────────────────────────

def lecture_items(index, stacks: list[str]) -> list[dict]:             # noqa: ANN001
    if not isinstance(index, dict) or not stacks:
        return []
    want = {techcanon.key(s) for s in stacks}
    best = None
    for it in index.get("items") or []:
        if not isinstance(it, dict) or not it.get("id"):
            continue
        tags = {techcanon.key(t) for t in it.get("tags") or [] if isinstance(t, str)}
        if not (tags & want):
            continue
        rank = (0 if it.get("level") == "입문" else 1, str(it.get("id")))
        if best is None or rank < best[0]:
            best = (rank, it)
    if not best:
        return []
    it = best[1]
    return [{"ref": f"lecture:{it['id']}", "kind": "lecture", "title": str(it.get("title_ko") or it.get("title") or "")[:160],
             "check": str(it.get("one_line") or "")[:300], "path": f"/lectures/{it['id']}", "links": []}]


def book_items(index, stacks: list[str]) -> list[dict]:                # noqa: ANN001
    if not isinstance(index, dict):
        return []
    books = {b.get("id"): b for b in index.get("books") or [] if isinstance(b, dict)}
    out, seen = [], set()
    for s in stacks:
        for bid in templates.BOOKS.get(techcanon.key(s), ()):
            b = books.get(bid)
            if not b or bid in seen:
                continue
            seen.add(bid)
            out.append({"ref": f"book:{bid}", "kind": "book",
                        "title": f"{b.get('title') or ''} {b.get('subtitle') or ''}".strip()[:160],
                        "check": str(b.get("blurb") or "")[:300], "path": f"/wiki/{bid}", "links": []})
    return out[:1]


# ── 기술로 넓히기: 모든 회사의 guide·roles + 공식 문서 ───────────────

INDEX_TTL_S = 3600
PER_KEY = 3
_PRIO = {"core": 0, "high": 1}
_MARKUP = re.compile(r"\[\d+\]|\{추론\}|\*\*")
_JOB_KEY = re.compile(r"^[a-z]+-[A-Za-z0-9_.:\-]{1,120}$")


def load_prefix(prefix: str) -> list[dict]:
    """viewer_doc 에서 key 가 prefix 로 시작하는 문서 전부([{key, payload}]). 테스트는 이 함수를 바꿔 끼운다."""
    from app.features.resume_gap import repository as repo
    try:
        return repo.docs_with_prefix(prefix)
    except Exception:                                                   # noqa: BLE001 — 자료가 없으면 빈 색인
        return []


def _keys_in(text: str) -> set[str]:
    return {k for _, _, k in techcanon.claimed(techcanon.norm(text or ""))}


def guide_stack_index(files: list[dict]) -> dict[str, list[dict]]:
    """guide 회사 파일들 → 기술 열쇠마다 학습 항목(좋은 것부터, 회사가 겹치지 않게 ≤PER_KEY). 순수 함수."""
    cand: dict[str, list[tuple[tuple, dict]]] = {}
    for f in files:
        doc = f.get("payload") if isinstance(f, dict) else None
        if not isinstance(doc, dict) or not doc.get("slug"):
            continue
        slug, name = str(doc["slug"]), str(doc.get("name") or "")
        for p in doc.get("postings") or []:
            if not isinstance(p, dict) or p.get("duplicate_of"):
                continue
            for i, s in enumerate(p.get("study") or []):
                if not isinstance(s, dict) or s.get("from") == "task" or not s.get("topic"):
                    continue
                in_topic = _keys_in(str(s.get("topic")))
                keys = in_topic | _keys_in(str(s.get("quote") or ""))
                if not keys:
                    continue
                links = _links(s.get("resources"))
                item = {"ref": f"guide:{slug}#{i}", "kind": "guide", "title": str(s["topic"])[:160],
                        "check": str(s.get("gap_check") or "")[:400], "drill": str(s.get("drill") or "")[:600],
                        "hours": s.get("hours") if isinstance(s.get("hours"), (int, float)) else None,
                        "links": links, "company": name[:60], "via": "stack", "_slug": slug}
                for k in keys:
                    rank = (0 if k in in_topic else 1, len(keys), _PRIO.get(s.get("priority"), 2), 0 if links else 1,
                            item["ref"])
                    cand.setdefault(k, []).append((rank, item))
    out: dict[str, list[dict]] = {}
    for k, xs in cand.items():
        seen: set[str] = set()
        picked = []
        for _, it in sorted(xs, key=lambda t: t[0]):
            if it["_slug"] in seen:
                continue
            seen.add(it["_slug"])
            picked.append({x: v for x, v in it.items() if x != "_slug"})
            if len(picked) >= PER_KEY:
                break
        out[k] = picked
    return out


def role_stack_index(files: list[dict]) -> dict[str, list[dict]]:
    """roles 풀이 파일들 → 기술 열쇠마다 '다른 회사의 비슷한 줄' 풀이(그 기술 하나만 말하는 줄 먼저). 순수 함수."""
    cand: dict[str, list[tuple[tuple, dict]]] = {}
    for f in files:
        item = f.get("payload") if isinstance(f, dict) else None
        if not isinstance(item, dict) or not item.get("id") or not isinstance(item.get("lines"), list):
            continue
        rid = str(item["id"])
        jobs = [j for j in item.get("jobs") or [] if isinstance(j, str) and _JOB_KEY.match(j)]
        res = {r.get("id"): r for r in item.get("resources") or [] if isinstance(r, dict)}
        for i, ln in enumerate(item["lines"]):
            if not isinstance(ln, dict) or ln.get("section") == "task":
                continue
            short = _MARKUP.sub("", str(ln.get("short") or "")).strip()
            if not short:
                continue
            keys = _keys_in(str(ln.get("quote") or ""))
            if not keys:
                continue
            far = _MARKUP.sub("", str(ln.get("how_far") or "")).strip()
            it = {"ref": f"roles:{rid}#{i}", "kind": "roles", "title": short[:200], "check": far[:300],
                  "path": f"/jobs/{jobs[0]}" if jobs else None, "quote": str(ln.get("quote") or "")[:200],
                  "links": _links([res[s] for s in ln.get("study") or [] if s in res], 2),
                  "company": str(item.get("company") or "")[:60], "via": "stack", "_rid": rid}
            for k in keys:
                cand.setdefault(k, []).append(((len(keys), 0 if it["links"] else 1, len(short), it["ref"]), it))
    out: dict[str, list[dict]] = {}
    for k, xs in cand.items():
        seen: set[str] = set()
        picked = []
        for _, it in sorted(xs, key=lambda t: t[0]):
            if it["_rid"] in seen:
                continue
            seen.add(it["_rid"])
            picked.append({x: v for x, v in it.items() if x not in ("_rid", "path") or (x == "path" and v)})
            if len(picked) >= PER_KEY:
                break
        out[k] = picked
    return out


_idx: dict[str, tuple[float, dict]] = {}
_idx_lock = threading.Lock()                 # _idx 읽고 쓰기
_build_lock = threading.Lock()               # 처음 만들 때 한 요청만(나머지는 기다렸다 같은 색인을 쓴다)
_idx_building: set[str] = set()


def _index(name: str, prefix: str, build) -> dict:                    # noqa: ANN001
    """한 시간 들고 있는 색인. 만료되면 뒤에서 한 번만 다시 만들고(single-flight) 그동안은 옛 색인을 쓴다."""
    with _idx_lock:
        hit = _idx.get(name)
        if hit and time.time() - hit[0] < INDEX_TTL_S:
            return hit[1]
        if hit:
            if name not in _idx_building:
                _idx_building.add(name)
                threading.Thread(target=_rebuild, args=(name, prefix, build), daemon=True).start()
            return hit[1]
    with _build_lock:
        with _idx_lock:
            hit = _idx.get(name)
        if hit:
            return hit[1]
        return _rebuild(name, prefix, build)


def _rebuild(name: str, prefix: str, build) -> dict:                  # noqa: ANN001
    try:
        files = [f for f in load_prefix(prefix) if not str(f.get("key", "")).endswith("index.json")]
        out = build(files)
    except Exception:                                                   # noqa: BLE001 — 자료가 깨져도 화면은 뜬다
        out = {}
    with _idx_lock:
        _idx[name] = (time.time(), out)
        _idx_building.discard(name)
    return out


def guide_index() -> dict:
    return _index("guide", "guide/companies/", guide_stack_index)


def role_index() -> dict:
    return _index("roles", "roles/items/", role_stack_index)


def docs_items(key: str) -> list[dict]:
    d = templates.OFFICIAL_DOCS.get(key)
    if not d:
        return []
    return [{"ref": f"docs:{re.sub(r'[^a-z0-9]', '', key)[:60]}", "kind": "docs", "title": d["title"], "check": d["check"],
             "links": [{"title": t, "url": u, "kind": "docs"} for t, u in d["links"][:3]], "via": "stack"}]


def stack_items(stack_names: list[str], *, exclude: set[str] | None = None, limit: int = 5,
                guide_idx: dict | None = None, role_idx: dict | None = None) -> list[dict]:
    """빠진 기술 이름들 → 배울 것(모든 회사 guide 하나 · 공식 문서 · 다른 회사의 비슷한 줄 풀이), exclude 의 ref 는 뺀다.
    앞쪽 두 기술까지만 본다(한 줄에 기술이 많아도 카드가 길어지지 않게)."""
    g = guide_idx if guide_idx is not None else guide_index()
    r = role_idx if role_idx is not None else role_index()
    seen = set(exclude or ())
    out: list[dict] = []

    def add(xs: list[dict], n: int) -> None:
        for it in xs:
            if len(out) >= limit or n <= 0:
                return
            if it["ref"] in seen:
                continue
            seen.add(it["ref"])
            out.append(dict(it))
            n -= 1

    keys = []
    for s in stack_names:
        k = techcanon.key(s)
        if k and k not in keys:
            keys.append(k)
    keys = keys[:2]
    for k in keys:
        add(g.get(k) or [], 1)
        add(docs_items(k), 1)
    for k in keys:
        add(r.get(k) or [], 1)
    for k in keys:                                                      # 아직 자리가 남으면 guide 를 하나 더
        add(g.get(k) or [], 1)
    return out
