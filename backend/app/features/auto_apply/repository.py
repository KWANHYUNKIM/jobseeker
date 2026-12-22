"""자동 지원 SQL(043). 회원이 부르는 쿼리는 모두 user_id 를 조건에 넣는다(남의 id = 없는 id).
도우미가 부르는 쿼리는 토큰으로 찾은 agent 의 user_id 로만 거른다."""
from __future__ import annotations

from psycopg.types.json import Jsonb

from app.db.session import connect, fetch_all, fetch_one

SET_COLS = "mode, sites, min_band, daily_max, company_gap_days, hour_from, hour_to, paused, planned_at, updated_at"
JOB_COLS = ("id, job_key, adapter, url, title, company, source, submit, status, question, error, receipt, attempt, "
            "created_at, updated_at, submitted_at")


# ── 설정 ────────────────────────────────────────────────

def settings(uid: int) -> dict | None:
    return fetch_one(f"SELECT {SET_COLS} FROM app_auto_apply_setting WHERE user_id = %s", (uid,))


def save_settings(uid: int, s: dict) -> dict:
    return fetch_one(
        f"""INSERT INTO app_auto_apply_setting (user_id, mode, sites, min_band, daily_max, company_gap_days, hour_from,
                                                hour_to, paused, updated_at)
            VALUES (%(uid)s, %(mode)s, %(sites)s, %(min_band)s, %(daily_max)s, %(gap)s, %(hf)s, %(ht)s, %(paused)s, now())
            ON CONFLICT (user_id) DO UPDATE SET mode = EXCLUDED.mode, sites = EXCLUDED.sites, min_band = EXCLUDED.min_band,
              daily_max = EXCLUDED.daily_max, company_gap_days = EXCLUDED.company_gap_days, hour_from = EXCLUDED.hour_from,
              hour_to = EXCLUDED.hour_to, paused = EXCLUDED.paused, updated_at = now()
            RETURNING {SET_COLS}""",
        {"uid": uid, "mode": s["mode"], "sites": Jsonb(s["sites"]), "min_band": s["min_band"], "daily_max": s["daily_max"],
         "gap": s["company_gap_days"], "hf": s["hour_from"], "ht": s["hour_to"], "paused": s["paused"]})


def mark_planned(uid: int) -> None:
    fetch_one("UPDATE app_auto_apply_setting SET planned_at = now() WHERE user_id = %s RETURNING user_id", (uid,))


# ── 도우미(PC) ───────────────────────────────────────────

def add_agent(uid: int, token_sha: str, name: str) -> dict:
    return fetch_one("INSERT INTO app_auto_apply_agent (user_id, token_sha256, name) VALUES (%s, %s, %s) "
                     "RETURNING id, name, created_at, last_seen_at", (uid, token_sha, name))


def agents(uid: int) -> list[dict]:
    return fetch_all("SELECT id, name, created_at, last_seen_at FROM app_auto_apply_agent "
                     "WHERE user_id = %s AND revoked_at IS NULL ORDER BY id DESC", (uid,))


def revoke_agent(uid: int, aid: int) -> bool:
    return fetch_one("UPDATE app_auto_apply_agent SET revoked_at = now() WHERE id = %s AND user_id = %s "
                     "AND revoked_at IS NULL RETURNING id", (aid, uid)) is not None


def agent_by_token(token_sha: str) -> dict | None:
    return fetch_one("UPDATE app_auto_apply_agent SET last_seen_at = now() WHERE token_sha256 = %s AND revoked_at IS NULL "
                     "RETURNING id, user_id, name", (token_sha,))


# ── 대기열 ───────────────────────────────────────────────

def jobs(uid: int, limit: int = 40) -> list[dict]:
    return fetch_all(f"SELECT {JOB_COLS} FROM app_auto_apply_job WHERE user_id = %s ORDER BY updated_at DESC, id DESC LIMIT %s",
                     (uid, limit))


