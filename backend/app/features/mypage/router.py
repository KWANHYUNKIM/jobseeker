"""내 정보 API — `/api/account` 아래(회원 미들웨어의 CSRF·no-store 가 그대로 걸린다). 로그인 필요.

    GET    /api/account/my                        지원 기록(단계 이력)·이력서·집계
    POST   /api/account/applications · PATCH/DELETE /applications/{aid}
    POST   /api/account/resumes · PUT/DELETE /resumes/{rid}
    GET    /api/account/preferences · PUT        관심 분야
    GET    /api/account/job-stars · PUT          관심 공고
    GET    /api/account/fit · /fit/jobs           관심 분야 + 이력서 기준 맞춤순
    GET    /api/account/plan                      홈의 '이번 주 서류 합격 플랜'(plan.py)
    GET    /api/account/verdicts                  모든 공고 판정 보기(거르기·정렬·묶기, browse.py)
    GET    /api/account/goal · PUT              목표(대기업·중견·중소)까지 남은 길(goal.py)
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from app.features.account.deps import current_user
from app.features.account.middleware import PREFIX
from app.features.fit import service as fit_service
from app.features.jobs import service as jobs_service
from app.features.jobs.schemas import JobsQuery, jobs_query
from app.features.mypage import browse, goal, job_stars, plan, service
from app.features.mypage.schemas import ApplicationIn, ApplicationPatch, GoalIn, PreferencesIn, ResumeIn

router = APIRouter(prefix=PREFIX, tags=["mypage"])


@router.get("/job-stars")
def stars(user: dict = Depends(current_user)) -> dict:
    return job_stars.read(user["id"])


@router.put("/job-stars")
def save_stars(body: job_stars.StarEdit, user: dict = Depends(current_user)) -> dict:
    return job_stars.edit(user["id"], body)


@router.get("/my")
def my(user: dict = Depends(current_user)) -> dict:
    return service.my_page(user["id"])


@router.get("/plan")
def my_plan(user: dict = Depends(current_user)) -> dict:
    return plan.build(user["id"])


@router.get("/verdicts")
def verdicts(scope: str = "all", bands: str = "high,mid", sort: str = "band", group: str = "band", size: str | None = None,
             only: str | None = None, offset: int = 0, limit: int = browse.PER_GROUP, user: dict = Depends(current_user)) -> dict:
    picked = tuple(b for b in bands.split(",") if b in browse.BANDS)
    if scope not in browse.SCOPES or sort not in browse.SORTS or group not in browse.GROUPS or not picked:
        raise HTTPException(422, "보기 설정이 올바르지 않아요")
    return browse.browse(user["id"], scope=scope, bands=picked, sort=sort, group=group, size=size, only=only,
                         offset=max(0, offset), limit=limit)


@router.get("/goal")
def get_goal(user: dict = Depends(current_user)) -> dict:
    return goal.report(user["id"])


@router.put("/goal")
def put_goal(body: GoalIn, user: dict = Depends(current_user)) -> dict:
    return goal.set_goal(user["id"], body.size)


@router.post("/applications")
def add_application(body: ApplicationIn, user: dict = Depends(current_user)) -> dict:
    return service.add_application(user["id"], body)


@router.patch("/applications/{aid}")
def edit_application(aid: int, body: ApplicationPatch, user: dict = Depends(current_user)) -> dict:
    return service.edit_application(user["id"], aid, body)


@router.delete("/applications/{aid}")
def delete_application(aid: int, user: dict = Depends(current_user)) -> dict:
    service.remove_application(user["id"], aid)
    return {"ok": True}


@router.get("/preferences")
def get_preferences(user: dict = Depends(current_user)) -> dict:
    """관심 분야 — 없으면 빈 값(apply_default=true)."""
    return service.preferences(user["id"])


@router.put("/preferences")
def put_preferences(body: PreferencesIn, user: dict = Depends(current_user)) -> dict:
    return service.save_preferences(user["id"], body)


@router.get("/fit")
def fit(limit: int = 3000, user: dict = Depends(current_user)) -> dict:
    """나에게 맞는 순서 — 관심 분야 + 이력서 기준. 홈·캘린더·재공고가 화면에서 줄 세울 때 쓴다."""
    return fit_service.public_ranking(user["id"], max(1, min(limit, 20000)))


@router.get("/fit/jobs")
def fit_jobs(q: JobsQuery = Depends(jobs_query), user: dict = Depends(current_user)) -> dict:
    """잡 리스트를 맞춤순으로 — /api/jobs 와 같은 모양. 관심 분야·이력서가 없으면 평소 순서."""
    if q.closed != "hide":           # 맞춤순은 모집중 공고 기준 — 마감 포함·마감만 보기는 평소 순서
        return jobs_service.list_jobs(q)
    ids = fit_service.order_ids(user["id"])
    return jobs_service.list_jobs_ordered(q, ids) if ids else jobs_service.list_jobs(q)


@router.post("/resumes")
def add_resume(body: ResumeIn, user: dict = Depends(current_user)) -> dict:
    return service.add_resume(user["id"], body)


@router.put("/resumes/{rid}")
def edit_resume(rid: int, body: ResumeIn, user: dict = Depends(current_user)) -> dict:
    return service.edit_resume(user["id"], rid, body)


@router.delete("/resumes/{rid}")
def delete_resume(rid: int, user: dict = Depends(current_user)) -> dict:
    service.remove_resume(user["id"], rid)
    return {"ok": True}
