"""이력서 본문·AI 점검 SQL — app_* 표(db/migrations/026)만 읽고 쓴다. 이 기능의 SQL 은 전부 여기 있다.

회원이 부르는 함수는 모두 user_id 를 받아 조건에 넣는다 — 남의 id 는 없는 id 와 똑같이 빈 답이 나온다.
워커가 쓰는 함수(아래쪽)는 워커의 커넥션을 받는다. 본문을 읽는 워커 쿼리는 다섯 칸만 고른다.
"""
from __future__ import annotations

import uuid

import psycopg
from psycopg.types.json import Jsonb

from app.db.session import connect, fetch_all, fetch_one

SEC_COLS = "sec_intro, sec_career, sec_project, sec_skill, sec_edu"
VERSION_META = "id, resume_id, seq, char_count, source, parent_version_id, from_review_id, created_at"
JOB_COLS = ("j.id, j.version_id, j.kind, j.mode, j.status, j.attempt, j.error_code, j.prompt_ver, j.rubric_ver, "
            "j.model, j.summary, j.created_at, j.started_at, j.finished_at, "
            "EXTRACT(EPOCH FROM now() - j.created_at)::int AS age_s, v.resume_id, v.seq AS version_seq, "
            "v.seq < (SELECT max(seq) FROM app_resume_version x WHERE x.resume_id = v.resume_id) AS stale")
BEAT_NAME = "review-worker"


# ── 이력서·판 ─────────────────────────────────────────────

def resume(uid: int, rid: int) -> dict | None:
    return fetch_one("SELECT id, title, url, note, kind, created_at FROM app_resume WHERE id = %s AND user_id = %s",
                     (rid, uid))


def versions(uid: int, rid: int) -> list[dict]:
    return fetch_all(f"SELECT {VERSION_META} FROM app_resume_version WHERE resume_id = %s AND user_id = %s "
                     "ORDER BY seq DESC", (rid, uid))


def latest_version(uid: int, rid: int) -> dict | None:
    return fetch_one(f"SELECT {VERSION_META}, {SEC_COLS}, contact FROM app_resume_version "
                     "WHERE resume_id = %s AND user_id = %s ORDER BY seq DESC LIMIT 1", (rid, uid))


def version_for_review(uid: int, vid: int) -> dict | None:
    """점검을 걸 판 — 해시를 만들 다섯 칸만 읽는다."""
    return fetch_one(f"SELECT id, resume_id, seq, char_count, {SEC_COLS} FROM app_resume_version "
                     "WHERE id = %s AND user_id = %s", (vid, uid))


