"""빈칸 화면 SQL — 029·030 표(app_gap_target·app_gap_mark·app_gap_event·app_gap_idea·app_gap_idea_grade)와 공고·직무
모집단·엔진 문서 읽기.

회원이 부르는 함수는 모두 user_id 를 조건에 넣는다(남의 id = 없는 id). 이력서 판의 글은 resume_fit.repository 가 다섯 칸만
읽는다 — 이 파일은 판의 **번호**만 읽는다. 연락처 칸은 어떤 쿼리도 고르지 않는다(테스트가 이 기능의 파일에서 그 칸
이름을 찾는다 — 0건이어야 한다).

동시에 두 번 온 /view(두 탭·더블 클릭)가 기록을 두 번 쓰지 않게: 기록은 한 트랜잭션·한 커넥션에서, 목표마다
advisory 잠금을 잡고 쓴다(`record_view`). line_flip·no_material 은 030 의 부분 유일 색인이 한 번 더 막는다.
"""
from __future__ import annotations

from psycopg.types.json import Jsonb

from app.db.session import connect, fetch_all, fetch_one

# advisory 잠금 열쇠의 앞자리(다른 기능의 잠금과 겹치지 않게) — 키 = NS << 40 | id
_NS_VIEW = 0x67A1
_NS_MARK = 0x67A2


def _lock_key(ns: int, n: int) -> int:
    return (ns << 40) | (int(n) & ((1 << 40) - 1))                      # 2^55 밑 — bigint 안


# ── 공고 ────────────────────────────────────────────────

_JOB = """
    SELECT j.id, j.site::text AS site, j.pid, j.title, j.url, j.company_id,
           co.display_name AS company_name, co.slug AS company_slug, co.norm AS company_norm,
           j.qualifications, j.preferences, j.career_min, j.accepts_entry,
           f.roles, f.career_bucket, f.stacks,
           s.status::text AS status, s.effective_deadline AS deadline, s.dday
      FROM job j
      JOIN company co ON co.id = j.company_id
      LEFT JOIN job_facet f ON f.job_id = j.id
      LEFT JOIN job_state s ON s.job_id = j.id
"""


def job_by_key(site: str, pid: str) -> dict | None:
    return fetch_one(_JOB + " WHERE j.site::text = %s AND j.pid = %s", (site, pid))


def jobs_by_ids(ids: list[int]) -> list[dict]:
    """공고 id → 같은 칼럼(판정 프로세스가 제 몸을 직접 읽는다 — 부모가 공고 본문을 넘기지 않게)."""
    return fetch_all(_JOB + " WHERE j.id = ANY(%s::bigint[])", (ids,))


def active_job_ids() -> list[int]:
    return [r["id"] for r in fetch_all("SELECT s.job_id AS id FROM job_state s WHERE s.status::text = 'active' ORDER BY s.job_id")]


def active_jobs() -> list[dict]:
    """모집중 공고 전부(같은 칼럼) — 모든 공고 판정(verdicts)이 한 번에 읽는다."""
    return fetch_all(_JOB + " WHERE s.status::text = 'active' ORDER BY j.id")


# ── 지원했어요(036) — 지원 기록 + 그 순간의 판정 사진 ────────────────────────

APPLIED_COLS = "id, stage, reached, applied_on, fit_band, fit_score, fit_at"


def application_for(uid: int, key: str) -> dict | None:
    return fetch_one(f"SELECT {APPLIED_COLS} FROM app_application WHERE user_id = %s AND ref_kind = 'job' AND ref_id = %s",
                     (uid, key))


