"""연동 관리 — 상태 보기 · 켜기/끄기 · 알림 종류 설정 · 해제(취소).

  · 켜기/끄기(pause/resume): 연결과 토큰은 그대로, 가져오기·알림만 멈춘다/다시 한다.
  · 해제(disconnect): 상대 서비스에 받은 권한을 돌려주고(가능하면) 우리 쪽 행·토큰을 지운다.
    Gmail 은 '가져온 지원 기록도 지우기'를 고를 수 있다(기본은 남긴다 — 사용자가 고친 기록일 수 있다).
  · 연결(connect): 키가 준비되면 상대 서비스 동의 화면으로 보낸다. 키가 없으면 무엇이 빠졌는지 말하고 멈춘다.
"""
from __future__ import annotations

import sys
import urllib.parse
import urllib.request

from app.core.exceptions import BadRequest, NotFound
from app.features.integrations import catalog, repository

STATUS_LABEL = {"none": "연결 안 됨", "active": "켜짐", "paused": "꺼짐"}


class NotReady(Exception):
    """키가 없어 연결을 열 수 없다(503)."""

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


def _provider(p: str) -> str:
    if p not in catalog.PROVIDERS:
        raise NotFound("없는 연동")
    return p


def _iso(v):                                                            # noqa: ANN001, ANN202
    return v.isoformat() if v else None


def overview(user_id: int) -> dict:
    have = {r["provider"]: r for r in repository.rows(user_id)}
    counts = repository.imported_counts(user_id)
    items = []
    for p in catalog.PROVIDERS:
        it, r = catalog.ITEMS[p], have.get(p)
        status = r["status"] if r else "none"
        items.append({
            "provider": p,
            "name": it.name,
            "what": it.what,
            "available": catalog.available(p),
            "status": status,
            "status_label": STATUS_LABEL[status],
            "account_label": r["account_label"] if r else None,
            "connected_at": _iso(r["connected_at"]) if r else None,
            "last_sync_at": _iso(r["last_sync_at"]) if r else None,
            "last_error": r["last_error"] if r else None,
            "settings": (r["settings"] or catalog.default_settings(p)) if r else catalog.default_settings(p),
            "imported": counts.get(p, 0) if p == "gmail" else None,
        })
    subs = repository.subscriptions(user_id)
    for it in items:
        if it["provider"] == "web_push":
            it["devices"] = [{"endpoint": d["endpoint"], "label": d["ua_label"] or "이름 없는 기기",
                              "created_at": _iso(d["created_at"]), "last_ok_at": _iso(d["last_ok_at"])} for d in subs]
    return {"items": items, "notify_kinds": catalog.NOTIFY_KINDS}


def connect_url(user_id: int, provider: str) -> dict:
    p = _provider(provider)
    miss = catalog.missing(p)
    if miss:
        raise NotReady(f"{catalog.ITEMS[p].name}은(는) 아직 준비 중이에요. 관리자가 키를 넣어야 연결할 수 있어요.")
    # 동의 화면·콜백·토큰 저장은 키를 받은 뒤 붙인다(키 없이는 시험할 수 없어서 미리 넣지 않았다).
    raise NotReady(f"{catalog.ITEMS[p].name} 연결 화면은 곧 열려요.")


def set_active(user_id: int, provider: str, active: bool) -> dict:
    p = _provider(provider)
    if not repository.set_status(user_id, p, "active" if active else "paused"):
        raise BadRequest("먼저 연결해 주세요")
    return overview(user_id)


def update_settings(user_id: int, provider: str, raw: dict) -> dict:
    p = _provider(provider)
    if not repository.set_settings(user_id, p, catalog.clean_settings(p, raw)):
        raise BadRequest("먼저 연결해 주세요")
    return overview(user_id)