def save_version(uid: int, rid: int, *, secs: dict, contact: str, body_sha: str, char_count: int, source: str,
                 base_seq: int | None, from_review_id: int | None, applied: list[dict], versions_max: int) -> dict:
    """새 판 하나를 넣는다(한 트랜잭션, 부모 줄을 잠근다). 같은 글이면 있던 판, base_seq 가 낡았으면 conflict.

    돌려주는 status: missing | conflict | same | limit | created.
    """
    with connect() as conn, conn.transaction(), conn.cursor() as cur:
        cur.execute("SELECT id FROM app_resume WHERE id = %s AND user_id = %s FOR UPDATE", (rid, uid))
        if not cur.fetchone():
            return {"status": "missing"}
        cur.execute(f"SELECT {VERSION_META} FROM app_resume_version WHERE resume_id = %s AND user_id = %s "
                    "ORDER BY seq DESC LIMIT 1", (rid, uid))
        latest = cur.fetchone()
        cur.execute(f"SELECT {VERSION_META} FROM app_resume_version WHERE resume_id = %s AND user_id = %s "
                    "AND body_sha256 = %s", (rid, uid, body_sha))
        same = cur.fetchone()
        if same:
            _drop_draft(cur, uid, rid)
            return {"status": "same", "version": same}
        if base_seq is not None and latest and latest["seq"] != base_seq:
            return {"status": "conflict", "current": latest}
        cur.execute("SELECT count(*) AS n FROM app_resume_version WHERE resume_id = %s AND user_id = %s", (rid, uid))
        if cur.fetchone()["n"] >= versions_max:
            # 가장 오래된, 어디에도 물려 있지 않은 판 하나를 치운다(점검·지원 기록이 가리키는 판은 남긴다).
            cur.execute(
                "DELETE FROM app_resume_version WHERE id = (SELECT v.id FROM app_resume_version v "
                "WHERE v.resume_id = %(rid)s AND v.user_id = %(uid)s AND v.id <> %(latest)s "
                "AND NOT EXISTS (SELECT 1 FROM app_review_job j WHERE j.version_id = v.id) "
                "AND NOT EXISTS (SELECT 1 FROM app_application a WHERE a.resume_version_id = v.id) "
                "ORDER BY v.seq LIMIT 1) RETURNING id", {"rid": rid, "uid": uid, "latest": latest["id"]})
            if not cur.fetchone():
                return {"status": "limit"}
        if from_review_id is not None:
            cur.execute("SELECT j.id FROM app_review_job j JOIN app_resume_version v ON v.id = j.version_id "
                        "WHERE j.id = %s AND j.user_id = %s AND v.resume_id = %s", (from_review_id, uid, rid))
            if not cur.fetchone():
                from_review_id, applied = None, []
        cur.execute(
            f"INSERT INTO app_resume_version (resume_id, user_id, seq, {SEC_COLS}, contact, body_sha256, "
            "char_count, source, parent_version_id, from_review_id) VALUES (%(rid)s, %(uid)s, %(seq)s, "
            "%(intro)s, %(career)s, %(project)s, %(skill)s, %(edu)s, %(contact)s, %(sha)s, %(n)s, %(source)s, "
            f"%(parent)s, %(from_review)s) RETURNING {VERSION_META}",
            {"rid": rid, "uid": uid, "seq": (latest["seq"] + 1) if latest else 1, **secs, "contact": contact,
             "sha": body_sha, "n": char_count, "source": source, "parent": latest["id"] if latest else None,
             "from_review": from_review_id})
        row = cur.fetchone()
        # 반영한 제안이 새 판의 어디에 들어갔나 — 반응 표는 덧붙이기만 하므로 가장 최근 반응을 옮겨 적은 새 줄을 단다.
        for a in applied if from_review_id is not None else []:
            cur.execute(
                "INSERT INTO app_review_reaction (item_id, job_id, user_id, action, event_key, applied_version_id, "
                "applied_span_start, applied_span_end) "
                "SELECT i.id, i.job_id, i.user_id, r.action, %(key)s, %(vid)s, %(s)s, %(e)s FROM app_review_item i "
                "JOIN LATERAL (SELECT action FROM app_review_reaction WHERE item_id = i.id AND user_id = i.user_id "
                "ORDER BY id DESC LIMIT 1) r ON true "
                "WHERE i.id = %(iid)s AND i.user_id = %(uid)s AND i.job_id = %(jid)s AND i.drop_reason IS NULL "
                "AND r.action IN ('accepted', 'edited')",
                {"key": uuid.uuid4(), "vid": row["id"], "s": a["span_start"], "e": a["span_end"],
                 "iid": a["item_id"], "uid": uid, "jid": from_review_id})
        _drop_draft(cur, uid, rid)
        return {"status": "created", "version": row}


def _drop_draft(cur: psycopg.Cursor, uid: int, rid: int) -> None:
    """판을 저장하면 그 이력서의 자동 저장 초안(027)은 할 일을 다 했다 — 같은 트랜잭션에서 지운다.
    027 이 아직 없는 DB 에서도 판 저장은 되게 세이브포인트 안에서 부르고 '표 없음'만 넘긴다."""
    try:
        with cur.connection.transaction():
            cur.execute("DELETE FROM app_resume_draft WHERE user_id = %s AND resume_id = %s", (uid, rid))
    except psycopg.errors.UndefinedTable:
        pass


# ── 동의 ─────────────────────────────────────────────────

def consents(uid: int) -> list[dict]:
    return fetch_all("SELECT kind, version, agreed_at, withdrawn_at FROM app_consent WHERE user_id = %s", (uid,))


def consent_active(uid: int, kind: str) -> bool:
    return fetch_one("SELECT 1 AS ok FROM app_consent WHERE user_id = %s AND kind = %s AND withdrawn_at IS NULL",
                     (uid, kind)) is not None


def put_consent(uid: int, kind: str, version: str, wording_sha: str) -> dict:
    return fetch_one(
        "INSERT INTO app_consent (user_id, kind, version, wording_sha256) VALUES (%s, %s, %s, %s) "
        "ON CONFLICT (user_id, kind) DO UPDATE SET version = EXCLUDED.version, "
        "wording_sha256 = EXCLUDED.wording_sha256, agreed_at = now(), withdrawn_at = NULL "
        "RETURNING kind, version, agreed_at, withdrawn_at", (uid, kind, version, wording_sha))


def withdraw_consent(uid: int, kind: str) -> dict | None:
    return fetch_one("UPDATE app_consent SET withdrawn_at = COALESCE(withdrawn_at, now()) "
                     "WHERE user_id = %s AND kind = %s RETURNING kind, version, agreed_at, withdrawn_at", (uid, kind))


# ── 점검 대기열(회원 쪽) ───────────────────────────────────

def beat_state(max_age_s: int) -> dict:
    row = fetch_one("SELECT seen_at > now() - make_interval(secs => %s) AS fresh, model_ok FROM app_worker_beat "
                    "WHERE name = %s", (max_age_s, BEAT_NAME))
    return {"fresh": bool(row and row["fresh"]), "model_ok": bool(row and row["fresh"] and row["model_ok"])}


