"""맞는 회사 SQL — 028 표(app_resume_profile·app_resume_vector·app_fit_list·app_fit_list_item)와 공고 읽기.

회원이 부르는 함수는 모두 user_id 를 조건에 넣는다(남의 id = 없는 id). 이력서 판은 다섯 칸만 읽는다 —
연락처 칸은 이 기능의 어떤 쿼리도 고르지 않는다(테스트가 이 기능의 파일에서 그 칸 이름을 찾는다 — 0건이어야 한다).
"""
from __future__ import annotations

import threading
import time

from psycopg.types.json import Jsonb

from app.db.session import connect, fetch_all, fetch_one

SECS = "sec_intro, sec_career, sec_project, sec_skill, sec_edu"

# ── 이력서 판 ─────────────────────────────────────────────


def latest_version(uid: int, rid: int) -> dict | None:
    return fetch_one(f"SELECT id, resume_id, seq, {SECS} FROM app_resume_version "
                     "WHERE resume_id = %s AND user_id = %s ORDER BY seq DESC LIMIT 1", (rid, uid))


def previous_version(uid: int, rid: int, seq: int) -> dict | None:
    """그 판 바로 앞 판 — 홈 플랜이 같은 공고를 이전 판으로 다시 판정해 전후를 견줄 때 쓴다."""
    return fetch_one(f"SELECT id, resume_id, seq, {SECS} FROM app_resume_version "
                     "WHERE resume_id = %s AND user_id = %s AND seq < %s ORDER BY seq DESC LIMIT 1", (rid, uid, seq))


def version(uid: int, vid: int) -> dict | None:
    return fetch_one(f"SELECT id, resume_id, seq, {SECS} FROM app_resume_version WHERE id = %s AND user_id = %s",
                     (vid, uid))


def resume_owned(uid: int, rid: int) -> bool:
    return fetch_one("SELECT 1 AS ok FROM app_resume WHERE id = %s AND user_id = %s", (rid, uid)) is not None


# ── 기술 사전(공고에 실제로 나온 표기) ─────────────────────

_vocab: tuple[float, list[str]] | None = None
_vocab_lock = threading.Lock()
VOCAB_TTL_S = 3600


def stack_vocab() -> list[str]:
    global _vocab
    with _vocab_lock:
        if _vocab and time.time() - _vocab[0] < VOCAB_TTL_S:
            return _vocab[1]
    rows = fetch_all("SELECT s, count(*) AS n FROM job_facet f CROSS JOIN LATERAL unnest(f.stacks) AS s "
                     "GROUP BY s HAVING count(*) >= 2 ORDER BY n DESC, s LIMIT 4000")
    vocab = [r["s"] for r in rows]
    with _vocab_lock:
        _vocab = (time.time(), vocab)
    return vocab


# ── 프로필·벡터 ─────────────────────────────────────────

def profile(uid: int, vid: int) -> dict | None:
    return fetch_one("SELECT version_id, stacks, years, entry, role_groups, n_chunks, long_chunk, extractor_ver "
                     "FROM app_resume_profile WHERE version_id = %s AND user_id = %s", (vid, uid))


def save_profile(uid: int, rid: int, vid: int, p: dict) -> None:
    with connect() as conn:
        conn.execute(
            "INSERT INTO app_resume_profile (version_id, user_id, resume_id, stacks, years, entry, role_groups, "
            "n_chunks, long_chunk, extractor_ver) VALUES (%(vid)s, %(uid)s, %(rid)s, %(stacks)s, %(years)s, %(entry)s, "
            "%(roles)s, %(n)s, %(long)s, %(ver)s) ON CONFLICT (version_id) DO UPDATE SET stacks = EXCLUDED.stacks, "
            "years = EXCLUDED.years, entry = EXCLUDED.entry, role_groups = EXCLUDED.role_groups, "
            "n_chunks = EXCLUDED.n_chunks, long_chunk = EXCLUDED.long_chunk, extractor_ver = EXCLUDED.extractor_ver, "
            "created_at = now() WHERE app_resume_profile.user_id = EXCLUDED.user_id",
            {"vid": vid, "uid": uid, "rid": rid, "stacks": p["stacks"], "years": p["years"], "entry": p["entry"],
             "roles": p["roles"], "n": p["n_chunks"], "long": p["long_chunk"], "ver": p["extractor_ver"]})


