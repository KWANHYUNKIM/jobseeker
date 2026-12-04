"""회원·지원 기록 SQL — app_* 표(db/migrations/021·022)만 읽고 쓴다.

backend 에서 DB 에 쓰는 곳은 여기 하나다. 쿼리마다 user_id 를 조건에 넣어 남의 기록을
건드릴 수 없게 한다. 세션·실패 제한·OAuth 진행 상태는 비밀의 sha256 만 받는다(원문 없음).
"""
from __future__ import annotations

import json

from psycopg.types.json import Jsonb

from app.db.session import connect, fetch_all, fetch_one

APP_COLS = ("id, ref_kind, ref_id, title, company, url, resume_id, stage, reached, "
            "applied_on, note, created_at, updated_at")


def _exec_one(sql: str, params: dict | tuple) -> dict | None:
    with connect() as conn, conn.cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchone() if cur.description else None


# ── 회원 ─────────────────────────────────────────────────

USER_COLS = "id, email, name, pw_hash, created_at"


def user_by_email(email: str) -> dict | None:
    return fetch_one(f"SELECT {USER_COLS} FROM app_user WHERE email = %s", (email,))


def email_taken(email: str) -> bool:
    return fetch_one("SELECT 1 AS ok FROM app_user WHERE email = %s", (email,)) is not None


def create_user(email: str, name: str, pw_hash: str, consent_version: str) -> dict:
    return _exec_one("INSERT INTO app_user (email, name, pw_hash, consent_version, consent_at, age14_at, "
                     "pw_changed_at) VALUES (%s, %s, %s, %s, now(), now(), now()) "
                     "RETURNING id, email, name, created_at", (email, name, pw_hash, consent_version))


def user_detail(uid: int) -> dict | None:
    return fetch_one("SELECT id, email, name, created_at, pw_hash IS NOT NULL AS has_password, "
                     "consent_version, consent_at, age14_at FROM app_user WHERE id = %s", (uid,))


def user_pw_hash(uid: int) -> str | None:
    row = fetch_one("SELECT pw_hash FROM app_user WHERE id = %s", (uid,))
    return row["pw_hash"] if row else None


def set_password(uid: int, pw_hash: str, email: str | None) -> bool:
    """비밀번호 바꾸기·설정. email 을 주면 지금 email 이 비어 있을 때만 채운다(소셜 전용 → 비밀번호 설정)."""
    row = _exec_one("UPDATE app_user SET pw_hash = %(h)s, pw_changed_at = now(), "
                    "email = COALESCE(email, %(e)s::text) "
                    "WHERE id = %(uid)s AND (%(e)s::text IS NULL OR email IS NULL) RETURNING id",
                    {"h": pw_hash, "e": email, "uid": uid})
    return row is not None


def update_hash(uid: int, pw_hash: str) -> None:
    """로그인 때 옛 매개변수 해시를 새 값으로(pw_changed_at 은 그대로 — 비밀번호는 같다)."""
    _exec_one("UPDATE app_user SET pw_hash = %s WHERE id = %s", (pw_hash, uid))


def touch_login(uid: int) -> None:
    _exec_one("UPDATE app_user SET last_login_at = now() WHERE id = %s", (uid,))


def delete_user(uid: int) -> None:
    """탈퇴 — 한 트랜잭션. 이벤트는 익명으로 남기고, 나머지(세션·이력서·지원·identity·flow)는 CASCADE."""
    with connect() as conn, conn.transaction(), conn.cursor() as cur:
        cur.execute("UPDATE app_auth_event SET user_id = NULL WHERE user_id = %s", (uid,))
        cur.execute("DELETE FROM app_user WHERE id = %s", (uid,))


# ── 소셜 신원 ─────────────────────────────────────────────

def identities(uid: int) -> list[dict]:
    return fetch_all("SELECT provider, subject, email, email_verified, created_at, last_login_at "
                     "FROM app_identity WHERE user_id = %s ORDER BY created_at", (uid,))


