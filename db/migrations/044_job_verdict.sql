SET lock_timeout = '3s';
-- 044 — 모든 공고 판정(app_job_verdict). 회원의 가장 새 이력서 판으로 모집중 공고 전부를 미리 판정해 두고, 홈 플랜·자동 지원이
-- 표를 읽는다(요청 안에서 판정하지 않는다). 백그라운드 resume_gap.verdicts 가 채운다 — 판이 바뀌면 전부, 아니면 새 공고만.
-- 한 회원 · 한 공고에 한 줄(가장 새 판의 결과만 둔다).
-- 적용: docker exec -i jobseeker-db psql -U jobseeker -d jobseeker -v ON_ERROR_STOP=1 < db/migrations/044_job_verdict.sql

BEGIN;

CREATE TABLE IF NOT EXISTS app_job_verdict (
    user_id     bigint      NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
    job_id      bigint      NOT NULL REFERENCES job(id) ON DELETE CASCADE,
    version_id  bigint      NOT NULL REFERENCES app_resume_version(id) ON DELETE CASCADE,
    band        text        NOT NULL CHECK (band IN ('high', 'mid', 'low', 'none')),
    score       real,
    reason      text,
    gap_count   int         NOT NULL,
    gaps        jsonb       NOT NULL,                      -- [{hash, tier, stacks}] — 빈칸 모으기용(공고 줄 글은 싣지 않는다)
    judged_at   timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (user_id, job_id)
);
CREATE INDEX IF NOT EXISTS app_job_verdict_band ON app_job_verdict (user_id, band, score DESC);

CREATE TABLE IF NOT EXISTS app_job_verdict_run (
    user_id      bigint      PRIMARY KEY REFERENCES app_user(id) ON DELETE CASCADE,
    version_id   bigint      REFERENCES app_resume_version(id) ON DELETE SET NULL,
    status       text        NOT NULL CHECK (status IN ('running', 'done', 'failed')),
    judged       int         NOT NULL DEFAULT 0,           -- 이번에 판정한 공고 수
    total        int         NOT NULL DEFAULT 0,           -- 표에 있는 이 회원의 공고 수
    ms           int,
    started_at   timestamptz NOT NULL DEFAULT now(),
    finished_at  timestamptz
);

COMMIT;