def vector_count(uid: int, vid: int) -> int:
    return fetch_one("SELECT count(*) AS n FROM app_resume_vector WHERE version_id = %s AND user_id = %s",
                     (vid, uid))["n"]


def save_vectors(uid: int, vid: int, rows: list[dict], model: str) -> None:
    with connect() as conn, conn.transaction():
        conn.execute("DELETE FROM app_resume_vector WHERE version_id = %s AND user_id = %s", (vid, uid))
        for r in rows:
            conn.execute("INSERT INTO app_resume_vector (version_id, user_id, chunk_no, kind, n_chars, embedding, model) "
                         "VALUES (%s, %s, %s, %s, %s, %s::vector, %s)",
                         (vid, uid, r["chunk_no"], r["kind"], r["n_chars"], str(r["embedding"]), model))


# ── 후보 ────────────────────────────────────────────────

_CANDIDATES = """
    SELECT j.id, j.site::text AS site, j.pid, j.title, j.company_id,
           co.display_name AS company_name, co.slug AS company_slug, co.norm AS company_norm,
           j.career_min, j.accepts_entry, j.qualifications, j.preferences,
           f.roles, f.career_bucket, f.region, f.stacks, f.stacks_lc,
           s.status::text AS status, s.status_source::text AS status_source, s.dday, s.effective_deadline AS deadline,
           CASE WHEN cs.status = 'active' THEN d.canonical_id ELSE j.id END AS grp,
           v.sim
      FROM job j
      JOIN job_state s  ON s.job_id = j.id AND s.status = 'active'
      JOIN job_facet f  ON f.job_id = j.id
      JOIN company co   ON co.id = j.company_id
      LEFT JOIN mv_job_dup d ON d.job_id = j.id
      LEFT JOIN job_state cs ON cs.job_id = d.canonical_id
      LEFT JOIN job_embedding e ON e.job_id = j.id
      LEFT JOIN LATERAL (
          SELECT max(1 - (e.embedding <=> rv.embedding)) AS sim
            FROM app_resume_vector rv
           WHERE rv.version_id = %(vid)s AND rv.user_id = %(uid)s
      ) v ON true
"""


def candidates(uid: int, vid: int) -> list[dict]:
    """모집중 공고 전부(사본 포함, grp = 모집중 대표 또는 자기) + 이력서 묶음과의 가장 큰 코사인."""
    return fetch_all(_CANDIDATES, {"vid": vid, "uid": uid})


# 첫 호출을 빠르게(2026-12-09, 새 판 저장 뒤 첫 요청 29초 — nginx 30초 바로 밑): 공고 읽기는 이력서 벡터와 상관이 없으므로
# 벡터를 만드는 동안 먼저 읽고(candidates_plain), 코사인은 벡터가 생긴 뒤 묶은 공고 id 에만 따로 잰다(similarities).
# 값은 위 한 쿼리의 LATERAL 과 같다(같은 식, 같은 표) — 공고 id 마다 이력서 묶음과의 코사인 중 가장 큰 값, 벡터가 없으면 None.
_CANDIDATES_PLAIN = """
    SELECT j.id, j.site::text AS site, j.pid, j.title, j.company_id,
           co.display_name AS company_name, co.slug AS company_slug, co.norm AS company_norm,
           j.career_min, j.accepts_entry, j.qualifications, j.preferences,
           f.roles, f.career_bucket, f.region, f.stacks, f.stacks_lc,
           s.status::text AS status, s.status_source::text AS status_source, s.dday, s.effective_deadline AS deadline,
           CASE WHEN cs.status = 'active' THEN d.canonical_id ELSE j.id END AS grp
      FROM job j
      JOIN job_state s  ON s.job_id = j.id AND s.status = 'active'
      JOIN job_facet f  ON f.job_id = j.id
      JOIN company co   ON co.id = j.company_id
      LEFT JOIN mv_job_dup d ON d.job_id = j.id
      LEFT JOIN job_state cs ON cs.job_id = d.canonical_id
"""


def candidates_plain() -> list[dict]:
    """candidates() 와 같은 행·같은 칸에서 sim 만 뺀 것 — 이력서 벡터를 기다리지 않는다."""
    return fetch_all(_CANDIDATES_PLAIN)