def apply_with_fit(uid: int, key: str, job: dict, rid: int, vid: int, *, score: int | None, band: str, ver: str) -> dict:
    """그 공고의 내 지원 기록을 만들거나(없으면) 있던 기록에 판·판정 사진을 단다. 한 트랜잭션.
    사진은 비어 있고 아직 '지원' 단계일 때만 — 결과가 난 뒤 찍으면 그 결과를 알고 낸 점수가 돼 보정을 오염시킨다.
    같은 공고를 두 번 빨리 눌러도 한 줄(ON CONFLICT → 잠금). 판은 글을 읽지 않고 번호·seq·키 있는 해시만 옮긴다."""
    with connect() as conn, conn.transaction(), conn.cursor() as cur:
        cur.execute("INSERT INTO app_application (user_id, ref_kind, ref_id, title, company, url, resume_id) "
                    "VALUES (%s, 'job', %s, %s, %s, %s, %s) ON CONFLICT DO NOTHING RETURNING id",
                    (uid, key, job["title"], job["company_name"], job["url"], rid))
        row = cur.fetchone()
        created = row is not None
        if created:
            cur.execute("INSERT INTO app_application_event (application_id, stage, on_date) "
                        "VALUES (%s, 'applied', CURRENT_DATE)", (row["id"],))
        else:
            cur.execute("SELECT id FROM app_application WHERE user_id = %s AND ref_kind = 'job' AND ref_id = %s FOR UPDATE",
                        (uid, key))
            row = cur.fetchone()
        cur.execute(
            "UPDATE app_application a SET resume_id = COALESCE(a.resume_id, v.resume_id), "
            "resume_version_id = COALESCE(a.resume_version_id, v.id), resume_version_seq = COALESCE(a.resume_version_seq, v.seq), "
            "resume_body_sha256 = COALESCE(a.resume_body_sha256, v.body_sha256), "
            "fit_score = CASE WHEN a.fit_at IS NULL AND a.stage = 'applied' THEN %(score)s ELSE a.fit_score END, "
            "fit_band = CASE WHEN a.fit_at IS NULL AND a.stage = 'applied' THEN %(band)s ELSE a.fit_band END, "
            "fit_ver = CASE WHEN a.fit_at IS NULL AND a.stage = 'applied' THEN %(ver)s ELSE a.fit_ver END, "
            "fit_at = CASE WHEN a.fit_at IS NULL AND a.stage = 'applied' THEN now() ELSE a.fit_at END, updated_at = now() "
            "FROM app_resume_version v WHERE a.id = %(aid)s AND a.user_id = %(uid)s AND v.id = %(vid)s AND v.user_id = %(uid)s",
            {"score": score, "band": band, "ver": ver, "aid": row["id"], "uid": uid, "vid": vid})
        cur.execute(f"SELECT {APPLIED_COLS} FROM app_application WHERE id = %s", (row["id"],))
        return {**cur.fetchone(), "created": created}


def company_aliases(company_id: int) -> list[str]:
    return [r["raw"] for r in fetch_all("SELECT raw FROM company_alias WHERE company_id = %s ORDER BY n_seen DESC LIMIT 50",
                                        (company_id,))]


def resume_owned(uid: int, rid: int) -> bool:
    return fetch_one("SELECT 1 AS ok FROM app_resume WHERE id = %s AND user_id = %s", (rid, uid)) is not None


def latest_version_id(uid: int, rid: int) -> int | None:
    """가장 새 판의 번호만(글은 읽지 않는다)."""
    r = fetch_one("SELECT id FROM app_resume_version WHERE resume_id = %s AND user_id = %s ORDER BY seq DESC LIMIT 1",
                  (rid, uid))
    return r["id"] if r else None


def latest_resume_with_body(uid: int) -> int | None:
    """가장 최근에 판을 저장한 이력서(공고 화면의 '내 이력서와 견주기' 기본값)."""
    r = fetch_one("SELECT v.resume_id FROM app_resume_version v JOIN app_resume r ON r.id = v.resume_id "
                  "WHERE v.user_id = %s AND r.user_id = %s ORDER BY v.created_at DESC, v.id DESC LIMIT 1", (uid, uid))
    return r["resume_id"] if r else None


