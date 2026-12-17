"""맞는 회사 카드 API — `/api/account/…` 아래라 AccountGuard(Origin·JSON 만·no-store)가 그대로 걸린다.

    POST /api/account/fit/companies  {resume_id, surface?}   가장 새 판으로 ≤5곳(같은 판이면 15분 동안 같은 목록)
    POST /api/account/fit/events     {list_id, position, action: click|dismiss|apply}

문지기는 이력서 기능과 같다(REVIEW_ALLOWED_USER_IDS 에 없으면 404). 기존 `GET /api/account/fit`(맞춤순)은 그대로다.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends

from app.features.resume_fit import service
from app.features.resume_fit.schemas import CompaniesIn, FitEventIn
from app.features.resume_review.router import PREFIX, allowed_user

router = APIRouter(prefix=PREFIX, tags=["resume-fit"])


@router.post("/fit/companies")
def fit_companies(body: CompaniesIn, user: dict = Depends(allowed_user)) -> dict:
    return service.companies(user["id"], body.resume_id, body.surface)


@router.post("/fit/events")
def fit_events(body: FitEventIn, user: dict = Depends(allowed_user)) -> dict:
    return service.event(user["id"], body.list_id, body.position, body.action)