def similarities(uid: int, vid: int, job_ids: list[int]) -> dict[int, float]:
    if not job_ids:
        return {}
    rows = fetch_all("SELECT e.job_id, max(1 - (e.embedding <=> rv.embedding)) AS sim FROM job_embedding e "
                     "JOIN app_resume_vector rv ON rv.version_id = %(vid)s AND rv.user_id = %(uid)s "
                     "WHERE e.job_id = ANY(%(ids)s) GROUP BY e.job_id", {"vid": vid, "uid": uid, "ids": job_ids})
    return {r["job_id"]: r["sim"] for r in rows}


def main_tasks(job_ids: list[int]) -> dict[int, str]:
    if not job_ids:
        return {}
    return {r["id"]: r["main_tasks"] for r in fetch_all("SELECT id, main_tasks FROM job WHERE id = ANY(%s)", (job_ids,))}


def applied_refs(uid: int) -> set[str]:
    return {r["ref_id"] for r in fetch_all("SELECT ref_id FROM app_application WHERE user_id = %s AND ref_kind = 'job' "
                                           "AND ref_id IS NOT NULL", (uid,))}


def dismissed_companies(uid: int) -> set[int]:
    return {r["company_id"] for r in fetch_all("SELECT DISTINCT company_id FROM app_fit_list_item "
                                               "WHERE user_id = %s AND dismissed_at IS NOT NULL", (uid,))}


def nudged_companies(uid: int) -> dict[int, set[int]]:
    out: dict[int, set[int]] = {}
    for r in fetch_all("SELECT company_id, job_id, group_job_ids FROM app_fit_list_item WHERE user_id = %s AND nudge",
                       (uid,)):
        out.setdefault(r["company_id"], set()).update([r["job_id"], *(r["group_job_ids"] or [])])
    return out


# ── 보여 준 목록(노출 기록) ─────────────────────────────────

def recent_list(uid: int, vid: int, recipe: str, ttl_s: int) -> dict | None:
    lst = fetch_one("SELECT id, resume_id, version_id, status, embedded, n_candidates, n_passed, filters, shown_at "
                    "FROM app_fit_list WHERE user_id = %s AND version_id = %s AND recipe_ver = %s "
                    "AND shown_at > now() - make_interval(secs => %s) ORDER BY id DESC LIMIT 1",
                    (uid, vid, recipe, ttl_s))
    if not lst:
        return None
    lst["items"] = fetch_all("SELECT position, reasons, nudge, dismissed_at, applied_at FROM app_fit_list_item "
                             "WHERE list_id = %s AND user_id = %s ORDER BY position", (lst["id"], uid))
    return lst


def save_list(uid: int, meta: dict, items: list[dict]) -> int:
    with connect() as conn, conn.transaction(), conn.cursor() as cur:
        cur.execute(
            "INSERT INTO app_fit_list (user_id, resume_id, version_id, surface, status, recipe_ver, embed_model, "
            "embedded, profile_hash, n_candidates, n_passed, filters) VALUES (%(uid)s, %(rid)s, %(vid)s, %(surface)s, "
            "%(status)s, %(recipe)s, %(model)s, %(embedded)s, %(phash)s, %(nc)s, %(np)s, %(filters)s) RETURNING id",
            {"uid": uid, "rid": meta["resume_id"], "vid": meta["version_id"], "surface": meta["surface"],
             "status": meta["status"], "recipe": meta["recipe_ver"], "model": meta["embed_model"],
             "embedded": meta["embedded"], "phash": meta["profile_hash"], "nc": meta["n_candidates"],
             "np": meta["n_passed"], "filters": Jsonb(meta["filters"])})
        lid = cur.fetchone()["id"]
        for it in items:
            cur.execute(
                "INSERT INTO app_fit_list_item (list_id, user_id, position, company_id, job_id, group_job_ids, "
                "rank_vector, rank_stack, rank_coverage, rank_fused, band, reason_codes, reasons, nudge, nudge_trigger) "
                "VALUES (%(lid)s, %(uid)s, %(pos)s, %(cid)s, %(jid)s, %(gids)s, %(rv)s, %(rs)s, %(rc)s, %(rf)s, "
                "%(band)s, %(codes)s, %(reasons)s, %(nudge)s, %(trig)s)",
                {"lid": lid, "uid": uid, "pos": it["position"], "cid": it["company_id"], "jid": it["job_id"],
                 "gids": it["group_job_ids"], "rv": it["ranks"]["vector"], "rs": it["ranks"]["stack"],
                 "rc": it["ranks"]["coverage"], "rf": it["ranks"]["fused"], "band": it["band"],
                 "codes": it["codes"], "reasons": Jsonb(it["reasons"]), "nudge": it["nudge"],
                 "trig": it["nudge_trigger"]})
        return lid


