"""연동 SQL — app_integration(023)과 가져온 지원 기록(app_application.source)."""
from __future__ import annotations

import json

from app.db.session import connect, fetch_all, fetch_one

_COLS = "provider, status, account_label, scopes, settings, connected_at, updated_at, last_sync_at, last_error"


def rows(user_id: int) -> list[dict]:
    return fetch_all(f"SELECT {_COLS} FROM app_integration WHERE user_id = %s", (user_id,))


def one(user_id: int, provider: str) -> dict | None:
    return fetch_one(f"SELECT {_COLS} FROM app_integration WHERE user_id = %s AND provider = %s", (user_id, provider))


def imported_counts(user_id: int) -> dict[str, int]:
    out = fetch_all("SELECT source, count(*) AS n FROM app_application WHERE user_id = %s AND source <> 'manual' "
                    "GROUP BY source", (user_id,))
    return {r["source"]: r["n"] for r in out}


def set_status(user_id: int, provider: str, status: str) -> bool:
    with connect() as conn, conn.cursor() as cur:
        cur.execute("UPDATE app_integration SET status = %s, updated_at = now() WHERE user_id = %s AND provider = %s",
                    (status, user_id, provider))
        conn.commit()
        return cur.rowcount == 1


def set_settings(user_id: int, provider: str, settings: dict) -> bool:
    with connect() as conn, conn.cursor() as cur:
        cur.execute("UPDATE app_integration SET settings = %s::jsonb, updated_at = now() WHERE user_id = %s AND provider = %s",
                    (json.dumps(settings), user_id, provider))
        conn.commit()
        return cur.rowcount == 1


def tokens(user_id: int, provider: str) -> dict | None:
    """해제할 때 상대 서비스에 권한을 돌려주려고만 읽는다(암호문)."""
    return fetch_one("SELECT access_token_enc, refresh_token_enc FROM app_integration WHERE user_id = %s AND provider = %s",
                     (user_id, provider))


def remove(user_id: int, provider: str, delete_imported: bool) -> tuple[bool, int]:
    """연동 행을 지운다(토큰도 같이). delete_imported 면 그 연동이 가져온 지원 기록도 지운다."""
    with connect() as conn, conn.transaction(), conn.cursor() as cur:
        cur.execute("DELETE FROM app_integration WHERE user_id = %s AND provider = %s", (user_id, provider))
        gone = cur.rowcount == 1
        n = 0
        if delete_imported and provider == "gmail":
            cur.execute("DELETE FROM app_application WHERE user_id = %s AND source = 'gmail'", (user_id,))
            n = cur.rowcount
        return gone, n


# ── 웹 푸시 구독(기기마다 한 줄) ─────────────────────────────────────────────
def ensure_row(user_id: int, provider: str, settings: dict) -> None:
    with connect() as conn, conn.cursor() as cur:
        cur.execute("INSERT INTO app_integration (user_id, provider, settings) VALUES (%s, %s, %s::jsonb) "
                    "ON CONFLICT (user_id, provider) DO NOTHING", (user_id, provider, json.dumps(settings)))
        conn.commit()


def add_subscription(user_id: int, endpoint: str, p256dh: str, auth: str, ua_label: str | None) -> bool:
    """새 기기면 넣고, 내 기기면 키를 갱신한다. 남의 구독 주소면 아무것도 바꾸지 않고 False —
    주소만 알면 남의 알림을 가로채던 것을 막는다(AppSec IDOR, resume_gap 의 app_gap_mark 와 같은 꼴)."""
    with connect() as conn, conn.cursor() as cur:
        cur.execute("INSERT INTO app_push_subscription (user_id, endpoint, p256dh, auth, ua_label) VALUES (%s,%s,%s,%s,%s) "
                    "ON CONFLICT (endpoint) DO UPDATE SET p256dh = EXCLUDED.p256dh, "
                    "auth = EXCLUDED.auth, ua_label = EXCLUDED.ua_label, fail_count = 0 "
                    "WHERE app_push_subscription.user_id = EXCLUDED.user_id",
                    (user_id, endpoint, p256dh, auth, ua_label))
        conn.commit()
        return cur.rowcount == 1


def subscriptions(user_id: int) -> list[dict]:
    return fetch_all("SELECT id, endpoint, p256dh, auth, ua_label, created_at, last_ok_at FROM app_push_subscription "
                     "WHERE user_id = %s ORDER BY created_at", (user_id,))


def remove_subscription(user_id: int, endpoint: str) -> int:
    with connect() as conn, conn.cursor() as cur:
        cur.execute("DELETE FROM app_push_subscription WHERE user_id = %s AND endpoint = %s", (user_id, endpoint))
        conn.commit()
        return cur.rowcount


def remove_all_subscriptions(user_id: int) -> int:
    with connect() as conn, conn.cursor() as cur:
        cur.execute("DELETE FROM app_push_subscription WHERE user_id = %s", (user_id,))
        conn.commit()
        return cur.rowcount


def mark_sent(sub_id: int, ok: bool) -> None:
    with connect() as conn, conn.cursor() as cur:
        if ok:
            cur.execute("UPDATE app_push_subscription SET last_ok_at = now(), fail_count = 0 WHERE id = %s", (sub_id,))
        else:
            cur.execute("UPDATE app_push_subscription SET fail_count = fail_count + 1 WHERE id = %s", (sub_id,))
        conn.commit()


def drop_subscription(sub_id: int) -> None:
    with connect() as conn, conn.cursor() as cur:
        cur.execute("DELETE FROM app_push_subscription WHERE id = %s", (sub_id,))
        conn.commit()
