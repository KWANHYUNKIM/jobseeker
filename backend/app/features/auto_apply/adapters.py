"""어느 지원 방식(어댑터)으로 내는가 — 공고 주소·본문으로 정한다. 순수 함수(DB 없음).

묶음(group)은 설정의 사이트별 켜기 단위이고, 위험도는 auto-apply-mechanics.md 의 판정(정지 위험)을 옮긴 것이다.
원티드는 약관이 봇 로그인·매크로를 금지해 '높음' — 기본 꺼짐(043 의 sites 기본값).
"""
from __future__ import annotations

import re
from urllib.parse import urlparse

ADAPTERS = ("greenhouse", "lever", "ashby", "email", "saramin", "jobkorea", "wanted", "portal")
GROUP = {"greenhouse": "ats", "lever": "ats", "ashby": "ats", "email": "email", "saramin": "saramin",
         "jobkorea": "jobkorea", "wanted": "wanted", "portal": "portal"}
GROUPS = ("ats", "email", "saramin", "jobkorea", "portal", "wanted")
RISK = {"ats": "low", "email": "low", "saramin": "mid", "jobkorea": "mid", "portal": "mid", "wanted": "high"}
LABEL = {"ats": "회사 채용 페이지(Greenhouse·Lever·Ashby)", "email": "이메일 지원 공고", "saramin": "사람인 즉시지원",
         "jobkorea": "잡코리아 즉시지원", "portal": "점핏·그리팅·자체 채용 포털", "wanted": "원티드"}
HOW = {"ats": "공개 지원서 · 로그인 없음 · 이력서 PDF 첨부", "email": "내 Gmail(로그인된 브라우저)로 이력서 PDF와 본문 발송",
       "saramin": "사이트에 저장한 이력서로 지원 · 도우미 브라우저에 한 번 로그인", "jobkorea": "사이트에 저장한 이력서로 지원 · 도우미 브라우저에 한 번 로그인",
       "portal": "회사마다 폼이 달라 채운 뒤 내가 확인", "wanted": "약관이 봇 로그인·매크로를 금지 — 계정 정지 가능"}

_EMAIL_APPLY = re.compile(r"(이메일|e-?mail|메일)\s*(로)?\s*(지원|접수|제출)|지원\s*방법\s*[:：]?\s*(이메일|e-?mail)", re.I)
_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


def _host(url: str) -> str:
    try:
        return (urlparse(url).hostname or "").lower()
    except ValueError:
        return ""


def apply_email(text: str | None) -> str | None:
    """본문이 '이메일로 지원'이라고 말하고 주소가 있으면 그 주소(첫 것). 아니면 None."""
    t = text or ""
    if not _EMAIL_APPLY.search(t):
        return None
    m = _EMAIL.search(t)
    return m.group(0) if m else None


def adapter_of(url: str, text: str | None = None) -> str:
    h = _host(url)
    if h.endswith("greenhouse.io"):
        return "greenhouse"
    if h.endswith("lever.co"):
        return "lever"
    if h.endswith("ashbyhq.com"):
        return "ashby"
    if h.endswith("wanted.co.kr"):
        return "wanted"
    if h.endswith("jobkorea.co.kr"):
        return "jobkorea"
    if h == "jumpit.saramin.co.kr":
        return "portal"
    if h.endswith("saramin.co.kr"):
        return "saramin"
    if apply_email(text):
        return "email"
    return "portal"


def describe(url: str, text: str | None = None) -> dict:
    a = adapter_of(url, text)
    g = GROUP[a]
    return {"adapter": a, "group": g, "risk": RISK[g], "label": LABEL[g]}