# ── 반응(S11·S12) ────────────────────────────────────────

def item(uid: int, lid: int, position: int) -> dict | None:
    return fetch_one("SELECT i.id, i.job_id, i.company_id, l.resume_id, l.version_id FROM app_fit_list_item i "
                     "JOIN app_fit_list l ON l.id = i.list_id "
                     "WHERE i.list_id = %s AND i.position = %s AND i.user_id = %s AND l.user_id = %s",
                     (lid, position, uid, uid))


def mark(uid: int, item_id: int, column: str) -> None:
    assert column in ("clicked_at", "dismissed_at")
    with connect() as conn:
        conn.execute(f"UPDATE app_fit_list_item SET {column} = COALESCE({column}, now()) "
                     "WHERE id = %s AND user_id = %s", (item_id, uid))


def apply_from_card(uid: int, it: dict, lid: int, position: int) -> dict:
    """카드에서 '지원함' — 그 공고의 내 지원 기록을 만들거나(없으면) 있던 기록에 목록·자리를 단다(비어 있을 때만).
    지원할 때 낸 판(resume_version_id·seq·키 있는 해시)도 비어 있으면 목록의 판으로 채운다. 한 트랜잭션."""
    with connect() as conn, conn.transaction(), conn.cursor() as cur:
        cur.execute("SELECT j.site::text AS site, j.pid, j.title, j.url, co.display_name AS company FROM job j "
                    "JOIN company co ON co.id = j.company_id WHERE j.id = %s", (it["job_id"],))
        job = cur.fetchone()
        if not job:
            return {"status": "missing"}
        ref = f"{job['site']}-{job['pid']}"
        cur.execute("SELECT id FROM app_application WHERE user_id = %s AND ref_kind = 'job' AND ref_id = %s "
                    "FOR UPDATE", (uid, ref))
        row = cur.fetchone()
        created = False
        if not row:
            cur.execute("INSERT INTO app_application (user_id, ref_kind, ref_id, title, company, url, resume_id, "
                        "from_list_id, from_position) VALUES (%s, 'job', %s, %s, %s, %s, %s, %s, %s) RETURNING id",
                        (uid, ref, job["title"], job["company"], job["url"], it["resume_id"], lid, position))
            row = cur.fetchone()
            cur.execute("INSERT INTO app_application_event (application_id, stage, on_date) "
                        "VALUES (%s, 'applied', CURRENT_DATE)", (row["id"],))
            created = True
        else:
            cur.execute("UPDATE app_application SET from_list_id = COALESCE(from_list_id, %s), "
                        "from_position = CASE WHEN from_list_id IS NULL THEN %s ELSE from_position END, "
                        "updated_at = now() WHERE id = %s AND user_id = %s", (lid, position, row["id"], uid))
        cur.execute(
            "UPDATE app_application a SET resume_version_id = v.id, resume_version_seq = v.seq, "
            "resume_body_sha256 = v.body_sha256 FROM app_resume_version v "
            "WHERE a.id = %s AND a.user_id = %s AND a.resume_version_id IS NULL AND v.id = %s AND v.user_id = %s",
            (row["id"], uid, it["version_id"], uid))
        cur.execute("UPDATE app_fit_list_item SET applied_at = COALESCE(applied_at, now()), "
                    "application_id = COALESCE(application_id, %s) WHERE id = %s AND user_id = %s",
                    (row["id"], it["id"], uid))
        return {"status": "created" if created else "linked", "application_id": row["id"]}


# ── 보관 기한 ───────────────────────────────────────────

def delete_old_lists(days: int) -> int:
    with connect() as conn, conn.cursor() as cur:
        cur.execute("DELETE FROM app_fit_list WHERE shown_at < now() - make_interval(days => %s)", (days,))
        return cur.rowcount
