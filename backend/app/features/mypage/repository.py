"""내 정보 SQL — app_resume·app_application(+event)·app_preference. 쿼리마다 user_id 를 조건에 넣어
남의 기록을 건드릴 수 없게 한다. 연결은 autocommit 이라 `fetch_one` 의 INSERT·UPDATE·DELETE … RETURNING 도 바로 반영된다.
"""
from __future__ import annotations

from psycopg.types.json import Jsonb

from app.db.session import connect, fetch_all, fetch_one


APP_COLS = ("id, ref_kind, ref_id, title, company, url, resume_id, stage, reached, "
            "applied_on, note, created_at, updated_at")


# ── 이력서 ───────────────────────────────────────────────

def resumes(user_id: int) -> list[dict]:
    return fetch_all("SELECT id, title, url, note, created_at FROM app_resume "
                     "WHERE user_id = %s ORDER BY created_at", (user_id,))


def create_resume(user_id: int, title: str, url: str | None, note: str | None) -> dict:
    return fetch_one("INSERT INTO app_resume (user_id, title, url, note) VALUES (%s, %s, %s, %s) "
                     "RETURNING id, title, url, note, created_at", (user_id, title, url, note))


def update_resume(user_id: int, rid: int, title: str, url: str | None, note: str | None) -> dict | None:
    return fetch_one("UPDATE app_resume SET title = %s, url = %s, note = %s WHERE id = %s AND user_id = %s "
                     "RETURNING id, title, url, note, created_at", (title, url, note, rid, user_id))


def delete_resume(user_id: int, rid: int) -> bool:
    return fetch_one("DELETE FROM app_resume WHERE id = %s AND user_id = %s RETURNING id", (rid, user_id)) is not None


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
    return fetch_one("DELETE FROM app_application WHERE id = %s AND user_id = %s RETURNING id",
                     (aid, user_id)) is not None


# ── 홈 플랜 — 공고 요약(찜·맞춤·지원한 공고, 관심 회사의 새 공고) ────────────────

_JOB_BRIEF = """
    SELECT j.site::text || '-' || j.pid AS key, j.title, j.url, j.company_id, co.display_name AS company,
           co.slug AS company_slug, co.logo_url AS logo, co.size::text AS size, j.always_open,
           f.roles, f.region, f.district, f.career_bucket,
           s.status::text AS status, s.effective_deadline AS deadline, s.dday,
           COALESCE(j.posted_on, j.first_seen_at::date) AS posted_on, j.first_seen_at
      FROM job j
      JOIN company co ON co.id = j.company_id
      LEFT JOIN job_facet f ON f.job_id = j.id
      LEFT JOIN job_state s ON s.job_id = j.id
"""


def jobs_by_keys(keys: list[str]) -> list[dict]:
    """공고 키(`사이트-번호`) → 화면 요약. 없는 키는 빠진다(순서는 부르는 쪽이 정한다)."""
    pairs = [k.split("-", 1) for k in dict.fromkeys(keys) if "-" in k]
    if not pairs:
        return []
    return fetch_all(_JOB_BRIEF + " WHERE (j.site::text, j.pid) IN (SELECT * FROM unnest(%s::text[], %s::text[]))",
                     ([p[0] for p in pairs], [p[1] for p in pairs]))


def verdict_rows(uid: int, size: str | None) -> list[dict]:
    """모든 공고 판정(044) + 화면 요약 — 모집중만, size 를 주면 그 규모(job_facet.company_size)만."""
    return fetch_all(_JOB_BRIEF.replace("SELECT ", "SELECT v.job_id AS v_job_id, v.band AS v_band, v.score AS v_score, v.reason AS v_reason, "
                                         "v.gap_count AS v_gap_count, v.gaps AS v_gaps, f.company_size AS v_size, ", 1)
                     + " JOIN app_job_verdict v ON v.job_id = j.id AND v.user_id = %s "
                       "WHERE s.status::text = 'active' AND (%s::text IS NULL OR f.company_size = %s)", (uid, size, size))


