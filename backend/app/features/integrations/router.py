"""연동 관리 API — `/api/account/integrations` (회원 미들웨어 아래라 CSRF·no-store 가 그대로 걸린다).

    GET    /api/account/integrations                      연동 목록·상태·알림 설정
    POST   /api/account/integrations/{p}/connect          연결 시작(키가 없으면 503 + 무엇이 없는지)
    POST   /api/account/integrations/{p}/pause|resume     끄기 · 켜기 (연결은 유지)
    PUT    /api/account/integrations/{p}/settings         알림 종류별 켜기/끄기
    POST   /api/account/integrations/{p}/disconnect       해제 — 권한 반납 + 행·토큰 삭제 (+ 가져온 기록 삭제 선택)
    GET    /api/account/integrations/web_push/key         웹 푸시 공개키(VAPID)
    POST   /api/account/integrations/web_push/subscribe   이 기기 등록 · /unsubscribe 이 기기만 끊기 · /test 테스트 알림
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.features.account import router as account_router
from app.features.integrations import service

router = APIRouter(prefix="/api/account/integrations", tags=["integrations"])
_user = account_router._user                                         # noqa: SLF001 — 같은 세션 규칙을 그대로 쓴다


class Settings(BaseModel):
    notify: dict[str, bool] = {}
    alba_filter: dict[str, list[str]] = {}


class Disconnect(BaseModel):
    delete_imported: bool = False


class PushSub(BaseModel):
    endpoint: str
    p256dh: str
    auth: str
    label: str | None = None


class PushEndpoint(BaseModel):
    endpoint: str


# 고정 경로는 /{provider}/… 보다 먼저 둔다.
@router.get("/web_push/key")
def push_key(user: dict = Depends(_user)) -> dict:                   # noqa: ARG001 — 로그인한 사람만
    return service.push_key()


@router.post("/web_push/subscribe")
def push_subscribe(body: PushSub, user: dict = Depends(_user)) -> dict:
    return service.push_subscribe(user["id"], body.endpoint, body.p256dh, body.auth, body.label)


@router.post("/web_push/unsubscribe")
def push_unsubscribe(body: PushEndpoint, user: dict = Depends(_user)) -> dict:
    return service.push_unsubscribe(user["id"], body.endpoint)


@router.post("/web_push/test")
def push_test(user: dict = Depends(_user)) -> dict:
    return service.push_test(user["id"])


@router.get("")
def overview(user: dict = Depends(_user)) -> dict:
    return service.overview(user["id"])


@router.post("/{provider}/connect")
def connect(provider: str, user: dict = Depends(_user)) -> dict:
    return service.connect_url(user["id"], provider)


@router.post("/{provider}/pause")
def pause(provider: str, user: dict = Depends(_user)) -> dict:
    return service.set_active(user["id"], provider, False)


@router.post("/{provider}/resume")
def resume(provider: str, user: dict = Depends(_user)) -> dict:
    return service.set_active(user["id"], provider, True)


@router.put("/{provider}/settings")
def settings(provider: str, body: Settings, user: dict = Depends(_user)) -> dict:
    return service.update_settings(user["id"], provider, body.model_dump())


@router.post("/{provider}/disconnect")
def disconnect(provider: str, body: Disconnect, user: dict = Depends(_user)) -> dict:
    return service.disconnect(user["id"], provider, body.delete_imported)


def install(app) -> None:                                           # noqa: ANN001
    @app.exception_handler(service.NotReady)
    async def _not_ready(_: Request, e: service.NotReady) -> JSONResponse:
        return JSONResponse({"detail": {"error": e.message}}, status_code=503)
