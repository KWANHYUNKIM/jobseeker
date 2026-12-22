"""PC 부품 가격 크롤러 → jd-viewer/public/hardware/prices.json (누적, 하루 한 번).

무엇을 사는지는 여기서 정하지 않는다. 부품 목록·스펙·등급은 hw-engine 이 공식 자료로
조사해 `public/hardware/parts.json` 에 두고, 이 크롤러는 그 부품마다 **오늘 최저가**만
받아 온다. 부품의 `price_query` 가 검색어와 거름 규칙이다.

수집처 (2026-09-29 조사 — robots/약관 확인):
  danawa : 통합검색 search.danawa.com/dsearch.php?query=…  (robots 허용, Crawl-delay 10)
           한 쪽에 상품마다 상품번호(pcode)·분류·최저가·상품명이 다 실려 있어서 상세
           페이지를 따로 열지 않는다. 가격 차트(/info/ajax/)와 목록 ajax(/list/ajax/)는
           robots 가 막는다 — 그래서 **가격 이력은 우리가 매일 찍어서 쌓는다.**
           약관·콘텐츠이용안내가 콘텐츠산업 진흥법으로 DB 를 보호한다고 적고 있어
           **가격 숫자·상품명·링크만** 남긴다. 이미지·설명·스펙 문자열·리뷰는 받지 않는다.
           스펙은 parts.json 이 제조사 공식 자료에서 가져온다.
           검색 결과의 기본 정렬은 **인기상품순**(saveDESC)이다 — 매물마다 그 쪽의 몇 번째였나를
           `rank` 로 남긴다. 뷰어가 "같은 칩 중 가장 많이 팔리는 제품"을 이 순서로 고른다.

누적 규칙:
  - 부품마다 그날의 최저가·중앙값·매물 수를 `history` 에 하루 한 줄 남긴다(같은 날 다시
    돌면 그 줄을 바꾼다). 지난날의 가격은 다시 받을 수 없으니 지우지 않는다.
  - 하루에 한 번만 돈다. 크롤 사이클은 30분마다 돌지만 가격은 하루 단위로 보면 충분하고,
    Crawl-delay 10초 × 부품 수(~70) 라 한 번에 12분쯤 걸린다. `--force` 로 다시 돈다.
  - 거름 규칙에 걸린 매물이 하나도 없으면 그날 줄을 비워 둔다(0원으로 적지 않는다).

사용:
    python -m crawlers.crawl_hardware                 # 오늘 아직 안 돌았으면 돈다
    python -m crawlers.crawl_hardware --force
    python -m crawlers.crawl_hardware --only gpu-rtx-5070,cpu-ryzen-7-9800x3d --dry-run
    python -m crawlers.crawl_hardware --selftest     # 파서 점검(네트워크 없이)
    python -m crawlers.crawl_hardware --refilter     # 받아 둔 매물에 거름(액세서리)만 다시 — 네트워크 없이

매물을 꼭 찾는다: 거르고 나서 진짜 매물이 MIN_REAL 개 미만이면 보조 검색어(price_query.alt, GPU 는
'지포스 RTX 4090' 처럼 다나와가 정식 카드에 붙이는 이름 꼴)로 더 찾는다.
"""
from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parent.parent))  # catch_capture 루트

import html
import json
import re
import statistics
import time
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path

from crawlers.jobs_common import USER_AGENT, jitter

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
HW_DIR = ROOT_DIR / "jd-viewer" / "public" / "hardware"
PARTS_PATH = HW_DIR / "parts.json"
OUT_PATH = HW_DIR / "prices.json"

SEARCH_URL = "https://search.danawa.com/dsearch.php?query={q}&tab=goods"
PRODUCT_URL = "https://prod.danawa.com/info/?pcode={pcode}"
CRAWL_DELAY_MS = 10_500     # robots.txt 의 Crawl-delay: 10 보다 조금 넉넉하게
TIMEOUT = 25
KEEP_OFFERS = 60
USED_KEEP = 20              # 부품마다 남기는 중고 매물 수(가격 오름차순)            # 부품마다 남기는 매물 수(가격 오름차순). 제품별 스펙(models/)이 제 가격을 찾으려면 잘리면 안 된다

