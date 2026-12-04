"""메시지함 — 받은 연락·알림을 한곳에. 들어오는 길: 우리 알림 사본(system) · Gmail(gmail) · 붙여넣기(paste).

다른 사이트 비밀번호로 로그인해 읽지 않는다(약관·보안). 당근 채팅·문자는 사용자가 붙여 넣는다 —
붙여 넣은 글에서 보낸 곳·연결할 지원을 짐작해 기본값으로 채워 주고(사용자가 바꾼다), 저장은 사용자가 고른 대로 한다.
"""
from __future__ import annotations

import re

from app.core.exceptions import BadRequest, NotFound
from app.db.docs import get_doc
from app.features.messages import matcher, repository

SENDERS = ("당근", "알바천국", "알바몬", "사람인", "잡코리아", "원티드", "문자", "카카오톡", "이메일", "기타")
_SENDER_HINTS = [("당근", r"당근|daangn"), ("알바천국", r"알바천국|alba\.co\.kr"), ("알바몬", r"알바몬|albamon"),
                 ("사람인", r"사람인|saramin"), ("잡코리아", r"잡코리아|jobkorea"), ("원티드", r"원티드|wanted")]
MAX_BODY = 4000


def _iso(v):                                                                # noqa: ANN001, ANN202
    return v.isoformat() if v else None


def _row(r: dict) -> dict:
    return {**{k: r[k] for k in ("id", "source", "sender", "kind", "title", "body", "url", "application_id", "post",
                                 "auto_linked")},
            "why": list(r.get("match_why") or []),
            "received_at": _iso(r["received_at"]), "read": r["read_at"] is not None,
            "application": ({"id": r["application_id"], "title": r["app_title"], "company": r["app_company"]}
                            if r["application_id"] and r.get("app_title") else None)}


def guess_sender(text: str) -> str | None:
    for name, pat in _SENDER_HINTS:
        if re.search(pat, text, re.I):
            return name
    if re.search(r"\[Web발신\]|01[016789]-?\d{3,4}-?\d{4}", text):
        return "문자"
    return None


def title_of(text: str) -> str:
    """붙여 넣은 글의 첫 줄(최대 60자)을 제목으로 — 링크와 앞머리 꼬리표([당근알바]·[Web발신])는 뺀다."""
    def clean(ln: str) -> str:
        ln = re.sub(r"https?://\S+", "", ln)
        ln = re.sub(r"^\s*(\[[^\]]{1,12}\]\s*)+", "", ln)
        return re.sub(r"\s+", " ", ln).strip()
    first = next((c for c in (clean(ln) for ln in text.splitlines()) if c), "") or "받은 연락"
    return first[:60] + ("…" if len(first) > 60 else "")


def inbox(user_id: int, *, unread: bool = False, application_id: int | None = None, limit: int = 50,
          before_id: int | None = None) -> dict:
    limit = max(1, min(limit, 100))
    rows = repository.list_(user_id, unread=unread, application_id=application_id, limit=limit, before_id=before_id)
    c = repository.counts(user_id)
    return {"items": [_row(r) for r in rows], "total": c["total"], "unread": c["unread"],
            "next_before": rows[-1]["id"] if len(rows) == limit else None, "senders": SENDERS}


def unread_count(user_id: int) -> dict:
    c = repository.counts(user_id)
    return {"unread": c["unread"], "latest_id": c.get("latest_id", 0)}


def since(user_id: int, after_id: int) -> dict:
    """팝업용 — after_id 뒤에 들어온 새 메시지(최대 5개)와 안 읽은 수. 화면이 20초마다·푸시를 받을 때 묻는다."""
    rows = repository.list_(user_id, unread=False, application_id=None, limit=5, before_id=None, after_id=after_id)
    c = repository.counts(user_id)
    return {"items": [_row(r) for r in rows], "unread": c["unread"], "latest_id": c.get("latest_id", 0)}


def _check_app(user_id: int, application_id: int | None) -> None:
    if application_id is not None and not repository.owns_application(user_id, application_id):
        raise NotFound("없는 지원 기록")


def _alba_posts() -> list[dict]:
    try:
        d = get_doc("file", "alba.json")
        return ((d or {}).get("payload") or {}).get("posts") or []
    except Exception:                                                        # noqa: BLE001 — 문서가 없어도 메시지는 받는다
        return []


def preview(user_id: int, text: str) -> dict:
    """붙여 넣는 동안 — 어디서·어느 공고·어느 지원으로 보이는지(저장 전)."""
    m = matcher.match(text, repository.my_applications(user_id), _alba_posts())
    m["sender"] = m["site"] or guess_sender(text)
    m["title"] = title_of(text) if text.strip() else ""
    return m


def paste(user_id: int, text: str, sender: str | None, application_id: int | None, title: str | None) -> dict:
    text = (text or "").strip()
    if not text:
        raise BadRequest("내용을 붙여 넣어 주세요")
    if len(text) > MAX_BODY:
        raise BadRequest(f"{MAX_BODY}자까지 넣을 수 있어요")
    m = matcher.match(text, repository.my_applications(user_id), _alba_posts())
    sender = (sender or "").strip() or m["site"] or guess_sender(text) or "기타"
    if sender not in SENDERS:
        sender = sender[:20]
    auto = application_id is None and m["application_id"] is not None
    application_id = application_id if application_id is not None else m["application_id"]
    _check_app(user_id, application_id)
    repository.insert(user_id, source="paste", sender=sender, title=(title or "").strip()[:80] or title_of(text),
                      body=text, application_id=application_id, url=(m["post"] or {}).get("url") or next(iter(matcher.urls(text)), None),
                      post=m["post"], why=m["why"], auto_linked=auto)
    return inbox(user_id)


def record_system(user_id: int, kind: str, title: str, body: str, url: str | None) -> None:
    """우리가 보낸 알림의 사본 — 기기가 못 받아도 메시지함에는 남는다. 실패해도 알림 발송을 막지 않는다."""
    try:
        repository.insert(user_id, source="system", sender="사이트 알림", kind=kind, title=title, body=body, url=url)
    except Exception:                                                        # noqa: BLE001 — 024 가 없을 때 등
        pass


def mark(user_id: int, ids: list[int] | None, read: bool) -> dict:
    repository.set_read(user_id, ids, read)
    return unread_count(user_id)


def link(user_id: int, message_id: int, application_id: int | None) -> dict:
    _check_app(user_id, application_id)
    if not repository.link(user_id, message_id, application_id):
        raise NotFound("없는 메시지")
    return {"ok": True}


def remove(user_id: int, message_id: int) -> dict:
    if not repository.delete(user_id, message_id):
        raise NotFound("없는 메시지")
    return unread_count(user_id)
