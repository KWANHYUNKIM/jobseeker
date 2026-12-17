"""빈칸 화면 API — `/api/account/gap/…` 아래라 AccountGuard(Origin·JSON 만·no-store)가 그대로 걸린다.

    GET    /api/account/gap/entry                  문지기 통과 확인 + 기본 이력서 id(공고 화면의 '내 이력서와 견주기' 버튼)
    POST   /api/account/gap/view     {resume_id, target:"job:<사이트>-<번호>"}   공고 한 건의 줄·조건·배울 것·프로젝트·표시
    POST   /api/account/gap/role     {resume_id, role, career}                    직군 × 경력의 기술 건수(+비율)와 내 것
    POST   /api/account/gap/company  {resume_id, company_id, role?}               회사 한 곳(× 직군)의 모집중 공고를 합친 줄·'N건 중 k건'
    GET    /api/account/gap/companies?q=…|norm=…                                   회사 고르기(모집중 개발 공고가 있는 회사, ≤20)
    PUT    /api/account/gap/marks    {target_id, line_hash, line_kind, item_kind, item_ref, status, reason?, evidence_url?, note?}
    POST   /api/account/gap/events   {target_id, event: link_click|insert_to_resume, line_hash?, item_kind?, item_ref?}
                                                   (회원마다 1분에 30번 — 넘으면 429)
    PUT    /api/account/gap/ideas/grade {target_id, idea_id, verdict: good|bad|null, reason?}   AI 초안 판정
    POST   /api/account/gap/applied  {resume_id, target}   '이 공고에 지원했어요' — 지원 기록 + 그 순간 판정 사진(036)
    GET    /api/account/gap/targets                내 목표 전부(하는 중·끝냄·표시 개수, 상한 200)
    DELETE /api/account/gap/targets/{tid}          목표와 그 표시·기록을 지운다

문지기는 이력서 기능과 같다(REVIEW_ALLOWED_USER_IDS 에 없으면 404). 남의 id 는 없는 id(404).
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from app.features.resume_gap import service
from app.features.resume_gap.schemas import CompanyIn, Empty, EventIn, IdeaGradeIn, MarkIn, RoleIn, ViewIn
from app.features.resume_review.router import PREFIX, allowed_user

router = APIRouter(prefix=PREFIX + "/gap", tags=["resume-gap"])


@router.get("/entry")
def gap_entry(user: dict = Depends(allowed_user)) -> dict:
    return service.entry(user["id"])


@router.get("/checked")
def checked_jobs(resume_id: int = Query(gt=0, le=9223372036854775807), user: dict = Depends(allowed_user)) -> dict:
    return service.checked_jobs(user["id"], resume_id)


@router.post("/view")
def gap_view(body: ViewIn, user: dict = Depends(allowed_user)) -> dict:
    return service.view(user["id"], body.resume_id, body.target)


@router.post("/applied")
def gap_applied(body: ViewIn, user: dict = Depends(allowed_user)) -> dict:
    return service.applied(user["id"], body.resume_id, body.target)


@router.post("/role")
def gap_role(body: RoleIn, user: dict = Depends(allowed_user)) -> dict:
    return service.role_view(user["id"], body.resume_id, body.role, body.career)


@router.post("/company")
def gap_company(body: CompanyIn, user: dict = Depends(allowed_user)) -> dict:
    return service.company_view(user["id"], body.resume_id, body.company_id, body.role)


@router.get("/companies")
def gap_companies(q: str | None = Query(default=None, max_length=40),
                  norm: str | None = Query(default=None, max_length=120),
                  user: dict = Depends(allowed_user)) -> dict:
    return service.search_companies(q, norm)


@router.put("/marks")
def gap_mark(body: MarkIn, user: dict = Depends(allowed_user)) -> dict:
    return service.put_mark(user["id"], body)


@router.post("/events")
def gap_event(body: EventIn, user: dict = Depends(allowed_user)) -> dict:
    return service.event(user["id"], body)


@router.put("/ideas/grade")
def gap_idea_grade(body: IdeaGradeIn, user: dict = Depends(allowed_user)) -> dict:
    return service.grade_idea(user["id"], body)


@router.get("/targets")
def gap_targets(user: dict = Depends(allowed_user)) -> dict:
    return service.list_targets(user["id"])


@router.delete("/targets/{tid}")
def gap_delete(tid: int, _body: Empty | None = None, user: dict = Depends(allowed_user)) -> dict:
    return service.delete_target(user["id"], tid)