def pref_snapshot(uid: int) -> dict:
    """관심 분야에 직군·경력을 딱 하나씩 골라 둔 회원만 값이 있다(여러 개면 NULL — 어느 쪽인지 모른다)."""
    try:
        row = fetch_one("SELECT CASE WHEN cardinality(roles) = 1 THEN roles[1] END AS role_group, "
                        "CASE WHEN cardinality(careers) = 1 THEN careers[1] END AS career_bucket "
                        "FROM app_preference WHERE user_id = %s", (uid,))
    except psycopg.errors.UndefinedTable:
        row = None
    return row or {"role_group": None, "career_bucket": None}


def job(uid: int, jid: int) -> dict | None:
    return fetch_one(f"SELECT {JOB_COLS} FROM app_review_job j JOIN app_resume_version v ON v.id = j.version_id "
                     "WHERE j.id = %s AND j.user_id = %s AND j.kind = 'review'", (jid, uid))


def jobs_for_resume(uid: int, rid: int, limit: int = 20) -> list[dict]:
    return fetch_all(f"SELECT {JOB_COLS} FROM app_review_job j JOIN app_resume_version v ON v.id = j.version_id "
                     "WHERE j.user_id = %s AND v.resume_id = %s AND j.kind = 'review' ORDER BY j.id DESC LIMIT %s",
                     (uid, rid, limit))


def reusable_job(uid: int, input_sha: str, prompt_ver: str) -> dict | None:
    """같은 입력(다섯 칸 + 프롬프트·채점표 판)으로 이미 있는 점검 — 모델을 다시 돌리지 않는다."""
    return fetch_one("SELECT id FROM app_review_job WHERE user_id = %s AND kind = 'review' AND input_sha256 = %s "
                     "AND prompt_ver = %s AND status IN ('queued', 'running', 'done') ORDER BY id DESC LIMIT 1",
                     (uid, input_sha, prompt_ver))


def active_job(uid: int) -> dict | None:
    return fetch_one("SELECT id FROM app_review_job WHERE user_id = %s AND kind = 'review' "
                     "AND status IN ('queued', 'running')", (uid,))


def quota(uid: int) -> dict:
    """굴러가는 24시간 안에 쓴 횟수(queued·running·done 만 — 실패·거절·취소는 돌려받는다)."""
    row = fetch_one("SELECT count(*) AS used, GREATEST(1, 86400 - EXTRACT(EPOCH FROM now() - min(created_at)))::int "
                    "AS retry_after_s FROM app_review_job WHERE user_id = %s AND kind = 'review' "
                    "AND status IN ('queued', 'running', 'done') AND created_at > now() - interval '24 hours'", (uid,))
    return {"used": int(row["used"]), "retry_after_s": int(row["retry_after_s"] or 0)}


def insert_job(uid: int, vid: int, *, input_sha: str, prompt_ver: str, rubric_ver: str, validator_ver: str,
               model: str, limit: int, role_group: str | None, career_bucket: str | None) -> int | None:
    """한 문장으로 넣는다 — 횟수 제한과 '하나만 돈다'를 DB 가 정한다. 못 넣으면 None."""
    row = fetch_one(
        "INSERT INTO app_review_job (user_id, version_id, kind, mode, input_sha256, prompt_ver, rubric_ver, "
        "validator_ver, model, role_group, career_bucket) "
        "SELECT %(uid)s, v.id, 'review', 'general', %(sha)s, %(pv)s, %(rv)s, %(vv)s, %(model)s, %(rg)s, %(cb)s "
        "FROM app_resume_version v WHERE v.id = %(vid)s AND v.user_id = %(uid)s "
        "AND (SELECT count(*) FROM app_review_job q WHERE q.user_id = %(uid)s AND q.kind = 'review' "
        "AND q.status IN ('queued', 'running', 'done') AND q.created_at > now() - interval '24 hours') < %(limit)s "
        "ON CONFLICT DO NOTHING RETURNING id",
        {"uid": uid, "vid": vid, "sha": input_sha, "pv": prompt_ver, "rv": rubric_ver, "vv": validator_ver,
         "model": model, "rg": role_group, "cb": career_bucket, "limit": limit})
    return row["id"] if row else None


def same_key_job(uid: int, vid: int, prompt_ver: str) -> dict | None:
    return fetch_one("SELECT id FROM app_review_job WHERE user_id = %s AND version_id = %s AND kind = 'review' "
                     "AND mode = 'general' AND prompt_ver = %s AND status IN ('queued', 'running', 'done')",
                     (uid, vid, prompt_ver))


def ahead(jid: int) -> int:
    row = fetch_one("SELECT count(*) AS n FROM app_review_job WHERE kind = 'review' "
                    "AND status IN ('queued', 'running') AND id < %s", (jid,))
    return int(row["n"])


