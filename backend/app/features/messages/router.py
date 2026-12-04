"""메시지함 API — `/api/account/messages` (회원 미들웨어 아래라 CSRF·no-store 가 그대로 걸린다).

    GET    /api/account/messages?unread=1&application_id=&before=   목록(새것부터 50개씩)·전체/안 읽은 수
    GET    /api/account/messages/unread                             안 읽은 수·가장 새 id(배지·팝업 기준점)
    GET    /api/account/messages/since?after=<id>                   그 뒤에 온 새 메시지(오른쪽 아래 팝업)
    POST   /api/account/messages/preview                            붙여 넣는 동안 짐작(어디서·어느 공고·어느 지원) {text}
    POST   /api/account/messages                                    붙여넣기로 추가 {text, sender?, application_id?, title?}
                                                                    — 지원을 안 고르면 짐작이 확실할 때 자동 연결
    POST   /api/account/messages/read                               읽음 {ids?: [...], read?: true} — ids 없으면 전부
    PUT    /api/account/messages/{id}/link                          지원 기록 연결 {application_id | null}
    DELETE /api/account/messages/{id}                               삭제
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from app.features.account import router as account_router
from app.features.messages import service

router = APIRouter(prefix="/api/account/messages", tags=["messages"])
_user = account_router._user                                         # noqa: SLF001 — 같은 세션 규칙


class Paste(BaseModel):
    text: str = Field(max_length=8000)
    sender: str | None = Field(default=None, max_length=40)
    application_id: int | None = None
    title: str | None = Field(default=None, max_length=200)


class Preview(BaseModel):
    text: str = Field(max_length=8000)


class Read(BaseModel):
    ids: list[int] | None = Field(default=None, max_length=500)
    read: bool = True


class Link(BaseModel):
    application_id: int | None = None


@router.get("")
def inbox(unread: bool = False, application_id: int | None = None, before: int | None = None,
          limit: int = Query(50, ge=1, le=100), user: dict = Depends(_user)) -> dict:
    return service.inbox(user["id"], unread=unread, application_id=application_id, limit=limit, before_id=before)


@router.get("/unread")
def unread(user: dict = Depends(_user)) -> dict:
    return service.unread_count(user["id"])


@router.get("/since")
def since(after: int = Query(0, ge=0), user: dict = Depends(_user)) -> dict:
    return service.since(user["id"], after)


@router.post("/preview")
def preview(body: Preview, user: dict = Depends(_user)) -> dict:
    return service.preview(user["id"], body.text)


@router.post("")
def paste(body: Paste, user: dict = Depends(_user)) -> dict:
    return service.paste(user["id"], body.text, body.sender, body.application_id, body.title)


@router.post("/read")
def read(body: Read, user: dict = Depends(_user)) -> dict:
    return service.mark(user["id"], body.ids, body.read)


@router.put("/{message_id}/link")
def link(message_id: int, body: Link, user: dict = Depends(_user)) -> dict:
    return service.link(user["id"], message_id, body.application_id)


@router.delete("/{message_id}")
def remove(message_id: int, user: dict = Depends(_user)) -> dict:
    return service.remove(user["id"], message_id)
