"""공고 조회 SQL — 뷰어 filter.ts(applyFilter·computeFacets)를 SQL 로 옮긴 것.

필터 축(지역·직군·경력·규모·스택)은 파이프라인이 `job_facet` 에 미리 채운다
(`catch_capture/store/jobs/facets.py`). 모집 상태는 `job_state` 뷰가 읽는 순간 계산한다.
"""
from __future__ import annotations

from app.db.session import cursor, fetch_one
from app.features.jobs.mapping import JOB_SELECT

# 고를 수 있는 축과, 각 축이 "맞는다" 는 조건. 칩 건수는 **자기 축만 빼고** 센다 —
# 그래야 숫자가 "이걸 누르면 몇 건이 되는지" 를 뜻한다. 빈 배열이면 그 축은 걸지 않는다.
AXES: dict[str, str] = {
    "sites":     "(cardinality(%(sites)s::text[]) = 0 OR b.site = ANY(%(sites)s::text[]))",
    "regions":   "(cardinality(%(regions)s::text[]) = 0 OR b.region = ANY(%(regions)s::text[]))",
    "districts": "(cardinality(%(districts)s::text[]) = 0 OR b.district = ANY(%(districts)s::text[]))",
    "sizes":     "(cardinality(%(sizes)s::text[]) = 0 OR b.company_size = ANY(%(sizes)s::text[]))",
    "careers":   "(cardinality(%(careers)s::text[]) = 0 OR b.career_bucket = ANY(%(careers)s::text[]))",
    "roles":     "(cardinality(%(roles)s::text[]) = 0 OR b.roles && %(roles)s::text[])",
    "stacks":    "(b.stacks_lc @> %(stacks)s::text[])",
    "reading":   "(NOT %(reading_only)s OR b.has_reading)",
}


def _except(*skip: str) -> str:
    return " AND ".join(cond for k, cond in AXES.items() if k not in skip) or "true"


# 직무 풀이(engine/roles) — 파이프라인(store.ingest.docs)이 viewer_doc 에 옮겨 둔 roles/index.json
# ('<사이트>-<번호>' → 풀이 id)을 공고에 잇는다. 상세 화면이 읽는 풀이와 같은 사본이라 표시는 있는데
# 풀이가 없는 일이 없다. 키는 첫 '-' 에서 자른다(ats 번호엔 쌍점이 들어간다 — service.split_key 와 같은 규칙).
# 풀이가 사본 공고(다른 사이트에 같이 올라온 것)에 붙어 있으면 목록에 보이는 대표 공고에 넘긴다.
# 문서가 없거나 모양이 틀리면 0행 — '풀이만'은 빈 결과가 되고 500 은 나지 않는다.
_READING = """
    SELECT DISTINCT ON (COALESCE(d.canonical_id, j.id))
           COALESCE(d.canonical_id, j.id) AS job_id, e.value AS item
      FROM viewer_doc vd
     CROSS JOIN LATERAL jsonb_each_text(
           CASE WHEN jsonb_typeof(vd.payload->'jobs') = 'object' THEN vd.payload->'jobs' ELSE '{}'::jsonb END) e
      -- 키 쪽을 enum 으로 바꿔야 job_site_pid_uniq (site, pid) 색인을 탄다(j.site::text 로 바꾸면
      -- 색인 열이 변해서 job 전체를 훑는다). 모르는 사이트 글자는 캐스트 오류(500) 대신 NULL → 0행.
      JOIN job j ON j.site = CASE WHEN split_part(e.key, '-', 1) = ANY(enum_range(NULL::job_site)::text[])
                                  THEN split_part(e.key, '-', 1)::job_site END
                AND j.pid = substr(e.key, strpos(e.key, '-') + 1)
      LEFT JOIN mv_job_dup d ON d.job_id = j.id
     WHERE vd.kind = 'file' AND vd.key = 'roles/index.json'
     ORDER BY COALESCE(d.canonical_id, j.id), (d.job_id IS NULL) DESC
"""