def shown_items(uid: int, jid: int) -> list[dict]:
    """화면에 나가는 항목만(drop_reason IS NULL) + 내 가장 최근 반응. 걸러진 것은 어떤 응답에도 없다."""
    return fetch_all(
        "SELECT i.id, i.section, i.rubric_item, i.kind, i.severity, i.span_start, i.span_end, i.quote, "
        "i.suggestion, i.reason, i.rank_shown, i.shown_at, r.action AS r_action, r.reason_code AS r_reason, "
        "r.created_at AS r_at FROM app_review_item i LEFT JOIN LATERAL ("
        "SELECT action, reason_code, created_at FROM app_review_reaction x WHERE x.item_id = i.id "
        "AND x.user_id = i.user_id ORDER BY x.id DESC LIMIT 1) r ON true "
        "WHERE i.job_id = %s AND i.user_id = %s AND i.drop_reason IS NULL AND i.rank_shown IS NOT NULL "
        "ORDER BY i.rank_shown", (jid, uid))


def job_reaction(uid: int, jid: int) -> dict | None:
    return fetch_one("SELECT action, created_at FROM app_review_reaction WHERE job_id = %s AND user_id = %s "
                     "AND item_id IS NULL ORDER BY id DESC LIMIT 1", (jid, uid))


def cancel(uid: int, jid: int) -> bool:
    return fetch_one("UPDATE app_review_job SET status = 'cancelled', finished_at = now() "
                     "WHERE id = %s AND user_id = %s AND status = 'queued' RETURNING id", (jid, uid)) is not None


def mark_shown(uid: int, ids: list[int]) -> dict:
    with connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT count(*) AS n FROM app_review_item WHERE id = ANY(%s) AND user_id = %s "
                    "AND drop_reason IS NULL", (ids, uid))
        mine = int(cur.fetchone()["n"])
        cur.execute("UPDATE app_review_item SET shown_at = now() WHERE id = ANY(%s) AND user_id = %s "
                    "AND drop_reason IS NULL AND shown_at IS NULL", (ids, uid))
        return {"mine": mine, "updated": cur.rowcount}


def showable_item(uid: int, item_id: int) -> dict | None:
    return fetch_one("SELECT id, job_id, kind FROM app_review_item WHERE id = %s AND user_id = %s "
                     "AND drop_reason IS NULL", (item_id, uid))


def add_reaction(uid: int, *, job_id: int, item_id: int | None, action: str, reason_code: str | None,
                 event_key: uuid.UUID) -> bool:
    """덧붙이기만 한다. 같은 event_key 가 또 오면 아무 일도 없다. 소유는 SELECT 의 조건이 정한다."""
    row = fetch_one(
        "INSERT INTO app_review_reaction (item_id, job_id, user_id, action, reason_code, event_key) "
        "SELECT %(item)s, j.id, j.user_id, %(action)s, %(reason)s, %(key)s FROM app_review_job j "
        "WHERE j.id = %(job)s AND j.user_id = %(uid)s "
        "ON CONFLICT (user_id, event_key) DO NOTHING RETURNING id",
        {"item": item_id, "job": job_id, "uid": uid, "action": action, "reason": reason_code, "key": event_key})
    return row is not None


# ── 답변 기반 고쳐 쓰기(compose, 035) ────────────────────────────────

COMPOSE_COLS = ("id, item_id, status, sentence, drop_reason, error_code, outcome, prompt_ver, created_at, finished_at, "
                "EXTRACT(EPOCH FROM now() - created_at)::int AS age_s")


def composable_item(uid: int, item_id: int) -> dict | None:
    """답을 받아 다시 쓸 수 있는 항목 — 내 것, 화면에 나간 것, 사실 확인 카드."""
    return fetch_one("SELECT id, job_id, quote, suggestion FROM app_review_item WHERE id = %s AND user_id = %s "
                     "AND drop_reason IS NULL AND kind = 'ask_fact'", (item_id, uid))


def compose_by_key(uid: int, qa_sha: str, prompt_ver: str) -> dict | None:
    return fetch_one(f"SELECT {COMPOSE_COLS} FROM app_review_compose WHERE user_id = %s AND qa_sha256 = %s "
                     "AND prompt_ver = %s AND status <> 'failed'", (uid, qa_sha, prompt_ver))


def compose(uid: int, cid: int) -> dict | None:
    return fetch_one(f"SELECT {COMPOSE_COLS} FROM app_review_compose WHERE id = %s AND user_id = %s", (cid, uid))


