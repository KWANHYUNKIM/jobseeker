"""메인 화면 SQL — 모집중인 국내 IT 공고를 회사별로 묶기 전의 행.

묶기·업종 가르기·정렬은 service 가 파이썬으로 한다(1만여 행이라 한 번 읽고 캐시한다).
'IT 공고' 는 직군이 '기타' 하나뿐인 공고를 뺀 것이다(job_facet.roles — 뷰어 칩과 같은 규칙).
"""
from __future__ import annotations

from app.db.session import cursor

_ROWS = """
    SELECT j.site::text AS site, j.pid, j.url, j.title, j.career_text, j.first_seen_at,
           s.dday, s.effective_deadline,
           f.region, f.district, f.career_bucket, f.roles, f.company_size, f.stacks,
           co.id AS company_id, co.display_name AS company, co.slug AS company_slug, co.logo_url
      FROM job j
      JOIN job_state s ON s.job_id = j.id AND s.status = 'active'
      JOIN job_facet f ON f.job_id = j.id
      JOIN company co  ON co.id = j.company_id
      LEFT JOIN mv_job_dup d ON d.job_id = j.id
     WHERE d.job_id IS NULL
       AND NOT j.overseas
       AND NOT (f.roles <@ ARRAY['기타']::text[])
"""


def active_it_rows() -> list[dict]:
    with cursor() as cur:
        cur.execute(_ROWS)
        return cur.fetchall()


# ── 숨은 알짜 회사(gems) ─────────────────────────────────────────────────
# 공고 본문의 개발 문화 신호는 회사마다 '그 신호가 적힌 모집중 공고 수'로 센다. 본문을 통째로 파이썬에
# 내려보내지 않으려고 정규식은 DB 에서 건다(~* = 대소문자 무시). 신호 목록은 gems.CULTURE 가 원본이다.

def gem_rows(signals: dict[str, str]) -> list[dict]:
    cols = ",\n           ".join(
        f"count(*) FILTER (WHERE x.t ~* %(p{i})s) AS sig{i}" for i in range(len(signals)))
    sql = f"""
    WITH x AS (
        SELECT co.id, co.display_name, co.slug, co.logo_url, f.company_size, f.stacks, j.title, j.site::text AS site,
               j.pid, s.dday, j.first_seen_at,
               concat_ws(' ', j.main_tasks, j.qualifications, j.preferences, j.benefits, j.full_jd) AS t
          FROM job j
          JOIN job_state s ON s.job_id = j.id AND s.status = 'active'
          JOIN job_facet f ON f.job_id = j.id
          JOIN company co  ON co.id = j.company_id
          LEFT JOIN mv_job_dup d ON d.job_id = j.id
         WHERE d.job_id IS NULL
           AND NOT j.overseas
           AND NOT (f.roles <@ ARRAY['기타']::text[])
           AND f.company_size IN ('중소기업', '중견기업')
    )
    SELECT x.id, x.display_name AS name, x.slug, x.logo_url AS logo,
           mode() WITHIN GROUP (ORDER BY x.company_size) AS size,
           count(*) AS active,
           min(x.dday) FILTER (WHERE x.dday >= 0) AS soonest_dday,
           (array_agg(x.title ORDER BY x.first_seen_at DESC))[1:2] AS titles,
           {cols}
      FROM x
     GROUP BY x.id, x.display_name, x.slug, x.logo_url
    """
    params = {f"p{i}": p for i, p in enumerate(signals.values())}
    with cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchall()


def gem_stacks() -> list[dict]:
    """회사 × 기술 스택 — 모집중 IT 공고(중소·중견)에 그 스택이 나온 공고 수."""
    with cursor() as cur:
        cur.execute("""
            SELECT j.company_id AS id, st AS stack, count(*) AS n
              FROM job j
              JOIN job_state s ON s.job_id = j.id AND s.status = 'active'
              JOIN job_facet f ON f.job_id = j.id
              LEFT JOIN mv_job_dup d ON d.job_id = j.id,
                   unnest(f.stacks) st
             WHERE d.job_id IS NULL AND NOT j.overseas AND f.company_size IN ('중소기업', '중견기업')
             GROUP BY 1, 2""")
        return cur.fetchall()


def company_facts() -> list[dict]:
    """회사 사실(020) — 직원 수와 회사 평균 연봉(원티드 → 없으면 국민연금 추정). 이름 표기는 names 에 전부."""
    with cursor() as cur:
        cur.execute("SELECT company_key, name, names, employees, wanted_avg_pay, nps_annual_est FROM company_fact")
        return cur.fetchall()


def wage_by_size() -> list[dict]:
    """가장 최근 해의 규모(인원)별 연봉 — 고용형태별근로실태조사, 대졸 이상·전 연령(020)."""
    with cursor() as cur:
        cur.execute("""SELECT year, size, annual_pay FROM market_wage_size
                        WHERE age = '전체' AND year = (SELECT max(year) FROM market_wage_size)""")
        return cur.fetchall()


# ── 회사 유형(sectors) — 하는 일로 도메인 가르기 ─────────────────────────────
def task_texts() -> list[dict]:
    """모집중 IT 공고마다 '하는 일' 글 — 제목 + 주요업무(없으면 본문 앞부분). 회사 이름별로 sectors 가 묶는다."""
    with cursor() as cur:
        cur.execute("""
            SELECT co.display_name AS company,
                   concat_ws(' ', j.title, coalesce(nullif(j.main_tasks, ''), left(j.full_jd, 3000))) AS t
              FROM job j
              JOIN job_state s ON s.job_id = j.id AND s.status = 'active'
              JOIN job_facet f ON f.job_id = j.id
              JOIN company co  ON co.id = j.company_id
              LEFT JOIN mv_job_dup d ON d.job_id = j.id
             WHERE d.job_id IS NULL
               AND NOT j.overseas
               AND NOT (f.roles <@ ARRAY['기타']::text[])""")
        return cur.fetchall()