def job(uid: int, jid: int) -> dict | None:
    return fetch_one(f"SELECT {JOB_COLS} FROM app_auto_apply_job WHERE id = %s AND user_id = %s", (jid, uid))


def job_by_key(uid: int, key: str) -> dict | None:
    return fetch_one(f"SELECT {JOB_COLS} FROM app_auto_apply_job WHERE user_id = %s AND job_key = %s", (uid, key))


def enqueue(uid: int, d: dict) -> dict:
    """같은 공고는 한 줄 — 있던 줄이 실패·취소였으면 다시 대기열로, 아니면 그대로 돌려준다."""
    return fetch_one(
        f"""INSERT INTO app_auto_apply_job (user_id, job_key, adapter, url, title, company, source, submit)
            VALUES (%(uid)s, %(key)s, %(adapter)s, %(url)s, %(title)s, %(company)s, %(source)s, %(submit)s)
            ON CONFLICT (user_id, job_key) DO UPDATE SET
              status = CASE WHEN app_auto_apply_job.status IN ('failed', 'cancelled') THEN 'queued' ELSE app_auto_apply_job.status END,
              submit = CASE WHEN app_auto_apply_job.status IN ('failed', 'cancelled') THEN EXCLUDED.submit ELSE app_auto_apply_job.submit END,
              error = CASE WHEN app_auto_apply_job.status IN ('failed', 'cancelled') THEN NULL ELSE app_auto_apply_job.error END,
              updated_at = now()
            RETURNING {JOB_COLS}""",
        {"uid": uid, **d})


def set_status(uid: int, jid: int, status: str, *, allowed_from: tuple[str, ...]) -> dict | None:
    return fetch_one(f"UPDATE app_auto_apply_job SET status = %s, question = NULL, lease_until = NULL, updated_at = now() "
                     f"WHERE id = %s AND user_id = %s AND status = ANY(%s) RETURNING {JOB_COLS}",
                     (status, jid, uid, list(allowed_from)))


def count_today(uid: int) -> dict:
    return fetch_one(
        "SELECT count(*) FILTER (WHERE status = 'submitted' AND submitted_at >= date_trunc('day', now())) AS submitted, "
        "count(*) FILTER (WHERE source = 'auto' AND created_at >= date_trunc('day', now())) AS auto_added "
        "FROM app_auto_apply_job WHERE user_id = %s", (uid,))


def recent_companies(uid: int, days: int) -> set[str]:
    """최근 days 일 안에 지원했거나 자동 지원 대기열에 넣은 회사 이름(같은 회사 간격 규칙)."""
    rows = fetch_all(
        "SELECT company FROM app_application WHERE user_id = %(uid)s AND company IS NOT NULL "
        "AND applied_on >= CURRENT_DATE - %(d)s UNION "
        "SELECT company FROM app_auto_apply_job WHERE user_id = %(uid)s AND company IS NOT NULL "
        "AND status <> 'cancelled' AND created_at >= now() - make_interval(days => %(d)s)", {"uid": uid, "d": days})
    return {r["company"] for r in rows}


def verdict_candidates(uid: int, bands: tuple[str, ...], limit: int = 400) -> list[dict]:
    """모든 공고 판정(044) 중 그 등급의 모집중 공고 — 유력 먼저, 점수 높은 순. pick() 이 읽는 꼴로 돌려준다."""
    rows = fetch_all(
        "SELECT j.site::text || '-' || j.pid AS key, j.url, co.display_name AS company, v.band FROM app_job_verdict v "
        "JOIN job j ON j.id = v.job_id JOIN company co ON co.id = j.company_id "
        "JOIN job_state s ON s.job_id = j.id AND s.status::text = 'active' "
        "WHERE v.user_id = %s AND v.band = ANY(%s) ORDER BY (v.band = 'high') DESC, v.score DESC NULLS LAST, j.id DESC "
        "LIMIT %s", (uid, list(bands), limit))
    return [{"key": r["key"], "url": r["url"], "company": r["company"], "verdict": {"band": r["band"]}} for r in rows]


