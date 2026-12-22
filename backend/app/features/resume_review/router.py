"""내 이력서 본문·AI 점검 API — 전부 `/api/account/…` 아래라 AccountGuard(Origin·JSON 만·no-store)가 그대로 걸린다.

    GET    /api/account/resumes/{rid}            이력서 + 가장 최근 판(다섯 칸·연락처) + 판 목록(글 없음) + 동의 상태
    PUT    /api/account/resumes/{rid}/body       새 판 저장(고치지 않는다 — 늘 새 판, 같은 글이면 있던 판)
    POST   /api/account/reviews                  점검 요청 → 202 {job} (있던 줄이면 200). 모델은 워커가 부른다
    GET    /api/account/reviews/{jid}            상태·진행 + 끝났으면 보이는 항목과 내 반응
    GET    /api/account/reviews?resume_id=       그 이력서의 점검 목록 + 남은 횟수
    POST   /api/account/reviews/{jid}/cancel     기다리는 점검 취소
    POST   /api/account/reviews/items/shown      화면에 보인 항목 기록
    POST   /api/account/reviews/reactions        수락·고쳐 씀·넘김(+이유)·엄지 — 덧붙이기만, event_key 로 한 번만
    POST   /api/account/reviews/items/{iid}/compose {answers}  사실 확인 답 → AI 문장 만들기 줄(202, 같은 답이면 200)
    GET    /api/account/reviews/compose/{cid}    그 줄의 상태·문장(검증을 못 넘으면 sentence 없이 dropped)
    POST   /api/account/reviews/compose/{cid}/outcome {outcome}  반영·고쳐 반영·괄호로 넣기·넘기기
    GET    /api/account/consents                 안내·선택 동의 상태와 문구
    PUT    /api/account/consents/{kind}          확인·동의      DELETE …  철회
    GET    /api/account/resumes/{rid}/draft      자동 저장 초안(027) — 없으면 {draft: null}
    PUT    …/draft {form, title?, base_seq?, rev?}  초안 쓰기(낡은 rev 는 409)      DELETE …  버리기
    GET·PUT·DELETE /api/account/resume-drafts/new  아직 만들지 않은 '새 이력서'의 초안(회원마다 하나)
    POST   /api/account/resumes/{rid}/ai-check   AI 글 검사(가장 최근 판) — 횟수 안 씀, 모델 안 부름, 저장 안 함
    POST   /api/account/ai-check/text {sections} 저장 전 폼 글의 AI 글 검사 — 저장·기록하지 않는다
    POST   /api/account/resume-files/read {name, data(base64)}  이력서 파일(PDF·docx·hwp·hwpx·그림·글)에서 글만 꺼낸다 — 파일은 저장하지 않는다

문지기: REVIEW_ALLOWED_USER_IDS 에 없는 회원은 모든 경로가 404(없는 경로와 같은 답). 비어 있으면 모두에게 404.
SQL 은 repository, 규칙은 service. 파일은 JSON(base64)으로만 받는다(multipart·URL 가져오기는 없다).
"""
from __future__ import annotations

import re

from fastapi import APIRouter, Depends, Request
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.core import config
from app.features.account import deps
from app.features.resume_review import service
from app.features.resume_review.schemas import (AiCheckTextIn, AnswerDraftIn, BodyIn, ComposeIn, ComposeOutcomeIn, ConsentIn, DraftIn,
                                                Empty, FileReadIn, ReactionIn, ReviewIn, ShownIn)

PREFIX = "/api/account"


def allowed_user(request: Request) -> dict:
    ids = config.settings.review_allowed_ids
    if not ids:
        raise service.not_found()
    user = deps.current_user(request)
    if user["id"] not in ids:
        raise service.not_found()
    return user


router = APIRouter(prefix=PREFIX, tags=["resume-review"])


@router.post("/resume-files/read")
def read_file(b: FileReadIn, user: dict = Depends(allowed_user)) -> dict:
    return service.read_file(user["id"], b)


@router.get("/resumes/{rid}")
def get_resume(rid: int, user: dict = Depends(allowed_user)) -> dict:
    return service.get_resume(user["id"], rid)


@router.put("/resumes/{rid}/body")
def put_body(rid: int, body: BodyIn, user: dict = Depends(allowed_user)) -> dict:
    return service.save_body(user["id"], rid, body)


@router.post("/reviews")
def post_review(body: ReviewIn, user: dict = Depends(allowed_user)) -> JSONResponse:
    from fastapi.encoders import jsonable_encoder
    status, out = service.request_review(user["id"], body.version_id)
    return JSONResponse(jsonable_encoder(out), status_code=status)


@router.get("/reviews")
def list_reviews(resume_id: int, user: dict = Depends(allowed_user)) -> dict:
    return service.list_reviews(user["id"], resume_id)


@router.post("/reviews/items/shown")
def items_shown(body: ShownIn, user: dict = Depends(allowed_user)) -> dict:
    return service.mark_shown(user["id"], body.item_ids)


