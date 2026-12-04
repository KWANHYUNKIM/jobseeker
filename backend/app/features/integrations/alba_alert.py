"""새 컴퓨터 알바 알림 — 크롤이 새로 받은 알바 공고를, 원하는 지역·분야를 골라 둔 회원에게 웹 푸시로 보낸다.

왜. 알바는 보통 1~3일 안에 사람을 구한다 — '연락이 없을 때 점검'에서 가장 큰 이유가 '늦게 지원'이었다(2026-11-29).
그래서 첫날 지원할 수 있게 올라오는 즉시 알린다.

  · 대상: 웹 푸시가 켜져 있고(status active) 알림 종류 `new_alba` 를 켠 회원. 기본은 꺼짐(스스로 켜야 온다).
  · 거르기: settings.alba_filter = {"sido": ["서울", …], "category": ["디자인", …]} — 비어 있으면 전부.
  · 기준 시각: app_integration.last_sync_at(웹 푸시 줄). 처음 켠 회차는 기준만 잡고 보내지 않는다(옛 공고 폭탄 방지).
  · 마감·같은 공고(dup_of)는 빼고, 한 번에 여러 건이면 한 알림으로 묶는다.
데이터는 크롤 단계가 viewer_doc 에 올린 alba.json 을 읽는다(backend 는 catch_capture 를 import 하지 않는다).

실행:  cd backend && python -m app.features.integrations.alba_alert        (한 번)
       python -m app.features.integrations.alba_alert --dry-run           (보내지 않고 누구에게 몇 건인지만)
반복은 automation/loops.py 의 `alba-alert` (크롤 회차 뒤 · 30분마다 albacheck 뒤).
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime

from app.db.docs import get_doc
from app.db.session import connect, fetch_all
from app.features.integrations import service

MAX_LINES = 3


def _ts(s: str | None) -> datetime | None:
    try:
        return datetime.fromisoformat(s) if s else None
    except ValueError:
        return None


def pick(posts: list[dict], since: datetime, f: dict) -> list[dict]:
    """since 뒤에 처음 본 모집 중 공고 중 지역·분야가 맞는 것(대표 공고만), 새것부터."""
    sido, cat = set(f.get("sido") or []), set(f.get("category") or [])
    out = []
    for p in posts:
        seen = _ts(p.get("first_seen_at"))
        if not seen or seen <= since or p.get("status") != "open" or p.get("dup_of"):
            continue
        if sido and p.get("sido") not in sido:
            continue
        if cat and p.get("category") not in cat:
            continue
        out.append(p)
    return sorted(out, key=lambda p: p.get("first_seen_at") or "", reverse=True)


def message(new: list[dict]) -> dict:
    def line(p: dict) -> str:
        pay = (p.get("pay") or {}).get("text") or ""
        where = " ".join(x for x in (p.get("sido"), p.get("sigungu")) if x)
        return " · ".join(x for x in (p.get("title"), where, pay) if x)

    if len(new) == 1:
        return {"title": "새 컴퓨터 알바", "body": line(new[0]), "url": f"/alba?id={new[0].get('id', '')}"}
    body = "\n".join(line(p) for p in new[:MAX_LINES])
    if len(new) > MAX_LINES:
        body += f"\n외 {len(new) - MAX_LINES}건"
    return {"title": f"새 컴퓨터 알바 {len(new)}건", "body": body, "url": "/alba"}


def _set_since(user_id: int, at: datetime) -> None:
    with connect() as conn, conn.cursor() as cur:
        cur.execute("UPDATE app_integration SET last_sync_at = %s WHERE user_id = %s AND provider = 'web_push'", (at, user_id))
        conn.commit()


def run(dry_run: bool = False) -> list[dict]:
    doc = get_doc("file", "alba.json")
    if not doc:
        print("[alba-alert] alba.json 문서가 없어요 — 크롤 회차가 아직 안 올렸다", file=sys.stderr)
        return []
    posts = (doc["payload"] or {}).get("posts") or []
    newest = max((t for t in (_ts(p.get("first_seen_at")) for p in posts) if t), default=None)
    users = fetch_all(
        "SELECT user_id, settings, last_sync_at FROM app_integration "
        "WHERE provider = 'web_push' AND status = 'active' AND (settings->'notify'->>'new_alba')::boolean IS TRUE")
    report = []
    for u in users:
        since = u["last_sync_at"]
        if since is None or newest is None:                    # 처음 — 기준만 잡는다
            if newest and not dry_run:
                _set_since(u["user_id"], newest)
            report.append({"user_id": u["user_id"], "new": 0, "first": True})
            continue
        new = pick(posts, since, (u["settings"] or {}).get("alba_filter") or {})
        r = {"user_id": u["user_id"], "new": len(new)}
        if new and not dry_run:
            m = message(new)
            r.update(service.notify(u["user_id"], "new_alba", m["title"], m["body"], m["url"]))
        if newest and newest > since and not dry_run:
            _set_since(u["user_id"], newest)
        report.append(r)
    return report


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    print(json.dumps(run(a.dry_run), ensure_ascii=False))
