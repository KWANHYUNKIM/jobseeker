"""추천('비슷한 공고') 품질 지표 — 한 바퀴 돌 때마다 재고, 기록하고, 사람이 판정한다.

추천은 회차마다 한 바퀴 돈다:
    임베딩(embed) → 유사도 계산(similar) → 뷰어에 노출 → 사람이 누른다(engagement)
여기서 네 영역으로 잰다(8773 콘솔의 KPI 4칸 = 영역 4개, 분모 고정).

  1. 파이프라인·신선도 — 화면 채움(마감·뷰어 거름 뒤 5개 채운 출발 공고), 임베딩 대기, 계산 나이, 마감 대상
  2. 규칙·결함        — 불변 규칙(0 이어야 함)과 **감지기**(추천기 규칙이 아님: 표기만 다른 같은 회사, job_dup 사본)를 가른다
  3. 쏠림            — 한 공고 최대 추천 횟수(N_5), 지니(추천 0회 공고 포함), 카탈로그 커버리지
  4. 정답도          — 고정 세트(시드)의 사람 판정 → 출발 공고별 precision@5, 구간별

정직하게 재기 위한 약속(IT_Company 회의 recsys-quality-console 10_plan §5 H1~H9):
  - 모집단은 모집중 ∩ 임베딩됨. 지니는 0회 공고를 포함한다.
  - 클릭률은 '노출' 이벤트가 생기기 전까지 계산하지 않는다 — 지금 셀 수 있는 것은 '상세 조회당 추천 클릭(하한)'.
  - 판정은 append-only(`var/recsys/labels.jsonl`), 판정자 필수, 현재 모델·텍스트 레시피 것만 센다.
  - 회차 비교는 같은 (모델, 설정 해시, 레시피 해시)의 직전 auto 기록과만 한다.

사용:
    python -m store.vectors.quality              # 지금 값을 출력
    python -m store.vectors.quality --record     # history.jsonl 에 한 줄 더한다(trigger=auto)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import sys as _sys
import time
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parent.parent.parent))

from core.paths import VAR_DIR  # noqa: E402
from store.db import conn as store_conn  # noqa: E402
from store.vectors import similar as sim  # noqa: E402
from store.vectors import text as _text  # noqa: E402
from store.vectors.config import (  # noqa: E402
    COMPANY_GROUPS, DUP_SCORE, EMBED_MODEL, MAX_EMBED_CHARS, MAX_PER_COMPANY, MIN_SCORE, TOP_K,
)

RECSYS_DIR = VAR_DIR / "recsys"
HISTORY = RECSYS_DIR / "history.jsonl"
LABELS = RECSYS_DIR / "labels.jsonl"
SETS_DIR = RECSYS_DIR / "sets"
ONLINE_DAYS = 7
HIST_STEP = 0.025

# ── 판정 v2 (QE R2 §5.2·5.4) ───────────────────────────────────────────
GRADES = {3: "지원할 만함", 2: "비슷함", 1: "관련만", 0: "무관"}
FLAGS = {"same_posting": "같은 공고", "same_company": "같은 회사", "dup_in_list": "목록 안 중복",
         "closed_at_judging": "판정 때 마감", "posting_quality": "공고 품질"}
REASONS = {"role_differs": "직군이 다름", "career_differs": "경력이 다름",
           "company_name_drove": "회사 이름이 점수를 끌어올림", "template_text": "템플릿 문구가 비슷함",
           "generic_title": "흔한 제목이라 가까움", "stale_vector_no_explain": "벡터가 오래돼 설명 불가",
           "agree_with_model": "모델 점수와 같은 판단", "other": "기타"}
TASKS = ("pair", "company_identity", "list", "sxs")
PASSES = ("first", "rejudge", "revise")
IDENTITY = ("same", "different", "unknown")
GUIDELINE_VERSION = "v0.1"
SET_VERSION = "v1"
SET_SEED = 20261204
MAIN_PER_BAND = 10
REPORT_N = 5
# 1위 점수 구간 — 세트를 고르는 층. 구간마다 8개 이상 판정이 끝나야 전체 한 숫자를 낸다.
BANDS = (("low", "1위 0.70 미만", 0.0, 0.70), ("mid", "1위 0.70~0.80", 0.70, 0.80), ("high", "1위 0.80 이상", 0.80, 2.0))
HEADLINE_MIN_PER_BAND = 8

# ── 상태 문턱(제안 — 10회차 auto 기록 뒤 다시 본다, 10_plan §4.3) ──────
TH = {
    "shown_fill_red": 0.95, "embed_pending_red": 0.05, "computed_age_red_h": 6,
    "closed_target_warn": 0.02, "shown_fill_drop_warn_pp": 1.0, "top1_p50_warn": 0.02,
    "coverage_drop_warn_pp": 3.0, "gini_rise_warn": 0.03, "max_hits_rise_warn": 0.5,
}

# 계열 판정 — similar._JOB_SQL 과 같은 규칙(긴 접두가 이긴다).
_GRP_CTE = """
grp AS (
    SELECT c.id AS company_id,
           COALESCE((
               SELECT g.name
                 FROM unnest(%(g_names)s::text[], %(g_prefixes)s::text[]) AS g(name, prefix)
                WHERE left(c.norm, length(g.prefix)) = g.prefix
                ORDER BY length(g.prefix) DESC
                LIMIT 1
           ), 'c' || c.id) AS grp
      FROM company c
)"""

# 회사 레코드가 표기별로 갈라진 경우('데이블(Dable)' ≠ '(주)데이블')를 잡는 느슨한 이름 — **감지기**다.
# 추천기(similar.py)에는 이 규칙이 없다. 추천기 규칙인 것처럼 보이면 거짓말이 된다(H1·H4).
_NAME_SQL = r"regexp_replace(lower({c}.display_name), '\([^)]*\)|주식회사|㈜|\s', '', 'g')"
# 뷰어 plainCompany(JobDetail.tsx:70 의 거름) — (주)·㈜·주식회사만 지운다.
_PLAIN_SQL = r"btrim(regexp_replace({c}.display_name, '\(주\)|㈜|주식회사', '', 'g'))"


def _loose_name(s: str) -> str:
    return re.sub(r"\([^)]*\)|주식회사|㈜|\s", "", (s or "").lower())


def _grp_params() -> dict:
    pairs = [(name, pre) for name, pres in COMPANY_GROUPS.items() for pre in pres]
    return {"g_names": [n for n, _ in pairs], "g_prefixes": [p for _, p in pairs]}


def config() -> dict:
    return {
        "model": EMBED_MODEL, "top_k": TOP_K, "min_score": MIN_SCORE, "dup_score": DUP_SCORE,
        "max_per_company": MAX_PER_COMPANY, "candidates": sim.CANDIDATES, "ef_search": sim.EF_SEARCH,
        "company_groups": len(COMPANY_GROUPS),
    }


def _h(b: bytes) -> str:
    return hashlib.sha1(b).hexdigest()[:10]


def config_hash() -> str:
    cfg = dict(config(), groups=COMPANY_GROUPS)
    return _h(json.dumps(cfg, sort_keys=True, ensure_ascii=False, default=list).encode("utf-8"))


def recipe_hash() -> str:
    """임베딩 입력 텍스트 레시피(text.py + 길이 상한)의 해시. 임베딩 때 적히기 전까지 콘솔이 직접 잰다."""
    src = _Path(_text.__file__).read_bytes()
    return _h(src + f"|{MAX_EMBED_CHARS}|{_text.SECTION_CHARS}".encode())


def _one(cur, sql: str, params: dict | None = None) -> dict:
    cur.execute(sql, params or {})
    return cur.fetchone() or {}


def _iso(v) -> str | None:
    return v.isoformat() if v is not None else None


def _rate(a, b, nd: int = 4):
    return round(a / b, nd) if b else None


def cycle_id(cur) -> str | None:
    """회차 id = job_similar 의 마지막 계산 시각. 같은 회차를 손으로 다시 기록해도 같은 id 다."""
    r = _one(cur, "SELECT max(computed_at) t FROM job_similar")
    return _iso(r.get("t"))


# ── 1. 파이프라인·신선도 ─────────────────────────────────────────────
def pipeline(cur) -> dict:
    out = {}
    for kind in ("job", "post"):
        e = _one(cur, f"SELECT count(*) n, max(embedded_at) last, "
                      f"count(DISTINCT model) models FROM {kind}_embedding")
        p = _one(cur, f"SELECT count(*) n FROM {kind}_embed_pending")
        s = _one(cur, f"SELECT count(*) n, count(DISTINCT {kind}_id) src, max(computed_at) last, "
                      f"extract(epoch FROM now() - max(computed_at)) age FROM {kind}_similar")
        out[kind] = {
            "embedded": e["n"], "embed_pending": p["n"], "embedded_at": _iso(e["last"]),
            "models": e["models"], "pairs": s["n"], "sources": s["src"], "computed_at": _iso(s["last"]),
            "computed_age_h": round(float(s["age"]) / 3600, 2) if s.get("age") is not None else None,
        }
    return out


def coverage(cur) -> dict:
    """채움. 모집단 = 모집중 ∩ 임베딩됨(H3). 화면 채움 = 지금 마감된 대상과 뷰어 거름
    (같은 제목 + 같은 plain 회사, JobDetail.tsx:70)을 뺀 뒤에도 5개가 남는 출발 공고."""
    r = _one(cur, f"""
        WITH src AS (
            SELECT a.job_id FROM job_state a JOIN job_embedding e ON e.job_id = a.job_id
             WHERE a.status = 'active'),
        per AS (SELECT job_id, count(*) n FROM job_similar GROUP BY job_id),
        live AS (
            SELECT s.job_id, count(*) n
              FROM job_similar s
              JOIN job_state t ON t.job_id = s.similar_id AND t.status = 'active'
              JOIN job a ON a.id = s.job_id JOIN job b ON b.id = s.similar_id
              JOIN company ca ON ca.id = a.company_id JOIN company cb ON cb.id = b.company_id
             WHERE NOT (a.title = b.title AND {_PLAIN_SQL.format(c="ca")} = {_PLAIN_SQL.format(c="cb")})
             GROUP BY s.job_id)
        SELECT (SELECT count(*) FROM job_state WHERE status = 'active')          AS active,
               count(*)                                                          AS eligible,
               count(*) FILTER (WHERE per.n >= %(k)s)                            AS full,
               count(*) FILTER (WHERE per.n BETWEEN 1 AND %(k)s - 1)             AS partial,
               count(*) FILTER (WHERE COALESCE(per.n, 0) = 0)                    AS no_candidate,
               count(*) FILTER (WHERE live.n >= %(k)s)                           AS shown_full
          FROM src LEFT JOIN per ON per.job_id = src.job_id
                   LEFT JOIN live ON live.job_id = src.job_id
    """, {"k": TOP_K})
    r = dict(r)
    r["not_embedded"] = r["active"] - r["eligible"]
    r["stored_fill"] = _rate(r["full"], r["eligible"])
    r["shown_fill"] = _rate(r["shown_full"], r["eligible"])
    r["basis"] = "모집중 ∩ 임베딩됨"
    return r


def scores(cur) -> dict:
    cur.execute("""
        SELECT rank, count(*) n, avg(score) mean,
               percentile_cont(0.1) WITHIN GROUP (ORDER BY score) p10,
               percentile_cont(0.5) WITHIN GROUP (ORDER BY score) p50,
               percentile_cont(0.9) WITHIN GROUP (ORDER BY score) p90
          FROM job_similar GROUP BY rank ORDER BY rank
    """)
    by_rank = [{k: (round(float(v), 4) if k not in ("rank", "n") else v) for k, v in r.items()}
               for r in cur.fetchall()]
    cur.execute("SELECT floor(score / %(s)s) b, count(*) n FROM job_similar GROUP BY b ORDER BY b",
                {"s": HIST_STEP})
    hist = [{"lo": round(float(r["b"]) * HIST_STEP, 3), "n": r["n"]} for r in cur.fetchall()]
    hi = sum(h["n"] for h in hist if h["lo"] >= 0.9 - 1e-9)
    return {"by_rank": by_rank, "hist": hist, "step": HIST_STEP, "ge_090": hi,
            "top1_p50": next((r["p50"] for r in by_rank if r["rank"] == 1), None)}


def rules(cur) -> dict:
    """규칙·결함 — 세 무리로 가른다(H4).
    invariants : 추천기 규칙이 지켜졌나. 0 이어야 한다.
    detectors  : 추천기 규칙이 아닌 감지기. 표기만 다른 같은 회사(회사 쌍으로 센다), job_dup 사본.
    freshness  : 계산 뒤에 생긴 낡음(마감). 규칙 버그가 아니다."""
    r = _one(cur, f"""
        WITH {_GRP_CTE},
        pairs AS (
            SELECT s.job_id, s.similar_id, s.score, ga.grp ga, gb.grp gb, sa.status st_a, sb.status st_b,
                   a.company_id ca, b.company_id cb
              FROM job_similar s
              JOIN job a ON a.id = s.job_id   JOIN grp ga ON ga.company_id = a.company_id
              JOIN job b ON b.id = s.similar_id JOIN grp gb ON gb.company_id = b.company_id
              JOIN job_state sa ON sa.job_id = s.job_id
              JOIN job_state sb ON sb.job_id = s.similar_id
        ),
        cap AS (SELECT job_id, gb, count(*) n FROM pairs GROUP BY job_id, gb),
        sn AS (
            SELECT p.ca, p.cb FROM pairs p
              JOIN company ca ON ca.id = p.ca JOIN company cb ON cb.id = p.cb
             WHERE p.ca <> p.cb AND {_NAME_SQL.format(c="ca")} = {_NAME_SQL.format(c="cb")})
        SELECT
          (SELECT count(*) FROM pairs)                                         AS pairs,
          (SELECT count(*) FROM pairs WHERE ga = gb)                           AS same_group,
          (SELECT count(*) FROM cap WHERE n > %(cap)s)                         AS over_company_cap,
          (SELECT count(*) FROM pairs WHERE score < %(lo)s OR score >= %(hi)s) AS out_of_band,
          (SELECT count(*) FROM sn)                                            AS same_name_pairs,
          (SELECT count(DISTINCT (least(ca, cb), greatest(ca, cb))) FROM sn)   AS same_name_companies,
          (SELECT count(*) FROM pairs WHERE st_b <> 'active')                  AS closed_target,
          (SELECT count(*) FROM pairs WHERE st_a <> 'active')                  AS closed_source
    """, {**_grp_params(), "cap": MAX_PER_COMPANY, "lo": MIN_SCORE, "hi": DUP_SCORE})
    d = _one(cur, """
        SELECT count(*) FILTER (WHERE dt.job_id IS NOT NULL)                                   AS target_copy,
               count(*) FILTER (WHERE COALESCE(da.canonical_id, s.job_id)
                                    = COALESCE(dt.canonical_id, s.similar_id))                 AS same_posting,
               count(*) FILTER (WHERE dt.job_id IS NOT NULL OR COALESCE(da.canonical_id, s.job_id)
                                    = COALESCE(dt.canonical_id, s.similar_id))                 AS any
          FROM job_similar s
          LEFT JOIN mv_job_dup da ON da.job_id = s.job_id
          LEFT JOIN mv_job_dup dt ON dt.job_id = s.similar_id
    """)
    pairs = r["pairs"] or 0
    return {
        "invariants": {"same_group": r["same_group"], "over_company_cap": r["over_company_cap"],
                       "out_of_band": r["out_of_band"]},
        "detectors": {"same_name_pairs": r["same_name_pairs"], "same_name_companies": r["same_name_companies"],
                      "job_dup_pairs": d.get("any") or 0, "job_dup_target_copy": d.get("target_copy") or 0,
                      "job_dup_same_posting": d.get("same_posting") or 0},
        "freshness": {"closed_target": r["closed_target"], "closed_source": r["closed_source"],
                      "closed_target_rate": _rate(r["closed_target"], pairs)},
    }


def detector_companies(limit: int = 200) -> list[dict]:
    """표기만 다른 같은 회사로 감지된 회사 쌍 — 사람이 같음/다름을 답하는 목록(규칙·결함 탭)."""
    with store_conn.cursor(autocommit=True) as cur:
        cur.execute(f"""
            WITH sn AS (
                SELECT least(a.company_id, b.company_id) c1, greatest(a.company_id, b.company_id) c2,
                       s.job_id, s.similar_id, s.score
                  FROM job_similar s JOIN job a ON a.id = s.job_id JOIN job b ON b.id = s.similar_id
                  JOIN company ca ON ca.id = a.company_id JOIN company cb ON cb.id = b.company_id
                 WHERE a.company_id <> b.company_id
                   AND {_NAME_SQL.format(c="ca")} = {_NAME_SQL.format(c="cb")})
            SELECT sn.c1, sn.c2, k1.display_name n1, k2.display_name n2, count(*) pairs,
                   (array_agg(ja.site::text || '-' || ja.pid ORDER BY sn.score DESC))[1] ex_src,
                   (array_agg(jb.site::text || '-' || jb.pid ORDER BY sn.score DESC))[1] ex_rec,
                   max(sn.score) top
              FROM sn JOIN company k1 ON k1.id = sn.c1 JOIN company k2 ON k2.id = sn.c2
              JOIN job ja ON ja.id = sn.job_id JOIN job jb ON jb.id = sn.similar_id
             GROUP BY sn.c1, sn.c2, k1.display_name, k2.display_name
             ORDER BY pairs DESC, sn.c1 LIMIT %(n)s
        """, {"n": limit})
        rows = [dict(r, top=round(float(r["top"]), 3)) for r in cur.fetchall()]
    answers = {}
    for x in read_labels():
        if x.get("task") == "company_identity":
            answers[(x.get("company_a"), x.get("company_b"))] = x
    for r in rows:
        a = answers.get((r["c1"], r["c2"]))
        r["answer"] = a.get("answer") if a else None
        r["answered_by"] = a.get("judge") if a else None
    return rows


def concentration(cur) -> dict:
    """쏠림. 대상 = 모집중 ∩ 임베딩됨, **추천 0회 공고 포함**(H3)."""
    r = _one(cur, """
        WITH t AS (SELECT a.job_id FROM job_state a JOIN job_embedding e ON e.job_id = a.job_id
                    WHERE a.status = 'active'),
        h AS (SELECT similar_id id, count(*) n FROM job_similar GROUP BY similar_id),
        x AS (SELECT t.job_id, COALESCE(h.n, 0) n FROM t LEFT JOIN h ON h.id = t.job_id),
        r AS (SELECT n, row_number() OVER (ORDER BY n) i, count(*) OVER () c, sum(n) OVER () s FROM x)
        SELECT max(c) targets, count(*) FILTER (WHERE n > 0) hit, max(n) max_hits,
               CASE WHEN max(s) > 0 THEN 2 * sum(i * n)::float / (max(c) * max(s)) - (max(c) + 1.0) / max(c) END gini,
               percentile_cont(0.5) WITHIN GROUP (ORDER BY n) p50,
               percentile_cont(0.99) WITHIN GROUP (ORDER BY n) p99,
               count(*) FILTER (WHERE n = 0) zero, count(*) FILTER (WHERE n = 1) one,
               count(*) FILTER (WHERE n BETWEEN 2 AND 5) b2_5, count(*) FILTER (WHERE n BETWEEN 6 AND 10) b6_10,
               count(*) FILTER (WHERE n BETWEEN 11 AND 20) b11_20, count(*) FILTER (WHERE n BETWEEN 21 AND 50) b21_50,
               count(*) FILTER (WHERE n > 50) b51
          FROM r
    """)
    out = {"targets": r["targets"], "hit": r["hit"], "max_hits": r["max_hits"],
           "gini": round(float(r["gini"]), 4) if r.get("gini") is not None else None,
           "coverage": _rate(r["hit"], r["targets"]), "p50": r["p50"], "p99": r["p99"],
           "dist": [{"lab": "0회", "n": r["zero"]}, {"lab": "1회", "n": r["one"]}, {"lab": "2~5", "n": r["b2_5"]},
                    {"lab": "6~10", "n": r["b6_10"]}, {"lab": "11~20", "n": r["b11_20"]},
                    {"lab": "21~50", "n": r["b21_50"]}, {"lab": "51회 이상", "n": r["b51"]}]}
    cur.execute("""
        WITH tot AS (SELECT count(*) n FROM job_similar),
        h AS (SELECT similar_id, count(*) n FROM job_similar GROUP BY similar_id ORDER BY n DESC
               LIMIT GREATEST(1, (SELECT count(*) FROM job_state WHERE status = 'active') / 100))
        SELECT sum(h.n)::float / NULLIF((SELECT n FROM tot), 0) share FROM h
    """)
    s = cur.fetchone()
    out["top1pct_share"] = round(float(s["share"]), 4) if s and s["share"] is not None else None
    cur.execute("""
        SELECT s.similar_id id, j.site::text || '-' || j.pid AS key, j.title, c.display_name company,
               count(*) hits, avg(s.score) score
          FROM job_similar s JOIN job j ON j.id = s.similar_id JOIN company c ON c.id = j.company_id
         GROUP BY s.similar_id, j.site, j.pid, j.title, c.display_name ORDER BY hits DESC LIMIT 10
    """)
    out["hubs"] = [dict(x, score=round(float(x["score"]), 3)) for x in cur.fetchall()]
    cur.execute("""
        SELECT c.display_name company, count(*) n
          FROM job_similar s JOIN job j ON j.id = s.similar_id JOIN company c ON c.id = j.company_id
         GROUP BY c.display_name ORDER BY n DESC LIMIT 10
    """)
    out["top_companies"] = [dict(x) for x in cur.fetchall()]
    return out


def role_match(cur) -> dict:
    """직군이 하나라도 겹치는 추천의 비율 + 무작위 쌍 기준선(lift, H9). 기준선은 시드 고정 2,000쌍."""
    r = dict(_one(cur, """
        SELECT count(*) FILTER (WHERE fa.roles && fb.roles)              AS hit,
               count(*) FILTER (WHERE cardinality(fa.roles) > 0
                                  AND cardinality(fb.roles) > 0)        AS known,
               (SELECT count(*) FROM job_similar)                      AS total
          FROM job_similar s
          JOIN job_facet fa ON fa.job_id = s.job_id
          JOIN job_facet fb ON fb.job_id = s.similar_id
    """))
    r["rate"] = _rate(r["hit"], r["known"])
    r["missing_facet"] = r["total"] - r["known"]
    try:
        cur.execute("SELECT setseed(0.42)")
        b = _one(cur, """
            WITH p AS (SELECT f.roles FROM job_facet f JOIN job_state s ON s.job_id = f.job_id
                        WHERE s.status = 'active' AND cardinality(f.roles) > 0 ORDER BY f.job_id),
            a AS (SELECT roles, row_number() OVER (ORDER BY random()) i FROM p),
            b AS (SELECT roles, row_number() OVER (ORDER BY random()) i FROM p)
            SELECT avg((a.roles && b.roles)::int)::float base, count(*) n
              FROM a JOIN b ON a.i = b.i WHERE a.i <= 2000
        """)
        r["baseline"] = round(float(b["base"]), 4) if b.get("base") is not None else None
        r["baseline_n"] = b.get("n")
    except Exception:                                        # noqa: BLE001
        r["baseline"] = None
    r["lift"] = round(r["rate"] / r["baseline"], 2) if r.get("rate") and r.get("baseline") else None
    if r["lift"] is None:
        r["note"] = "기준선 미측정"
    return r


# ── 3. 온라인 ──────────────────────────────────────────────────────────
def online(cur, days: int = ONLINE_DAYS) -> dict:
    """노출 이벤트(similar_list_shown)가 아직 없다 → 클릭률(CTR)은 계산 불가(H2).
    지금 셀 수 있는 것은 '상세 조회당 추천 클릭(하한)' — 화면에 추천이 안 떴던 조회까지 분모에 들어가 낮게 나온다."""
    r = dict(_one(cur, """
        WITH ev AS (SELECT * FROM engagement_event WHERE at > now() - make_interval(days => %(d)s)),
        views AS (SELECT count(*) n FROM ev JOIN job j ON j.url = ev.item WHERE ev.kind = 'view'),
        clicks AS (
            SELECT s.rank FROM ev
              JOIN job a ON a.url = ev.source
              JOIN job b ON b.url = ev.item
              LEFT JOIN job_similar s ON s.job_id = a.id AND s.similar_id = b.id
             WHERE ev.kind = 'click'
        )
        SELECT (SELECT n FROM views) views,
               (SELECT count(*) FROM clicks) clicks,
               (SELECT count(*) FROM clicks WHERE rank IS NULL) clicks_unranked,
               (SELECT count(DISTINCT sid) FROM ev) sessions
    """, {"d": days}), days=days)
    r["ctr"] = None
    r["ctr_reason"] = "노출 이벤트 없음 — similar_list_shown 이 생기면 계산"
    r["detail_click_lb"] = _rate(r["clicks"], r["views"])
    r["detail_click_lb_label"] = "상세 조회당 추천 클릭 (하한)"
    return r


# ── 4. 사람 판정 (append-only, v2) ─────────────────────────────────────
def _norm_label(x: dict) -> dict | None:
    if "schema" in x and x.get("schema") == 2:
        return x
    if "job_id" in x and "similar_id" in x:                # v1 줄 — 지우지 않고 읽는다
        return {"schema": 1, "task": "pair", "kind": "grade", "source_job": x["job_id"],
                "cand_job": x["similar_id"], "judge": "legacy" if not x.get("reviewer") else f"legacy:{x['reviewer']}",
                "pass": "first", "grade": None, "legacy_verdict": x.get("verdict"), "flags": [],
                "score_at_cycle": x.get("score"), "rank_at_cycle": x.get("rank"), "model": x.get("model"),
                "recipe_hash": None, "judged_at": x.get("at"), "note": x.get("note", "")}
    return None


def read_labels() -> list[dict]:
    """모든 줄을 그대로 돌려준다(덮어쓰지 않는다, H5). 같은 쌍의 두 판정자는 둘 다 남는다."""
    if not LABELS.exists():
        return []
    out = []
    for line in LABELS.read_text(encoding="utf-8").splitlines():
        try:
            x = _norm_label(json.loads(line))
        except ValueError:
            continue
        if x:
            out.append(x)
    return out


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def _append(rec: dict) -> dict:
    RECSYS_DIR.mkdir(parents=True, exist_ok=True)
    with LABELS.open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return rec


def _pair_context(source: int, cand: int) -> dict:
    with store_conn.cursor(autocommit=True) as cur:
        cur.execute("SELECT id, content_hash FROM job WHERE id IN (%s, %s)", (source, cand))
        hashes = {r["id"]: r["content_hash"] for r in cur.fetchall()}
        if source not in hashes or cand not in hashes:
            raise ValueError("없는 공고")
        cur.execute("SELECT rank, score FROM job_similar WHERE job_id = %s AND similar_id = %s", (source, cand))
        s = cur.fetchone()
        cid = cycle_id(cur)
    return {"cycle_id": cid, "content_hash": [hashes[source], hashes[cand]],
            "rank_at_cycle": s["rank"] if s else None,
            "score_at_cycle": round(float(s["score"]), 4) if s else None}


def add_label(body: dict) -> dict:
    """판정 한 줄을 더한다. 서버가 회차·설정·레시피·내용 해시·점수를 채운다 — 화면은 점수를 몰라도 된다."""
    judge = str(body.get("judge") or "").strip()[:40]
    if not judge:
        raise ValueError("판정자(judge)가 필요하다")
    task = body.get("task") or "pair"
    if task not in TASKS:
        raise ValueError(f"task 는 {TASKS} 중 하나")
    base = {"schema": 2, "task": task, "judge": f"human:{judge}", "judged_at": _now(),
            "guideline_version": GUIDELINE_VERSION, "model": EMBED_MODEL,
            "config_hash": config_hash(), "recipe_hash": recipe_hash(), "note": str(body.get("note") or "")[:300]}
    if task == "company_identity":
        a, b = sorted((int(body["company_a"]), int(body["company_b"])))
        ans = body.get("answer")
        if ans not in IDENTITY:
            raise ValueError(f"answer 는 {IDENTITY} 중 하나")
        return _append({**base, "company_a": a, "company_b": b, "answer": ans})
    src, cand = int(body["source_job"]), int(body["cand_job"])
    kind = body.get("kind") or "grade"
    ctx = _pair_context(src, cand)
    rec = {**base, **ctx, "source_job": src, "cand_job": cand, "kind": kind,
           "set_version": body.get("set_version"), "shown_order": body.get("shown_order"),
           "snapshot_at": _now()}
    if kind == "reason":
        code = body.get("reason_code")
        if code not in REASONS:
            raise ValueError(f"reason_code 는 {tuple(REASONS)} 중 하나")
        if code == "other" and not rec["note"]:
            raise ValueError("기타는 메모가 필요하다")
        rec["reason_code"] = code
        return _append(rec)
    p = body.get("pass") or "first"
    if p not in PASSES:
        raise ValueError(f"pass 는 {PASSES} 중 하나")
    flags = [f for f in (body.get("flags") or []) if f in FLAGS]
    if body.get("cannot_judge"):
        rec.update(grade=None, cannot_judge=True, cannot_reason=str(body.get("cannot_reason") or "")[:120])
    else:
        g = body.get("grade")
        if g not in GRADES and str(g) not in {str(k) for k in GRADES}:
            raise ValueError("grade 는 0~3 또는 cannot_judge")
        rec.update(grade=int(g), cannot_judge=False)
    rec.update({"pass": p, "flags": flags})
    return _append(rec)


def _first_grades(labels: list[dict], current_only: bool = True) -> dict:
    """(source, cand) → 첫 판정(블라인드) 줄. 현재 모델·레시피 것만(H5)."""
    rh = recipe_hash()
    out: dict[tuple, dict] = {}
    for x in labels:
        if x.get("task") != "pair" or x.get("kind", "grade") != "grade" or x.get("pass") != "first":
            continue
        if current_only and (x.get("model") != EMBED_MODEL or x.get("recipe_hash") != rh):
            continue
        out.setdefault((x["source_job"], x["cand_job"]), x)
    return out


def _bootstrap(vals: list[float], reps: int = 1000) -> list[float] | None:
    if len(vals) < 2:
        return None
    rnd = random.Random(7)
    means = sorted(sum(rnd.choice(vals) for _ in vals) / len(vals) for _ in range(reps))
    return [round(means[int(reps * 0.025)], 3), round(means[int(reps * 0.975) - 1], 3)]


def labels_summary() -> dict:
    labels = read_labels()
    st = load_set()
    first = _first_grades(labels)
    rh = recipe_hash()
    other = sum(1 for x in labels if x.get("task") == "pair" and x.get("kind", "grade") == "grade"
                and (x.get("model") != EMBED_MODEL or x.get("recipe_hash") != rh))
    per_source = []
    if st:
        for s in st["sources"]:
            cands = [c["cand_job"] for c in s["cands"]]
            got = [first.get((s["source_job"], c)) for c in cands]
            done = sum(1 for g in got if g)
            graded = [g for g in got if g and not g.get("cannot_judge")]
            full = done == len(cands) and len(cands) > 0
            prec = (sum(1 for g in graded if (g.get("grade") or 0) >= 2) / len(graded)) if (full and graded) else None
            per_source.append({"source_job": s["source_job"], "key": s.get("key"), "band": s["band"],
                               "main": s["main"], "held_out": s.get("held_out", False),
                               "done": done, "n": len(cands), "full": full,
                               "precision": round(prec, 4) if prec is not None else None})
    main = [p for p in per_source if p["main"]]
    by_band = []
    for key, lab, _, _ in BANDS:
        ps = [p["precision"] for p in main if p["band"] == key and p["precision"] is not None]
        by_band.append({"band": key, "label": lab, "sources": sum(1 for p in main if p["band"] == key),
                        "full": len(ps), "precision": round(sum(ps) / len(ps), 4) if ps else None,
                        "ci": _bootstrap(ps)})
    headline = None
    if st and all(b["full"] >= HEADLINE_MIN_PER_BAND for b in by_band):
        w = st.get("band_weights") or {}
        headline = round(sum(w.get(b["band"], 0) * (b["precision"] or 0) for b in by_band), 4)
    # 엇갈린 쌍: 점수 높은데 판정 ≤ 1, 점수 낮은데 판정 3 — 판정 뒤에만 보인다.
    disagree = [{"source_job": k[0], "cand_job": k[1], "grade": v.get("grade"), "score": v.get("score_at_cycle"),
                 "judge": v.get("judge")}
                for k, v in first.items() if v.get("score_at_cycle") is not None and v.get("grade") is not None
                and ((v["score_at_cycle"] >= 0.85 and v["grade"] <= 1) or (v["score_at_cycle"] < 0.65 and v["grade"] == 3))]
    pairs_done = sum(p["done"] for p in main)
    return {
        "lines": len(labels), "judges": sorted({x.get("judge") or "-" for x in labels}),
        "first_pass": len(first), "other_recipe": other,
        "revised": sum(1 for x in labels if x.get("pass") == "revise"),
        "set_version": st.get("set_version") if st else None,
        "main_sources": len(main), "main_full": sum(1 for p in main if p["full"]),
        "main_pairs": sum(p["n"] for p in main), "main_pairs_done": pairs_done,
        "by_band": by_band, "headline": headline, "per_source": per_source,
        "disagree": disagree, "preliminary": True,
        "precision_note": "출발 공고별 상위 5개 중 판정 2 이상 비율 — 판정을 다 마친 출발 공고만, 다시 판정 전이라 '예비'",
    }


# ── 고정 판정 세트(시드 · set_version · 1/3 보류) ─────────────────────
def _set_path(version: str = SET_VERSION) -> _Path:
    return SETS_DIR / f"{version}.json"


def load_set(version: str = SET_VERSION) -> dict | None:
    p = _set_path(version)
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except ValueError:
        return None


def build_set(seed: int = SET_SEED, version: str = SET_VERSION) -> dict:
    """한 번 만들면 그대로 둔다(고정). 1위 점수 구간별 10개 = 본 세트 30, 감지기에 걸린 출발 공고 5개 = 보고용.
    본 세트의 1/3 은 보류(held_out) — 나중에 조정이 세트에 과적합됐는지 볼 몫이다."""
    existing = load_set(version)
    if existing:
        return existing
    with store_conn.cursor(autocommit=True) as cur:
        cur.execute(f"""
            WITH src AS (
                SELECT s.job_id FROM job_similar s JOIN job_state a ON a.job_id = s.job_id AND a.status = 'active'
                 GROUP BY s.job_id HAVING count(*) >= %(k)s)
            SELECT s.job_id, j.site::text || '-' || j.pid AS key,
                   max(s.score) FILTER (WHERE s.rank = 1) top1,
                   bool_or(ca.id <> cb.id AND {_NAME_SQL.format(c="ca")} = {_NAME_SQL.format(c="cb")}) det
              FROM job_similar s JOIN src ON src.job_id = s.job_id
              JOIN job j ON j.id = s.job_id JOIN job b ON b.id = s.similar_id
              JOIN company ca ON ca.id = j.company_id JOIN company cb ON cb.id = b.company_id
             GROUP BY s.job_id, j.site, j.pid ORDER BY s.job_id
        """, {"k": TOP_K})
        rows = cur.fetchall()
        rnd = random.Random(seed)
        picked: list[dict] = []
        weights = {}
        for key, _, lo, hi in BANDS:
            pool = [r for r in rows if lo <= float(r["top1"]) < hi and not r["det"]]
            weights[key] = round(len([r for r in rows if lo <= float(r["top1"]) < hi]) / max(len(rows), 1), 4)
            chosen = rnd.sample(pool, min(MAIN_PER_BAND, len(pool)))
            n_hold = round(len(chosen) / 3)
            for i, r in enumerate(chosen):
                picked.append({"source_job": r["job_id"], "key": r["key"], "band": key, "main": True,
                               "held_out": i < n_hold})
        det = [r for r in rows if r["det"]]
        for r in rnd.sample(det, min(REPORT_N, len(det))):
            band = next(k for k, _, lo, hi in BANDS if lo <= float(r["top1"]) < hi)
            picked.append({"source_job": r["job_id"], "key": r["key"], "band": band, "main": False,
                           "held_out": False, "stratum": "detector"})
        for p in picked:
            cur.execute("SELECT similar_id, rank, score FROM job_similar WHERE job_id = %s ORDER BY rank",
                        (p["source_job"],))
            cands = [{"cand_job": c["similar_id"], "rank": c["rank"], "score": round(float(c["score"]), 4)}
                     for c in cur.fetchall()]
            order = list(range(len(cands)))
            rnd.shuffle(order)
            p["cands"] = [cands[i] for i in order]          # 화면에 보일 순서(무작위, 고정)
        cid = cycle_id(cur)
    main = [p for p in picked if p["main"]]
    rnd.shuffle(main)
    out = {"set_version": version, "seed": seed, "created_at": _now(), "cycle_id": cid,
           "model": EMBED_MODEL, "config_hash": config_hash(), "recipe_hash": recipe_hash(),
           "bands": [{"band": k, "label": lab, "lo": lo, "hi": hi} for k, lab, lo, hi in BANDS],
           "band_weights": weights, "sources": main + [p for p in picked if not p["main"]]}
    SETS_DIR.mkdir(parents=True, exist_ok=True)
    _set_path(version).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    return out


_ORIG_SQL = """
    SELECT j.id, j.site::text || '-' || j.pid AS key, j.url, j.title, c.display_name company, c.id company_id,
           j.career_text career, j.location_text location, j.deadline_on, st.status,
           j.main_tasks, j.qualifications, j.preferences, j.content_hash,
           COALESCE(array_agg(t.name ORDER BY t.name) FILTER (WHERE t.id IS NOT NULL), '{}') AS tech_stack
      FROM job j JOIN company c ON c.id = j.company_id JOIN job_state st ON st.job_id = j.id
      LEFT JOIN job_tech jt ON jt.job_id = j.id
      LEFT JOIN tech t ON t.id = jt.tech_id AND NOT t.is_noise
     WHERE j.id = ANY(%s)
     GROUP BY j.id, c.display_name, c.id, st.status