def improve_active(uid: int, version: str) -> bool:
    """선택 동의 'improve' 가 지금 판(문구)으로 켜져 있나 — line_flip(학습 신호)은 이때만 쓴다."""
    return fetch_one("SELECT 1 AS ok FROM app_consent WHERE user_id = %s AND kind = 'improve' AND withdrawn_at IS NULL "
                     "AND version = %s", (uid, version)) is not None


# ── 엔진 문서(viewer_doc) ─────────────────────────────────

def docs_with_prefix(prefix: str) -> list[dict]:
    """viewer_doc(kind='file') 중 key 가 prefix 로 시작하는 것 전부 — 회사·직무 전체에서 기술로 자료를 찾을 때."""
    return fetch_all("SELECT key, payload FROM viewer_doc WHERE kind = 'file' AND key LIKE %s ORDER BY key",
                     (prefix.replace("%", "").replace("_", r"\_") + "%",))


# ── 직무 모집단(모집중, 사본 묶음마다 한 건) ─────────────────

_ROLE_ROWS = """
    SELECT DISTINCT ON (grp) id, company_id, stacks, qualifications, preferences
      FROM (
        SELECT j.id, j.company_id, f.stacks, j.qualifications, j.preferences,
               CASE WHEN cs.status = 'active' THEN d.canonical_id ELSE j.id END AS grp
          FROM job j
          JOIN job_state s ON s.job_id = j.id AND s.status = 'active'
          JOIN job_facet f ON f.job_id = j.id
          LEFT JOIN mv_job_dup d ON d.job_id = j.id
          LEFT JOIN job_state cs ON cs.job_id = d.canonical_id
         WHERE f.roles @> ARRAY[%(role)s]::text[] AND f.career_bucket = %(bucket)s
           AND (s.dday IS NULL OR s.dday >= 0)
      ) x
     ORDER BY grp, (id = grp) DESC, id
"""


def role_rows(role: str, bucket: str) -> list[dict]:
    return fetch_all(_ROLE_ROWS, {"role": role, "bucket": bucket})


_ROLE_UNKNOWN = """
    SELECT count(DISTINCT CASE WHEN cs.status = 'active' THEN d.canonical_id ELSE j.id END) AS n
      FROM job j
      JOIN job_state s ON s.job_id = j.id AND s.status = 'active'
      JOIN job_facet f ON f.job_id = j.id
      LEFT JOIN mv_job_dup d ON d.job_id = j.id
      LEFT JOIN job_state cs ON cs.job_id = d.canonical_id
     WHERE f.roles @> ARRAY[%s]::text[] AND f.career_bucket = '정보없음'
       AND (s.dday IS NULL OR s.dday >= 0)
"""


def role_unknown_career(role: str) -> int:
    """경력 구간을 모르는 모집중 공고 — 모집단과 같은 규칙(사본 묶음마다 한 건, 마감일 지난 것 빼기)으로 센다."""
    r = fetch_one(_ROLE_UNKNOWN, (role,))
    return r["n"] if r else 0


# ── 회사 한 곳(모집중, 사본 묶음마다 한 건 — mv_company_stack 은 평생 누적이라 쓰지 않는다) ─────

_COMPANY_ROWS = """
    SELECT DISTINCT ON (grp) id, site, pid, title, url, company_id, company_name, company_slug, company_norm,
           qualifications, preferences, career_min, accepts_entry, roles, career_bucket, stacks, status, deadline, dday
      FROM (
        SELECT j.id, j.site::text AS site, j.pid, j.title, j.url, j.company_id,
               co.display_name AS company_name, co.slug AS company_slug, co.norm AS company_norm,
               j.qualifications, j.preferences, j.career_min, j.accepts_entry,
               f.roles, f.career_bucket, f.stacks,
               s.status::text AS status, s.effective_deadline AS deadline, s.dday,
               CASE WHEN cs.status = 'active' THEN d.canonical_id ELSE j.id END AS grp
          FROM job j
          JOIN company co ON co.id = j.company_id
          JOIN job_state s ON s.job_id = j.id AND s.status = 'active'
          JOIN job_facet f ON f.job_id = j.id
          LEFT JOIN mv_job_dup d ON d.job_id = j.id
          LEFT JOIN job_state cs ON cs.job_id = d.canonical_id
         WHERE j.company_id = %s AND (s.dday IS NULL OR s.dday >= 0)
      ) x
     ORDER BY grp, (id = grp) DESC, id
     LIMIT %s
"""