# 상품 한 줄은 다음 상품이 시작하는 곳까지다. 상품 안에도 <ul> 이 여럿이라 </ul> 로는 못 끊는다.
# 마지막 상품은 쪽 끝까지 가므로 ITEM_MAX 로 자른다(한 상품은 20~30KB).
ITEM_RE = re.compile(r'id="productItem(\d+)"(.*?)(?=id="productItem\d+"|\Z)', re.S)
ITEM_MAX = 40_000
CATE_RE = re.compile(r'id="productItem_categoryInfo_\d+"\s+value="([^"]*)"')
PRICE_RE = re.compile(r'id="min_price_\d+"\s+value="(\d+)"')
NAME_RE = re.compile(r'<p class="prod_name">\s*<a[^>]*>(.*?)</a>', re.S)
# 옵션 한 줄: <li id="productInfoDetail_<pcode>"> … <strong>409,640</strong>원 … <span class="text">24GB</span>
OPT_PRICE_RE = re.compile(r'<strong>([\d,]+)</strong>\s*원')
OPT_LABEL_RE = re.compile(r'<p class="memory_sect">.*?<span class="text">(.*?)</span>', re.S)
# 보증·상태가 다른 매물은 같은 물건의 가격으로 치지 않는다 — 최저가가 늘 중고·병행이 된다.
# '[호환품]' 은 정품 이름을 빌린 다른 물건이다(990 PRO 2TB 를 찾으면 정품의 반값에 섞여 나온다).
ALWAYS_NOT = ["중고", "리퍼", "해외구매", "병행수입", "전시", "반품", "호환품"]


def _norm(s: str) -> str:
    """비교용 — 대소문자·공백을 지운다. 'RTX 5070 Ti' 와 'RTX5070TI' 를 같게 본다."""
    return re.sub(r"\s+", "", s).lower()


def fetch(q: str) -> str:
    req = urllib.request.Request(SEARCH_URL.format(q=urllib.parse.quote(q)),
                                 headers={"User-Agent": USER_AGENT, "Accept": "text/html",
                                          "Accept-Language": "ko-KR,ko;q=0.9"})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        return resp.read().decode("utf-8", "ignore")