def identity_owner(provider: str, subject: str) -> int | None:
    row = fetch_one("SELECT user_id FROM app_identity WHERE provider = %s AND subject = %s", (provider, subject))
    return row["user_id"] if row else None


def add_identity(uid: int, provider: str, subject: str, email: str | None, verified: bool) -> None:
    _exec_one("INSERT INTO app_identity (user_id, provider, subject, email, email_verified, last_login_at) "
              "VALUES (%s, %s, %s, %s, %s, now())", (uid, provider, subject, email, verified))


def touch_identity(provider: str, subject: str) -> None:
    _exec_one("UPDATE app_identity SET last_login_at = now() WHERE provider = %s AND subject = %s",
              (provider, subject))


def delete_identity(uid: int, provider: str) -> bool:
    return _exec_one("DELETE FROM app_identity WHERE user_id = %s AND provider = %s RETURNING id",
                     (uid, provider)) is not None


def create_social_user(flow_hash: str, name: str, consent_version: str) -> dict | None:
    """가입 단계 flow 를 꺼내(1회용) 회원 + identity 를 한 트랜잭션에 만든다. flow 가 없거나 지났으면 None."""
    with connect() as conn, conn.transaction(), conn.cursor() as cur:
        cur.execute("DELETE FROM app_oauth_flow WHERE id_hash = %s AND stage = 'signup' AND expires_at > now() "
                    "RETURNING provider, profile, next_path", (flow_hash,))
        flow = cur.fetchone()
        if not flow:
            return None
        prof = flow["profile"] if isinstance(flow["profile"], dict) else json.loads(flow["profile"] or "{}")
        cur.execute("INSERT INTO app_user (email, name, pw_hash, consent_version, consent_at, age14_at, last_login_at) "
                    "VALUES (NULL, %s, NULL, %s, now(), now(), now()) RETURNING id, email, name, created_at",
                    (name, consent_version))
        user = cur.fetchone()
        cur.execute("INSERT INTO app_identity (user_id, provider, subject, email, email_verified, last_login_at) "
                    "VALUES (%s, %s, %s, %s, %s, now())",
                    (user["id"], flow["provider"], prof["subject"], prof.get("email"),
                     bool(prof.get("email_verified"))))
        return {"user": user, "provider": flow["provider"], "next_path": flow["next_path"]}


# ── 세션 ─────────────────────────────────────────────────

def create_session(token_hash: str, sid: str, user_id: int, *, days: int, idle_days: int, method: str,
                   ua: str | None, ip_prefix: str | None, max_sessions: int = 10) -> dict:
    with connect() as conn, conn.transaction(), conn.cursor() as cur:
        cur.execute("INSERT INTO app_session (token_hash, sid, user_id, expires_at, method, ua, ip_prefix) "
                    "VALUES (%s, %s, %s, now() + make_interval(days => %s), %s, %s, %s) "
                    "RETURNING GREATEST(0, EXTRACT(EPOCH FROM expires_at - now()))::bigint AS ttl",
                    (token_hash, sid, user_id, days, method, ua, ip_prefix))
        row = cur.fetchone()
        # 사용자당 최대 개수 — 마지막 사용이 가장 오래된 것부터 지운다(ASVS 7.1.2).
        cur.execute("DELETE FROM app_session WHERE token_hash IN (SELECT token_hash FROM app_session "
                    "WHERE user_id = %s ORDER BY last_seen_at DESC, created_at DESC OFFSET %s)",
                    (user_id, max_sessions))
        # 따로 도는 정리 작업이 없어도 쌓이지 않게 로그인할 때 같이 치운다.
        cur.execute("DELETE FROM app_session WHERE expires_at < now() "
                    "OR last_seen_at < now() - make_interval(days => %s)", (idle_days,))
        cur.execute("DELETE FROM app_oauth_flow WHERE expires_at < now()")
        return row


