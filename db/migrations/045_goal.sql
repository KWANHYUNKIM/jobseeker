SET lock_timeout = '3s';
-- 045 — 내 목표(대기업·중견·중소)와 목표 보고서. 보고서의 '무엇을 하면 몇 곳이 바뀌나'는 그 규모 공고를 이력서에 한 줄을
-- 더한 가정으로 다시 판정한 결과라 몇 초 걸린다 — 요청 밖에서 계산해 두고 이력서 판·목표가 같으면 그대로 쓴다.
-- 적용: docker exec -i jobseeker-db psql -U jobseeker -d jobseeker -v ON_ERROR_STOP=1 < db/migrations/045_goal.sql

BEGIN;

CREATE TABLE IF NOT EXISTS app_goal (
    user_id     bigint      PRIMARY KEY REFERENCES app_user(id) ON DELETE CASCADE,
    size        text        CHECK (size IN ('대기업', '중견기업', '중소기업')),   -- NULL = 목표 없음
    version_id  bigint      REFERENCES app_resume_version(id) ON DELETE SET NULL,
    sims        jsonb,                                     -- 다시 판정 결과(이 판·이 목표)
    sims_status text        NOT NULL DEFAULT 'none' CHECK (sims_status IN ('none', 'running', 'done', 'failed')),
    updated_at  timestamptz NOT NULL DEFAULT now()
);

COMMIT;