def insert_compose(uid: int, item_id: int, *, qa: list[dict], qa_sha: str, prompt_ver: str, limit: int) -> int | None:
    """한 문장으로 넣는다 — 24시간 횟수와 같은 답 중복은 DB 가 정한다. 못 넣으면 None.
    예전에 실패한 같은 답은 다시 대기열로 돌린다(모델 시간 초과는 답 탓이 아니다)."""
    row = fetch_one(
        "INSERT INTO app_review_compose (item_id, user_id, qa, qa_sha256, prompt_ver) "
        "SELECT %(item)s, %(uid)s, %(qa)s, %(sha)s, %(pv)s "
        "WHERE (SELECT count(*) FROM app_review_compose c WHERE c.user_id = %(uid)s "
        "AND c.created_at > now() - interval '24 hours') < %(limit)s "
        "ON CONFLICT (user_id, qa_sha256, prompt_ver) DO UPDATE SET status = 'queued', attempt = 0, lease_until = NULL, "
        "error_code = NULL, finished_at = NULL, sentence = NULL, drop_reason = NULL, dropped_text = NULL, model = NULL, "
        "model_digest = NULL, tokens_in = NULL, tokens_out = NULL, latency_ms = NULL "
        "WHERE app_review_compose.status = 'failed' RETURNING id",
        {"item": item_id, "uid": uid, "qa": Jsonb(qa), "sha": qa_sha, "pv": prompt_ver, "limit": limit})
    return row["id"] if row else None


def set_compose_outcome(uid: int, cid: int, outcome: str) -> bool:
    """회원이 고른 결과. 끝난 줄에만, 마지막 고름이 남는다(다시 고르기를 누르면 바뀐다)."""
    return fetch_one("UPDATE app_review_compose SET outcome = %s, outcome_at = now() WHERE id = %s AND user_id = %s "
                     "AND status = 'done' RETURNING id", (outcome, cid, uid)) is not None


def fail_exhausted_compose(conn: psycopg.Connection, max_attempts: int) -> int:
    """빌린 시간이 끝났는데 시도를 다 쓴 compose — 다시 잡지 않고 실패로 닫는다(워커를 죽이는 줄이 끝없이 돌지 않게)."""
    cur = conn.execute("UPDATE app_review_compose SET status = 'failed', error_code = 'model_timeout', finished_at = now(), "
                       "lease_until = NULL WHERE status = 'running' AND lease_until < now() AND attempt >= %s", (max_attempts,))
    return cur.rowcount


def claim_compose(conn: psycopg.Connection, lease_s: int, max_attempts: int) -> dict | None:
    """compose 일감 하나 + 그 항목의 원문과 이력서 다섯 칸(C1·C2 의 기준). 한 문장, SKIP LOCKED.
    시도를 다 쓴 줄은 잡지 않는다(fail_exhausted_compose 가 닫는다)."""
    return conn.execute(
        "WITH c AS (UPDATE app_review_compose SET status = 'running', attempt = attempt + 1, "
        "lease_until = now() + make_interval(secs => %s) WHERE id = (SELECT id FROM app_review_compose "
        "WHERE attempt < %s AND (status = 'queued' OR (status = 'running' AND lease_until < now())) ORDER BY id "
        "FOR UPDATE SKIP LOCKED LIMIT 1) RETURNING id, item_id, user_id, qa, attempt, prompt_ver) "
        f"SELECT c.*, i.quote, i.rubric_item, j.role_group, {', '.join('v.' + s.strip() for s in SEC_COLS.split(','))} FROM c "
        "JOIN app_review_item i ON i.id = c.item_id JOIN app_review_job j ON j.id = i.job_id "
        "JOIN app_resume_version v ON v.id = j.version_id AND v.user_id = c.user_id", (lease_s, max_attempts)).fetchone()


def finish_compose(conn: psycopg.Connection, cid: int, attempt: int, fields: dict) -> bool:
    cur = conn.execute(
        "UPDATE app_review_compose SET status = %(status)s, sentence = %(sentence)s, drop_reason = %(drop_reason)s, "
        "dropped_text = %(dropped_text)s, "
        "error_code = %(error_code)s, model = %(model)s, model_digest = %(model_digest)s, tokens_in = %(tokens_in)s, "
        "tokens_out = %(tokens_out)s, latency_ms = %(latency_ms)s, exemplar_ids = %(exemplar_ids)s, finished_at = now(), "
        "lease_until = NULL WHERE id = %(cid)s AND status = 'running' AND attempt = %(attempt)s",
        {"exemplar_ids": None, **fields, "cid": cid, "attempt": attempt})
    return cur.rowcount == 1


# ── 지원서 문항 답 초안(042) — compose 와 같은 대기열 꼴 ───────────────────────────────────

ANSWER_COLS = ("id, job_key, question, limit_chars, status, answer, drop_reason, error_code, created_at, finished_at, "
               "EXTRACT(EPOCH FROM now() - created_at)::int AS age_s")