def company_info(cid: int) -> dict | None:
    return fetch_one("SELECT id, display_name AS name, slug, norm FROM company WHERE id = %s", (cid,))


def company_rows(cid: int, limit: int) -> list[dict]:
    """그 회사의 모집중 공고(사본 묶음마다 대표 한 건) — 공고 화면(_JOB)과 같은 칸."""
    return fetch_all(_COMPANY_ROWS, (cid, limit))


def _like(s: str) -> str:
    return "%" + s.replace("\\", "").replace("%", r"\%").replace("_", r"\_") + "%"


_COMPANY_SEARCH = """
    SELECT co.id, co.display_name AS name, co.slug, co.norm,
           count(DISTINCT CASE WHEN cs.status = 'active' THEN d.canonical_id ELSE j.id END) AS open
      FROM company co
      JOIN job j ON j.company_id = co.id
      JOIN job_state s ON s.job_id = j.id AND s.status = 'active'
      JOIN job_facet f ON f.job_id = j.id
      LEFT JOIN mv_job_dup d ON d.job_id = j.id
      LEFT JOIN job_state cs ON cs.job_id = d.canonical_id
     WHERE (s.dday IS NULL OR s.dday >= 0) AND f.roles && %(roles)s::text[]
       AND ({cond})
     GROUP BY co.id
     ORDER BY open DESC, co.display_name
     LIMIT %(lim)s
"""


def search_companies(*, q: str | None, norm: str | None, roles: list[str], limit: int) -> list[dict]:
    """모집중 개발 공고가 있는 회사 — 이름·norm 부분 일치(q) 또는 norm 정확 일치(회사 화면의 진입)."""
    if norm:
        cond, p = "co.norm = %(norm)s", {"norm": norm}
    else:
        qq = (q or "").strip()
        cond = "co.display_name ILIKE %(like)s OR co.norm LIKE %(nlike)s OR co.slug = %(q)s"
        p = {"like": _like(qq), "nlike": _like(qq.lower().replace(" ", "")), "q": qq.lower()}
    return fetch_all(_COMPANY_SEARCH.replace("{cond}", cond), {**p, "roles": list(roles), "lim": limit})


# ── 목표 ────────────────────────────────────────────────

def upsert_target(uid: int, kind: str, ref: str, resume_id: int | None, title: str | None, *, cap: int) -> dict:
    """목표 하나(있으면 마지막 본 시각만). 회원의 목표가 cap 을 넘으면 표시가 없는 가장 오래된 것부터 지운다(PRV-21)."""
    with connect() as conn, conn.transaction(), conn.cursor() as cur:
        cur.execute(
            "INSERT INTO app_gap_target (user_id, kind, ref, resume_id, title) VALUES (%s, %s, %s, %s, %s) "
            "ON CONFLICT (user_id, kind, ref) DO UPDATE SET resume_id = EXCLUDED.resume_id, "
            "title = COALESCE(EXCLUDED.title, app_gap_target.title), last_viewed_at = now() "
            "RETURNING id, kind, ref, closed, created_at", (uid, kind, ref, resume_id, title))
        row = cur.fetchone()
        # 남길 수 = cap − 1(방금 본 것) − 표시가 있는 목표 수. 그 밖의 표시 없는 목표는 오래된 것부터 지운다.
        cur.execute(
            "WITH others AS (SELECT t.id, t.last_viewed_at, "
            "                       EXISTS (SELECT 1 FROM app_gap_mark m WHERE m.target_id = t.id) AS marked "
            "                  FROM app_gap_target t WHERE t.user_id = %(uid)s AND t.id <> %(keep)s), "
            "     victims AS (SELECT id FROM others WHERE NOT marked ORDER BY last_viewed_at DESC "
            "                 OFFSET GREATEST(%(cap)s - 1 - (SELECT count(*) FROM others WHERE marked), 0)) "
            "DELETE FROM app_gap_target WHERE user_id = %(uid)s AND id IN (SELECT id FROM victims)",
            {"uid": uid, "keep": row["id"], "cap": cap})
        return row


