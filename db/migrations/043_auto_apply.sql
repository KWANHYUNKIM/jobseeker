SET lock_timeout = '3s';
-- 043 — 자동 지원. 서버는 대기열·설정·저장한 문항 답·감사 기록만 갖고, 실제 제출은 회원 PC의 지원 도우미(apply-agent)가
-- 도우미 전용 Chrome 프로필로 한다. 서버는 다른 사이트의 비밀번호·쿠키, 회원의 연락처·이력서 파일을 받지 않는다.
-- 근거: _meetings/login-home/auto-apply-research.md · auto-apply-mechanics.md (원티드는 약관상 위험 높음 — 기본 꺼짐)
-- 적용: docker exec -i jobseeker-db psql -U jobseeker -d jobseeker -v ON_ERROR_STOP=1 < db/migrations/043_auto_apply.sql

BEGIN;

CREATE TABLE IF NOT EXISTS app_auto_apply_setting (
    user_id           bigint      PRIMARY KEY REFERENCES app_user(id) ON DELETE CASCADE,
    mode              text        NOT NULL DEFAULT 'confirm' CHECK (mode IN ('confirm', 'auto')),
    sites             jsonb       NOT NULL DEFAULT '{"ats": true, "email": false, "saramin": false, "jobkorea": false, "portal": false, "wanted": false}',
    min_band          text        NOT NULL DEFAULT 'high' CHECK (min_band IN ('high', 'mid')),
    daily_max         int         NOT NULL DEFAULT 5 CHECK (daily_max BETWEEN 1 AND 30),
    company_gap_days  int         NOT NULL DEFAULT 30 CHECK (company_gap_days BETWEEN 0 AND 365),
    hour_from         int         NOT NULL DEFAULT 9 CHECK (hour_from BETWEEN 0 AND 23),
    hour_to           int         NOT NULL DEFAULT 21 CHECK (hour_to BETWEEN 1 AND 24),
    paused            boolean     NOT NULL DEFAULT false,      -- 킬 스위치 — 켜면 도우미가 아무것도 가져가지 않는다
    planned_at        timestamptz,                             -- '조건 맞으면 바로 제출' 이 큐를 마지막으로 채운 때
    updated_at        timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS app_auto_apply_agent (
    id            bigserial   PRIMARY KEY,
    user_id       bigint      NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
    token_sha256  text        NOT NULL UNIQUE,                 -- 토큰은 한 번만 보여 주고 해시만 둔다
    name          text        NOT NULL DEFAULT '내 PC',
    created_at    timestamptz NOT NULL DEFAULT now(),
    last_seen_at  timestamptz,
    revoked_at    timestamptz
);

CREATE TABLE IF NOT EXISTS app_auto_apply_job (
    id            bigserial   PRIMARY KEY,
    user_id       bigint      NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
    job_key       text        NOT NULL,
    adapter       text        NOT NULL CHECK (adapter IN ('greenhouse', 'lever', 'ashby', 'email', 'saramin', 'jobkorea', 'wanted', 'portal')),
    url           text        NOT NULL,
    title         text        NOT NULL,
    company       text,
    source        text        NOT NULL CHECK (source IN ('manual', 'auto')),
    submit        boolean     NOT NULL DEFAULT true,           -- false = 채워만 두고 제출은 회원이 누른다
    status        text        NOT NULL DEFAULT 'queued' CHECK (status IN ('queued', 'running', 'needs_answer', 'needs_human',
                                                                         'submitted', 'failed', 'cancelled')),
    question      jsonb,                                       -- needs_answer: [{key, label, kind, options}]
    error         text,
    receipt       jsonb,                                       -- 제출 뒤 화면의 제목·주소·확인 문구(글만, 파일은 PC 에)
    attempt       int         NOT NULL DEFAULT 0,
    lease_until   timestamptz,
    agent_id      bigint      REFERENCES app_auto_apply_agent(id) ON DELETE SET NULL,
    created_at    timestamptz NOT NULL DEFAULT now(),
    updated_at    timestamptz NOT NULL DEFAULT now(),
    submitted_at  timestamptz,
    CONSTRAINT app_auto_apply_job_once UNIQUE (user_id, job_key)  -- 같은 공고에 두 번 내지 않는다
);
CREATE INDEX IF NOT EXISTS app_auto_apply_job_queue ON app_auto_apply_job (user_id, id) WHERE status IN ('queued', 'running');
CREATE INDEX IF NOT EXISTS app_auto_apply_job_day ON app_auto_apply_job (user_id, submitted_at) WHERE status = 'submitted';

CREATE TABLE IF NOT EXISTS app_auto_apply_answer (
    user_id     bigint      NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
    q_key       text        NOT NULL,                          -- 정규화한 문항 이름(라벨) — 다음 회사의 같은 문항에 다시 쓴다
    label       text        NOT NULL,
    answer      text        NOT NULL,
    updated_at  timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (user_id, q_key)
);

CREATE TABLE IF NOT EXISTS app_auto_apply_event (
    id          bigserial   PRIMARY KEY,
    job_id      bigint      NOT NULL REFERENCES app_auto_apply_job(id) ON DELETE CASCADE,
    user_id     bigint      NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
    event       text        NOT NULL,
    detail      jsonb,
    created_at  timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS app_auto_apply_event_job ON app_auto_apply_event (job_id, id);

COMMIT;