def _revoke(provider: str, tok: dict | None) -> bool:
    """상대 서비스에 권한 반납 — 실패해도 우리 쪽 해제는 진행한다(사용자가 상대 설정에서 직접 끊을 수 있다)."""
    if not tok or not (tok.get("access_token_enc") or tok.get("refresh_token_enc")):
        return True
    try:
        from app.features.integrations import secret
        raw = secret.open_(tok.get("refresh_token_enc") or tok.get("access_token_enc"))
        if provider == "gmail":
            url = "https://oauth2.googleapis.com/revoke?" + urllib.parse.urlencode({"token": raw})
            req = urllib.request.Request(url, method="POST", headers={"Content-Type": "application/x-www-form-urlencoded"})
        else:  # 카카오 — talk_message 동의만 철회(카카오 로그인 연결은 건드리지 않는다)
            req = urllib.request.Request("https://kapi.kakao.com/v2/user/revoke/scopes",
                                         data=urllib.parse.urlencode({"scopes": '["talk_message"]'}).encode(),
                                         headers={"Authorization": f"Bearer {secret.open_(tok['access_token_enc'])}"})
        with urllib.request.urlopen(req, timeout=5):               # noqa: S310 — 고정 URL
            return True
    except Exception as e:                                          # noqa: BLE001
        print(f"[integrations] {provider} 권한 반납 실패(우리 쪽 해제는 진행): {e}", file=sys.stderr)
        return False


def disconnect(user_id: int, provider: str, delete_imported: bool) -> dict:
    p = _provider(provider)
    if p == "web_push":
        repository.remove_all_subscriptions(user_id)
    revoked = _revoke(p, repository.tokens(user_id, p))
    gone, n = repository.remove(user_id, p, delete_imported)
    if not gone:
        raise BadRequest("연결돼 있지 않아요")
    return {"ok": True, "revoked": revoked, "deleted_records": n, **overview(user_id)}


# ── 웹 푸시 ───────────────────────────────────────────────────────────────
def push_key() -> dict:
    from app.features.integrations import webpush
    return {"public_key": webpush.public_key_b64()}


def push_subscribe(user_id: int, endpoint: str, p256dh: str, auth: str, ua_label: str | None) -> dict:
    if not endpoint.startswith("https://"):
        raise BadRequest("잘못된 구독 주소예요")
    repository.ensure_row(user_id, "web_push", catalog.default_settings("web_push"))
    # 남의 구독 주소였으면 repository 가 아무것도 안 바꾼다 — 답은 똑같이 돌려준다(있는지 알려 주지 않는다).
    repository.add_subscription(user_id, endpoint, p256dh, auth, (ua_label or "")[:60] or None)
    return overview(user_id)


def push_unsubscribe(user_id: int, endpoint: str) -> dict:
    repository.remove_subscription(user_id, endpoint)
    return overview(user_id)


def notify(user_id: int, kind: str, title: str, body: str, url: str = "/me", *, force: bool = False) -> dict:
    """알림 보내기 — 켜진 연동 + 그 알림 종류가 켜져 있을 때만. 지금은 웹 푸시(카카오톡은 키가 오면 같은 자리에 붙는다).
    사라진 구독(404·410)은 지운다."""
    from app.features.integrations import webpush
    from app.features.messages import service as messages
    if kind != "test":                                  # 메시지함에는 켜짐·꺼짐과 상관없이 사본을 남긴다
        messages.record_system(user_id, kind, title, body, url)
    row = repository.one(user_id, "web_push")
    if not row:
        return {"sent": 0, "failed": 0, "skipped": True}
    on = (row["settings"] or {}).get("notify", {}).get(kind, True)
    if not force and (row["status"] != "active" or not on):
        return {"sent": 0, "failed": 0, "skipped": True}
    sent = failed = 0
    for sub in repository.subscriptions(user_id):
        code = webpush.send(sub, {"title": title, "body": body, "url": url, "kind": kind})
        if code in (200, 201, 202):
            sent += 1
            repository.mark_sent(sub["id"], True)
        elif code in (404, 410):
            repository.drop_subscription(sub["id"])
            failed += 1
        else:
            repository.mark_sent(sub["id"], False)
            failed += 1
    return {"sent": sent, "failed": failed, "skipped": False}


def push_test(user_id: int) -> dict:
    row = repository.one(user_id, "web_push")
    if not row:
        raise BadRequest("먼저 이 기기에서 알림을 켜 주세요")
    if row["status"] != "active":
        raise BadRequest("알림이 꺼져 있어요. 켜고 다시 시도해 주세요")
    r = notify(user_id, "test", "알림 테스트", "이 기기로 알림이 잘 와요.", "/me?tab=account", force=True)
    if not r["sent"]:
        raise BadRequest("보내지 못했어요. 이 기기에서 알림을 다시 켜 주세요")
    return r