def verdict_run(uid: int) -> dict | None:
    return fetch_one("SELECT r.status, r.judged_at_s, r.finished_at, r.gains, rv.seq AS version_seq FROM "
                     "(SELECT status, finished_at, version_id, gains, EXTRACT(EPOCH FROM now() - finished_at)::int AS judged_at_s "
                     "FROM app_job_verdict_run WHERE user_id = %s) r LEFT JOIN app_resume_version rv ON rv.id = r.version_id", (uid,))


def verdict_count(uid: int) -> int:
    return fetch_one("SELECT count(*) AS n FROM app_job_verdict WHERE user_id = %s", (uid,))["n"]


def goal(uid: int) -> dict | None:
    return fetch_one("SELECT size, version_id, sims, sims_status, updated_at FROM app_goal WHERE user_id = %s", (uid,))


def save_goal(uid: int, size: str | None) -> None:
    fetch_one("INSERT INTO app_goal (user_id, size, sims_status) VALUES (%s, %s, 'none') ON CONFLICT (user_id) DO UPDATE SET "
              "size = EXCLUDED.size, sims = NULL, sims_status = 'none', updated_at = now() RETURNING user_id", (uid, size))


def save_sims(uid: int, size: str, version_id: int, status: str, sims: dict | None) -> None:
    fetch_one("UPDATE app_goal SET version_id = %s, sims = %s, sims_status = %s, updated_at = now() "
              "WHERE user_id = %s AND size = %s RETURNING user_id", (version_id, Jsonb(sims) if sims is not None else None, status, uid, size))


def posting_texts(size: str, roles: list[str]) -> list[str]:
    """그 규모·직군의 모집중 공고 글(주요 업무·자격·우대) — '요즘 무엇을 묻나' 비율을 셈다."""
    rows = fetch_all("SELECT concat_ws(' ', j.main_tasks, j.qualifications, j.preferences) AS t FROM job j "
                     "JOIN job_facet f ON f.job_id = j.id JOIN job_state s ON s.job_id = j.id AND s.status::text = 'active' "
                     "WHERE f.company_size = %s AND (cardinality(%s::text[]) = 0 OR f.roles && %s::text[])", (size, roles, roles))
    return [r["t"] or "" for r in rows]


def new_jobs_of_companies(company_ids: list[int], days: int, limit: int = 200) -> list[dict]:
    """그 회사들이 최근 days 일 안에 낸 모집중 공고(우리가 처음 본 날 기준, 새것부터)."""
    if not company_ids:
        return []
    return fetch_all(_JOB_BRIEF + " WHERE j.company_id = ANY(%s::bigint[]) "
                     "AND j.first_seen_at >= now() - make_interval(days => %s) AND s.status::text = 'active' "
                     "ORDER BY j.first_seen_at DESC LIMIT %s", (company_ids, days, limit))


# ── 관심 분야(025) ────────────────────────────────────────

PREF_COLS = "roles, careers, regions, sizes, stacks, apply_default, updated_at"


def preferences(user_id: int) -> dict | None:
    return fetch_one(f"SELECT {PREF_COLS} FROM app_preference WHERE user_id = %s", (user_id,))


def save_preferences(user_id: int, p: dict) -> dict:
    return fetch_one(
        f"""INSERT INTO app_preference (user_id, roles, careers, regions, sizes, stacks, apply_default, updated_at)
            VALUES (%(uid)s, %(roles)s, %(careers)s, %(regions)s, %(sizes)s, %(stacks)s, %(apply_default)s, now())
            ON CONFLICT (user_id) DO UPDATE SET roles = EXCLUDED.roles, careers = EXCLUDED.careers,
              regions = EXCLUDED.regions, sizes = EXCLUDED.sizes, stacks = EXCLUDED.stacks,
              apply_default = EXCLUDED.apply_default, updated_at = now()
            RETURNING {PREF_COLS}""",
        {"uid": user_id, **p})
