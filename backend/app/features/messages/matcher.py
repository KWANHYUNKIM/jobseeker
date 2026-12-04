"""들어온 메시지 → 어디서 왔나 · 어느 공고인가 · 내 어느 지원인가.

메시지가 들어오는 순간(붙여넣기·Gmail) 한 번 돈다. 근거는 우리가 이미 가진 것뿐:
  ① 글 속 링크 — 출처 사이트(호스트)와 공고 번호를 그대로 읽는다. 크롤한 알바 공고(viewer_doc alba.json)와 주소로 맞춘다.
  ② 낱말 겹침 — 내 지원 기록(공고 이름·회사)과, 링크가 없으면 모집 중 알바 공고 제목과 겹치는 낱말 비율로 고른다.
확실할 때만(점수 문턱) 잇고, 아니면 후보만 돌려준다 — 사람이 고친다.
"""
from __future__ import annotations

import re
from urllib.parse import unquote, urlsplit

SITE_BY_HOST = [
    ("daangn.com", "당근"), ("karrotmarket", "당근"), ("alba.co.kr", "알바천국"), ("albamon.com", "알바몬"),
    ("saramin.co.kr", "사람인"), ("jobkorea.co.kr", "잡코리아"), ("wanted.co.kr", "원티드"),
    ("jumpit", "점핏"), ("thinkcontest", "씽굿"), ("wevity", "위비티"), ("contestkorea", "콘테스트코리아"),
]
APP_MIN = 0.5     # 지원 기록: 제목 낱말의 절반 이상 겹치거나 회사 이름이 들어 있으면
POST_MIN = 0.6    # 알바 공고(링크 없이 제목만): 제목 낱말의 60% 이상
_STOP = {"모집", "채용", "구합니다", "구해요", "알바", "아르바이트", "급구", "단기", "장기", "가능", "합니다", "있습니다",
         "안녕하세요", "감사합니다", "지원", "공고", "관련", "문의", "주세요"}
_URL = re.compile(r"https?://[^\s<>\"')\]]+")


def tokens(text: str) -> set[str]:
    return {t for t in re.findall(r"[0-9A-Za-z가-힣]+", (text or "").lower()) if len(t) >= 2 and t not in _STOP}


def urls(text: str) -> list[str]:
    return [u.rstrip(".,") for u in _URL.findall(text or "")]


def site_of(url: str) -> str | None:
    host = urlsplit(url).netloc.lower()
    return next((name for key, name in SITE_BY_HOST if key in host), None)


def _overlap(msg: set[str], title: str) -> float:
    t = tokens(title)
    return len(msg & t) / len(t) if t else 0.0


def _norm(url: str) -> str:
    """비교용 주소 — 스킴·www·쿼리·끝의 /apply·/ 를 떼고 한글은 풀어 둔다(당근 지원 화면 = 공고 주소 + /apply)."""
    u = urlsplit(unquote(url))
    path = re.sub(r"/(apply|applications?)/?$", "", u.path).rstrip("/")
    return u.netloc.lower().removeprefix("www.").removeprefix("m.") + path


def _slug_id(post: dict) -> str | None:
    """공고 id 의 원본 번호(daangn-7novieaiynx7 → 7novieaiynx7). 6자 미만이면 우연히 겹칠 수 있어 안 쓴다."""
    tail = (post.get("id") or "").split("-", 1)[-1]
    return tail if len(tail) >= 6 else None


def _num_tail(url: str) -> str | None:
    m = re.findall(r"\d{4,}", urlsplit(url).path + "?" + urlsplit(url).query)
    return m[-1] if m else None


def match(text: str, applications: list[dict], alba_posts: list[dict]) -> dict:
    """{"site", "post": {id,title,url,sido,sigungu,pay}|None, "application_id", "score", "why"}."""
    msg = tokens(text)
    links = urls(text)
    site = next((s for s in (site_of(u) for u in links) if s), None)
    post, why = None, []

    # ① 링크로 공고 찾기 — 같은 주소, 또는 같은 출처의 같은 공고 번호
    for u in links:
        num = _num_tail(u)
        for p in alba_posts:
            pu = p.get("url") or ""
            sid = _slug_id(p)
            if pu and (_norm(pu) == _norm(u)
                       or (num and num == _num_tail(pu) and site_of(pu) == site_of(u))
                       or (sid and site_of(pu) == site_of(u) and re.search(rf"[-/=]{re.escape(sid)}(?:[/?#]|$)", unquote(u)))):
                post = p
                why.append("링크 주소가 모아 둔 공고와 같아요")
                break
        if post:
            break

    # ② 링크가 없으면 모집 중 알바 공고 제목과 낱말 겹침
    if not post and msg:
        best = max(((p, _overlap(msg, p.get("title", ""))) for p in alba_posts if p.get("status") == "open"),
                   key=lambda x: x[1], default=(None, 0.0))
        if best[0] is not None and best[1] >= POST_MIN and len(tokens(best[0].get("title", ""))) >= 2:
            post = best[0]
            why.append(f"공고 제목 낱말이 {round(best[1] * 100)}% 겹쳐요")
    if post and not site:
        site = {"daangn": "당근", "albacheonguk": "알바천국", "albamon": "알바몬", "saramin": "사람인",
                "jobkorea": "잡코리아"}.get(post.get("source") or "daangn")

    # ③ 내 지원 기록 — 공고 id(ref_id)가 같으면 바로, 아니면 제목·회사 겹침
    app_id, score = None, 0.0
    if post:
        hit = next((a for a in applications if a.get("ref_id") == post.get("id")), None)
        if hit:
            app_id, score = hit["id"], 1.0
            why.append("이 공고에 낸 지원이 있어요")
    if app_id is None and msg:
        for a in applications:
            s = _overlap(msg, a.get("title", ""))
            if a.get("company") and tokens(a["company"]) and tokens(a["company"]) <= msg:
                s = max(s, 0.8)
            if s > score:
                app_id, score = a["id"], s
        if score < APP_MIN:
            app_id = None
        elif app_id is not None:
            why.append("내 지원 기록의 공고 이름·회사와 겹쳐요")

    slim = None
    if post:
        slim = {k: post.get(k) for k in ("id", "title", "url", "sido", "sigungu", "category")}
        slim["pay"] = (post.get("pay") or {}).get("text")
    return {"site": site, "post": slim, "application_id": app_id, "score": round(score, 2), "why": why}
