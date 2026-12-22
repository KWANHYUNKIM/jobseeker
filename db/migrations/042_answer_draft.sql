SET lock_timeout = '3s';
-- 042 — 지원서 문항 답 초안(app_answer_draft). 홈 플랜 '지원 준비'의 자기소개 문항 AI 초안과 자동 지원이 회사 문항에 쓸 답.
-- 모델은 resume_review 워커가 부른다(8771 요청 안에서 부르지 않는다 — compose 와 같은 대기열 꼴).
-- 같은 회원·같은 공고·같은 문항(정규화 해시)이면 한 줄 — 실패한 줄만 다시 대기열로 돌린다.
-- 적용: docker exec -i jobseeker-db psql -U jobseeker -d jobseeker -v ON_ERROR_STOP=1 < db/migrations/042_answer_draft.sql

BEGIN;

CREATE TABLE IF NOT EXISTS app_answer_draft (
    id           bigserial   PRIMARY KEY,
    user_id      bigint      NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
    job_key      text        NOT NULL,                  -- '<사이트>-<번호>'
    question     text        NOT NULL,                  -- 공고 원문의 문항(공개 글)
    q_sha256     text        NOT NULL,                  -- 정규화한 문항의 해시 — 같은 문항이면 다시 돌리지 않는다
    limit_chars  int         CHECK (limit_chars BETWEEN 50 AND 5000),
    posting      jsonb       NOT NULL,                  -- 만들 때의 공고 요약(제목·회사·자격요건 앞부분)
    status       text        NOT NULL DEFAULT 'queued' CHECK (status IN ('queued', 'running', 'done', 'failed')),
    attempt      int         NOT NULL DEFAULT 0,
    lease_until  timestamptz,
    answer       text,                                  -- 검증을 통과한 초안. 못 넘었으면 NULL
    drop_reason  text        CHECK (drop_reason IN ('empty', 'too_long', 'pii', 'copy')),
    error_code   text        CHECK (error_code IN ('model_timeout', 'schema_invalid', 'no_resume')),
    prompt_ver   text        NOT NULL,
    model        text,
    latency_ms   int,
    created_at   timestamptz NOT NULL DEFAULT now(),
    finished_at  timestamptz,
    CONSTRAINT app_answer_draft_uniq UNIQUE (user_id, job_key, q_sha256, prompt_ver)
);

CREATE INDEX IF NOT EXISTS app_answer_draft_queue ON app_answer_draft (id) WHERE status IN ('queued', 'running');
CREATE INDEX IF NOT EXISTS app_answer_draft_user ON app_answer_draft (user_id, created_at DESC);

COMMIT;