def insert_answer_draft(uid: int, d: dict, *, limit: int) -> int | None:
    """한 문장으로 넣는다 — 24시간 횟수와 같은 문항 중복은 DB 가 정한다. 실패한 같은 문항은 다시 대기열로. 못 넣으면 None."""
    row = fetch_one(
        "INSERT INTO app_answer_draft (user_id, job_key, question, q_sha256, limit_chars, posting, prompt_ver) "
        "SELECT %(uid)s, %(key)s, %(q)s, %(sha)s, %(lim)s, %(posting)s, %(pv)s "
        "WHERE (SELECT count(*) FROM app_answer_draft x WHERE x.user_id = %(uid)s "
        "AND x.created_at > now() - interval '24 hours') < %(limit)s "
        "ON CONFLICT (user_id, job_key, q_sha256, prompt_ver) DO UPDATE SET status = 'queued', attempt = 0, "
        "lease_until = NULL, answer = NULL, drop_reason = NULL, error_code = NULL, finished_at = NULL "
        "WHERE app_answer_draft.status = 'failed' RETURNING id",
        {"uid": uid, "key": d["job_key"], "q": d["question"], "sha": d["sha"], "lim": d["limit"],
         "posting": Jsonb(d["posting"]), "pv": d["prompt_ver"], "limit": limit})
    return row["id"] if row else None


def posting_brief(site: str, pid: str) -> dict | None:
    """초안에 넣을 공고 요약(공개 글) — 제목·회사·주요 업무·자격요건 앞부분."""
    return fetch_one("SELECT j.title, co.display_name AS company, left(j.main_tasks, 800) AS tasks, "
                     "left(j.qualifications, 1200) AS qualifications FROM job j JOIN company co ON co.id = j.company_id "
                     "WHERE j.site::text = %s AND j.pid = %s", (site, pid))


def answer_draft_by_key(uid: int, key: str, sha: str, prompt_ver: str) -> dict | None:
    return fetch_one(f"SELECT {ANSWER_COLS} FROM app_answer_draft WHERE user_id = %s AND job_key = %s AND q_sha256 = %s "
                     "AND prompt_ver = %s", (uid, key, sha, prompt_ver))


def answer_draft(uid: int, did: int) -> dict | None:
    return fetch_one(f"SELECT {ANSWER_COLS} FROM app_answer_draft WHERE id = %s AND user_id = %s", (did, uid))


def fail_exhausted_draft(conn: psycopg.Connection, max_attempts: int) -> int:
    cur = conn.execute("UPDATE app_answer_draft SET status = 'failed', error_code = 'model_timeout', finished_at = now(), "
                       "lease_until = NULL WHERE status = 'running' AND lease_until < now() AND attempt >= %s", (max_attempts,))
    return cur.rowcount


def claim_draft(conn: psycopg.Connection, lease_s: int, max_attempts: int) -> dict | None:
    """초안 일감 하나 + 그 회원의 가장 새 이력서 판 다섯 칸(글이 있는 이력서 중). SKIP LOCKED."""
    return conn.execute(
        "WITH d AS (UPDATE app_answer_draft SET status = 'running', attempt = attempt + 1, "
        "lease_until = now() + make_interval(secs => %s) WHERE id = (SELECT id FROM app_answer_draft "
        "WHERE attempt < %s AND (status = 'queued' OR (status = 'running' AND lease_until < now())) ORDER BY id "
        "FOR UPDATE SKIP LOCKED LIMIT 1) RETURNING id, user_id, question, limit_chars, posting, attempt, prompt_ver) "
        f"SELECT d.*, {', '.join('v.' + s.strip() for s in SEC_COLS.split(','))} FROM d "
        f"LEFT JOIN LATERAL (SELECT {SEC_COLS} FROM app_resume_version v WHERE v.user_id = d.user_id "
        "ORDER BY v.id DESC LIMIT 1) v ON true", (lease_s, max_attempts)).fetchone()


def finish_draft(conn: psycopg.Connection, did: int, attempt: int, fields: dict) -> bool:
    cur = conn.execute(
        "UPDATE app_answer_draft SET status = %(status)s, answer = %(answer)s, drop_reason = %(drop_reason)s, "
        "error_code = %(error_code)s, model = %(model)s, latency_ms = %(latency_ms)s, finished_at = now(), "
        "lease_until = NULL WHERE id = %(did)s AND status = 'running' AND attempt = %(attempt)s",
        {**fields, "did": did, "attempt": attempt})
    return cur.rowcount == 1


def requeue_draft(conn: psycopg.Connection, did: int, attempt: int) -> None:
    conn.execute("UPDATE app_answer_draft SET status = 'queued', lease_until = NULL, attempt = attempt - 1 "
                 "WHERE id = %s AND status = 'running' AND attempt = %s", (did, attempt))


def requeue_compose(conn: psycopg.Connection, cid: int, attempt: int) -> None:
    """모델이 꺼져 있었다 — 시도를 세지 않고 돌려놓는다."""
    conn.execute("UPDATE app_review_compose SET status = 'queued', lease_until = NULL, attempt = attempt - 1 "
                 "WHERE id = %s AND status = 'running' AND attempt = %s", (cid, attempt))


# ── 워커 ─────────────────────────────────────────────────

def worker_connect(dsn: str) -> psycopg.Connection:
    from psycopg.rows import dict_row
    conn = psycopg.connect(dsn, row_factory=dict_row, autocommit=True)
    conn.execute("SET statement_timeout = '15s'")
    conn.execute("SET lock_timeout = '3s'")
    return conn