@router.post("/reviews/reactions")
def reactions(body: ReactionIn, user: dict = Depends(allowed_user)) -> dict:
    return service.react(user["id"], body)


@router.post("/reviews/items/{iid}/compose")
def post_compose(iid: int, body: ComposeIn, user: dict = Depends(allowed_user)) -> JSONResponse:
    from fastapi.encoders import jsonable_encoder
    status, out = service.request_compose(user["id"], iid, body)
    return JSONResponse(jsonable_encoder(out), status_code=status)


@router.post("/answer-drafts")
def post_answer_draft(body: AnswerDraftIn, user: dict = Depends(allowed_user)) -> JSONResponse:
    from fastapi.encoders import jsonable_encoder
    status, out = service.request_draft(user["id"], body)
    return JSONResponse(jsonable_encoder(out), status_code=status)


@router.get("/answer-drafts/{did}")
def get_answer_draft(did: int, user: dict = Depends(allowed_user)) -> dict:
    return service.get_answer_draft(user["id"], did)


@router.get("/reviews/compose/{cid}")
def get_compose(cid: int, user: dict = Depends(allowed_user)) -> dict:
    return service.get_compose(user["id"], cid)


@router.post("/reviews/compose/{cid}/outcome")
def compose_outcome(cid: int, body: ComposeOutcomeIn, user: dict = Depends(allowed_user)) -> dict:
    return service.compose_outcome(user["id"], cid, body)


@router.get("/reviews/{jid}")
def get_review(jid: int, user: dict = Depends(allowed_user)) -> dict:
    return service.get_review(user["id"], jid)


@router.post("/reviews/{jid}/cancel")
def cancel_review(jid: int, _: Empty | None = None, user: dict = Depends(allowed_user)) -> dict:
    return service.cancel_review(user["id"], jid)


@router.get("/consents")
def get_consents(user: dict = Depends(allowed_user)) -> dict:
    return service.get_consents(user["id"])


@router.put("/consents/{kind}")
def put_consent(kind: str, body: ConsentIn, user: dict = Depends(allowed_user)) -> dict:
    return service.put_consent(user["id"], kind, body.version)


@router.delete("/consents/{kind}")
def delete_consent(kind: str, user: dict = Depends(allowed_user)) -> dict:
    return service.withdraw_consent(user["id"], kind)


@router.get("/resumes/{rid}/draft")
def get_draft(rid: int, user: dict = Depends(allowed_user)) -> dict:
    return service.get_draft(user["id"], rid)


@router.put("/resumes/{rid}/draft")
def put_draft(rid: int, body: DraftIn, user: dict = Depends(allowed_user)) -> dict:
    return service.put_draft(user["id"], rid, body)


@router.delete("/resumes/{rid}/draft")
def delete_draft(rid: int, _: Empty | None = None, user: dict = Depends(allowed_user)) -> dict:
    return service.delete_draft(user["id"], rid)


@router.get("/resume-drafts/new")
def get_new_draft(user: dict = Depends(allowed_user)) -> dict:
    return service.get_draft(user["id"], None)


@router.put("/resume-drafts/new")
def put_new_draft(body: DraftIn, user: dict = Depends(allowed_user)) -> dict:
    return service.put_draft(user["id"], None, body)


@router.delete("/resume-drafts/new")
def delete_new_draft(_: Empty | None = None, user: dict = Depends(allowed_user)) -> dict:
    return service.delete_draft(user["id"], None)


@router.post("/resumes/{rid}/ai-check")
def ai_check_resume(rid: int, _: Empty | None = None, user: dict = Depends(allowed_user)) -> dict:
    return service.ai_check_resume(user["id"], rid)


@router.post("/ai-check/text")
def ai_check_text(body: AiCheckTextIn, user: dict = Depends(allowed_user)) -> dict:  # noqa: ARG001 — 문지기만
    return service.ai_check_text(body)


# ── 형식 오류(422)가 입력을 되돌려 보내지 않게 ───────────────────

_OURS = re.compile(rf"^{PREFIX}/(?:reviews|consents|resume-drafts|gap|ai-check)(?:/|$)|^{PREFIX}/resumes/[^/]+/(?:body|draft|ai-check)$")
BAD_REQUEST = {"detail": {"code": "bad_request", "error": "요청 형식이 올바르지 않습니다"}}


def install(app) -> None:                                           # noqa: ANN001
    """FastAPI 의 기본 422 는 거절한 입력(`input`)을 응답에 그대로 싣는다 — 이력서 글이 그 길로 새지 않게,
    이 기능의 경로는 정해진 문구의 400 만 돌려준다. 다른 경로는 예전 그대로다."""

    @app.exception_handler(RequestValidationError)
    async def _validation(request: Request, e: RequestValidationError) -> JSONResponse:
        if _OURS.match(request.url.path):
            return JSONResponse(BAD_REQUEST, status_code=400)
        return await request_validation_exception_handler(request, e)