def find_target(uid: int, kind: str, ref: str) -> dict | None:
    return fetch_one("SELECT id, kind, ref, resume_id, title, closed FROM app_gap_target "
                     "WHERE user_id = %s AND kind = %s AND ref = %s", (uid, kind, ref))


def target(uid: int, tid: int) -> dict | None:
    return fetch_one("SELECT id, kind, ref, resume_id, title, closed FROM app_gap_target WHERE id = %s AND user_id = %s",
                     (tid, uid))


def delete_target(uid: int, tid: int) -> bool:
    with connect() as conn, conn.cursor() as cur:
        cur.execute("DELETE FROM app_gap_target WHERE id = %s AND user_id = %s", (tid, uid))
        return cur.rowcount > 0


def targets(uid: int, limit: int) -> list[dict]:
    """회원의 목표 전부(상한 = cap 이라 지울 수 있는 것이 다 보인다)."""
    return fetch_all(
        "SELECT t.id, t.kind, t.ref, t.title, t.closed, t.last_viewed_at, "
        "count(m.id) FILTER (WHERE m.status = 'doing') AS doing, count(m.id) FILTER (WHERE m.status = 'done') AS done, "
        "count(m.id) AS marks "
        "FROM app_gap_target t LEFT JOIN app_gap_mark m ON m.target_id = t.id AND m.user_id = t.user_id "
        "WHERE t.user_id = %s GROUP BY t.id ORDER BY t.last_viewed_at DESC LIMIT %s", (uid, limit))


# ── 표시 ────────────────────────────────────────────────

def marks(uid: int, tid: int) -> list[dict]:
    return fetch_all("SELECT line_hash, line_kind, item_kind, item_ref, status, reason, evidence_url, note, updated_at "
                     "FROM app_gap_mark WHERE target_id = %s AND user_id = %s ORDER BY id", (tid, uid))


def put_mark(uid: int, tid: int, m: dict, version_id: int | None, *, cap: int) -> dict | None:
    """표시 하나 쓰기(마지막에 쓴 것이 이긴다) + 기록 한 줄. 한 트랜잭션 — 회원마다 잠금을 잡고 상한(cap)을 센다.
    상한에 걸리면 None(새 표시일 때만 — 있던 표시를 바꾸는 것은 언제나 된다)."""
    with connect() as conn, conn.transaction(), conn.cursor() as cur:
        cur.execute("SELECT pg_advisory_xact_lock(%s)", (_lock_key(_NS_MARK, uid),))
        cur.execute("SELECT (SELECT count(*) FROM app_gap_mark WHERE user_id = %(uid)s) AS n, EXISTS ("
                    "SELECT 1 FROM app_gap_mark WHERE target_id = %(tid)s AND user_id = %(uid)s AND line_hash = %(h)s "
                    "AND item_kind = %(ik)s AND item_ref = %(ir)s) AS has",
                    {"uid": uid, "tid": tid, "h": m["line_hash"], "ik": m["item_kind"], "ir": m["item_ref"]})
        c = cur.fetchone()
        if not c["has"] and c["n"] >= cap:
            return None
        cur.execute(
            "INSERT INTO app_gap_mark (target_id, user_id, line_hash, line_kind, item_kind, item_ref, status, reason, "
            "evidence_url, note) VALUES (%(tid)s, %(uid)s, %(h)s, %(lk)s, %(ik)s, %(ir)s, %(st)s, %(rs)s, %(ev)s, %(nt)s) "
            "ON CONFLICT (target_id, line_hash, item_kind, item_ref) DO UPDATE SET line_kind = EXCLUDED.line_kind, "
            "status = EXCLUDED.status, reason = EXCLUDED.reason, evidence_url = EXCLUDED.evidence_url, "
            "note = EXCLUDED.note, updated_at = now() WHERE app_gap_mark.user_id = EXCLUDED.user_id "
            "RETURNING line_hash, line_kind, item_kind, item_ref, status, reason, evidence_url, note, updated_at",
            {"tid": tid, "uid": uid, "h": m["line_hash"], "lk": m["line_kind"], "ik": m["item_kind"],
             "ir": m["item_ref"], "st": m["status"], "rs": m.get("reason"), "ev": m.get("evidence_url"),
             "nt": m.get("note")})
        row = cur.fetchone()
        cur.execute("INSERT INTO app_gap_event (user_id, target_id, version_id, event, line_hash, item_kind, item_ref, "
                    "status) VALUES (%s, %s, %s, 'mark', %s, %s, %s, %s)",
                    (uid, tid, version_id, m["line_hash"], m["item_kind"], m["item_ref"], m["status"]))
        return row


