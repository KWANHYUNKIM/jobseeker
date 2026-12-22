"""자동 지원 API(043).

회원(쿠키 · /api/account 미들웨어의 CSRF·no-store 가 걸린다):
    GET    /api/account/auto-apply                    설정·사이트·도우미·대기열·오늘 숫자·저장한 답
    PUT    /api/account/auto-apply/settings
    POST   /api/account/auto-apply/jobs               {job_key, submit} 대기열에 넣기
    POST   /api/account/auto-apply/jobs/{id}/cancel | /resume | /answer {items}
    GET    /api/account/auto-apply/jobs/{id}/events   감사 기록
    DELETE /api/account/auto-apply/answers/{key}
    POST   /api/account/auto-apply/agents {name}      도우미 토큰 발급(한 번만 보인다) · DELETE /agents/{id}
도우미(회원 PC 의 apply-agent · Authorization: Bearer jsa_…, 쿠키 없음):
    POST   /api/auto-apply/agent/claim                일감 하나(없으면 job=null)
    POST   /api/auto-apply/agent/jobs/{id}/report     {status, question?, error?, receipt?, steps?}
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Header

from app.features.account.deps import current_user
from app.features.account.middleware import PREFIX
from app.features.auto_apply import repository as repo
from app.features.auto_apply import service
from app.features.auto_apply.schemas import AgentIn, AnswerIn, EnqueueIn, ReportIn, SettingsIn

router = APIRouter(tags=["auto-apply"])
P = PREFIX + "/auto-apply"


@router.get(P)
def overview(user: dict = Depends(current_user)) -> dict:
    return service.overview(user["id"])


@router.put(P + "/settings")
def put_settings(body: SettingsIn, user: dict = Depends(current_user)) -> dict:
    return service.save_settings(user["id"], body.model_dump())


@router.post(P + "/jobs")
def add_job(body: EnqueueIn, user: dict = Depends(current_user)) -> dict:
    return service.enqueue(user["id"], body.job_key, submit=body.submit)


@router.post(P + "/jobs/{jid}/cancel")
def cancel(jid: int, user: dict = Depends(current_user)) -> dict:
    return service.cancel(user["id"], jid)


@router.post(P + "/jobs/{jid}/resume")
def resume(jid: int, user: dict = Depends(current_user)) -> dict:
    return service.resume(user["id"], jid)


@router.post(P + "/jobs/{jid}/answer")
def answer(jid: int, body: AnswerIn, user: dict = Depends(current_user)) -> dict:
    return service.answer(user["id"], jid, [x.model_dump() for x in body.items])


@router.get(P + "/jobs/{jid}/events")
def events(jid: int, user: dict = Depends(current_user)) -> dict:
    return {"events": repo.events(user["id"], jid)}


@router.delete(P + "/answers/{key}")
def forget(key: str, user: dict = Depends(current_user)) -> dict:
    return service.forget_answer(user["id"], key)


@router.post(P + "/agents")
def add_agent(body: AgentIn, user: dict = Depends(current_user)) -> dict:
    return service.issue_token(user["id"], body.name)


@router.delete(P + "/agents/{aid}")
def del_agent(aid: int, user: dict = Depends(current_user)) -> dict:
    return service.revoke(user["id"], aid)


def _agent(authorization: str | None = Header(None)) -> dict:
    return service.agent_from_header(authorization)


@router.post("/api/auto-apply/agent/claim")
def agent_claim(agent: dict = Depends(_agent)) -> dict:
    return service.claim(agent)


@router.post("/api/auto-apply/agent/jobs/{jid}/report")
def agent_report(jid: int, body: ReportIn, agent: dict = Depends(_agent)) -> dict:
    return service.report(agent, jid, body.model_dump())