# 모집단 — 모집 상태·검색어·중복 제거. 어느 축의 건수를 세든 **언제나** 걸린다.
# v_job 대신 표를 직접 조인한다: v_job 은 공고마다 기술 스택을 모아 붙이는 무거운
# 뷰라 4만 건을 칩 건수용으로 훑기엔 비싸다. 본문은 페이지에 실릴 건만 v_job 에서 읽는다.
_BASE = """
    SELECT j.id, j.site::text AS site, j.first_seen_at, s.status::text AS status,
           f.region, f.district, f.company_size, f.career_bucket, f.roles, f.stacks,
           f.stacks_lc, (rd.job_id IS NOT NULL) AS has_reading,
           CASE WHEN %(q)s = '' THEN 0
                WHEN strpos(lower(co.display_name), %(q)s) > 0 THEN 0
                WHEN strpos(lower(j.title), %(q)s) > 0 THEN 1
                ELSE 2 END AS q_rank
      FROM job j
      JOIN job_state s  ON s.job_id = j.id
      JOIN job_facet f  ON f.job_id = j.id
      JOIN company co   ON co.id = j.company_id
      LEFT JOIN mv_job_dup d ON d.job_id = j.id
      LEFT JOIN (""" + _READING + """) rd ON rd.job_id = j.id
     WHERE d.job_id IS NULL
       AND (%(closed)s = 'show' OR (%(closed)s = 'hide') = (s.status = 'active'))
       AND NOT (%(unverified_hide)s AND s.status = 'active' AND s.status_source = 'unknown')
       AND (%(sem)s OR %(q)s = '' OR f.hay LIKE %(q_like)s ESCAPE '\\')
       AND (NOT %(sem)s OR j.id = ANY(%(sem_ids)s::bigint[]))
"""

# 칩 건수 — b(_BASE) 위에서 센다. _FACETS(따로)·_LIST(페이지와 한 문장)가 같이 쓴다.
_FACET_COUNTS = f"""
    SELECT 'total' AS axis, NULL AS name, count(*) AS n FROM b WHERE {_except()}
    UNION ALL
    SELECT 'sites', site, count(*) FROM b WHERE {_except('sites')} GROUP BY site
    UNION ALL
    SELECT 'careers', career_bucket, count(*) FROM b WHERE {_except('careers')} GROUP BY career_bucket
    UNION ALL
    -- 지역을 셀 때는 시군구도 같이 뺀다 — 시군구는 지역에 딸린 축이라 '서울 강남구' 를
    -- 고른 채로 다른 시도를 세면 전부 0 이 된다.
    SELECT 'regions', region, count(*) FROM b WHERE {_except('regions', 'districts')} GROUP BY region
    UNION ALL
    SELECT 'districts', district, count(*) FROM b
     WHERE {_except('districts')} AND %(one_region)s::text IS NOT NULL
       AND b.region = %(one_region)s::text AND b.district IS NOT NULL
     GROUP BY district
    UNION ALL
    SELECT 'sizes', company_size, count(*) FROM b
     WHERE {_except('sizes')} AND company_size IS NOT NULL GROUP BY company_size
    UNION ALL
    SELECT 'roles', r, count(*) FROM b, unnest(b.roles) r WHERE {_except('roles')} GROUP BY r
    UNION ALL
    SELECT 'stacks', t, count(*) FROM b, unnest(b.stacks) t WHERE {_except('stacks')} GROUP BY t
    UNION ALL
    -- '직무 풀이만' 칩의 숫자 — 다른 조건은 다 걸고 자기만 빼서 "켜면 몇 건" 을 센다
    SELECT 'reading', NULL, count(*) FROM b WHERE {_except('reading')} AND b.has_reading
"""
_FACETS = f"\n    WITH b AS MATERIALIZED ({_BASE})" + _FACET_COUNTS

# MATERIALIZED — 맞춤순(sem_ids 1만 4천 개) + '직무 풀이만' 에서 플래너가 _READING 을 1행으로 잘못 보고
# CTE 를 펼쳐 job_state(마감 원장 14만 행)를 풀이 수만큼(779번) 다시 돌렸다: 13.6 s → 한 번만 계산.
# 순서는 array_position(행마다 배열을 처음부터 훑는다 — 1만 4천 × 1만 4천) 대신 번호표를 한 번 만들어 잇는다.
# 같은 id 가 두 번 오면 앞 순서(array_position 과 같은 규칙).
_PAGE_IDS = f"""
    WITH b AS MATERIALIZED ({_BASE}),
         o AS (SELECT u.id, min(u.ord) AS ord
                 FROM unnest(%(sem_ids)s::bigint[]) WITH ORDINALITY AS u(id, ord)
                GROUP BY u.id)
    SELECT b.id FROM b LEFT JOIN o ON o.id = b.id
     WHERE {_except()}
     ORDER BY CASE WHEN %(sem)s THEN o.ord END,
              b.q_rank, b.first_seen_at DESC, b.id DESC
     LIMIT %(limit)s OFFSET %(offset)s
"""