def current_database(conn: psycopg.Connection) -> str:
    return conn.execute("SELECT current_database() AS db").fetchone()["db"]


def beat(conn: psycopg.Connection, model_ok: bool) -> None:
    conn.execute(
        "INSERT INTO app_worker_beat (name, seen_at, model_ok, model_seen_at) "
        "VALUES (%(n)s, now(), %(ok)s, CASE WHEN %(ok)s THEN now() END) "
        "ON CONFLICT (name) DO UPDATE SET seen_at = now(), model_ok = EXCLUDED.model_ok, "
        "model_seen_at = CASE WHEN EXCLUDED.model_ok THEN now() ELSE app_worker_beat.model_seen_at END",
        {"n": BEAT_NAME, "ok": model_ok})


def fail_exhausted(conn: psycopg.Connection, max_attempts: int) -> int:
    """빌린 시간이 끝났는데 시도를 다 쓴 일감 — 다시 잡지 않고 실패로 닫는다."""
    cur = conn.execute("UPDATE app_review_job SET status = 'failed', error_code = 'model_timeout', "
                       "finished_at = now(), lease_until = NULL WHERE kind = 'review' AND status = 'running' "
                       "AND lease_until < now() AND attempt >= %s", (max_attempts,))
    return cur.rowcount


def claim(conn: psycopg.Connection, lease_s: int) -> dict | None:
    """일감 하나를 잡는다 — autocommit 한 문장. 두 워커가 같은 줄을 잡을 수 없다(SKIP LOCKED)."""
    return conn.execute(
        "UPDATE app_review_job SET status = 'running', attempt = attempt + 1, started_at = now(), "
        "lease_until = now() + make_interval(secs => %s) "
        "WHERE id = (SELECT id FROM app_review_job WHERE kind = 'review' AND (status = 'queued' "
        "OR (status = 'running' AND lease_until < now())) ORDER BY id FOR UPDATE SKIP LOCKED LIMIT 1) "
        "RETURNING id, user_id, version_id, attempt, prompt_ver, role_group, career_bucket", (lease_s,)).fetchone()


def version_sections(conn: psycopg.Connection, vid: int, uid: int) -> dict | None:
    """모델에 보낼 다섯 칸. 여섯째 칸은 이 SELECT 에 없다."""
    return conn.execute(f"SELECT {SEC_COLS} FROM app_resume_version WHERE id = %s AND user_id = %s",
                        (vid, uid)).fetchone()


def progress(conn: psycopg.Connection, jid: int, attempt: int, patch: dict) -> bool:
    cur = conn.execute("UPDATE app_review_job SET summary = summary || %s WHERE id = %s AND status = 'running' "
                       "AND attempt = %s", (Jsonb(patch), jid, attempt))
    return cur.rowcount == 1


def requeue(conn: psycopg.Connection, jid: int, attempt: int, *, spend: bool) -> bool:
    """대기열로 돌려놓는다. spend=False 면 이번 시도를 세지 않는다(모델이 꺼진 것은 일감 탓이 아니다)."""
    cur = conn.execute("UPDATE app_review_job SET status = 'queued', lease_until = NULL, started_at = NULL, "
                       "attempt = attempt - %s, summary = '{}'::jsonb WHERE id = %s AND status = 'running' "
                       "AND attempt = %s", (0 if spend else 1, jid, attempt))
    return cur.rowcount == 1


ITEM_COLS = ("job_id, user_id, seq, section, rubric_item, kind, severity, span_start, span_end, quote, suggestion, "
             "reason, grounded, suggestion_sha256, features_json, rank_model, rank_shown, drop_reason, policy")


def finish(conn: psycopg.Connection, jid: int, attempt: int, *, status: str, error_code: str | None,
           fields: dict, items: list[dict]) -> bool:
    """마지막 쓰기 — 한 트랜잭션. 아직 내 것(running·같은 attempt)일 때만 쓴다. 0줄이면 결과를 버린다."""
    with conn.transaction():
        cur = conn.execute(
            "UPDATE app_review_job SET status = %(status)s, error_code = %(err)s, finished_at = now(), "
            "lease_until = NULL, model = %(model)s, model_digest = %(digest)s, latency_ms = %(latency_ms)s, "
            "tokens_in = %(tokens_in)s, tokens_out = %(tokens_out)s, summary = %(summary)s "
            "WHERE id = %(jid)s AND status = 'running' AND attempt = %(attempt)s RETURNING user_id",
            {"status": status, "err": error_code, "jid": jid, "attempt": attempt, "model": fields.get("model"),
             "digest": fields.get("model_digest"), "latency_ms": fields.get("latency_ms"),
             "tokens_in": fields.get("tokens_in"), "tokens_out": fields.get("tokens_out"),
             "summary": Jsonb(fields.get("summary") or {})})
        row = cur.fetchone()
        if not row:
            return False
        for seq, it in enumerate(items, 1):
            conn.execute(
                f"INSERT INTO app_review_item ({ITEM_COLS}) VALUES (%(job)s, %(uid)s, %(seq)s, %(section)s, "
                "%(rubric_item)s, %(kind)s, %(severity)s, %(span_start)s, %(span_end)s, %(quote)s, %(suggestion)s, "
                "%(reason)s, %(grounded)s, %(suggestion_sha256)s, %(features)s, %(rank_model)s, %(rank_shown)s, "
                "%(drop_reason)s, 'rule')",
                {"job": jid, "uid": row["user_id"], "seq": seq, **{k: it[k] for k in (
                    "section", "rubric_item", "kind", "severity", "span_start", "span_end", "quote", "suggestion",
                    "reason", "grounded", "suggestion_sha256", "rank_model", "rank_shown", "drop_reason")},
                 "features": Jsonb(it["features_json"])})
        return True