"""


def original_fields(ids: list[int]) -> dict[int, dict]:
    with store_conn.cursor(autocommit=True) as cur:
        cur.execute(_ORIG_SQL, (list(ids),))
        rows = cur.fetchall()
    out = {}
    for r in rows:
        r = dict(r, tech_stack=list(r["tech_stack"] or []), deadline_on=_iso(r["deadline_on"]))
        out[r["id"]] = r
    return out


def rating_next(judge: str, skip: str = "") -> dict:
    """다음에 판정할 (출발, 후보). **점수·순위·감지기·남의 판정은 싣지 않는다**(H6) — 1단계는 블라인드다."""
    st = build_set()
    judge_id = f"human:{judge.strip()}" if judge.strip() else None
    mine = {(x["source_job"], x["cand_job"]) for x in read_labels()
            if judge_id and x.get("judge") == judge_id and x.get("task") == "pair"
            and x.get("kind", "grade") == "grade" and x.get("pass") == "first"}
    skipped = {s for s in skip.split(",") if s}
    main = [s for s in st["sources"] if s["main"]]
    total_pairs = sum(len(s["cands"]) for s in main)
    done_pairs = sum(1 for s in main for c in s["cands"] if (s["source_job"], c["cand_job"]) in mine)
    for si, s in enumerate(st["sources"]):
        for ci, c in enumerate(s["cands"]):
            k = (s["source_job"], c["cand_job"])
            if k in mine or f"{k[0]}:{k[1]}" in skipped:
                continue
            f = original_fields([s["source_job"], c["cand_job"]])
            a, b = f.get(s["source_job"]), f.get(c["cand_job"])
            if not a or not b:
                continue
            return {"done": False, "set_version": st["set_version"], "source_job": s["source_job"],
                    "cand_job": c["cand_job"], "shown_order": ci + 1, "n_cands": len(s["cands"]),
                    "source_index": si + 1, "n_sources": len(main), "main": s["main"],
                    "pairs_done": done_pairs, "pairs_total": total_pairs,
                    "a": _blind(a), "b": _blind(b)}
    return {"done": True, "set_version": st["set_version"], "pairs_done": done_pairs, "pairs_total": total_pairs,
            "n_sources": len(main)}


def _blind(r: dict) -> dict:
    return {k: r.get(k) for k in ("key", "url", "title", "company", "career", "location", "status",
                                  "deadline_on", "tech_stack", "main_tasks")}


# ── 공고 한 건: 저장된 추천 + 후보 100개를 SQL 순서로 다시 걸러 본다 ───
_JOB_CARD = """
    SELECT j.id, j.site::text || '-' || j.pid AS key, j.url, j.title, c.display_name company, c.id company_id,
           j.career_text career, st.status,
           COALESCE(f.roles, '{}') roles, COALESCE(f.stacks, '{}') stacks
      FROM job j JOIN company c ON c.id = j.company_id
      JOIN job_state st ON st.job_id = j.id
      LEFT JOIN job_facet f ON f.job_id = j.id