def session_user(token_hash: str, *, idle_days: int, reauth_minutes: int) -> dict | None:
    """유효한 세션(절대·유휴 만료 둘 다 SQL 한 번에)과 그 회원."""
    return fetch_one(
        "SELECT u.id, u.email, u.name, u.created_at, u.pw_hash IS NOT NULL AS has_password, "
        "s.sid, s.method, "
        "s.auth_at > now() - make_interval(mins => %(re)s) AS auth_fresh, "
        "s.last_seen_at < now() - interval '5 minutes' AS stale, "
        "GREATEST(0, EXTRACT(EPOCH FROM s.expires_at - now()))::bigint AS ttl "
        "FROM app_session s JOIN app_user u ON u.id = s.user_id "
        "WHERE s.token_hash = %(th)s AND s.expires_at > now() "
        "AND s.last_seen_at > now() - make_interval(days => %(idle)s)",
        {"th": token_hash, "idle": idle_days, "re": reauth_minutes})


def touch_session(token_hash: str) -> None:
    _exec_one("UPDATE app_session SET last_seen_at = now() WHERE token_hash = %s", (token_hash,))


def delete_session(token_hash: str) -> int | None:
    row = _exec_one("DELETE FROM app_session WHERE token_hash = %s RETURNING user_id", (token_hash,))
    return row["user_id"] if row else None


def rotate_session(old_hash: str, new_hash: str, *, mark_auth: bool) -> dict | None:
    """같은 행(sid·created_at·expires_at 그대로)의 토큰만 바꾼다. mark_auth 면 auth_at = now()."""
    return _exec_one("UPDATE app_session SET token_hash = %s, last_seen_at = now(), "
                     "auth_at = CASE WHEN %s THEN now() ELSE auth_at END "
                     "WHERE token_hash = %s AND expires_at > now() "
                     "RETURNING GREATEST(0, EXTRACT(EPOCH FROM expires_at - now()))::bigint AS ttl",
                     (new_hash, mark_auth, old_hash))


def delete_other_sessions(uid: int, keep_sid: str) -> int:
    with connect() as conn, conn.cursor() as cur:
        cur.execute("DELETE FROM app_session WHERE user_id = %s AND sid <> %s", (uid, keep_sid))
        return cur.rowcount


def delete_session_sid(uid: int, sid: str) -> bool:
    return _exec_one("DELETE FROM app_session WHERE user_id = %s AND sid = %s RETURNING sid", (uid, sid)) is not None


def sessions(uid: int, idle_days: int) -> list[dict]:
    return fetch_all("SELECT sid, method, created_at, last_seen_at, ua, ip_prefix FROM app_session "
                     "WHERE user_id = %s AND expires_at > now() "
                     "AND last_seen_at > now() - make_interval(days => %s) ORDER BY last_seen_at DESC",
                     (uid, idle_days))


# ── OAuth 진행 상태(1회용) ─────────────────────────────────

def create_flow(id_hash: str, *, provider: str, intent: str, state: str, nonce: str, verifier: str,
                user_id: int | None, next_path: str, stage: str = "start", profile: dict | None = None,
                minutes: int = 10) -> None:
    _exec_one("INSERT INTO app_oauth_flow (id_hash, provider, intent, stage, state, nonce, code_verifier, "
              "user_id, next_path, profile, expires_at) "
              "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, now() + make_interval(mins => %s))",
              (id_hash, provider, intent, stage, state, nonce, verifier, user_id, next_path,
               Jsonb(profile) if profile is not None else None, minutes))


def take_flow(id_hash: str) -> dict | None:
    """꺼내면서 지운다(1회용, 동시에 두 번 써도 한 쪽만 받는다). 지난 것도 지우고 expired 로 알린다."""
    return _exec_one("DELETE FROM app_oauth_flow WHERE id_hash = %s "
                     "RETURNING provider, intent, stage, state, nonce, code_verifier, user_id, next_path, "
                     "expires_at <= now() AS expired", (id_hash,))


def pending_flow(id_hash: str) -> dict | None:
    return fetch_one("SELECT provider, profile, next_path FROM app_oauth_flow "
                     "WHERE id_hash = %s AND stage = 'signup' AND expires_at > now()", (id_hash,))


