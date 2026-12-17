"""인스타 — 캡션·날짜·게시물 코드만 읽는다. 이미지는 한 장도 받지 않는다.

careers 의 전용 크롬(로그인된 ig-chrome, CDP 9333)을 이어받아 읽기만 한다. `careers.instagram.run` 은
카드 이미지를 내려받으므로(지원자 이력서가 찍혀 있을 수 있다) 절대 부르지 않는다.
- 하루 20개, 게시물 사이 6~12초. 로그인 풀림·확인 화면이면 24시간 쉰다.
- 본 것 장부(ig_seen.json)는 결과를 쓴 뒤에만 표시한다 — 읽다 실패한 게시물은 다음에 다시 본다.
- 계정 아이디·@멘션은 메모리에서 지우고, 이메일·전화번호는 저장 전에 가린다.
"""
from __future__ import annotations

import random
import re
import time
from datetime import timedelta
from urllib.parse import quote

from . import store

CDP = "http://127.0.0.1:9333"
TAGS = ["개발자이력서", "개발자포트폴리오", "개발자자소서", "개발자서류합격", "개발자이력서피드백", "신입개발자", "백엔드개발자",
        "프론트엔드개발자", "개발자취업", "개발자이직"]
SEEN = store.DIR / "ig_seen.json"
PAUSE_UNTIL = store.DIR / "ig_pause_until.txt"
DAY_LIMIT = 20
_HANDLE = re.compile(r"@[\w.]+")
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
_PHONE = re.compile(r"01[016789][-.\s]?\d{3,4}[-.\s]?\d{4}")


def scrub(text: str) -> str:
    # 메일을 먼저 가린다 — 아이디(@…)를 먼저 지우면 메일의 앞부분만 남는다
    out = _HANDLE.sub("", _EMAIL.sub("[메일]", text or ""))
    return re.sub(r"[ \t]{2,}", " ", _PHONE.sub("[전화]", out)).strip()


def _paused() -> bool:
    try:
        return store.now() < PAUSE_UNTIL.read_text().strip()
    except FileNotFoundError:
        return False


def _pause_day(reason: str) -> None:
    from datetime import datetime
    until = (datetime.now(store.KST) + timedelta(hours=24)).isoformat(timespec="seconds")
    PAUSE_UNTIL.parent.mkdir(parents=True, exist_ok=True)
    PAUSE_UNTIL.write_text(until)
    raise RuntimeError(f"instagram paused 24h: {reason}")


def _today_count() -> int:
    t = store.today().isoformat()
    return sum(r.get("new", 0) for r in store.read_jsonl(store.RUNS) if r.get("source") == "instagram" and str(r.get("started", "")).startswith(t))


def parse_meta(og_title: str, og_desc: str) -> tuple[str, str]:
    """(표시 이름, 캡션). og:title = 'Instagram의 이름님 : "캡션"'"""
    name, cap = "", ""
    m = re.match(r"\s*Instagram의\s+(.+?)님\s*:\s*[\"“](.*)[\"”]?\s*$", og_title or "", re.S)
    if m:
        name, cap = m.group(1).strip(), m.group(2)
    else:
        m = re.search(r':\s*["“](.*)["”]\s*\.?\s*$', og_desc or "", re.S)
        cap = m.group(1) if m else ""
    return name, cap.rstrip('"” ')


def collect(known: set[str]) -> tuple[list[dict], list[str]]:
    if _paused():
        return [], ["instagram paused (24h back-off)"]
    left = DAY_LIMIT - _today_count()
    if left <= 0:
        return [], []
    import urllib.request
    try:
        urllib.request.urlopen(CDP + "/json/version", timeout=2)
    except Exception:  # noqa: BLE001
        return [], ["ig-chrome (CDP 9333) not running — start careers' 전용 크롬"]
    from playwright.sync_api import sync_playwright
    seen = set(store.load_json(SEEN, []))
    out: list[dict] = []
    errors: list[str] = []
    with sync_playwright() as p:
        b = p.chromium.connect_over_cdp(CDP)
        ctx = b.contexts[0]
        if not any(c["name"] == "sessionid" for c in ctx.cookies("https://www.instagram.com")):
            _pause_day("not logged in")
        page = ctx.new_page()
        try:
            for tag in random.sample(TAGS, 3):
                if len(out) >= left:
                    break
                page.goto(f"https://www.instagram.com/explore/search/keyword/?q={quote('#' + tag)}", wait_until="domcontentloaded")
                time.sleep(random.uniform(4, 7))
                if "challenge" in page.url or "accounts/login" in page.url:
                    _pause_day("challenge/login page")
                codes = []
                for h in page.eval_on_selector_all('a[href*="/p/"]', "els => els.map(e => e.getAttribute('href'))"):
                    m = re.search(r"/p/([\w-]+)/", h or "")
                    if m and m.group(1) not in codes:
                        codes.append(m.group(1))
                for code in codes:
                    if len(out) >= left:
                        break
                    key = f"ig:{code}"
                    if key in known or code in seen:
                        continue
                    try:
                        page.goto(f"https://www.instagram.com/p/{code}/", wait_until="domcontentloaded")
                        time.sleep(random.uniform(3, 5))
                        meta = page.evaluate("""() => ({
                          t: (document.querySelector('meta[property="og:title"]') || {}).content || '',
                          d: (document.querySelector('meta[property="og:description"]') || {}).content || '',
                          time: (document.querySelector('main time[datetime]') || document.querySelector('time[datetime]') || {getAttribute: () => ''}).getAttribute('datetime') || ''})""")
                    except Exception as e:  # noqa: BLE001
                        errors.append(f"post {code}: {e}"[:160])
                        continue
                    name, cap = parse_meta(meta["t"], meta["d"])
                    cap = scrub(cap)
                    item = {"id": key, "source": "instagram", "url": f"https://www.instagram.com/p/{code}/",
                            "title": cap.split("\n")[0][:80], "caption": cap[:1200], "channel": None,
                            "published_on": (meta["time"] or "")[:10] or None, "date_source": "time_tag",
                            "duration_s": None, "tag": tag}
                    store.save_json(store.RAW / f"{code}.json", {"name": name, "caption": cap, "saved": store.now()})
                    out.append(item)
                    known.add(key)
                    seen.add(code)
                    store.save_json(SEEN, sorted(seen))       # 쓴 뒤에만 '봤다'
                    time.sleep(random.uniform(6, 12))
        finally:
            page.close()
    return out, errors


def purge_raw(days: int = 30) -> int:
    """캡션·자막 원문은 30일 뒤 지운다."""
    import os
    cut = time.time() - days * 86400
    n = 0
    for f in [*store.RAW.glob("*.json"), *store.RAW.glob("*.vtt")]:   # 인스타 캡션 + 첨삭 영상 자막(clinic_pairs)
        if os.path.getmtime(f) < cut:
            f.unlink(missing_ok=True)
            n += 1
    return n
