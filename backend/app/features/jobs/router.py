"""공고 API 경로.

    GET /api/jobs?region=서울&role=백엔드&closed=hide&page=1   목록 + 칩 건수
    GET /api/jobs/{site}-{pid}                                 공고 한 건(본문 포함)
    GET /api/jobs/map?region=서울&...                          채용 지도 — 같은 조건의 공고 전부를 회사별로
    GET /api/jobs/lookup?url=...                               url → 주소 키
    GET /api/jobs/all                                          전량(파일 내보내기와 같은 모양, ETag)
"""
from __future__ import annotations

import hashlib

from fastapi import APIRouter, Depends, Header, Path, Query
from fastapi.responses import JSONResponse, Response

from app.features.jobs import service
from app.features.jobs.constants import JOB_KEY_MAX, JOB_KEY_PATTERN
from app.features.jobs.schemas import JobsQuery, jobs_query

router = APIRouter(prefix="/api/jobs", tags=["jobs"])


@router.get("")
def list_jobs(q: JobsQuery = Depends(jobs_query)) -> dict:
    return service.list_jobs(q)


@router.get("/all")
def all_jobs(if_none_match: str | None = Header(None)) -> Response:
    """공고 전량 — 전량을 메모리에 올려 검색·통계를 내는 쪽(agent-mcp·admin)용.

    크다(본문 포함 수십 MB, gzip 으로 줄어든다). 그래서 ETag 를 붙인다 — 바뀐 게 없으면 304 로
    끝나고 DB 를 훑지도 않는다. 뷰어 화면은 이걸 쓰지 않는다(쪽 단위 /api/jobs).
    같은 머신(127.0.0.1:8771)에서만 부른다 — 밖으로 여는 nginx·serve_viewer 는 이 주소를 404 로 막는다(SEC-09).
    """
    etag = f'"{service.fingerprint()}"'
    if if_none_match == etag:
        return Response(status_code=304, headers={"ETag": etag})
    return JSONResponse(service.all_jobs(), headers={"ETag": etag})


@router.get("/map")
def map_points(q: JobsQuery = Depends(jobs_query), if_none_match: str | None = Header(None)) -> Response:
    """채용 지도 — 목록과 같은 조건의 공고 전부를 회사별로(이름·시군구·주소·공고 수·평균 연봉). 쪽·limit 는 무시한다.

    전국이면 회사 5천 곳 가까이(약 1.6 MB, gzip 400 KB)라 지도를 열 때마다 다시 받으면 느리다. 응답 내용으로 ETag 를 단다 —
    좌표는 캐시 밖에서 붙어 DB 지문(fingerprint)만으로는 바뀐 걸 못 가른다. 같으면 304 로 끝낸다."""
    resp = JSONResponse(service.map_points(q))
    etag = f'"{hashlib.blake2b(resp.body, digest_size=12).hexdigest()}"'
    headers = {"ETag": etag, "Cache-Control": "no-cache"}
    # 약한 비교(RFC 9110 13.1.2) — nginx 가 응답을 gzip 으로 다시 압축하면 ETag 앞에 W/ 를 붙이고, 브라우저는 그걸
    # If-None-Match 로 돌려보낸다. 글자 그대로 견주면 운영(nginx 뒤)에서는 304 가 한 번도 안 나간다.
    if if_none_match and etag in {t.strip().removeprefix("W/") for t in if_none_match.split(",")}:
        return Response(status_code=304, headers=headers)
    resp.headers.update(headers)
    return resp


@router.get("/lookup")
def lookup(url: str = Query(..., max_length=2048, description="공고 원문 URL")) -> dict:
    """추천 목록은 url 만 들고 있다 — 그 공고의 주소 키를 돌려준다."""
    return service.lookup(url)


@router.get("/{key}")
def get_job(key: str = Path(..., max_length=JOB_KEY_MAX, pattern=JOB_KEY_PATTERN)) -> dict:
    """공고 한 건(본문 포함). key 는 뷰어 주소의 `/jobs/<사이트>-<번호>` 그 부분이다."""
    return service.get_job(key)