def cancel_claimed(conn: psycopg.Connection, jid: int, attempt: int) -> None:
    conn.execute("UPDATE app_review_job SET status = 'cancelled', finished_at = now(), lease_until = NULL "
                 "WHERE id = %s AND status = 'running' AND attempt = %s", (jid, attempt))


def expire_stuck(conn: psycopg.Connection, hours: int = 24) -> int:
    """하루 넘게 끝나지 않은 줄을 failed/expired 로 닫는다(줄은 지우지 않는다 — 점검 기록이기도 하다)."""
    cur = conn.execute("UPDATE app_review_job SET status = 'failed', error_code = 'expired', finished_at = now(), "
                       "lease_until = NULL WHERE status IN ('queued', 'running') "
                       "AND created_at < now() - make_interval(hours => %s)", (hours,))
    return cur.rowcount


# ── 자동 저장 초안(027) ────────────────────────────────────
# 회원 한 명에 이력서마다 하나(resume_id) + '새 이력서' 하나(resume_id NULL). 워커는 이 표를 읽지 않는다 — 모델로 안 간다.

DRAFT_COLS = "resume_id, form, title, base_seq, rev, updated_at"


def get_draft(uid: int, rid: int | None) -> dict | None:
    return fetch_one(f"SELECT {DRAFT_COLS} FROM app_resume_draft WHERE user_id = %s AND resume_id IS NOT DISTINCT FROM %s",
                     (uid, rid))


def put_draft(uid: int, rid: int | None, *, form: dict, title: str, base_seq: int | None, rev: int | None) -> dict:
    """초안을 쓴다(한 트랜잭션). rev 가 지금 것과 다르면 conflict — 다른 창이 먼저 썼거나, 판 저장으로 지워졌다.

    돌려주는 status: missing | conflict(current: {rev, updated_at} | None) | saved(draft: 글 없는 메타).
    """
    meta = "rev, base_seq, title, updated_at"
    with connect() as conn, conn.transaction(), conn.cursor() as cur:
        if rid is not None:
            cur.execute("SELECT id FROM app_resume WHERE id = %s AND user_id = %s FOR UPDATE", (rid, uid))
            if not cur.fetchone():
                return {"status": "missing"}
        cur.execute("SELECT rev, updated_at FROM app_resume_draft WHERE user_id = %s AND resume_id IS NOT DISTINCT FROM %s "
                    "FOR UPDATE", (uid, rid))
        cur_row = cur.fetchone()
        params = {"uid": uid, "rid": rid, "form": Jsonb(form), "title": title, "base": base_seq}
        if cur_row:
            if rev is not None and rev != cur_row["rev"]:
                return {"status": "conflict", "current": cur_row}
            cur.execute(f"UPDATE app_resume_draft SET form = %(form)s, title = %(title)s, base_seq = %(base)s, "
                        f"rev = rev + 1, updated_at = now() WHERE user_id = %(uid)s "
                        f"AND resume_id IS NOT DISTINCT FROM %(rid)s RETURNING {meta}", params)
            return {"status": "saved", "draft": cur.fetchone()}
        if rev:                                                     # 본 초안이 있었는데 사라졌다(판 저장·버리기)
            return {"status": "conflict", "current": None}
        cur.execute(f"INSERT INTO app_resume_draft (user_id, resume_id, form, title, base_seq) "
                    f"VALUES (%(uid)s, %(rid)s, %(form)s, %(title)s, %(base)s) ON CONFLICT DO NOTHING RETURNING {meta}",
                    params)
        row = cur.fetchone()
        if not row:                                                 # 다른 창이 같은 순간에 먼저 넣었다
            return {"status": "conflict", "current": None}
        return {"status": "saved", "draft": row}


def delete_draft(uid: int, rid: int | None) -> int:
    with connect() as conn, conn.cursor() as cur:
        cur.execute("DELETE FROM app_resume_draft WHERE user_id = %s AND resume_id IS NOT DISTINCT FROM %s", (uid, rid))
        return cur.rowcount