# 칩 건수 + 페이지 id 를 **한 문장**으로 — 예전엔 _FACETS 와 _PAGE_IDS 가 같은 _BASE(job_state·
# _READING 포함, 요청의 대부분)를 두 번 만들었다. 같은 b 를 같이 쓰면 한 번이다(약 300 → 170 ms).
# 페이지 행은 axis='page', n=공고 id, pos=순서. UNION ALL 은 순서를 약속하지 않아서 pos 로 다시 줄 세운다.
_LIST = f"""
    WITH b AS MATERIALIZED ({_BASE}),
         o AS (SELECT u.id, min(u.ord) AS ord
                 FROM unnest(%(sem_ids)s::bigint[]) WITH ORDINALITY AS u(id, ord)
                GROUP BY u.id)
    SELECT axis, name, n, NULL::bigint AS pos
      FROM ({_FACET_COUNTS}) f
    UNION ALL
    SELECT 'page', NULL, p.id, p.pos
      FROM (SELECT b.id, row_number() OVER w AS pos
              FROM b LEFT JOIN o ON o.id = b.id
             WHERE {_except()}
            WINDOW w AS (ORDER BY CASE WHEN %(sem)s THEN o.ord END,
                                  b.q_rank, b.first_seen_at DESC, b.id DESC)
             ORDER BY pos
             LIMIT %(limit)s OFFSET %(offset)s) p
"""

# 칩을 0건이어도 자리에 남겨 두는 축(지역·규모)은 "데이터에 존재하는 값" 이 따로
# 필요하다 — 모집 상태를 바꿀 때 칩이 나타났다 사라지며 자리가 흔들리지 않게.
_PRESENT = """
    SELECT count(*) AS all_total,
           array_agg(DISTINCT f.region) AS regions,
           array_agg(DISTINCT f.company_size) FILTER (WHERE f.company_size IS NOT NULL) AS sizes
      FROM job j
      JOIN job_facet f ON f.job_id = j.id
      LEFT JOIN mv_job_dup d ON d.job_id = j.id
     WHERE d.job_id IS NULL
"""


def _job_rows_sql(where: str) -> str:
    """v_job 의 Job 컬럼 + job_facet 의 화면용 값.

    v_job 에도 region·company_size 가 있어서(원본 표기·미분류) 바로 조인하면 이름이
    겹친다. v_job 쪽을 먼저 하위 쿼리로 닫고 facet 값은 f_ 접두어로 붙인다.
    """
    return ("SELECT x.*, f.roles AS f_roles, f.region AS f_region, f.district AS f_district,"
            "       f.company_size AS f_company_size"
            "  FROM (" + JOB_SELECT + ", v.id FROM v_job v WHERE " + where + ") x"
            "  LEFT JOIN job_facet f ON f.job_id = x.id")


# 페이지에 실린 공고의 풀이 — 화면이 줄마다 풀이 파일을 받지 않게 id 와 한 줄 요약을 같이 싣는다.
_PAGE_READINGS = """
    SELECT rd.job_id, rd.item, doc.payload->'tldr'->>'oneline' AS oneline
      FROM (""" + _READING + """) rd
      LEFT JOIN viewer_doc doc ON doc.kind = 'file' AND doc.key = 'roles/items/' || rd.item || '.json'
     WHERE rd.job_id = ANY(%(ids)s::bigint[])
"""


def page_readings(ids: list[int], cur=None) -> dict[int, dict]:
    """cur 를 주면 그 연결에서 읽는다 — list_page 가 연 연결을 같이 써서 요청당 연결을 하나 아낀다."""
    if not ids:
        return {}
    if cur is None:
        with cursor() as c:
            return page_readings(ids, c)
    cur.execute(_PAGE_READINGS, {"ids": ids})
    return {r["job_id"]: {"id": r["item"], "oneline": r["oneline"]} for r in cur.fetchall()}


def list_page(params: dict) -> tuple[list[dict], list[int], dict[int, dict], dict, dict[int, dict]]:
    """칩 건수 행, 페이지의 공고 id(순서대로), id → 행, 존재하는 지역·규모, id → 풀이.

    전부 한 연결에서 읽는다(연결을 새로 여는 데 Docker 너머로 15~30 ms 든다)."""
    with cursor() as cur:
        cur.execute(_LIST, params)
        out = cur.fetchall()
        facet_rows = [r for r in out if r["axis"] != "page"]
        ids = [r["n"] for r in sorted((r for r in out if r["axis"] == "page"), key=lambda r: r["pos"])]
        rows: dict[int, dict] = {}
        if ids:
            cur.execute(_job_rows_sql("v.id = ANY(%(ids)s)"), {"ids": ids})
            rows = {r["id"]: r for r in cur.fetchall()}
        cur.execute(_PRESENT)
        present = cur.fetchone()
        readings = page_readings([i for i in ids if i in rows], cur)
    return facet_rows, ids, rows, present, readings