# ── 기록 ────────────────────────────────────────────────

_INSERT_EVENT = ("INSERT INTO app_gap_event (user_id, target_id, version_id, event, line_hash, item_kind, item_ref, "
                 "status, lines, gap_ver) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) ON CONFLICT DO NOTHING")


def add_event(uid: int, tid: int, event: str, *, version_id: int | None = None, line_hash: str | None = None,
              item_kind: str | None = None, item_ref: str | None = None, status: str | None = None,
              lines: list | None = None, gap_ver: str | None = None) -> None:
    with connect() as conn:
        conn.execute(_INSERT_EVENT, (uid, tid, version_id, event, line_hash, item_kind, item_ref, status,
                                     Jsonb(lines) if lines is not None else None, gap_ver))


def record_view(uid: int, tid: int, vid: int, *, ttl_s: int, lines: list[dict], no_material: list[str],
                flips_allowed: bool, gap_ver: str) -> dict | None:
    """한 번 보여 준 것의 기록 — shown(같은 판이면 ttl 에 한 번) · line_flip(앞 판의 ○ 가 이 판에서 ✓, 동의가 있을 때만) ·
    no_material. 한 커넥션·한 트랜잭션, 목표마다 잠금. 이미 ttl 안에 적었으면 None, 아니면 {flips}."""
    with connect() as conn, conn.transaction(), conn.cursor() as cur:
        cur.execute("SELECT pg_advisory_xact_lock(%s)", (_lock_key(_NS_VIEW, tid),))
        mark = next(([{"k": "v", "ver": x["ver"]}] for x in lines if x.get("k") == "v" and x.get("ver")), [])
        cur.execute("SELECT 1 FROM app_gap_event WHERE user_id = %s AND target_id = %s AND version_id = %s "
                    "AND event = 'shown' AND created_at > now() - make_interval(secs => %s) AND lines @> %s LIMIT 1",
                    (uid, tid, vid, ttl_s, Jsonb(mark)))         # 판정 규칙이 바뀌었으면(ver) 15분 안이라도 새로 적는다
        if cur.fetchone():
            return None
        flips: list[str] = []
        if flips_allowed:
            cur.execute("SELECT e.lines FROM app_gap_event e JOIN app_resume_version v ON v.id = e.version_id "
                        "WHERE e.user_id = %s AND e.target_id = %s AND e.event = 'shown' AND e.version_id <> %s "
                        "AND v.user_id = %s AND v.id < %s ORDER BY e.id DESC LIMIT 1", (uid, tid, vid, uid, vid))
            prev = cur.fetchone()
            was = {x.get("h") for x in (prev or {}).get("lines") or [] if isinstance(x, dict) and x.get("s") == "missing"}
            flips = [x["h"] for x in lines if x["s"] == "met" and x["h"] in was]
        rows = [(uid, tid, vid, "shown", None, None, None, None, Jsonb(lines), gap_ver)]
        rows += [(uid, tid, vid, "line_flip", h, None, None, "met", None, gap_ver) for h in flips]
        rows += [(uid, tid, vid, "no_material", h, None, None, None, None, gap_ver) for h in no_material]
        cur.executemany(_INSERT_EVENT, rows)
        return {"flips": len(flips)}


