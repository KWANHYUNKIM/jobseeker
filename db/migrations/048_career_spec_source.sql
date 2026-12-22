SET lock_timeout = '3s';
-- 048 — career_spec 에 독취사 밖의 출처(잡코리아 합격자소서)를 같이 싣는다.
--   source        'dokchi' | 'jobkorea'
--   school_region 수도권·서울·지방·해외(잡코리아가 주는 칸)
--   extras        출처마다 다른 횟수 칸 {cert_n, awards, volunteer, abroad_n, clubs, campus, social, intern_n, lang2}
-- 적용: docker exec -i jobseeker-db psql -U jobseeker -d jobseeker -v ON_ERROR_STOP=1 < db/migrations/048_career_spec_source.sql

ALTER TABLE career_spec ADD COLUMN IF NOT EXISTS source text NOT NULL DEFAULT 'dokchi';
ALTER TABLE career_spec ADD COLUMN IF NOT EXISTS school_region text;
ALTER TABLE career_spec ADD COLUMN IF NOT EXISTS extras jsonb;
CREATE INDEX IF NOT EXISTS career_spec_source_idx ON career_spec (source);
