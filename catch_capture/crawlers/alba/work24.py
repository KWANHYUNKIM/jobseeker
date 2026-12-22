"""고용24 채용정보 Open API. WORK24_AUTH_KEY 설정 시 시간선택제만 조회한다.

키는 서버 환경변수로만 받는다. 검색 상한 때문에 누락될 수 있어 마감일이
명시된 건만 싣고, 검색에서 사라진 것만으로 마감시키지 않는다.
"""
from __future__ import annotations

import os
import re
from datetime import datetime
from urllib.parse import urlencode, urlsplit
from xml.etree import ElementTree as ET

from crawlers.alba.common import Source, pay_obj, split_region, today_kst

API = "https://www.work24.go.kr/cm/openApi/call/wk/callOpenApiSvcInfo210L01.do"
KEYWORDS = ("마케팅", "SNS", "콘텐츠", "웹디자인", "영상편집", "쇼핑몰", "웹개발",
            "프로그래머", "데이터", "문서작성", "번역", "AI")


def _date(value: str) -> str | None:
    value = re.sub(r"[./-]", "", value.strip())
    if not re.fullmatch(r"(?:\d{6}|\d{8})", value):
        return None
    try:
        return datetime.strptime(value, "%Y%m%d" if len(value) == 8 else "%y%m%d").date().isoformat()
    except ValueError:
        return None


def parse_list(xml: str, today: str) -> tuple[dict, int]:
    root = ET.fromstring(xml)
    if root.tag != "wantedRoot" or root.findtext("total") is None:
        raise ValueError("고용24 목록 응답을 확인할 수 없습니다")
    rows = {}
    for job in root.findall("wanted"):
        def field(name: str) -> str:
            return (job.findtext(name) or "").strip()

        pid, url = field("wantedAuthNo"), field("wantedInfoUrl")
        deadline = _date(field("closeDt"))
        if (not pid or not deadline or deadline < today or field("empTpCd") not in {"11", "21"}
                or urlsplit(url).scheme != "https"
                or urlsplit(url).hostname not in {"www.work24.go.kr", "work24.go.kr", "www.work.go.kr"}
                or "authkey=" in url.lower()):
            continue
        sido, sigungu = split_region(field("region"))
        posted = _date(field("regDt"))
        rows[pid] = {
            "url": url, "title": field("title"), "sido": sido, "sigungu": sigungu,
            "employment": "시간선택제", "hours": field("holidayTpNm"),
            "posted_at": posted, "deadline": deadline,
            "pay": pay_obj(field("minSal"), field("salTpNm"), field("sal")),
            "lastmod": field("smodifyDtm") or posted or "",
        }
    return rows, int(root.findtext("total"))


class Work24(Source):
    name = "work24"
    label = "고용24"
    listing_open_only = True

    def __init__(self):
        super().__init__()
        self.rows = {}

    def listing(self) -> dict:
        key = os.getenv("WORK24_AUTH_KEY", "").strip()
        if not key:
            raise RuntimeError("고용24 인증키가 설정되지 않았습니다")
        self.rows = {}
        today = today_kst()
        for keyword in KEYWORDS:
            for page in range(1, 4):
                query = urlencode(dict(authKey=key, callTp="L", returnType="XML", startPage=page,
                                       display=100, empTp="11|21", keyword=keyword))
                try:
                    xml = self.http.get(f"{API}?{query}", accept="application/xml")[2]
                    found, total = parse_list(xml, today)
                except Exception:
                    # 요청 URL과 응답에는 인증키가 있을 수 있어 로그에 남기지 않는다.
                    raise RuntimeError("고용24 인증키·API 응답·연결 상태를 확인하세요") from None
                self.rows.update(found)
                if page * 100 >= total:
                    break
        return self.rows

    def detail(self, pid: str, e: dict) -> dict | None:
        return self.rows.get(pid)
