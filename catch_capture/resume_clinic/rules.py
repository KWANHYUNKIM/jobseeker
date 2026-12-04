"""굳은 규칙 — 모델보다 먼저, 늘 이긴다. 규칙마다 고정 id 가 있어서 결정 기록에 그대로 남는다.

R-DOC-*  서류 낱말(이력서·포트폴리오·자소서·채용공고 분석) — 없으면 X-NOTDOC
R-DEV-*  개발 낱말 — 제목·채널 이름·설명 어디에도 없으면 X-NOTDEV
X-*      제외(날짜·길이·언어·학원·광고·본인 시연·삭제 요청)
"""
from __future__ import annotations

import re
from datetime import date

from store.jobs.facets import classify_roles

from . import store

TOPIC_RULES: list[tuple[str, str, re.Pattern]] = [
    ("R-DOC-POSTING", "posting", re.compile(r"채용\s*공고.{0,12}(분석|데이터)|공고\s*[\d,]+\s*(개|건|만)|채용\s*시장|채용\s*트렌드")),
    ("R-DOC-PORTFOLIO", "portfolio", re.compile(r"포트폴리오|포폴")),
    ("R-DOC-COVER", "cover_letter", re.compile(r"자소서|자기\s*소개서|지원\s*동기")),
    ("R-DOC-RESUME", "resume", re.compile(r"이력서|레쥬메|레주메|경력\s*기술서|서류\s*(합격|탈락|전형|광탈|통과)|서류에서|첨삭", re.I)),
]

DEV = re.compile(
    r"(?<!비)개발자|(?<!비)개발\s*(직군|취업|신입)|백엔드|프론트(엔드)?|풀스택|데이터\s*(엔지니어|분석가|사이언티스트)|AI\s*엔지니어|"
    r"머신\s*러닝|ML\s*엔지니어|임베디드|펌웨어|정보\s*보안|보안\s*(엔지니어|취업)|QA|테스트\s*엔지니어|"
    r"게임\s*(클라이언트|서버|프로그래머|개발)|DevOps|데브옵스|클라우드\s*엔지니어|SRE|iOS|안드로이드|모바일\s*개발|"
    r"코딩|프로그래머|소프트웨어|SW\s*(개발|엔지니어)|IT\s*(취업|기업|업계)|네카라|토스|카카오|컴공|비전공",
    re.I)

ACADEMY = re.compile(
    r"아카데미|academy|학원|부트캠프|교육원|교육센터|국비|내일배움|인재원|캠퍼스|아이티윌|메타코드|이젠|ITUP|"
    r"직업전문학교|평생교육|그린컴퓨터|쌍용교육|멋쟁이사자|스파르타|코드잇|제로베이스|에어클래스",
    re.I)
AD = re.compile(r"#\s*광고|유료\s*광고|광고\s*포함|광고\s*표기|제작비를\s*지급|협찬|#ad\b|#sponsored", re.I)
SELF_DEMO = re.compile(r"(포트폴리오|포폴)\s*(영상|시연)|시연\s*영상|\[\s*(포트폴리오|포폴)[^\]]*\]|포트폴리오\s*\(")
ANALYSIS = re.compile(r"합격|첨삭|방법|기준|특징|팁|이유|만드는|만들기|쓰는|작성|피드백|리뷰|비교|체크|실수|전략|가이드|공개")
HANGUL = re.compile(r"[가-힣]")
_NOT_GROUP = re.compile(r"AI\s*시대|AI\s*활용|AI\s*로|AI\s*가|AI\s*에게|AI\s*툴|챗\s*GPT|클로드|Claude|제미나이|채용\s*공고\s*데이터|데이터\s*분석가\s*\d|데이터를", re.I)
MIN_SECONDS = 120


def topic_of(text: str) -> tuple[str | None, list[str]]:
    hits = [rid for rid, _, p in TOPIC_RULES if p.search(text)]
    for rid, topic, p in TOPIC_RULES:
        if p.search(text):
            return topic, hits
    return None, hits


def groups_of(title: str, extra: str = "") -> list[str]:
    """facets.classify_roles(뷰어 직군 필터와 같은 규칙)를 감싼다 — 'AI 시대' 같은 말이 AI/ML 로 잘못 붙는 걸 먼저 지운다."""
    clean = _NOT_GROUP.sub(" ", f"{title} {extra}")
    roles = [r for r in classify_roles(clean) if r in store.GROUPS]
    return roles or [store.COMMON]


def check(item: dict, opt: set[str] | None = None, wf: date | None = None) -> tuple[str | None, list[str], str | None]:
    """(제외 코드 또는 None, 맞은 규칙 id들, 주제). 제외 코드가 있으면 모델에 묻지 않는다."""
    title = item.get("title") or ""
    channel = item.get("channel") or ""
    desc = item.get("caption") or item.get("description") or ""
    text = f"{title}\n{desc[:400]}"
    hits: list[str] = []
    opt = opt if opt is not None else store.optout()
    if {item["id"], item.get("channel_id") or "-"} & opt:
        return "X-OPTOUT", ["X-OPTOUT"], None
    pub = item.get("published_on")
    if not pub:
        return "X-NODATE", ["X-NODATE"], None
    if pub < (wf or store.window_from()).isoformat():
        return "X-DATE", ["X-DATE"], None
    if item["source"] == "youtube" and (item.get("duration_s") or 0) and item["duration_s"] < MIN_SECONDS:
        return "X-SHORT", ["X-SHORT"], None
    if not HANGUL.search(title + desc[:200]):
        return "X-LANG", ["X-LANG"], None
    if ACADEMY.search(channel) or (item["source"] == "instagram" and ACADEMY.search(desc[:300])):
        return "X-ACADEMY", ["X-ACADEMY"], None
    if AD.search(text):
        return "X-AD", ["X-AD"], None
    topic, thits = topic_of(text)
    hits += thits
    if not topic:
        return "X-NOTDOC", hits + ["X-NOTDOC"], None
    if not DEV.search(f"{text}\n{channel}"):
        return "X-NOTDEV", hits + ["X-NOTDEV"], topic
    hits.append("R-DEV")
    if topic == "portfolio" and SELF_DEMO.search(title) and not ANALYSIS.search(title):
        return "X-SELF-DEMO", hits + ["X-SELF-DEMO"], topic
    return None, hits, topic