def delete_old_events(days: int, user_ids: list[int] | None = None) -> int:
    """보관 기한이 지난 기록. user_ids 를 주면 그 회원 것만(테스트가 남의 기록을 건드리지 않게)."""
    with connect() as conn, conn.cursor() as cur:
        if user_ids is None:
            cur.execute("DELETE FROM app_gap_event WHERE created_at < now() - make_interval(days => %s)", (days,))
        else:
            cur.execute("DELETE FROM app_gap_event WHERE created_at < now() - make_interval(days => %s) "
                        "AND user_id = ANY(%s)", (days, list(user_ids)))
        return cur.rowcount


def delete_stale_targets(days: int, user_ids: list[int] | None = None) -> int:
    """표시가 하나도 없고 days 일 동안 안 본 목표(PRV-21). 표시가 있는 목표는 회원이 지울 때까지 남는다."""
    q = ("DELETE FROM app_gap_target t WHERE t.last_viewed_at < now() - make_interval(days => %s) "
         "AND NOT EXISTS (SELECT 1 FROM app_gap_mark m WHERE m.target_id = t.id)")
    params: tuple = (days,)
    if user_ids is not None:
        q += " AND t.user_id = ANY(%s)"
        params = (days, list(user_ids))
    with connect() as conn, conn.cursor() as cur:
        cur.execute(q, params)
        return cur.rowcount


# ── AI 프로젝트 초안(T-C) ──────────────────────────────────

def idea_want(set_hash: str, job_key: str, role_group: str | None, lines: list[dict], stacks: list[str],
              company_names: list[str], prompt_ver: str) -> dict | None:
    """줄 묶음의 초안 줄 — 없으면 대기열에 넣는다(같은 묶음은 한 번만). 지금 상태를 돌려준다."""
    with connect() as conn, conn.cursor() as cur:
        cur.execute(
            "INSERT INTO app_gap_idea (set_hash, job_key, role_group, lines, stacks, company_names, prompt_ver) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s) ON CONFLICT (set_hash) DO UPDATE SET last_wanted_at = now() "
            "RETURNING set_hash, status, ideas, prompt_ver, model",
            (set_hash, job_key, role_group, Jsonb(lines), list(stacks), list(company_names), prompt_ver))
        return cur.fetchone()


def idea_claim(lease_s: int) -> dict | None:
    """대기 중(또는 빌린 시간이 지난) 한 건을 잡는다 — 두 루프가 같은 줄을 잡지 않는다."""
    with connect() as conn, conn.cursor() as cur:
        cur.execute(
            "UPDATE app_gap_idea SET status = 'running', attempt = attempt + 1, "
            "leased_until = now() + make_interval(secs => %s) WHERE set_hash = ("
            "  SELECT set_hash FROM app_gap_idea WHERE status = 'queued' OR (status = 'running' AND leased_until < now())"
            "  ORDER BY last_wanted_at DESC LIMIT 1 FOR UPDATE SKIP LOCKED) "
            "RETURNING set_hash, job_key, role_group, lines, stacks, company_names, attempt, prompt_ver", (lease_s,))
        return cur.fetchone()


def idea_finish(set_hash: str, attempt: int, **f) -> bool:                    # noqa: ANN003
    cols = ("status", "ideas", "dropped", "flagged", "error_code", "validator_ver", "model", "model_digest",
            "tokens_in", "tokens_out", "latency_ms")
    vals = [Jsonb(f.get(c)) if c in ("ideas", "dropped") and f.get(c) is not None else f.get(c) for c in cols]
    with connect() as conn, conn.cursor() as cur:
        cur.execute(f"UPDATE app_gap_idea SET {', '.join(f'{c} = %s' for c in cols)}, finished_at = now(), "
                    "leased_until = NULL WHERE set_hash = %s AND attempt = %s AND status = 'running'",
                    (*vals, set_hash, attempt))
        return cur.rowcount > 0


