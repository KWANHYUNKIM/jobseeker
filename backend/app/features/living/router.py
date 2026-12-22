"""근무지 주변 생활 정보 API — 채용 지도.

    GET /api/living?lat=&lng=[&radius=500]   반경 안 상권(업소 점·업종별 수)·먹자골목·배달 반경별 음식점 수 + 그 시군구 최근 3개월 아파트·오피스텔 시세(요약·단지별)
"""
from __future__ import annotations

from fastapi import APIRouter, Query

from app.features.living import service

router = APIRouter(prefix="/api", tags=["living"])


@router.get("/living")
def living(lat: float = Query(..., ge=33.0, le=38.7), lng: float = Query(..., ge=124.5, le=132.0),
           radius: int = Query(500, ge=100, le=1000)) -> dict:
    return service.living(round(lat, 4), round(lng, 4), radius)


@router.get("/living/complex")
def complex_buildings(sgg: str = Query(..., pattern=r"^\d{5}$"), bjd: str = Query(..., pattern=r"^\d{5}$"),
                      jibun: str = Query(..., pattern=r"^\d{1,4}(-\d{1,4})?$")) -> dict:
    """단지 건물 — 동별 지상·지하 층수·높이·건축면적, 호별 층·전용면적(건축물대장). 화면이 3D 로 쌓는다"""
    return service.complex_buildings(sgg, bjd, jibun)


@router.get("/living/around")
def around_buildings(lat: float = Query(..., ge=33, le=39), lng: float = Query(..., ge=124, le=132),
                     radius: int = Query(450, ge=100, le=800)) -> dict:
    """조망용 주변 건물 — 반경 안 건물 외곽선·지상 층수(브이월드)"""
    return service.around_buildings(round(lat, 4), round(lng, 4), radius)
