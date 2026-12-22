SET lock_timeout = '3s';
-- 046 — 빈칸별 효과. 판정 워커가 이력서 새 판을 판정할 때 자주 비는 기술마다 '이력서에 한 줄을 더했다'고 치고 그 빈칸이
-- 있는 공고를 다시 판정해, 유력·보통으로 올라가는 곳 수를 둔다(플랜의 '오늘 할 일' 효과 숫자).
-- 적용: docker exec -i jobseeker-db psql -U jobseeker -d jobseeker -v ON_ERROR_STOP=1 < db/migrations/046_verdict_gains.sql

ALTER TABLE app_job_verdict_run ADD COLUMN IF NOT EXISTS gains jsonb;   -- {기술: {jobs, to_high, to_mid, line}}