# ── 실패 제한·이벤트 ──────────────────────────────────────

def fail_count(key_hash: str, minutes: int) -> int:
    row = fetch_one("SELECT count(*) AS n FROM app_auth_fail "
                    "WHERE key_hash = %s AND at > now() - make_interval(mins => %s)", (key_hash, minutes))
    return int(row["n"]) if row else 0


def add_fails(*key_hashes: str) -> None:
    with connect() as conn, conn.cursor() as cur:
        cur.executemany("INSERT INTO app_auth_fail (key_hash) VALUES (%s)", [(k,) for k in key_hashes])


def cleanup_fails() -> None:
    _exec_one("DELETE FROM app_auth_fail WHERE at < now() - interval '1 day'", ())


def cleanup_events(noisy_kinds: tuple[str, ...], noisy_days: int) -> None:
    """보존 — 1년. 무인증으로 쌓일 수 있는 시끄러운 종류(csrf_reject·login_throttled …)는 더 짧게."""
    _exec_one("DELETE FROM app_auth_event WHERE at < now() - interval '1 year' "
              "OR (kind = ANY(%s) AND at < now() - make_interval(days => %s))", (list(noisy_kinds), noisy_days))


def mark_once(key_hash: str, minutes: int) -> bool:
    """창 안에서 이 키를 처음 보면 기록하고 True. 이미 있으면 False(감사 이벤트 중복 막기, 펜테스트 P1-P1).
    여러 프로세스가 동시에 오면 드물게 둘 다 True 일 수 있다 — 창당 한두 줄이면 충분하다."""
    row = _exec_one("INSERT INTO app_auth_fail (key_hash) SELECT %(k)s WHERE NOT EXISTS ("
                    "SELECT 1 FROM app_auth_fail WHERE key_hash = %(k)s AND at > now() - make_interval(mins => %(m)s)) "
                    "RETURNING 1 AS ok", {"k": key_hash, "m": minutes})
    return row is not None


def event_count(kind: str, minutes: int) -> int:
    row = fetch_one("SELECT count(*) AS n FROM app_auth_event "
                    "WHERE kind = %s AND at > now() - make_interval(mins => %s)", (kind, minutes))
    return int(row["n"]) if row else 0


def add_event(kind: str, *, user_id: int | None, method: str | None, ok: bool, ip_prefix: str | None,
              ua: str | None, email_hash: str | None, detail: str | None) -> None:
    _exec_one("INSERT INTO app_auth_event (user_id, kind, method, ok, ip_prefix, ua, email_hash, detail) "
              "VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
              (user_id, kind, method, ok, ip_prefix, ua, email_hash, detail))

# ── 이력서 ───────────────────────────────────────────────

def resumes(user_id: int) -> list[dict]:
    return fetch_all("SELECT id, title, url, note, created_at FROM app_resume "
                     "WHERE user_id = %s ORDER BY created_at", (user_id,))


def create_resume(user_id: int, title: str, url: str | None, note: str | None) -> dict:
    return _exec_one("INSERT INTO app_resume (user_id, title, url, note) VALUES (%s, %s, %s, %s) "
                     "RETURNING id, title, url, note, created_at", (user_id, title, url, note))


def update_resume(user_id: int, rid: int, title: str, url: str | None, note: str | None) -> dict | None:
    return _exec_one("UPDATE app_resume SET title = %s, url = %s, note = %s WHERE id = %s AND user_id = %s "
                     "RETURNING id, title, url, note, created_at", (title, url, note, rid, user_id))


def delete_resume(user_id: int, rid: int) -> bool:
    return _exec_one("DELETE FROM app_resume WHERE id = %s AND user_id = %s RETURNING id", (rid, user_id)) is not None


def resume_owned(user_id: int, rid: int) -> bool:
    return fetch_one("SELECT 1 AS ok FROM app_resume WHERE id = %s AND user_id = %s", (rid, user_id)) is not None


# ── 지원 기록 ─────────────────────────────────────────────

