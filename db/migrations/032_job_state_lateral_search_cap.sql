SET lock_timeout = '3s';
-- 032 — 모집 상태(job_state)가 마감 원장을 공고마다 색인으로 한 줄만 읽게 하고, 검색 함수의 후보 상한(200)을 n 에 맞춘다.
--
-- 2026-12-10 윈도우 개발 DB 에 적용함(사용자 확인 후). schema.sql 6절·10절도 같은 글자로 맞췄다.
--   운영(맥) DB 는 아래 '적용' 줄로 따로 돌린다. 설명: Desktop/IT_Company/_meetings/reading-filter-speed/31_공부노트_DB.md
--
-- 1) job_state — 예전엔 job_closure_latest(DISTINCT ON 뷰)를 조인했다. 그 뷰는 조인 조건을 안으로 못 받아서
--    공고 20건만 필요해도 원장 14만 8천 행을 전부 줄 세웠다(v_job 페이지 20건: 47 ms → 1 ms, 전량 59 → 49 ms,
--    목록 한 요청의 칩+페이지 문장 161 → 130 ms, 맞춤순+풀이만 147 → 101 ms — ROLLBACK 안에서 잰 값).
--    LATERAL + LIMIT 1 은 job_closure_latest_idx (job_id, checked_at DESC) 로 공고마다 맨 위 한 줄만 읽는다.
--    결과는 같다(옛 뷰와 EXCEPT 양쪽 0행). 컬럼 이름·순서·타입이 그대로라 CREATE OR REPLACE 로 된다 —
--    v_job·job_dup·job_recheck_queue 를 DROP 하지 않는다. job_closure_latest 뷰는 남는다(job_recheck_queue 가 쓴다).
--    상태는 여전히 읽는 순간 계산한다(저장하지 않는다 — db/README §3 원칙 그대로).
--
-- 2) search_jobs — fts·vec 후보를 LIMIT 200 으로 자른 뒤 LIMIT n 을 걸어서, '직무 풀이만' 의미 검색이
--    1000 건(SEMANTIC_HITS_READING)을 달라고 해도 ~395 건만 왔다. 후보를 GREATEST(n, 200) 으로 —
--    n ≤ 200 인 기존 호출은 글자 그대로 같은 결과(재어 봄: n=100 12경우 모두 같은 id·순서),
--    n=1000 은 1000 건, 시간은 그대로(~190–240 ms, 대부분 job_state·임베딩 거리 계산).
--
-- 정합 쿼리(기대 0행, 적용 전후 같아야 한다 — 적용 전엔 job_state 를 옛 정의로 떠 둔 뒤 비교):
--   SELECT count(*) FROM (SELECT * FROM job_state EXCEPT SELECT * FROM job_state_before) x;
--
-- 적용:  docker exec -i jobseeker-db psql -U jobseeker -d jobseeker -v ON_ERROR_STOP=1 < db/migrations/032_job_state_lateral_search_cap.sql
--        (두 번 돌려도 안전하다. CREATE OR REPLACE VIEW 는 job_state 에 잠깐 ACCESS EXCLUSIVE 를 잡는다 —
--         lock_timeout 3s 로 읽는 쪽을 오래 세우지 않고, 못 잡으면 실패하니 다시 돌린다)
-- 되돌리기: schema.sql 6절의 옛 job_state 정의와 10절의 옛 search_jobs 를 CREATE OR REPLACE 로 다시 돌린다.

BEGIN;

CREATE OR REPLACE VIEW job_state AS
SELECT
    j.id AS job_id,
    CASE
        WHEN o.value IS NOT NULL                       THEN (o.value #>> '{}')::job_status
        WHEN c.closed                                  THEN 'closed'::job_status
        WHEN c.deadline_on IS NOT NULL
             AND c.deadline_on < CURRENT_DATE          THEN 'closed'::job_status
        WHEN j.always_open                             THEN 'active'::job_status
        WHEN j.deadline_on IS NOT NULL
             AND j.deadline_on < CURRENT_DATE          THEN 'closed'::job_status
        ELSE 'active'::job_status
    END AS status,
    CASE
        WHEN o.value IS NOT NULL        THEN 'override'::status_source
        WHEN c.job_id IS NOT NULL       THEN 'ledger'::status_source
        WHEN j.always_open              THEN 'always_open'::status_source
        WHEN j.deadline_on IS NOT NULL  THEN 'deadline'::status_source
        ELSE 'unknown'::status_source
    END AS status_source,
    COALESCE(c.deadline_on, j.deadline_on) AS effective_deadline,
    (COALESCE(c.deadline_on, j.deadline_on) - CURRENT_DATE) AS dday,
    c.checked_at AS last_verified_at
FROM job j
-- 공고마다 가장 최근 재확인 한 줄 — job_closure_latest_idx (job_id, checked_at DESC) 의 맨 앞 한 칸.
LEFT JOIN LATERAL (
    SELECT cc.job_id, cc.checked_at, cc.closed, cc.deadline_on
      FROM job_closure_check cc
     WHERE cc.job_id = j.id
     ORDER BY cc.checked_at DESC
     LIMIT 1
) c ON true
LEFT JOIN job_override o ON o.job_id = j.id AND o.field = 'status';

CREATE OR REPLACE FUNCTION search_jobs(
    q             text,
    q_embedding   vector(1024),
    n             integer DEFAULT 20,
    include_closed boolean DEFAULT false,
    k             integer DEFAULT 60     -- RRF 상수
) RETURNS TABLE (job_id bigint, rrf real, fts_rank integer, vec_rank integer)
LANGUAGE sql STABLE AS $$
    WITH pool AS (
        SELECT j.id, j.search_tsv
          FROM job j JOIN job_state s ON s.job_id = j.id
         WHERE include_closed OR s.status = 'active'
    ),
    fts AS (
        SELECT p.id,
               row_number() OVER (ORDER BY ts_rank_cd(p.search_tsv, websearch_to_tsquery('simple', q)) DESC) AS r
          FROM pool p
         WHERE p.search_tsv @@ websearch_to_tsquery('simple', q)
         LIMIT GREATEST(n, 200)
    ),
    vec AS (
        SELECT e.job_id AS id,
               row_number() OVER (ORDER BY e.embedding <=> q_embedding) AS r
          FROM job_embedding e JOIN pool p ON p.id = e.job_id
         ORDER BY e.embedding <=> q_embedding
         LIMIT GREATEST(n, 200)
    )
    SELECT COALESCE(f.id, v.id)                                   AS job_id,
           (COALESCE(1.0 / (k + f.r), 0) + COALESCE(1.0 / (k + v.r), 0))::real AS rrf,
           f.r::integer, v.r::integer
      FROM fts f FULL OUTER JOIN vec v ON v.id = f.id
     ORDER BY 2 DESC
     LIMIT n;
$$;

COMMENT ON FUNCTION search_jobs IS 'FTS + 벡터 RRF 하이브리드. q_embedding 은 호출부가 Ollama 로 만들어 넘긴다. 후보는 GREATEST(n,200)';

COMMIT;