def find_by_key(site: str, pid: str) -> dict | None:
    return fetch_one(_job_rows_sql("v.site::text = %s AND v.pid = %s"), (site, pid))


def find_key_by_url(url: str) -> dict | None:
    return fetch_one("SELECT site::text AS site, pid FROM job WHERE url = %s", (url,))


# ── 전량(파일 내보내기와 같은 모양) — agent-mcp·admin 처럼 전량을 메모리에 올리는 쪽용 ──

_ALL = JOB_SELECT + """
      FROM v_job v
     WHERE NOT EXISTS (SELECT 1 FROM job_dup d WHERE d.job_id = v.id)
     ORDER BY v.first_seen_at DESC, v.id DESC
"""

# 전량이 바뀌었는지 싸게 가늠하는 지문. 공고가 들어오거나(last_seen_at·건수) 닫히거나
# (재확인·수동 보정) 날짜가 넘어가면(마감일 경과로 상태가 바뀐다) 달라진다.
_FINGERPRINT = """
    SELECT md5(concat_ws('|', (SELECT count(*) FROM job), (SELECT max(last_seen_at) FROM job),
                         (SELECT max(gone_at) FROM job),
                         (SELECT max(checked_at) FROM job_closure_check),
                         (SELECT max(created_at) FROM job_override), current_date)) AS fp
"""


def fingerprint() -> str:
    return fetch_one(_FINGERPRINT)["fp"]


def all_rows() -> list[dict]:
    with cursor() as cur:
        cur.execute(_ALL)
        return cur.fetchall()


# ── 채용 지도 — 목록과 같은 b(_BASE)·축 조건, 화면에 찍을 몇 칸만 ──────────────────────────────
# 본문 속 근무지 도로명 주소 — '경기 안양시 동안구 흥안대로439번길 20'. 근무지 칸에 도로명이 있는 공고는 전국 모집중의 3%뿐이고
# 나머지는 대개 본문에만 주소를 적는다(사람인·잡코리아의 '근무지역' 문단) — 이것만으로 지도에 올릴 수 있는 공고가 8배 늘었다
# substring(... FROM 정규식)은 첫 번째 괄호의 일치를 돌려준다 — 전체를 괄호 하나로 감싼다(안 그러면 '경기'만 온다)
BODY_ADDR = (r"((서울|경기|인천|부산|대구|광주|대전|울산|세종|강원|충[청북남]+|전[라북남]+|경[상북남]+|제주)[가-힣]*[[:space:]]+[가-힣]+[시군구]"
             r"([[:space:]]+[가-힣]+[구군])?[[:space:]]+[가-힣0-9.·]+(로|길)[[:space:]]*[0-9]+(-[0-9]+)?)")
_MAP = f"""
    WITH b AS MATERIALIZED ({_BASE})
    SELECT j.site::text AS site, j.pid, j.title, j.location_text AS location, co.display_name AS company,
           b.region, b.district, b.company_size AS size,
           j.work_address, j.work_lat, j.work_lng, j.company_address,
           CASE WHEN j.location_text ~ '(로|길)[[:space:]]*[0-9]' THEN NULL
                ELSE substring(j.full_jd FROM %(body_addr)s) END AS body_addr
      FROM b JOIN job j ON j.id = b.id JOIN company co ON co.id = j.company_id
     WHERE {_except()}
     ORDER BY b.first_seen_at DESC
     LIMIT %(map_limit)s
"""


def map_rows(params: dict, limit: int) -> list[dict]:
    with cursor() as cur:
        cur.execute(_MAP, {**params, "map_limit": limit, "body_addr": BODY_ADDR})
        return cur.fetchall()


def company_facts_brief(keys: list[str]) -> dict[str, dict]:
    if not keys:
        return {}
    with cursor() as cur:
        cur.execute("SELECT company_key, address, wanted_avg_pay, nps_annual_est FROM company_fact WHERE company_key = ANY(%s)", (keys,))
        return {r["company_key"]: r for r in cur.fetchall()}


def company_addrs(keys: list[str]) -> dict[str, dict]:
    """LLM 이 찾아 검증한 근무지(migrations/038, geo.addr_llm) — source 'jd'·'rag'(공고 글) | 'kakao'·'vworld'(장소 검색 — 회사 주소)"""
    if not keys:
        return {}
    with cursor() as cur:
        cur.execute("SELECT company_key, address, source FROM company_addr WHERE company_key = ANY(%s) AND address IS NOT NULL", (keys,))
        return {r["company_key"]: r for r in cur.fetchall()}