def idea_requeue(set_hash: str, attempt: int) -> None:
    with connect() as conn:
        conn.execute("UPDATE app_gap_idea SET status = 'queued', attempt = attempt - 1, leased_until = NULL "
                     "WHERE set_hash = %s AND attempt = %s AND status = 'running'", (set_hash, attempt))


def idea_row(set_hash: str) -> dict | None:
    return fetch_one("SELECT set_hash, status, ideas, prompt_ver FROM app_gap_idea WHERE set_hash = %s", (set_hash,))


def delete_unwanted_ideas(days: int) -> int:
    with connect() as conn, conn.cursor() as cur:
        cur.execute("DELETE FROM app_gap_idea WHERE last_wanted_at < now() - make_interval(days => %s)", (days,))
        return cur.rowcount


def idea_grades(uid: int, idea_ids: list[str]) -> dict[str, dict]:
    if not idea_ids:
        return {}
    return {r["idea_id"]: r for r in fetch_all(
        "SELECT idea_id, verdict, reason FROM app_gap_idea_grade WHERE user_id = %s AND idea_id = ANY(%s)",
        (uid, list(idea_ids)))}


def put_idea_grade(uid: int, idea_id: str, set_hash: str, idx: int, verdict: str, reason: str | None,
                   idea: dict, prompt_ver: str | None) -> dict:
    with connect() as conn, conn.cursor() as cur:
        cur.execute(
            "INSERT INTO app_gap_idea_grade (user_id, idea_id, set_hash, idx, verdict, reason, idea, prompt_ver) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s) ON CONFLICT (user_id, idea_id) DO UPDATE SET "
            "verdict = EXCLUDED.verdict, reason = EXCLUDED.reason, updated_at = now() "
            "RETURNING idea_id, verdict, reason", (uid, idea_id, set_hash, idx, verdict, reason, Jsonb(idea), prompt_ver))
        return cur.fetchone()


def delete_idea_grade(uid: int, idea_id: str) -> None:
    with connect() as conn:
        conn.execute("DELETE FROM app_gap_idea_grade WHERE user_id = %s AND idea_id = %s", (uid, idea_id))


def checked_jobs(uid: int, version_id: int, rule: str) -> list[dict]:
    """Latest recorded comparison for this owner, version and rule. No resume text.
    band = the verdict recorded with it (lines item k='v'; older rows have none)."""
    return fetch_all("""
        WITH latest AS (
            SELECT DISTINCT ON (e.target_id) t.ref AS key, e.lines, e.created_at
            FROM app_gap_event e JOIN app_gap_target t ON t.id=e.target_id AND t.user_id=e.user_id
            WHERE e.user_id=%s AND e.version_id=%s AND e.gap_ver=%s
              AND t.kind='job' AND e.event='shown'
            ORDER BY e.target_id, e.created_at DESC, e.id DESC
        )
        SELECT key, created_at, counts.total, counts.met, counts.ev,
               (SELECT item->>'s' FROM jsonb_array_elements(lines) item WHERE item->>'k'='v' LIMIT 1) AS band,
               (SELECT item->>'r' FROM jsonb_array_elements(lines) item WHERE item->>'k'='v' LIMIT 1) AS reason,
               (SELECT item->>'ver' FROM jsonb_array_elements(lines) item WHERE item->>'k'='v' LIMIT 1) AS ver
        FROM latest
        CROSS JOIN LATERAL (
            SELECT count(*) AS total, count(*) FILTER (WHERE item->>'s'='met') AS met,
                   count(*) FILTER (WHERE item->>'s'='ev') AS ev
            FROM jsonb_array_elements(lines) item WHERE item->>'k'='r'
        ) counts
        ORDER BY created_at DESC, key
    """, (uid, version_id, rule))