def claim(uid: int, agent_id: int, lease_s: int, *, auto_ok: bool) -> dict | None:
    """그 회원의 대기 줄 하나(빌린 시간이 끝난 running 포함). auto_ok 가 아니면(시간 밖·하루 한도) 회원이 직접 넣은 줄만."""
    return fetch_one(
        f"""UPDATE app_auto_apply_job SET status = 'running', attempt = attempt + 1, agent_id = %(agent)s,
                   lease_until = now() + make_interval(secs => %(lease)s), updated_at = now()
            WHERE id = (SELECT id FROM app_auto_apply_job WHERE user_id = %(uid)s
                          AND (status = 'queued' OR (status = 'running' AND lease_until < now()))
                          AND attempt < 3 AND (source = 'manual' OR %(auto)s)
                        ORDER BY (source = 'manual') DESC, id FOR UPDATE SKIP LOCKED LIMIT 1)
            RETURNING {JOB_COLS}""", {"uid": uid, "agent": agent_id, "lease": lease_s, "auto": auto_ok})


def finish(uid: int, jid: int, agent_id: int, f: dict) -> dict | None:
    """도우미의 보고 — 그 도우미가 빌린 줄일 때만 쓴다(늦게 온 보고가 다른 도우미의 일을 덮지 않게)."""
    return fetch_one(
        f"""UPDATE app_auto_apply_job SET status = %(status)s, question = %(question)s, error = %(error)s,
                   receipt = %(receipt)s, lease_until = NULL, updated_at = now(),
                   submitted_at = CASE WHEN %(status)s = 'submitted' THEN now() ELSE submitted_at END
            WHERE id = %(jid)s AND user_id = %(uid)s AND agent_id = %(agent)s AND status = 'running'
            RETURNING {JOB_COLS}""",
        {"status": f["status"], "question": Jsonb(f["question"]) if f.get("question") is not None else None,
         "error": f.get("error"), "receipt": Jsonb(f["receipt"]) if f.get("receipt") is not None else None,
         "jid": jid, "uid": uid, "agent": agent_id})


def fail_exhausted(uid: int) -> int:
    with connect() as conn:
        cur = conn.execute("UPDATE app_auto_apply_job SET status = 'failed', error = 'agent_timeout', lease_until = NULL, "
                           "updated_at = now() WHERE user_id = %s AND status = 'running' AND lease_until < now() "
                           "AND attempt >= 3", (uid,))
        return cur.rowcount


# ── 저장한 문항 답 · 기록 ───────────────────────────────────

def answers(uid: int) -> list[dict]:
    return fetch_all("SELECT q_key, label, answer, updated_at FROM app_auto_apply_answer WHERE user_id = %s ORDER BY label",
                     (uid,))


def save_answers(uid: int, rows: list[dict]) -> None:
    with connect() as conn, conn.transaction():
        for r in rows:
            conn.execute("INSERT INTO app_auto_apply_answer (user_id, q_key, label, answer) VALUES (%s, %s, %s, %s) "
                         "ON CONFLICT (user_id, q_key) DO UPDATE SET label = EXCLUDED.label, answer = EXCLUDED.answer, "
                         "updated_at = now()", (uid, r["key"], r["label"], r["answer"]))


def delete_answer(uid: int, key: str) -> bool:
    return fetch_one("DELETE FROM app_auto_apply_answer WHERE user_id = %s AND q_key = %s RETURNING q_key",
                     (uid, key)) is not None


def log(uid: int, jid: int, event: str, detail: dict | None = None) -> None:
    fetch_one("INSERT INTO app_auto_apply_event (job_id, user_id, event, detail) VALUES (%s, %s, %s, %s) RETURNING id",
              (jid, uid, event, Jsonb(detail) if detail is not None else None))


def events(uid: int, jid: int) -> list[dict]:
    return fetch_all("SELECT event, detail, created_at FROM app_auto_apply_event WHERE job_id = %s AND user_id = %s "
                     "ORDER BY id", (jid, uid))
