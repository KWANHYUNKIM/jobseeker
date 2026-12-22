-- 039 공고의 근무지 칸(번지·좌표)과 그 회사 주소를 공고에 둔다 — 채용 지도가 정확 핀을 찍는 1순위 근거.
--
-- 왜: 근무지 보수(catch_capture pipeline.backfill_location)는 잡코리아 JSON-LD·원티드 상세에서 번지까지 받아 놓고
--     '시도 시군구'로 접어 location_text 에만 남기고 나머지를 버렸다. 사람인은 아예 묻지 않았다(상세 view-ajax 의
--     근무지 위치 칸에 번지·위경도가 있다). 그래서 지도 주소를 LLM·장소 검색으로 뒤늦게 다시 찾고 있었다.
-- 쓰는 쪽: backfill_location 이 크롤 회차마다(통합 전) 원본에서 받아 누적 폴더에 work_* · company_address 를 붙이고,
--     store.ingest.crawl 이 값이 있을 때만 이 칸을 갱신한다(없다고 지우지 않는다 — posted_on 과 같은 이유).
-- 읽는 쪽: backend /api/jobs/map. company_address 는 근무지 칸이 쓸 수 없을 때만 '회사 주소'로 쓴다.
-- 적용:  docker exec -i jobseeker-db psql -U jobseeker -d jobseeker -v ON_ERROR_STOP=1 < db/migrations/039_job_workplace.sql
--        (두 번 돌려도 안전하다)

ALTER TABLE job ADD COLUMN IF NOT EXISTS work_address    text;              -- 원본 근무지 칸 그대로(우편번호만 뗀다)
ALTER TABLE job ADD COLUMN IF NOT EXISTS work_lat        double precision;  -- 원본이 준 좌표(사람인), 없으면 NULL
ALTER TABLE job ADD COLUMN IF NOT EXISTS work_lng        double precision;
ALTER TABLE job ADD COLUMN IF NOT EXISTS company_address text;              -- 원본의 기업정보 주소(사람인 기업정보 JSON-LD)

-- 보강 결과의 신뢰도(geo.addr_llm 의 주소 신뢰도 모델) — 모델이 없을 때 찾은 것은 NULL
ALTER TABLE company_addr ADD COLUMN IF NOT EXISTS confidence real;
