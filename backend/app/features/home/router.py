"""메인 화면 API.

    GET /api/home                      회사 카드(규모 칩 건수 포함) + 로고 띠 + 구역(TOP 50 의 앞 10건)
        ?size=대기업&industry=금융&sort=popular|new|count&limit=48&offset=0&always=exclude|only
    GET /api/home/company/{slug}       회사 하나의 모집중 IT 공고 — 오른쪽 패널
    GET /api/home/gems                 숨은 알짜 회사 — 덜 알려진 중소·중견 중 문화·트렌드·급여가 갖춰진 곳
    GET /api/home/sectors?limit=9      회사 유형별 — 유형 10개(SI·컨설팅·금융·방산·공공…) + IT 스타트업 안의 하는 일, 카드 앞 limit 곳
    GET /api/home/sectors/{key}?offset=0&limit=24   유형 하나의 회사 목록(모두 보기). 예전 key(si·bank…)도 받는다
    GET /api/home/section/{key}        구역 하나의 TOP 50(신입·경력·오늘 뜬·인턴·업종…) — 더보기

모집중인 IT 공고만 센다(직군이 '기타' 뿐인 공고 제외). 해외 근무 위주 회사는 규모 대신 '해외 기업'.
"""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Path, Query

from app.features.home import gems as gems_service
from app.features.home import sectors as sectors_service
from app.features.home import service
from app.features.home.industry import INDUSTRIES

router = APIRouter(prefix="/api/home", tags=["home"])

# 받는 값은 전부 허용 목록으로 좁힌다 — 밖에 열린 API 라, 모르는 값은 계산까지 가기 전에 422 로 돌려보낸다.
Size = Literal["", "대기업", "중견기업", "중소기업", "해외 기업"]
Sort = Literal["popular", "new", "count"]
Industry = Literal[("",) + INDUSTRIES]  # type: ignore[valid-type]
SLUG = r"^[a-z0-9][a-z0-9-]{0,79}$"                       # store/db/slug.py 가 만드는 ASCII 슬러그
SECTOR = r"^[a-z][a-z-]{0,39}$"                           # sectors.TYPES·SUBS key(예전 key 포함)
SECTION = r"^(entry|experienced|today|intern|midsmall|overseas|always|ind:[^/]{1,20})$"
Always = Literal["", "exclude", "only"]


@router.get("")
def home(size: Size = "", industry: Industry = "", sort: Sort = "popular",
         limit: int = Query(48, ge=1, le=200), offset: int = Query(0, ge=0, le=5000),
         always: Always = "") -> dict:
    return service.home(size=size, industry=industry, sort=sort, limit=limit, offset=offset, always=always)


@router.get("/gems")
def gems(limit: int = Query(8, ge=1, le=40)) -> dict:
    return gems_service.gems(limit=limit)


@router.get("/sectors")
def sectors(limit: int = Query(9, ge=1, le=16)) -> dict:
    return sectors_service.sectors(limit=limit)


@router.get("/sectors/{key}")
def sector(key: str = Path(pattern=SECTOR), offset: int = Query(0, ge=0, le=5000),
           limit: int = Query(24, ge=1, le=60)) -> dict:
    return sectors_service.sector(key, offset=offset, limit=limit)


@router.get("/company/{slug}")
def company(slug: str = Path(pattern=SLUG)) -> dict:
    return service.company(slug)


@router.get("/section/{key}")
def section(key: str = Path(pattern=SECTION)) -> dict:
    return service.section(key)
