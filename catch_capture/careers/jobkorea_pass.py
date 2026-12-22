"""잡코리아 합격자소서의 '합격자 정보' — 합격한 사람의 스펙 칸만 모은다(자소서 글은 받지 않는다).

    python -m careers.jobkorea_pass run [--posts 300]   # 새 글 + 옛 쪽 거슬러 읽기(회차당 상한)
    python -m careers.jobkorea_pass all                  # 끝 쪽까지 다 읽는다(처음 한 번, 약 8천 건·3~4시간)

- 목록 /starter/passassay?Page=N(쪽당 20건) → 상세 /starter/PassAssay/View/<번호> 의 ul.specLists 와 머리줄
  ('2022년 하반기 신입 백엔드개발자')·회사 이름만 읽는다. robots.txt(User-agent: *)는 회차마다 다시 읽어 막힌 길은 열지 않는다.
- 남기는 것: 칸 값(학교 지역·유형·전공·학점/만점·어학·자격증 수·경험 횟수)과 회사·시기·직무. 자소서 글·조회수·글쓴이는 버린다.
- 한 사람이 여러 회사 합격자소서를 올리면 스펙 칸이 똑같다 — 지우지 않고 그대로 두고, 학습·비교에서 스펙 지문으로 묶는다.
- 기록: var/careers/jk_pass.jsonl(독취사 기록과 같은 모양, src='jobkorea', article='jk-<번호>') → store.ingest.dokchi 가 DB 로.
"""
from __future__ import annotations

import argparse
import html
import json
import random
import re
import time
import urllib.error
import urllib.request

from . import store
from .dokchi import company as known_company, job_family

BASE = "https://www.jobkorea.co.kr"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
SPECS = store.DIR / "jk_pass.jsonl"
STATE = store.DIR / "jk_pass_state.json"       # {"next_page": 옛 쪽 커서, "gone": [지워진 번호]}
GAP = (1.2, 2.0)

_HEAD = re.compile(r"(\d{4})년\s*(상반기|하반기)?\s*(신입|경력|인턴)?\s*(.*)")
_SCHOOL = re.compile(r"^(수도권|서울|지방|해외)?\s*(\d)년$|^(대학원|고졸|해외대학)$")
_COUNT = {"인턴": "intern_n", "수상": "awards", "자원봉사": "volunteer", "해외경험": "abroad_n", "동아리": "clubs",
          "교내활동": "campus", "사회활동": "social"}
_ACTIVITY = ("awards", "volunteer", "clubs", "campus", "social")


