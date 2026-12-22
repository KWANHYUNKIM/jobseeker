SET lock_timeout = '3s';
-- 047 — 독취사 스펙의 학점 만점(4.5·4.3·4.0). 같은 3.8 도 만점이 다르면 다른 점수라 스펙 모델이 만점 대비 비율로 쓴다.
-- 원문에 '3.8/4.3' 처럼 적힌 글만 채워지고, 없으면 NULL(짐작하지 않는다).
-- 적용: docker exec -i jobseeker-db psql -U jobseeker -d jobseeker -v ON_ERROR_STOP=1 < db/migrations/047_career_spec_gpa_max.sql

ALTER TABLE career_spec ADD COLUMN IF NOT EXISTS gpa_max numeric;
