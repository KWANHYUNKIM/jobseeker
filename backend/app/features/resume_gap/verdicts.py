"""모든 공고 판정(044) — 회원의 가장 새 이력서 판으로 모집중 공고 전부를 judge_fast 로 판정해 app_job_verdict 에 둔다.

    python -m app.features.resume_gap.verdicts --user 2            # 한 회원(판이 같으면 새 공고만)
    python -m app.features.resume_gap.verdicts --user 2 --full     # 전부 다시
    python -m app.features.resume_gap.verdicts --loop 10           # 이력서 기능 회원 전부를 10분마다(새 판·새 공고만)

빠른 이유: 상세 화면용 자료를 뺀 judge_fast(evaluate 와 판정이 같다), 공고 줄 종류 분류는 글마다 한 번(lru_cache),
공고는 한 번의 SQL, 판정은 프로세스 여러 개로 나눠서. 맞춤순(임베딩)으로 잘 맞는 공고부터 판정해 앞쪽이 먼저 찬다.
요청 안에서는 돌지 않는다 — 홈 플랜·자동 지원은 표만 읽는다.
"""
from __future__ import annotations

import argparse
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor

from psycopg.types.json import Jsonb

from app.core import config
from app.db.session import connect, fetch_all, fetch_one
from app.features.resume_fit import repository as fit_repo
from app.features.resume_gap import repository as repo

PROCS = max(2, (os.cpu_count() or 4) - 2)                            # 32코어 PC 실측: 16개 6.7초 · 24개 6.4초 · 30개 5.8초
CHUNK = 300
WATCH_S = 20                                                        # 이력서 새 판을 알아채는 간격(가벼운 물음 하나)
_P: dict | None = None
_SECS: dict | None = None


def _log(event: str, **kv) -> None:                                  # noqa: ANN003
    print(f"[verdicts] {event} " + " ".join(f"{k}={v}" for k, v in kv.items()), file=sys.stderr, flush=True)


def _judge_chunk(job: tuple[list[int], dict, dict]) -> list[tuple[int, dict]]:
    """(공고 id 묶음, 프로필, 이력서 절) → 판정. 프로필을 일감과 같이 넘겨서 풀을 회원·판이 바뀌어도 다시 쓴다
    (Windows 는 프로세스 16개를 띄우고 앱을 불러오는 데만 5초가 든다 — 상주 워커는 그 비용을 처음 한 번만 낸다)."""
    from app.features.resume_gap.service import judge_fast
    ids, p, secs = job
    return [(r["id"], judge_fast(r, p, secs)) for r in repo.jobs_by_ids(ids)]


def make_pool(procs: int = PROCS) -> ProcessPoolExecutor:
    return ProcessPoolExecutor(max_workers=procs)


def order_by_fit(uid: int, ids: list[int]) -> list[int]:
    """맞춤순(관심 분야 + 이력서 임베딩) 앞쪽부터 — 순위가 없는 공고는 뒤에 원래 순서대로."""
    from app.features.fit import service as fit_service
    try:
        rank = {x["id"]: i for i, x in enumerate(fit_service.ranking(uid)["items"])}
    except Exception as e:                                              # noqa: BLE001 — 임베딩이 꺼져 있으면 공고 순서대로
        _log("fit_off", why=type(e).__name__)
        return ids
    big = len(rank) + 1
    return sorted(ids, key=lambda i: rank.get(i, big))


GAIN_TOP = 5
GAIN_MAX_ROWS = 1500