def fetch(path: str) -> str:
    req = urllib.request.Request(BASE + path, headers={"User-Agent": UA, "Accept-Language": "ko-KR,ko;q=0.9"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8", "replace")


def robots():
    from crawlers.alba.common import Robots
    return Robots(fetch("/robots.txt"))


def list_ids(page: int) -> list[int]:
    t = fetch(f"/starter/passassay?Page={page}")
    return list(dict.fromkeys(int(x) for x in re.findall(r"PassAssay/View/(\d+)", t)))


def _clean_company(name: str) -> str | None:
    name = re.sub(r"\(주\)|㈜|주식회사|\(유\)|\(재\)|\(사\)", "", html.unescape(name or "")).strip()
    return (known_company(name) or name) or None


def parse(pid: int, page: str) -> dict | None:
    """상세 쪽 → 스펙 기록. 합격자 정보 칸이 없으면(지운 글·빈 쪽) None."""
    ul = re.search(r'<ul class="specLists">([\s\S]*?)</ul>', page)
    if not ul:
        return None
    items = [html.unescape(re.sub(r"<[^>]+>", "", x)).strip() for x in re.findall(r"<li(?: class=\"\")?>([\s\S]*?)</li>", ul.group(1))]
    head = re.search(r"</strong>\s*<em>([^<]*)</em>", page)
    co = re.search(r'title="기업 홈 이동">([^<]*)<', page)
    m = _HEAD.match(html.unescape(head.group(1)).strip()) if head else None
    role = (m.group(4).strip() if m else None) or None
    rec = {"src": "jobkorea", "menu": 0, "article": f"jk-{pid}", "stage": "합격",
           "period": f"{m.group(1)}년 {m.group(2) or ''}".strip() if m else None,
           "company": _clean_company(co.group(1)) if co else None, "role": role,
           "job_family": job_family(role or ""), "hire_type": (m.group(3) if m else None),
           "school_type": None, "school_region": None, "national": None, "major": None, "gpa": None, "gpa_max": None,
           "toeic": None, "speaking": None, "certs": [], "intern": None, "abroad": None, "activities": None, "parttime": None,
           "extras": {}, "template": True, "at": time.strftime("%Y-%m-%d")}
    for it in items:
        if not it or "읽음" in it:
            continue
        if s := _SCHOOL.match(it):
            rec["school_region"] = s.group(1) or ("해외" if s.group(3) == "해외대학" else None)
            rec["school_type"] = {"4": "4년제", "2": "전문대", "3": "전문대"}.get(s.group(2) or "", None) or \
                {"대학원": "대학원", "고졸": "고졸", "해외대학": "4년제"}.get(s.group(3) or "")
        elif g := re.match(r"학점\s*([\d.]+)\s*/\s*([\d.]+)", it):
            rec["gpa"], rec["gpa_max"] = g.group(1), g.group(2)
        elif t := re.match(r"토익\s*(\d{3})", it):
            rec["toeic"] = t.group(1)
        elif sp := re.match(r"(토스|오픽)\s*(?:Level\s*)?(\S+)", it, re.I):
            rec["speaking"] = f"Lv{sp.group(2)}" if sp.group(1) == "토스" else sp.group(2).upper()
        elif c := re.match(r"자격증\s*(\d+)\s*개", it):
            rec["extras"]["cert_n"] = int(c.group(1))
        elif lg := re.match(r"제\s*2\s*외국어\s*(\d+)\s*개", it):
            rec["extras"]["lang2"] = int(lg.group(1))
        elif n := re.match(r"(\S+)\s*(\d+)\s*회$", it):
            key = _COUNT.get(n.group(1))
            if key:
                rec["extras"][key] = int(n.group(2))
        elif rec["major"] is None and re.search(r"[가-힣]", it) and len(it) <= 30:
            rec["major"] = it
    ex = rec["extras"]
    rec["intern"] = True if ex.get("intern_n") else None
    rec["abroad"] = True if ex.get("abroad_n") else None
    rec["activities"] = True if any(ex.get(k) for k in _ACTIVITY) else None
    return rec


def _state() -> dict:
    return json.loads(STATE.read_text("utf-8")) if STATE.exists() else {"next_page": 1, "gone": []}


def _known() -> set[str]:
    if not SPECS.exists():
        return set()
    return {json.loads(ln)["article"] for ln in SPECS.read_text("utf-8").splitlines() if ln.strip()}


def _pause() -> None:
    time.sleep(random.uniform(*GAP))


def run(posts: int = 300, until_end: bool = False) -> dict:
    """1쪽부터 새 글을 받고(이미 본 글만 있는 쪽을 만나면 멈춘다), 남은 몫으로 옛 쪽 커서를 이어 간다."""
    rb = robots()
    if not rb.allowed(BASE + "/starter/passassay") or not rb.allowed(BASE + "/starter/PassAssay/View/1"):
        print("잡코리아 robots 가 합격자소서를 막았어요 — 이번 회차는 건너뜀", flush=True)
        return {"got": 0, "blocked": True}
    st, known = _state(), _known()
    gone = set(st.get("gone", []))
    got = read = 0

    def take(ids: list[int]) -> bool:
        nonlocal got, read
        for pid in ids:
            if f"jk-{pid}" in known or pid in gone:
                continue
            if not until_end and read >= posts:
                return False
            _pause()
            try:
                rec = parse(pid, fetch(f"/starter/PassAssay/View/{pid}"))
            except (urllib.error.URLError, TimeoutError) as e:
                print(f"  {pid} 못 읽음: {type(e).__name__}", flush=True)
                continue
            read += 1
            if rec is None:
                gone.add(pid)
                continue
            with SPECS.open("a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            known.add(rec["article"])
            got += 1
        return True

    page = 1
    while page < st["next_page"]:                 # 새 글: 앞쪽부터, 전부 아는 쪽이 나오면 그만
        _pause()
        ids = list_ids(page)
        if not ids or all(f"jk-{i}" in known or i in gone for i in ids):
            break
        if not take(ids):
            break
        page += 1
    page = st["next_page"]
    while until_end or read < posts:              # 옛 쪽: 커서부터 끝까지 거슬러 간다
        _pause()
        ids = list_ids(page)
        if not ids:                               # 끝 쪽을 넘었다 — 커서는 그대로(새 글은 앞에 쌓여 옛 글을 뒤로 밀 뿐이라 건너뛰는 글은 없다)
            st["done_at"] = time.strftime("%Y-%m-%dT%H:%M:%S")
            break
        if not take(ids):
            break
        page += 1
        st["next_page"] = page
        STATE.write_text(json.dumps({**st, "gone": sorted(gone)}, ensure_ascii=False), "utf-8")
    st["next_page"] = page
    STATE.write_text(json.dumps({**st, "gone": sorted(gone)}, ensure_ascii=False), "utf-8")
    print(f"잡코리아 합격자소서 스펙 {got}건 (상세 {read}건 읽음, 옛 쪽 커서 {page})", flush=True)
    _to_db()
    return {"got": got, "read": read, "next_page": page}


def _to_db() -> None:
    try:
        from store.ingest.dokchi import sync
        print(f"  DB {sync()}", flush=True)
    except Exception as e:  # noqa: BLE001 — DB 가 내려가 있어도 회차는 끝난다
        print(f"  DB 적재 실패: {type(e).__name__}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", nargs="?", default="run", choices=["run", "all"])
    ap.add_argument("--posts", type=int, default=300)
    a = ap.parse_args()
    run(posts=a.posts, until_end=a.cmd == "all")


if __name__ == "__main__":
    main()