def applications(user_id: int) -> list[dict]:
    return fetch_all(f"SELECT {APP_COLS} FROM app_application WHERE user_id = %s "
                     "ORDER BY applied_on DESC, id DESC", (user_id,))


def application(user_id: int, aid: int) -> dict | None:
    return fetch_one(f"SELECT {APP_COLS} FROM app_application WHERE id = %s AND user_id = %s", (aid, user_id))


def application_by_ref(user_id: int, kind: str, ref_id: str) -> dict | None:
    return fetch_one(f"SELECT {APP_COLS} FROM app_application "
                     "WHERE user_id = %s AND ref_kind = %s AND ref_id = %s", (user_id, kind, ref_id))


def events(user_id: int) -> list[dict]:
    return fetch_all("SELECT e.id, e.application_id, e.stage, e.on_date, e.note FROM app_application_event e "
                     "JOIN app_application a ON a.id = e.application_id WHERE a.user_id = %s "
                     "ORDER BY e.on_date, e.id", (user_id,))


def create_application(user_id: int, d: dict) -> dict:
    with connect() as conn, conn.transaction(), conn.cursor() as cur:
        cur.execute(
            f"INSERT INTO app_application (user_id, ref_kind, ref_id, title, company, url, resume_id, "
            f"stage, reached, applied_on, note) VALUES (%(uid)s, %(ref_kind)s, %(ref_id)s, %(title)s, "
            f"%(company)s, %(url)s, %(resume_id)s, %(stage)s, %(reached)s, %(applied_on)s, %(note)s) "
            f"RETURNING {APP_COLS}", {**d, "uid": user_id})
        row = cur.fetchone()
        cur.execute("INSERT INTO app_application_event (application_id, stage, on_date) VALUES (%s, 'applied', %s)",
                    (row["id"], row["applied_on"]))
        if row["stage"] != "applied":
            cur.execute("INSERT INTO app_application_event (application_id, stage) VALUES (%s, %s)",
                        (row["id"], row["stage"]))
        return row


def update_application(user_id: int, aid: int, fields: dict, event: dict | None) -> dict | None:
    sets = ", ".join(f"{k} = %({k})s" for k in fields)
    with connect() as conn, conn.transaction(), conn.cursor() as cur:
        cur.execute(f"UPDATE app_application SET {sets}, updated_at = now() "
                    f"WHERE id = %(aid)s AND user_id = %(uid)s RETURNING {APP_COLS}",
                    {**fields, "aid": aid, "uid": user_id})
        row = cur.fetchone()
        if row and event:
            cur.execute("INSERT INTO app_application_event (application_id, stage, on_date, note) "
                        "VALUES (%s, %s, COALESCE(%s, CURRENT_DATE), %s)",
                        (aid, event["stage"], event.get("on_date"), event.get("note")))
        return row


def delete_application(user_id: int, aid: int) -> bool:
    return _exec_one("DELETE FROM app_application WHERE id = %s AND user_id = %s RETURNING id",
                     (aid, user_id)) is not None


# ── 관심 분야(025) ────────────────────────────────────────

PREF_COLS = "roles, careers, regions, sizes, stacks, apply_default, updated_at"


def preferences(user_id: int) -> dict | None:
    return fetch_one(f"SELECT {PREF_COLS} FROM app_preference WHERE user_id = %s", (user_id,))


def save_preferences(user_id: int, p: dict) -> dict:
    return _exec_one(
        f"""INSERT INTO app_preference (user_id, roles, careers, regions, sizes, stacks, apply_default, updated_at)
            VALUES (%(uid)s, %(roles)s, %(careers)s, %(regions)s, %(sizes)s, %(stacks)s, %(apply_default)s, now())
            ON CONFLICT (user_id) DO UPDATE SET roles = EXCLUDED.roles, careers = EXCLUDED.careers,
              regions = EXCLUDED.regions, sizes = EXCLUDED.sizes, stacks = EXCLUDED.stacks,
              apply_default = EXCLUDED.apply_default, updated_at = now()
            RETURNING {PREF_COLS}""",
        {"uid": user_id, **p})