def _text(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", s))).strip()


# 2026-11 다나와 통합검색이 Next.js 로 바뀌었다 — 상품 목록이 HTML 이 아니라 RSC 페이로드
# (self.__next_f.push([1,"…"]))의 "products":[…] 배열에 실려 온다. 옛 마크업(productItem)은
# 사라져서 옛 파서는 모든 부품에 '검색 0건' 을 냈다. 필드는 그대로 대응된다:
#   productSeq=pcode · productName(<b> 강조 포함)=상품명 · minPrice=최저가 · categoryNameList=분류
#   bundleList=용량 옵션(옵션마다 productSeq·minPrice·bundleName)
RSC_CHUNK_RE = re.compile(r'self\.__next_f\.push\(\[1,"(.*?)"\]\)</script>', re.S)
RSC_PRODUCTS_RE = re.compile(r'"products":\[\{')


def _rsc_products(page: str) -> list[dict] | None:
    """RSC 페이로드에서 상품 배열을 꺼낸다. 새 마크업이 아니면 None(옛 파서로 간다)."""
    chunks = RSC_CHUNK_RE.findall(page)
    if not chunks:
        return None
    try:
        txt = "".join(json.loads(f'"{c}"') for c in chunks)
    except ValueError:
        return None
    m = RSC_PRODUCTS_RE.search(txt)
    if not m:
        return None
    try:
        arr, _ = json.JSONDecoder().raw_decode(txt, m.end() - 2)
    except ValueError:
        return None
    return arr if isinstance(arr, list) else None


def _parse_rsc(products: list[dict]) -> list[dict]:
    out, seen = [], set()
    for rank, p in enumerate(products, 1):
        name = _text(str(p.get("productName") or ""))
        if not name:
            continue
        cate = "_".join(str(c) for c in (p.get("categoryNameList") or []))
        opts = [(str(b.get("productSeq") or ""), b.get("minPrice"), str(b.get("bundleName") or ""))
                for b in (p.get("bundleList") or []) if isinstance(b, dict)]
        if not opts:
            # 옵션이 하나뿐인 상품은 용량 표기가 상품 자신의 bundleName 에 있다('32GB(16Gx2)').
            # 이걸 안 붙이면 메모리 상품명에 용량이 없어 'DDR5-6000 16GB' 같은 규칙에 하나도 안 걸린다.
            opts = [(str(p.get("productSeq") or ""), p.get("minPrice"), str(p.get("bundleName") or ""))]
        for pcode, price, label in opts:
            label = _text(label)
            try:
                price = int(str(price).replace(",", ""))
            except (TypeError, ValueError):
                continue
            if not pcode or pcode in seen or price <= 0:
                continue
            seen.add(pcode)
            out.append({"cate": cate, "pcode": pcode, "price": price, "rank": rank,
                        "name": f"{name} {label}".strip() if label and label not in name else name})
    return out


def parse(page: str) -> list[dict]:
    """검색 결과 한 쪽 → [{pcode, cate, price, name}]. 가격이 없는 상품(단종·품절)은 뺀다.

    새 마크업(Next.js RSC)이 먼저고, 없으면 옛 HTML(productItem)로 읽는다.

    다나와는 용량만 다른 상품(16GB·32GB, 1TB·2TB)을 한 줄로 묶고 옵션마다 상품번호와
    가격을 따로 단다. 대표가(min_price)는 옵션 중 가장 싼 값이라 그대로 쓰면 16GB 를 찾는데
    8GB 값이 잡힌다 — 그래서 옵션이 있으면 옵션마다 한 건으로 펼치고, 옵션 글자(용량)를
    상품명 뒤에 붙여 거름 규칙이 볼 수 있게 한다.
    """
    products = _rsc_products(page)
    if products is not None:
        return _parse_rsc(products)
    out, seen = [], set()
    # rank: 쪽 안에서 몇 번째 상품이었나(1부터). 기본 정렬이 인기순이라 곧 인기 순위다.
    # 옵션으로 펼친 매물(16GB·32GB)은 같은 줄의 순위를 나눠 가진다.
    for rank, m in enumerate(ITEM_RE.finditer(page), 1):
        body = m.group(2)[:ITEM_MAX]
        cate, name = CATE_RE.search(body), NAME_RE.search(body)
        if not name:
            continue
        base = {"cate": html.unescape(cate.group(1)) if cate else "", "name": _text(name.group(1))}
        opts = _options(body)
        if not opts:
            price = PRICE_RE.search(body)
            opts = [(m.group(1), price.group(1), "")] if price else []
        for pcode, price, label in opts:
            label = _text(label)
            price = int(price.replace(",", ""))
            if pcode in seen or price <= 0:
                continue
            seen.add(pcode)
            out.append({**base, "pcode": pcode, "price": price, "rank": rank,
                        "name": f"{base['name']} {label}".strip() if label and label not in base["name"] else base["name"]})
    return out


def _options(body: str) -> list[tuple[str, str, str]]:
    """옵션 줄을 줄 단위로 끊어 읽는다 — 한 줄에 용량 표시가 없을 때 다음 줄 것을 끌어오지 않게."""
    out = []
    for chunk in body.split('id="productInfoDetail_')[1:]:
        pcode = re.match(r"(\d+)", chunk)
        price = OPT_PRICE_RE.search(chunk)
        if pcode and price:
            label = OPT_LABEL_RE.search(chunk)
            out.append((pcode.group(1), price.group(1), label.group(1) if label else ""))
    return out


def _has(name: str, token: str) -> bool:
    """'GOLD|골드' 처럼 | 로 적은 말은 그중 하나만 있어도 된다 — 다나와 표기가 한영으로 섞인다."""
    return any(_norm(t) in name for t in token.split("|"))


def match(items: list[dict], rule: dict) -> list[dict]:
    """부품의 거름 규칙(분류·반드시 들어갈 말·들어가면 안 되는 말)에 맞는 매물만."""
    cate = rule.get("cate", "")
    must = rule.get("must", [])
    nots = list(rule.get("not", [])) + ALWAYS_NOT
    got = []
    for it in items:
        n = _norm(it["name"])
        if cate and cate not in it["cate"]:
            continue
        if not all(_has(n, t) for t in must) or any(_has(n, t) for t in nots):
            continue
        if it["price"] <= 0:
            continue
        got.append(it)
    return got


# 다나와는 오픈마켓의 GPU 액세서리(라이저 케이블·지지대·전원 어댑터·교체 팬)를 '그래픽카드' 분류에
# 그대로 넣는다(진짜 카드 이름에도 "트리플 팬 쿨러"가 붙어 "쿨러"·"팬" 은 금지어로 못 쓴다). 이름에 'RTX 4090' 이 들어 있어 규칙의 must 도 통과한다 — 단종 칩(4090)은 진짜 카드
# 매물이 적어 인기순 1~19위가 전부 이런 물건이었고, 최저가가 9,970원으로 찍혔다(2026-11).
ACCESSORY = {
    "gpu": ["라이저", "케이블", "어댑터", "젠더", "커넥터", "홀더", "지지대", "받침대", "브래킷|브라켓",
            "마운트", "베젤", "배플", "도킹", "교체", "수리", "블럭|블록", "수냉", "쿨링팬|냉각팬",
            "팬용|선풍기", "라디에이터", "라이트보드", "사이드패널",
            "도크|확장독", "게이밍pc|gamingpc|미니pc"],   # 외장 GPU 독·완제품 PC 도 같은 분류로 온다
}
# 이름으로 못 거른 것(이름에 부품 종류가 안 적힌 교체 팬 등)은 값으로 거른다.
#   ① 뷰어의 '가격 확인 필요'(priceSuspect)와 같은 문턱 — 성능 지수 45 이상 GPU 가 10만원 미만이면 카드가 아니다.
#   ② 매물이 GPU_REL_MIN_N 개 이상이면 남은 것의 중앙값 × GPU_REL_FLOOR 미만도 뺀다 — 진짜 카드가 같은 칩
#      카드값의 1/3 아래로 팔리지 않는다(7900 XTX 중앙 133만원인데 16만원짜리 '헬하운드' 같은 것).
GPU_FLOOR, GPU_FLOOR_INDEX = 100_000, 45
GPU_REL_FLOOR, GPU_REL_MIN_N = 0.3, 5


def drop_accessories(offers: list[dict], part: dict) -> list[dict]:
    """부품이 아닌 매물(액세서리)을 뺀다. 부품 분류마다의 금지어 + GPU 값 문턱."""
    words = ACCESSORY.get(part.get("category", ""), [])
    floor = (GPU_FLOOR if part.get("category") == "gpu"
             and ((part.get("perf") or {}).get("index") or 0) >= GPU_FLOOR_INDEX else 0)
    kept = [o for o in offers
            if o["price"] >= floor and not any(_has(_norm(o["name"]), w) for w in words)]
    if part.get("category") == "gpu" and len(kept) >= GPU_REL_MIN_N:
        cut = statistics.median(o["price"] for o in kept) * GPU_REL_FLOOR
        kept = [o for o in kept if o["price"] >= cut]
    return kept


def match_used(items: list[dict], rule: dict) -> list[dict]:
    """다나와 중고 항목만 — match 와 같은 규칙에서 '중고' 금지만 푼다. 다나와는 중고를 두 꼴로 싣는다:
    따로 매기는 중고 시세 상품('지포스 RTX 4070 D6X 12GB (중고)')과 상품 안의 중고 옵션('16GB 중고')."""
    nots = [t for t in list(rule.get("not", [])) + ALWAYS_NOT if t != "중고"]
    cate = rule.get("cate", "")
    out, seen = [], set()
    for it in items:
        n = _norm(it["name"])
        if "중고" not in it["name"] or it["pcode"] in seen or it["price"] <= 0:
            continue
        if cate and cate not in it["cate"]:
            continue
        if not all(_has(n, t) for t in rule.get("must", [])) or any(_has(n, t) for t in nots):
            continue
        seen.add(it["pcode"])
        out.append(it)
    return out


def summarize(offers: list[dict]) -> dict:
    prices = sorted(o["price"] for o in offers)
    return {"min": prices[0], "median": int(statistics.median(prices)), "n": len(prices)}


def _load(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def run(force: bool = False, only: set[str] | None = None, dry_run: bool = False) -> dict:
    today = datetime.now().strftime("%Y-%m-%d")
    parts = _load(PARTS_PATH, {}).get("parts", [])
    prev = _load(OUT_PATH, {"schema": 1, "source": "danawa", "parts": {}})
    if not force and not only and prev.get("day") == today and prev.get("complete"):
        print(f"[hardware] 오늘({today}) 가격은 이미 받았다 — 건너뜀(--force 로 다시)", flush=True)
        return {"skipped": True, "total": len(prev.get("parts", {})), "priced": None, "failed": 0}

    targets = [p for p in parts if p.get("price_query") and (not only or p["id"] in only)]
    book = prev.setdefault("parts", {})
    priced = failed = empty = 0
    junk_days: list[tuple[str, str]] = []     # 받아 둔 값이 전부 액세서리라 지운 (날, 부품)
    for i, p in enumerate(targets):
        if i:
            time.sleep(jitter(CRAWL_DELAY_MS, ratio=0.1, floor_ms=CRAWL_DELAY_MS) / 1000)
        rule = p["price_query"]
        try:
            items, offers, used = search_offers(p)
        except Exception as e:  # 한 부품이 실패해도 나머지는 받는다
            failed += 1
            print(f"  [!] {p['id']} — {e}", flush=True)
            continue
        offers = sorted(offers, key=lambda o: o["price"])
        # 묶음으로만 파는 부품(메모리 '32Gx2' 패키지) — 한 개 값으로 나눠 부품의 단위와 맞춘다
        per = int(rule.get("per") or 1)
        if per > 1:
            offers = [{**o, "price": o["price"] // per, "name": f"{o['name']} (÷{per})"} for o in offers]
        rec = book.setdefault(p["id"], {"history": []})
        if used:
            # 중고 시세 — 새 가격과 섞지 않고 따로 남긴다(화면이 '중고 ○원~'으로 곁들인다). 하루 한 줄씩 쌓는다
            used = sorted(used, key=lambda o: o["price"])
            if per > 1:
                used = [{**o, "price": o["price"] // per, "name": f"{o['name']} (÷{per})"} for o in used]
            us = summarize(used)
            rec["used"] = {"day": today, **us,
                           "offers": [{"pcode": o["pcode"], "name": o["name"], "price": o["price"],
                                       "url": PRODUCT_URL.format(pcode=o["pcode"])} for o in used[:USED_KEEP]]}
            uh = [h for h in rec.get("used_history", []) if h.get("d") != today]
            uh.append({"d": today, **us})
            rec["used_history"] = sorted(uh, key=lambda h: h["d"])
        if not offers:
            empty += 1
            rec["last_empty"] = today
            day = _forget_junk(rec, p)
            if day:
                junk_days.append((day, p["id"]))
            print(f"  [ ] {p['id']:<32} 검색 {len(items)}건 중 맞는 매물 없음 — q={rule['q']!r}", flush=True)
            continue
        s = summarize(offers)
        rec.update(day=today, **s,
                   offers=[{"pcode": o["pcode"], "name": o["name"], "price": o["price"], "rank": o["rank"],
                            "url": PRODUCT_URL.format(pcode=o["pcode"])} for o in offers[:KEEP_OFFERS]])
        hist = [h for h in rec.get("history", []) if h.get("d") != today]
        hist.append({"d": today, **s})
        rec["history"] = sorted(hist, key=lambda h: h["d"])
        priced += 1
        print(f"  [+] {p['id']:<32} {s['min']:>10,}원 (중앙 {s['median']:,} · {s['n']}건)", flush=True)

    prev.update(schema=1, source="danawa", day=today, updated_at=datetime.now().isoformat(timespec="seconds"),
                complete=not only and failed == 0)
    stats = {"total": len(targets), "priced": priced, "empty": empty, "failed": failed}
    if dry_run:
        print(f"[hardware] dry-run — 저장 안 함 {stats}", flush=True)
        return stats
    OUT_PATH.write_text(json.dumps(prev, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    try:  # 이중 쓰기 — 실패해도 크롤 단계는 죽지 않는다
        from store.market import hardware as _db
        if _db.enabled():
            _db.ingest(parts, prev, today)
    except Exception as e:
        print(f"[hardware] DB 이중 쓰기 건너뜀: {e}", flush=True)
    _db_forget(junk_days)
    print(f"[hardware] {stats} → {OUT_PATH}", flush=True)
    return stats


# 거르고 나서 진짜 매물이 이만큼도 안 남으면 다른 검색어로 더 찾는다.
MIN_REAL = 3
# 다나와는 국내 정식 카드 이름을 '<제조사> 지포스 RTX 4090 …' · '<제조사> 라데온 RX 7600 …' 꼴로 적는다.
# 'RTX 4090' 으로만 찾으면 단종 칩은 이런 카드보다 이름에 4090 을 넣은 액세서리가 먼저 온다.
FAMILY_KO = {"geforce": "지포스", "radeon": "라데온", "arc": "인텔 아크"}


def fallback_queries(part: dict) -> list[str]:
    """기본 검색어로 진짜 매물이 모자랄 때 차례로 더 찾을 검색어. 부품에 적은 것(price_query.alt)이 먼저."""
    rule = part.get("price_query") or {}
    out = list(rule.get("alt") or [])
    if part.get("category") == "gpu":
        name = part.get("name", "")
        low = name.lower()
        for fam, ko in FAMILY_KO.items():
            if low.startswith(fam):
                out.append(f"{ko} {name[len(fam):].strip()}")      # 'GeForce RTX 4090' → '지포스 RTX 4090'
                break
        else:
            out.append(name)
    q = rule.get("q", "")
    return [x for x in dict.fromkeys(out) if x and x != q]


def search_offers(part: dict) -> tuple[list[dict], list[dict], list[dict]]:
    """부품 하나의 매물 — 기본 검색어로 받고 액세서리를 거른다. 진짜 매물이 MIN_REAL 개 미만이면
    보조 검색어(fallback_queries)로 더 받아 합친다(pcode 로 겹침 제거, 인기 순위는 기본 검색이 앞).
    보조 검색마다 Crawl-delay 를 지킨다. 반환: (기본 검색의 원 결과, 거른 매물, 중고 매물).
    중고는 같은 검색 결과에서 따로 고른다 — 검색을 더 하지 않는다."""
    rule = part["price_query"]
    items = parse(fetch(rule["q"]))
    pool = [items]
    offers = drop_accessories(match(items, rule), part)
    for k, q in enumerate(fallback_queries(part), 1):
        if len(offers) >= MIN_REAL:
            break
        time.sleep(jitter(CRAWL_DELAY_MS, ratio=0.1, floor_ms=CRAWL_DELAY_MS) / 1000)
        got = parse(fetch(q))
        pool.append([{**o, "rank": o["rank"] + 1000 * k} for o in got])
        more = match(pool[-1], rule)
        seen = {o["pcode"] for o in offers}
        # 순위는 검색마다 1부터다 — 보조 검색의 것은 뒤로 민다(기본 검색 1위가 늘 대표 제품 후보)
        offers += [o for o in more if o["pcode"] not in seen]
        offers = drop_accessories(offers, part)
        print(f"      + 보조 검색 {q!r} → 진짜 매물 {len(offers)}건", flush=True)
    used = drop_accessories(match_used([o for got in pool for o in got], rule), part)
    if not offers:
        # 새 제품이 하나도 없다 — 국내 판매가 끝난 단종 칩(RTX 4070). 다나와가 따로 매기는 중고 시세
        # ('지포스 RTX 4070 D6X 12GB (중고)')로 물러선다. 이름의 '(중고)' 로 화면이 '중고 시세' 라고 적는다.
        if used:
            print(f"      + 새 제품이 없어 중고 시세 {len(used)}건으로 물러섬", flush=True)
        offers = used
    return items, offers, used


def _forget_junk(rec: dict, part: dict) -> str | None:
    """지난번에 받아 둔 매물이 지금 거름으로 보면 전부 액세서리였으면 그 값을 지운다 — 남겨 두면
    매물이 안 잡히는 날마다 그 값(9,970원 같은)이 계속 최저가로 뜬다. 지웠으면 그날(DB 에서도 지운다)."""
    if rec.get("offers") and not drop_accessories(rec["offers"], part):
        day = rec.get("day")
        for k in ("offers", "min", "median", "n", "day"):
            rec.pop(k, None)
        rec["history"] = [h for h in rec.get("history", []) if h.get("d") != day]
        return day or ""
    return None


def _db_forget(rows: list[tuple[str, str]]) -> None:
    if not rows:
        return
    try:  # 이중 쓰기 — 실패해도 크롤 단계는 죽지 않는다
        from store.market import hardware as _db
        if _db.enabled():
            _db.forget(rows)
    except Exception as e:
        print(f"[hardware] DB 에서 액세서리 값 지우기 건너뜀: {e}", flush=True)


def refilter() -> dict:
    """받아 둔 매물에 지금의 거름(drop_accessories)을 다시 적용한다. 거름을 고친 날, 하루치 크롤
    (부품 ~70개 × 10초)을 기다리지 않고 화면의 엉터리 값을 걷어 낸다. 그날 줄(history)도 다시 센다.
    지난날 줄은 매물이 남아 있지 않아 다시 셀 수 없다 — 그대로 둔다."""
    parts = {p["id"]: p for p in _load(PARTS_PATH, {}).get("parts", [])}
    doc = _load(OUT_PATH, {"parts": {}})
    changed = 0
    cleared: list[tuple[str, str]] = []
    for pid, rec in (doc.get("parts") or {}).items():
        p = parts.get(pid)
        if not p or not rec.get("offers"):
            continue
        day = _forget_junk(rec, p)
        if day is not None:
            cleared.append((day, pid))
            print(f"  [-] {pid:<32} 받아 둔 매물이 전부 액세서리 — 값을 지움", flush=True)
            continue
        kept = drop_accessories(rec["offers"], p)
        if len(kept) == len(rec["offers"]):
            continue
        s = summarize(kept)
        rec.update(offers=kept, **s)
        rec["history"] = [{**h, **s} if h.get("d") == rec.get("day") else h for h in rec.get("history", [])]
        changed += 1
        print(f"  [~] {pid:<32} {s['min']:>10,}원 (중앙 {s['median']:,} · {s['n']}건)", flush=True)
    OUT_PATH.write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    try:  # 이중 쓰기 — run() 과 같다
        from store.market import hardware as _db
        if _db.enabled() and doc.get("day"):
            _db.ingest(list(parts.values()), doc, doc["day"])
    except Exception as e:
        print(f"[hardware] DB 이중 쓰기 건너뜀: {e}", flush=True)
    _db_forget(cleared)
    stats = {"changed": changed, "cleared": len(cleared)}
    print(f"[hardware] refilter {stats} → {OUT_PATH}", flush=True)
    return stats


_FIXTURE = """
<li id="productItem100" class="prod_item">
 <input type="hidden" id="productItem_categoryInfo_100" value="PC 주요 부품_RAM" />
 <input type="hidden" id="min_price_100" value="180000" />
 <p class="prod_name"><a href="#">삼성전자 DDR5-5600</a></p>
 <div class="prod_pricelist"><ul>
  <li id="productInfoDetail_101"><p class="price_sect"><a><strong>790,390</strong>원</a></p>
   <p class="memory_sect"><span class="text"> 32GB </span></p></li>
  <li id="productInfoDetail_102"><p class="price_sect"><a><strong>349,900</strong>원</a></p>
   <p class="memory_sect"><span class="text"> 16GB </span></p></li>
  <li id="productInfoDetail_103"><p class="price_sect"><a><strong>338,510</strong>원</a></p>
   <p class="memory_sect"><span class="text"> 16GB 중고 </span></p></li>
 </ul></div>
</li>
<li id="productItem200" class="prod_item">
 <input type="hidden" id="productItem_categoryInfo_200" value="PC 주요 부품_파워" />
 <input type="hidden" id="min_price_200" value="148840" />
 <p class="prod_name"><a href="#">마이크로닉스 Classic II 850W 80PLUS골드 풀모듈러 ATX3.1</a></p>
</li>
"""


def selftest() -> int:
    """파서·거름 규칙 점검 — 다나와 마크업이 바뀌면 여기서 먼저 깨진다."""
    items = parse(_FIXTURE)
    assert [i["pcode"] for i in items] == ["101", "102", "103", "200"], items
    ram16 = match(items, {"cate": "RAM", "must": ["DDR5-5600", "16GB"]})
    assert [i["pcode"] for i in ram16] == ["102"], ram16  # 32GB 옵션·중고는 빠진다
    psu = match(items, {"cate": "파워", "must": ["850W", "GOLD|골드"]})
    assert [i["price"] for i in psu] == [148840], psu  # 한글 '골드' 도 GOLD 로 본다
    assert summarize(ram16) == {"min": 349900, "median": 349900, "n": 1}

    # 새 마크업(2026-11~, Next.js RSC) — 같은 상품을 같은 결과로 읽어야 한다
    products = [
        {"productSeq": 100, "productName": "삼성전자 <b>DDR5</b>-5600", "minPrice": 180000,
         "categoryNameList": ["PC 주요 부품", "RAM"],
         "bundleList": [{"productSeq": "101", "minPrice": 790390, "bundleName": "32GB"},
                        {"productSeq": "102", "minPrice": 349900, "bundleName": "16GB"},
                        {"productSeq": "103", "minPrice": 338510, "bundleName": "16GB 중고"}]},
        {"productSeq": 200, "productName": "마이크로닉스 Classic II 850W 80PLUS골드 풀모듈러 ATX3.1",
         "minPrice": 148840, "categoryNameList": ["PC 주요 부품", "파워"], "bundleList": []},
        # 옵션이 하나뿐인 메모리 — 용량은 상품 자신의 bundleName 에 있다
        {"productSeq": 300, "productName": "KLEVV DDR5-6000 CL30 패키지", "minPrice": 189000,
         "categoryNameList": ["PC 주요 부품", "RAM", "DDR5"], "bundleName": "<b>16GB</b>", "bundleList": []},
    ]
    # 실제 페이로드처럼 공백 없이(separators) — "products":[{ 로 찾는다
    payload = json.dumps(json.dumps({"x": 1, "products": products}, ensure_ascii=False,
                                    separators=(",", ":")))[1:-1]
    rsc = f'<script>self.__next_f.push([1,"{payload}"])</script>'
    items2 = parse(rsc)
    assert [i["pcode"] for i in items2] == ["101", "102", "103", "200", "300"], items2
    assert [i["pcode"] for i in match(items2, {"cate": "RAM", "must": ["DDR5-6000", "16GB"]})] == ["300"]
    assert [i["pcode"] for i in match(items2, {"cate": "RAM", "must": ["DDR5-5600", "16GB"]})] == ["102"]
    assert [i["price"] for i in match(items2, {"cate": "파워", "must": ["850W", "GOLD|골드"]})] == [148840]
    # 중고 — 상품 안의 중고 옵션('16GB 중고')과 따로 매기는 중고 시세('… (중고)')를 둘 다 잡고, 새 매물에는 안 섞는다
    assert [i["pcode"] for i in match_used(items2, {"cate": "RAM", "must": ["DDR5-5600", "16GB"]})] == ["103"]
    sold = [{"pcode": "900", "name": "지포스 RTX 4070 D6X 12GB (중고)", "price": 520000, "cate": "그래픽카드", "rank": 1}]
    assert [i["pcode"] for i in match_used(sold, {"cate": "그래픽카드", "must": ["4070"]})] == ["900"]
    assert match(sold, {"cate": "그래픽카드", "must": ["4070"]}) == []
    print("[hardware] selftest ok")
    return 0


def main(argv: list[str]) -> int:
    if "--selftest" in argv:
        return selftest()
    if "--refilter" in argv:
        refilter()
        return 0
    only = None
    if "--only" in argv:
        only = set(argv[argv.index("--only") + 1].split(","))
    stats = run(force="--force" in argv, only=only, dry_run="--dry-run" in argv)
    return 1 if stats.get("failed") else 0


if __name__ == "__main__":
    raise SystemExit(main(_sys.argv[1:]))
