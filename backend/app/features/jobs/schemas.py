"""공고 API 의 요청 형식.

응답 본문(Job)은 뷰어 `types.ts` 의 Job 그대로라 `mapping.row_to_job` 이 만든다 —
여기에 같은 필드를 다시 적으면 세 번째 사본이 된다.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from fastapi import HTTPException, Query

from app.features.jobs.constants import MAX_FILTER_VALUES, PAGE_MAX, PAGE_SIZE_DEFAULT, PAGE_SIZE_MAX
from app.utils.text import split_multi

Closed = Literal["hide", "show", "only"]
Unverified = Literal["show", "hide"]
Reading = Literal["show", "only"]


@dataclass
class JobsQuery:
    """`/api/jobs` 의 질의. 이름은 뷰어 `features/jobs/api.ts` 의 toParams 와 같아야 한다
    (tests/features/jobs/test_contract.py 가 양쪽을 대조한다)."""

    site: list[str]
    career: list[str]
    stack: list[str]
    role: list[str]
    region: list[str]
    district: list[str]
    size: list[str]
    q: str
    semantic: bool
    closed: Closed
    unverified: Unverified
    page: int
    limit: int
    # 직무 풀이(engine/roles)가 있는 공고만 — 맨 뒤에 둬서 기존 호출(위치 인자)이 그대로 돈다
    reading: Reading = "show"

    def cache_key(self) -> tuple:
        def norm(v: list[str]) -> tuple:
            return tuple(sorted(split_multi(v)))
        return (norm(self.site), norm(self.career), norm(self.stack), norm(self.role),
                norm(self.region), norm(self.district), norm(self.size), self.q, self.semantic,
                self.closed, self.unverified, self.page, self.limit, self.reading)


def jobs_query(
    site: list[str] = Query([], description="사이트(wanted, saramin …). 여러 번 또는 쉼표"),
    career: list[str] = Query([], description="경력 구간(신입/무관, 1-2년 …)"),
    stack: list[str] = Query([], description="기술 스택 — 고른 것을 **전부** 가진 공고"),
    role: list[str] = Query([], description="직군(백엔드 …) — 하나라도 맞으면"),
    region: list[str] = Query([], description="시도(서울 …)"),
    district: list[str] = Query([], description="시군구(지역을 하나 골랐을 때)"),
    size: list[str] = Query([], description="회사 규모(대기업·중견기업·중소기업)"),
    q: str = Query("", description="검색어 — 회사·제목·본문 부분일치"),
    semantic: bool = Query(False, description="검색어를 의미 검색(하이브리드)으로"),
    closed: Closed = "hide",
    unverified: Unverified = "show",
    page: int = Query(1, ge=1, le=PAGE_MAX),
    limit: int = Query(PAGE_SIZE_DEFAULT, ge=1, le=PAGE_SIZE_MAX),
    reading: Reading = Query("show", description="직무 풀이 — only 면 풀이가 있는 공고만"),
) -> JobsQuery:
    # 한 축의 값 수 상한 — ?stack=a,b,c… 처럼 쉼표로 묶은 것도 풀어서 센다(AppSec SEC-09).
    for name, values in (("site", site), ("career", career), ("stack", stack), ("role", role),
                         ("region", region), ("district", district), ("size", size)):
        if len(values) > MAX_FILTER_VALUES or len(split_multi(values)) > MAX_FILTER_VALUES:
            raise HTTPException(422, f"{name} 값은 {MAX_FILTER_VALUES}개까지")
    return JobsQuery(site, career, stack, role, region, district, size, q, semantic, closed,
                     unverified, page, limit, reading)