def gains(uid: int, p: dict, secs: dict, pool: ProcessPoolExecutor | None, procs: int) -> dict:
    """빈칸별 효과 — 보통·어려움 공고(경력 연수·다른 직군으로 막힌 곳은 빼고)에서 자주 비는 기술마다 이력서에 그 기술
    한 줄(goal.PIECES)을 더했다고 치고, 그 빈칸이 있는 공고를 다시 판정해 올라가는 곳을 센다."""
    from collections import Counter

    from app.features.mypage.goal import PIECES
    from app.features.resume_fit import service as fit_service
    rows = fetch_all("SELECT job_id, band, gaps FROM app_job_verdict WHERE user_id = %s AND band IN ('mid', 'low') "
                     "AND coalesce(reason, '') NOT IN ('role', 'years', 'enroll')", (uid,))
    stacks_of = {r["job_id"]: {s for g in (r["gaps"] or []) for s in (g.get("stacks") or [])} for r in rows}
    band = {r["job_id"]: r["band"] for r in rows}
    top = Counter(s for ss in stacks_of.values() for s in ss).most_common(GAIN_TOP)
    vocab = fit_repo.stack_vocab()
    out = {}
    for stack, n in top:
        ids = [i for i, ss in stacks_of.items() if stack in ss][:GAIN_MAX_ROWS]
        line = PIECES.get(stack, f"{stack} 를 실무 프로젝트에서 사용")
        secs2 = dict(secs, project=f"{secs.get('project') or ''}\n{line}.")
        p2 = fit_service.build_profile(secs2, None, vocab)
        chunks = [(ids[i:i + CHUNK], p2, secs2) for i in range(0, len(ids), CHUNK)]
        after: dict[int, str] = {}
        for got in (pool.map(_judge_chunk, chunks) if pool is not None and procs > 1 else map(_judge_chunk, chunks)):
            after.update({jid: v["band"] for jid, v in got})
        out[stack] = {"jobs": n, "line": line,
                      "to_high": sum(1 for i, b in after.items() if b == "high"),
                      "to_mid": sum(1 for i, b in after.items() if b == "mid" and band[i] == "low")}
    return out


def version_changed(uid: int) -> bool:
    """가장 새 이력서 판이 마지막 판정의 판과 다른가(본문 있는 이력서의 가장 새 판 — latest_version 과 같은 기준)."""
    rid = repo.latest_resume_with_body(uid)
    v = fit_repo.latest_version(uid, rid) if rid else None
    prev = fetch_one("SELECT version_id FROM app_job_verdict_run WHERE user_id = %s", (uid,))
    return bool(v) and (not prev or prev["version_id"] != v["id"])


def _save(uid: int, vid: int, got: list[tuple[int, dict]]) -> None:
    with connect() as conn, conn.cursor() as cur:
        cur.executemany(
            "INSERT INTO app_job_verdict (user_id, job_id, version_id, band, score, reason, gap_count, gaps, judged_at) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, now()) ON CONFLICT (user_id, job_id) DO UPDATE SET "
            "version_id = EXCLUDED.version_id, band = EXCLUDED.band, score = EXCLUDED.score, reason = EXCLUDED.reason, "
            "gap_count = EXCLUDED.gap_count, gaps = EXCLUDED.gaps, judged_at = now()",
            [(uid, jid, vid, v["band"], v["score"], v["reason"], len(v["gaps"]), Jsonb(v["gaps"])) for jid, v in got])