"""


def _card(r: dict) -> dict:
    return dict(r, roles=list(r["roles"] or []), stacks=list(r["stacks"] or [])[:8])


def find_job(q: str) -> int | None:
    q = (q or "").strip()
    if not q:
        return None
    with store_conn.cursor(autocommit=True) as cur:
        if q.isdigit():
            cur.execute("SELECT id FROM job WHERE id = %s", (int(q),))
        elif "-" in q and " " not in q and not q.startswith("http"):     # site-pid (뷰어 주소)
            site, _, pid = q.partition("-")
            cur.execute("SELECT id FROM job WHERE site::text = %s AND pid = %s", (site, pid))
        else:
            cur.execute("SELECT id FROM job WHERE url = %s", (q,))
        r = cur.fetchone()
    return r["id"] if r else None


def _dup_map(cur, ids: list[int]) -> dict[int, int]:
    cur.execute("SELECT job_id, canonical_id FROM mv_job_dup WHERE job_id = ANY(%s)", (ids,))
    return {r["job_id"]: r["canonical_id"] for r in cur.fetchall()}


def _detectors(src: dict, r: dict, dup: dict[int, int]) -> list[str]:
    out = []
    if r["company_id"] != src["company_id"] and _loose_name(r["company"]) == _loose_name(src["company"]):
        out.append("같은 회사(표기만 다름)")
    if dup.get(src["id"], src["id"]) == dup.get(r["id"], r["id"]):
        out.append("같은 공고 사본(job_dup)")
    elif r["id"] in dup:
        out.append("사본 공고(job_dup)")
    return out


def inspect(job_id: int, neighbors: bool = True, k: int | None = None) -> dict:
    """공고 한 건: 굳혀 둔 추천 + 날것의 후보(similar.py 와 같은 HNSW top-100)를 **SQL 과 같은 순서**로 다시 거른다(H1):
    마감 → 점수 띠 → 같은 계열 → 회사 상한 → TOP_K. 감지기(표기만 다른 같은 회사, job_dup)는 규칙과 따로 단다."""
    k = k or sim.CANDIDATES
    with store_conn.cursor(autocommit=True) as cur:
        cur.execute(_JOB_CARD + " WHERE j.id = %s", (job_id,))
        src = cur.fetchone()
        if not src:
            return {"error": "없는 공고"}
        cur.execute(_JOB_CARD.replace("SELECT j.id", "SELECT s.rank, s.score, s.computed_at, j.id")
                    + " JOIN job_similar s ON s.similar_id = j.id WHERE s.job_id = %s ORDER BY s.rank",
                    (job_id,))
        recs = [dict(_card(r), score=round(float(r["score"]), 4), computed_at=_iso(r["computed_at"]))
                for r in cur.fetchall()]
        dup = _dup_map(cur, [job_id] + [r["id"] for r in recs])
        for r in recs:
            r["detectors"] = _detectors(src, r, dup)
            r["closed_now"] = r["status"] != "active"
        out = {"job": _card(src), "recs": recs, "cycle_id": cycle_id(cur)}
        if not neighbors:
            return out
        cur.execute(f"SET hnsw.ef_search = {sim.EF_SEARCH}")
        cur.execute(f"""
            WITH {_GRP_CTE},
            me AS (SELECT e.embedding, gj.grp FROM job_embedding e JOIN job j ON j.id = e.job_id
                     JOIN grp gj ON gj.company_id = j.company_id WHERE e.job_id = %(id)s),
            nn AS (
                SELECT e.job_id, 1 - (e.embedding <=> (SELECT embedding FROM me)) score
                  FROM job_embedding e WHERE e.job_id <> %(id)s
                 ORDER BY e.embedding <=> (SELECT embedding FROM me) LIMIT %(k)s
            )
            SELECT nn.score, g.grp, (g.grp = (SELECT grp FROM me)) same_group, c.*
              FROM nn JOIN ({_JOB_CARD}) c ON c.id = nn.job_id
              JOIN job j ON j.id = nn.job_id JOIN grp g ON g.company_id = j.company_id
             ORDER BY nn.score DESC
        """, {**_grp_params(), "id": job_id, "k": k})
        rows = cur.fetchall()
        dup.update(_dup_map(cur, [r["id"] for r in rows]))
    stored = {r["id"]: r["rank"] for r in recs}
    per_grp: dict[str, int] = {}
    funnel = {"pool": len(rows), "active": 0, "band": 0, "other_group": 0, "cap": 0, "top": 0}
    nb = []
    live_rank = 0
    for r in rows:
        score = float(r["score"])
        stage = None
        if r["status"] != "active":
            why, stage = "마감", "active"
        elif score < MIN_SCORE:
            why, stage = f"점수 {MIN_SCORE} 미만", "band"
        elif score >= DUP_SCORE:
            why, stage = f"중복(점수 {DUP_SCORE} 이상)", "band"
        elif r["same_group"]:
            why, stage = "같은 회사 계열", "other_group"
        else:
            per_grp[r["grp"]] = per_grp.get(r["grp"], 0) + 1      # SQL row_number 와 같은 몫만 센다
            if per_grp[r["grp"]] > MAX_PER_COMPANY:
                why, stage = f"회사 상한({MAX_PER_COMPANY}개)", "cap"
            else:
                live_rank += 1
                why = f"추천 {live_rank}위" if live_rank <= TOP_K else "순위 밖"
                stage = "top" if live_rank > TOP_K else None
        for key in ("active", "band", "other_group", "cap", "top"):
            if stage == key:
                break
            funnel[key] += 1
        nb.append(dict(_card({x: r[x] for x in ("id", "key", "url", "title", "company", "company_id", "career",
                                                 "status", "roles", "stacks")}),
                       score=round(score, 4), why=why, stored_rank=stored.get(r["id"]),
                       group_seq=per_grp.get(r["grp"]) if not r["same_group"] else None,
                       detectors=_detectors(src, r, dup)))
    funnel["top"] = min(funnel["top"], TOP_K)
    funnel["stored"] = len(recs)
    funnel["stored_outside_pool"] = sum(1 for r in recs if r["id"] not in {x["id"] for x in nb})
    out["neighbors"] = nb
    out["funnel"] = funnel
    out["note"] = ("후보는 지금 순간의 상태(마감)로 다시 거른 것이다. 저장된 추천은 마지막 계산 시각의 상태라 "
                   "그 사이 마감된 공고는 다르게 보일 수 있다.")
    return out


# ── 스냅샷 — 단계별로 돈다(콘솔이 단계마다 진행을 보여 준다) ─────────
SNAPSHOT_STEPS = (
    ("pipeline", "파이프라인"), ("coverage", "커버리지"), ("scores", "점수 분포"), ("rules", "규칙 점검"),
    ("concentration", "쏠림"), ("role_match", "직군 일치"), ("online", "클릭"), ("labels", "판정 요약"),
)


def snapshot_step(key: str, cur) -> dict:
    fn = {"pipeline": pipeline, "coverage": coverage, "scores": scores, "rules": rules,
          "concentration": concentration, "role_match": role_match, "online": online}.get(key)
    if key == "labels":
        return labels_summary()
    return fn(cur)


def snapshot(progress=None) -> dict:
    """progress(key, phase, result_or_error) — 단계 시작('start')·끝('done')마다 부른다."""
    t0 = time.time()
    snap = {"at": _now(), "config": config(), "config_hash": config_hash(), "recipe_hash": recipe_hash()}
    with store_conn.cursor(autocommit=True) as cur:
        snap["cycle_id"] = cycle_id(cur)
        for key, _ in SNAPSHOT_STEPS:
            if progress:
                progress(key, "start", None)
            try:
                snap[key] = snapshot_step(key, cur)
            except Exception as e:
                if progress:
                    progress(key, "fail", e)
                raise
            if progress:
                progress(key, "done", snap[key])
    snap["took_s"] = round(time.time() - t0, 2)
    snap["status"] = status(snap)
    return snap


def _flat(s: dict, trigger: str = "auto") -> dict:
    """추이 표에 쓸 숫자만. 허브·분포는 뺀다."""
    cov, con, rm, on, lab, ru = (s["coverage"], s["concentration"], s["role_match"], s["online"],
                                 s["labels"], s["rules"])
    return {
        "at": s["at"], "cycle_id": s.get("cycle_id"), "trigger": trigger, "model": s["config"]["model"],
        "config_hash": s.get("config_hash"), "recipe_hash": s.get("recipe_hash"), "config": s["config"],
        "pairs": s["pipeline"]["job"]["pairs"], "embed_pending": s["pipeline"]["job"]["embed_pending"],
        "active": cov["active"], "eligible": cov["eligible"], "shown_fill": cov["shown_fill"],
        "stored_fill": cov["stored_fill"], "no_candidate": cov["no_candidate"], "not_embedded": cov["not_embedded"],
        "top1_p50": s["scores"]["top1_p50"],
        "coverage": con["coverage"], "gini": con["gini"], "max_hits": con["max_hits"],
        "role_match": rm["rate"], "role_lift": rm.get("lift"),
        "detail_click_lb": on["detail_click_lb"], "clicks": on["clicks"],
        "precision": lab["headline"], "main_full": lab["main_full"], "labels": lab["lines"],
        **{f"inv_{k}": v for k, v in ru["invariants"].items()},
        **{f"det_{k}": v for k, v in ru["detectors"].items()},
        **{f"fr_{k}": v for k, v in ru["freshness"].items()},
    }


def append_history(s: dict, trigger: str = "auto") -> dict:
    row = _flat(s, trigger)
    RECSYS_DIR.mkdir(parents=True, exist_ok=True)
    with HISTORY.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
    return row


def record(trigger: str = "auto", progress=None) -> dict:
    s = snapshot(progress)
    append_history(s, trigger)
    return s


def history(limit: int = 200) -> list[dict]:
    if not HISTORY.exists():
        return []
    out = []
    for line in HISTORY.read_text(encoding="utf-8").splitlines()[-limit:]:
        try:
            x = json.loads(line)
        except ValueError:
            continue
        x.setdefault("trigger", "legacy")              # v0 줄: trigger·해시 없음 → 비교 대상 아님
        x.setdefault("cycle_id", None)
        if "gini" in x and "coverage" not in x and "catalog_coverage" in x:
            x["gini_basis"] = "0회 제외(v0)"
        out.append(x)
    return out


def previous_like(s: dict, rows: list[dict] | None = None) -> tuple[dict | None, str]:
    """같은 (모델, 설정, 레시피)의 직전 auto 기록. 없으면 이유를 돌려준다."""
    rows = rows if rows is not None else history()
    autos = [r for r in rows if r.get("trigger") == "auto" and r.get("cycle_id") and r["cycle_id"] != s.get("cycle_id")]
    if not autos:
        return None, "지난 회차 없음"
    like = [r for r in autos if r.get("model") == s["config"]["model"] and r.get("config_hash") == s.get("config_hash")
            and r.get("recipe_hash") == s.get("recipe_hash")]
    if not like:
        return None, "설정 바뀜"
    return like[-1], ""


# ── 상태 규칙(10_plan §4.2) — 영역 4개, 분모 고정 ─────────────────────
def status(s: dict) -> dict:
    cov, pipe, ru, con, lab, on = (s["coverage"], s["pipeline"]["job"], s["rules"], s["concentration"],
                                   s["labels"], s["online"])
    prev, why = previous_like(s)
    areas = {}

    def area(key, level, reason=""):
        areas[key] = {"level": level, "reason": reason}

    lv, rs = "ok", ""
    if cov["shown_fill"] is not None and cov["shown_fill"] < TH["shown_fill_red"]:
        lv, rs = "bad", "화면 채움 95% 미만"
    elif cov["active"] and pipe["embed_pending"] / cov["active"] > TH["embed_pending_red"]:
        lv, rs = "bad", "임베딩 대기 5% 넘음"
    elif pipe["computed_age_h"] is not None and pipe["computed_age_h"] > TH["computed_age_red_h"]:
        lv, rs = "bad", f"유사도 계산이 {pipe['computed_age_h']:.0f}시간 전"
    elif (ru["freshness"]["closed_target_rate"] or 0) > TH["closed_target_warn"] and (pipe["computed_age_h"] or 0) >= 1:
        lv, rs = "warn", "마감된 추천 대상 2% 넘음"
    elif prev and prev.get("shown_fill") is not None and cov["shown_fill"] is not None and \
            (cov["shown_fill"] - prev["shown_fill"]) * 100 < -TH["shown_fill_drop_warn_pp"]:
        lv, rs = "warn", "화면 채움이 지난 회차보다 1%p 넘게 줄었음"
    area("pipeline", lv, rs)

    inv = sum(ru["invariants"].values())
    det = ru["detectors"]
    if inv:
        area("rules", "bad", f"불변 규칙 위반 {inv}")
    elif det["same_name_companies"]:
        area("rules", "bad", "감지기 걸림")
    elif det["job_dup_pairs"]:
        area("rules", "warn", "job_dup 사본 추천")
    else:
        area("rules", "ok")

    lv, rs = "ok", ""
    if prev:
        if prev.get("gini") is not None and con["gini"] is not None and con["gini"] - prev["gini"] > TH["gini_rise_warn"]:
            lv, rs = "warn", "지니가 0.03 넘게 올랐음"
        elif prev.get("max_hits") and con["max_hits"] and con["max_hits"] > prev["max_hits"] * (1 + TH["max_hits_rise_warn"]):
            lv, rs = "warn", "최대 추천 횟수가 50% 넘게 늘었음"
        elif prev.get("coverage") is not None and con["coverage"] is not None and \
                (con["coverage"] - prev["coverage"]) * 100 < -TH["coverage_drop_warn_pp"]:
            lv, rs = "warn", "커버리지가 3%p 넘게 줄었음"
    area("concentration", lv, rs)

    if lab["headline"] is None:
        area("accuracy", "unknown", f"판정 {lab['main_full']}/{lab['main_sources'] or 30} 소스")
    else:
        area("accuracy", "ok")
    bad = sum(1 for a in areas.values() if a["level"] in ("bad", "warn"))
    unk = sum(1 for a in areas.values() if a["level"] == "unknown")
    if bad:
        title = f"{len(areas)}개 영역 중 {bad}곳 확인 필요" + (f" · {unk}곳 데이터 없음" if unk else "")
    elif unk:
        title = f"{len(areas) - unk}개 영역 정상 · {unk}곳 데이터 없음"
    else:
        title = f"모두 정상 — 추천 {round((cov['shown_fill'] or 0) * 100, 1)}% 채움"
    return {"areas": areas, "title": title, "prev_at": prev.get("at") if prev else None,
            "prev_cycle": prev.get("cycle_id") if prev else None, "compare": why or "같은 설정",
            "ctr_reason": on["ctr_reason"]}


def main() -> int:
    ap = argparse.ArgumentParser(description="추천 품질 지표")
    ap.add_argument("--record", action="store_true", help="var/recsys/history.jsonl 에 한 줄 더한다")
    ap.add_argument("--trigger", default="auto", choices=("auto", "manual"))
    args = ap.parse_args()
    s = record(args.trigger) if args.record else snapshot()
    print(json.dumps(_flat(s, args.trigger), ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
