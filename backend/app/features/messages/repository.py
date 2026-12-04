"""메시지함 SQL — app_message(024). 늘 user_id 로 거른다(남의 메시지를 id 로 못 건드린다)."""
from __future__ import annotations

import json

from app.db.session import connect, fetch_all, fetch_one

_COLS = ("m.id, m.source, m.sender, m.kind, m.title, m.body, m.url, m.application_id, m.received_at, m.read_at, "
         "m.post, m.match_why, m.auto_linked, "
         "a.title AS app_title, a.company AS app_company")


def list_(user_id: int, *, unread: bool, application_id: int | None, limit: int, before_id: int | None,
          after_id: int | None = None) -> list[dict]:
    where, args = ["m.user_id = %s"], [user_id]
    if after_id is not None:
        where.append("m.id > %s")
        args.append(after_id)
    if unread:
        where.append("m.read_at IS NULL")
    if application_id is not None:
        where.append("m.application_id = %s")
        args.append(application_id)
    if before_id is not None:
        where.append("m.id < %s")
        args.append(before_id)
    args.append(limit)
    return fetch_all(f"SELECT {_COLS} FROM app_message m LEFT JOIN app_application a ON a.id = m.application_id "
                     f"WHERE {' AND '.join(where)} ORDER BY m.received_at DESC, m.id DESC LIMIT %s", tuple(args))


def counts(user_id: int) -> dict:
    return fetch_one("SELECT count(*) AS total, count(*) FILTER (WHERE read_at IS NULL) AS unread, "
                     "coalesce(max(id), 0) AS latest_id "
                     "FROM app_message WHERE user_id = %s", (user_id,)) or {"total": 0, "unread": 0}


def owns_application(user_id: int, application_id: int) -> bool:
    return bool(fetch_one("SELECT 1 FROM app_application WHERE id = %s AND user_id = %s", (application_id, user_id)))


def insert(user_id: int, *, source: str, title: str, body: str | None = None, sender: str | None = None,
           kind: str | None = None, url: str | None = None, application_id: int | None = None,
           source_ref: str | None = None, post: dict | None = None, why: list[str] | None = None,
           auto_linked: bool = False) -> dict | None:
    with connect() as conn, conn.cursor() as cur:
        cur.execute(
            "INSERT INTO app_message (user_id, source, sender, kind, title, body, url, application_id, source_ref, "
            "post, match_why, auto_linked) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s::jsonb,%s,%s) "
            "ON CONFLICT DO NOTHING RETURNING id",
            (user_id, source, sender, kind, title, body, url, application_id, source_ref,
             json.dumps(post, ensure_ascii=False) if post else None, why or [], auto_linked))
        r = cur.fetchone()
        conn.commit()
    return r


def set_read(user_id: int, ids: list[int] | None, read: bool) -> int:
    with connect() as conn, conn.cursor() as cur:
        val = "now()" if read else "NULL"
        if ids is None:
            cur.execute(f"UPDATE app_message SET read_at = {val} WHERE user_id = %s AND read_at IS {'NULL' if read else 'NOT NULL'}",
                        (user_id,))
        else:
            cur.execute(f"UPDATE app_message SET read_at = {val} WHERE user_id = %s AND id = ANY(%s)", (user_id, ids))
        conn.commit()
        return cur.rowcount


def link(user_id: int, message_id: int, application_id: int | None) -> int:
    with connect() as conn, conn.cursor() as cur:
        cur.execute("UPDATE app_message SET application_id = %s, auto_linked = false WHERE user_id = %s AND id = %s",
                    (application_id, user_id, message_id))
        conn.commit()
        return cur.rowcount


def delete(user_id: int, message_id: int) -> int:
    with connect() as conn, conn.cursor() as cur:
        cur.execute("DELETE FROM app_message WHERE user_id = %s AND id = %s", (user_id, message_id))
        conn.commit()
        return cur.rowcount


def my_applications(user_id: int) -> list[dict]:
    return fetch_all("SELECT id, ref_id, title, company FROM app_application WHERE user_id = %s", (user_id,))