def run(uid: int, *, procs: int = PROCS, full: bool = False, pool: ProcessPoolExecutor | None = None) -> dict:
    from app.features.resume_gap.service import _profile
    rid = repo.latest_resume_with_body(uid)
    v = fit_repo.latest_version(uid, rid) if rid else None
    if not v:
        return {"user": uid, "status": "no_resume"}
    t0 = time.perf_counter()
    prev = fetch_one("SELECT version_id, gains IS NOT NULL AS has_gains FROM app_job_verdict_run WHERE user_id = %s", (uid,))
    new_version = not prev or prev["version_id"] != v["id"]
    rows = repo.active_job_ids()
    t_read = time.perf_counter() - t0
    if prev and prev["version_id"] == v["id"] and not full:
        have = {r["job_id"] for r in fetch_all("SELECT job_id FROM app_job_verdict WHERE user_id = %s AND version_id = %s",
                                                (uid, v["id"]))}
        rows = [i for i in rows if i not in have]
    fetch_one("INSERT INTO app_job_verdict_run (user_id, version_id, status, started_at) VALUES (%s, %s, 'running', now()) "
              "ON CONFLICT (user_id) DO UPDATE SET version_id = EXCLUDED.version_id, status = 'running', started_at = now(), "
              "finished_at = NULL RETURNING user_id", (uid, v["id"]))
    p, secs, _prefs = _profile(uid, v)
    rows = order_by_fit(uid, rows)
    chunks = [(rows[i:i + CHUNK], p, secs) for i in range(0, len(rows), CHUNK)]
    judged = 0
    t1 = time.perf_counter()
    try:
        if procs <= 1 or len(rows) < CHUNK:
            results = map(_judge_chunk, chunks)
        elif pool is not None:
            results = pool.map(_judge_chunk, chunks)
        else:
            own = make_pool(procs)
            results = own.map(_judge_chunk, chunks)
        for got in results:
            _save(uid, v["id"], got)
            judged += len(got)
        if procs > 1 and pool is None and len(rows) >= CHUNK:
            own.shutdown()
    except Exception:
        fetch_one("UPDATE app_job_verdict_run SET status = 'failed', finished_at = now() WHERE user_id = %s RETURNING user_id", (uid,))
        raise
    t_judge = time.perf_counter() - t1
    if full or new_version or not prev["has_gains"]:
        t2 = time.perf_counter()
        own = None if pool is not None or procs <= 1 else make_pool(procs)
        try:
            g = gains(uid, p, secs, pool or own, procs)
        finally:
            if own is not None:
                own.shutdown()
        fetch_one("UPDATE app_job_verdict_run SET gains = %s WHERE user_id = %s RETURNING user_id", (Jsonb(g), uid))
        _log("gains", user=uid, s=round(time.perf_counter() - t2, 1), top=",".join(f"{k}:{v['to_high']}/{v['to_mid']}" for k, v in g.items()))
    with connect() as conn:
        conn.execute("DELETE FROM app_job_verdict d USING job_state s WHERE d.user_id = %s AND d.job_id = s.job_id "
                     "AND s.status::text <> 'active'", (uid,))
    total = fetch_one("SELECT count(*) AS n FROM app_job_verdict WHERE user_id = %s", (uid,))["n"]
    ms = int((time.perf_counter() - t0) * 1000)
    fetch_one("UPDATE app_job_verdict_run SET status = 'done', judged = %s, total = %s, ms = %s, finished_at = now() "
              "WHERE user_id = %s RETURNING user_id", (judged, total, ms, uid))
    out = {"user": uid, "version": v["seq"], "judged": judged, "total": total, "procs": procs,
           "read_s": round(t_read, 1), "judge_s": round(t_judge, 1), "all_s": round(ms / 1000, 1)}
    _log("done", **out)
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="verdicts")
    ap.add_argument("--user", type=int)
    ap.add_argument("--full", action="store_true")
    ap.add_argument("--procs", type=int, default=PROCS)
    ap.add_argument("--loop", type=int, metavar="MINUTES", help="새 공고를 판정하는 간격(이력서 새 판은 WATCH_S 마다 본다)")
    a = ap.parse_args(argv)
    users = [a.user] if a.user else sorted(config.settings.review_allowed_ids)

    pool = make_pool(a.procs) if a.loop and a.procs > 1 else None   # 상주 워커는 풀을 한 번만 띄운다

    def once(uid: int) -> None:
        try:
            print(run(uid, procs=a.procs, full=a.full, pool=pool), flush=True)
        except Exception as e:                                          # noqa: BLE001 — 한 회원의 실패가 나머지를 막지 않게
            _log("failed", user=uid, why=f"{type(e).__name__}: {str(e)[:200]}")

    for uid in users:
        once(uid)
    if not a.loop:
        return 0
    last_full = time.monotonic()
    while True:
        time.sleep(WATCH_S)
        due = time.monotonic() - last_full >= a.loop * 60
        for uid in users:
            if due or version_changed(uid):
                once(uid)
        if due:
            last_full = time.monotonic()


if __name__ == "__main__":
    raise SystemExit(main())
