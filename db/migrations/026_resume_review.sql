SET lock_timeout = '3s';
-- 026 — 내 이력서 본문(버전)과 AI 점검(이력서 첨삭) — 대기열·지적 항목·반응·동의·워커 생존 신호.
--
-- 왜. 대표 요청(2026-12-09): "자동 이력서 첨삭 … 이력서 자소서 관리가 있다." / "머신러닝을 해줄거야 계속해서
-- 첨삭해주는건". 지금 app_resume 은 제목·메모·링크뿐이라 본문이 없고, 첨삭을 돌릴 곳도 결과를 둘 곳도 없다.
-- 설계는 IT_Company 회의(_meetings/resume-ai-review/20_build_contract.md §2).
--
--   app_resume.kind          'resume' | 'cover_letter' — 자소서도 같은 표를 쓴다(화면은 나중).
--   app_resume_version       본문 한 판. 다섯 칸(소개·경력·프로젝트·기술·학력) + contact(연락처, 모델에 안 보낸다).
--                            고치지 않는다(UPDATE 경로 없음) — 저장할 때마다 새 판, 같은 글이면 같은 판.
--   app_review_job           대기열 한 줄 = 점검 기록. 8771 은 줄만 넣고, 모델은 따로 도는 워커가 부른다.
--   app_review_item          지적 한 건. 근거 인용(quote)은 본문의 정확한 조각이다. 걸러지거나 잘린 것도
--                            shown_at NULL + drop_reason 으로 **남긴다**(화면에는 절대 안 나간다) — 학습 재료.
--   app_review_reaction      수락·고쳐 씀·넘김·엄지. 덧붙이기만 한다(가장 최근 줄이 답), 자유 글 칸 없음.
--   app_consent              들머리 안내 확인(resume_notice)과 선택 동의 둘(improve·gold_text, 기본 꺼짐).
--   app_worker_beat          워커가 살아 있나·모델이 떠 있나. 개인정보 없음.
--   app_application          + 지원할 때 낸 판(resume_version_id·seq·키 있는 해시) — 나중에 채울 수 없는 값.
--
-- 처음부터 두는 학습용 칸(나중에 채울 수 없다): item 의 features_json·rank_model·rank_shown·drop_reason·
-- score·scorer_ver·policy, reaction 의 applied_*, job 의 role_group·career_bucket.
-- 해시 셋(body_sha256·input_sha256·resume_body_sha256)은 REVIEW_HMAC_KEY 로 만든 HMAC-SHA256 이다(맨 해시 아님).
-- 전부 app_user 에서 CASCADE — 탈퇴하면 한 트랜잭션에 다 지워진다. 이력서를 지우면 그 판·점검·반응이 같이 간다.
-- PostgreSQL 15 미만에서도 돌게 복합 FK 를 쓰지 않는다(소유 확인은 쿼리가 한다 + 아래 정합 쿼리, 기대 0행).
--
--   SELECT count(*) FROM app_application a JOIN app_resume_version v ON v.id = a.resume_version_id
--    WHERE v.user_id <> a.user_id;
--
-- 적용:  docker exec -i jobseeker-db psql -U jobseeker -d jobseeker -v ON_ERROR_STOP=1 < db/migrations/026_resume_review.sql
--        (두 번 돌려도 안전하다. 021~025 가 먼저 있어야 한다)

BEGIN;

ALTER TABLE app_resume ADD COLUMN IF NOT EXISTS kind text NOT NULL DEFAULT 'resume'
    CHECK (kind IN ('resume', 'cover_letter'));

CREATE TABLE IF NOT EXISTS app_resume_version (
    id                 bigserial   PRIMARY KEY,
    resume_id          bigint      NOT NULL REFERENCES app_resume(id) ON DELETE CASCADE,
    user_id            bigint      NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
    seq                integer     NOT NULL CHECK (seq >= 1),
    sec_intro          text        NOT NULL DEFAULT '',
    sec_career         text        NOT NULL DEFAULT '',
    sec_project        text        NOT NULL DEFAULT '',
    sec_skill          text        NOT NULL DEFAULT '',
    sec_edu            text        NOT NULL DEFAULT '',
    contact            text        NOT NULL DEFAULT '',     -- 모델에 보내지 않는다(워커의 SELECT 에 없다)
    body_sha256        text        NOT NULL,                -- HMAC(다섯 칸 + contact)
    char_count         integer     NOT NULL,                -- 다섯 칸의 합
    source             text        NOT NULL DEFAULT 'form' CHECK (source IN ('paste', 'form')),
    parent_version_id  bigint      REFERENCES app_resume_version(id) ON DELETE SET NULL,
    from_review_id     bigint,                              -- 어느 점검을 보고 고친 판인가(FK 는 아래에서)
    created_at         timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT app_resume_version_size CHECK (
        char_length(sec_intro) + char_length(sec_career) + char_length(sec_project)
        + char_length(sec_skill) + char_length(sec_edu) BETWEEN 1 AND 20000),
    CONSTRAINT app_resume_version_core CHECK (sec_career <> '' OR sec_project <> ''),
    CONSTRAINT app_resume_version_contact CHECK (char_length(contact) <= 1000),
    CONSTRAINT app_resume_version_seq_uniq UNIQUE (resume_id, seq),
    CONSTRAINT app_resume_version_body_uniq UNIQUE (resume_id, body_sha256),
    CONSTRAINT app_resume_version_owner_uniq UNIQUE (id, user_id)
);
CREATE INDEX IF NOT EXISTS app_resume_version_user ON app_resume_version (user_id);

CREATE TABLE IF NOT EXISTS app_review_job (
    id                bigserial   PRIMARY KEY,
    user_id           bigint      NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
    version_id        bigint      NOT NULL REFERENCES app_resume_version(id) ON DELETE CASCADE,
    kind              text        NOT NULL DEFAULT 'review' CHECK (kind IN ('review', 'extract', 'embed')),
    mode              text        NOT NULL DEFAULT 'general' CHECK (mode IN ('general', 'posting')),
    target_ref        text,
    target_jd_sha256  text,
    status            text        NOT NULL DEFAULT 'queued'
                      CHECK (status IN ('queued', 'running', 'done', 'failed', 'refused', 'cancelled')),
    attempt           integer     NOT NULL DEFAULT 0,
    lease_until       timestamptz,
    input_sha256      text        NOT NULL,                 -- HMAC(다섯 칸 + prompt_ver + rubric_ver)
    model             text,
    model_digest      text,
    prompt_ver        text        NOT NULL,
    rubric_ver        text        NOT NULL,
    validator_ver     text        NOT NULL,
    error_code        text        CHECK (error_code IN ('model_timeout', 'schema_invalid', 'ungrounded',
                                                        'refused_input', 'expired')),
    latency_ms        integer,
    tokens_in         integer,
    tokens_out        integer,
    summary           jsonb       NOT NULL DEFAULT '{}'::jsonb,   -- 숫자·깃발만. 글 없음
    role_group        text,                                 -- 점검하던 때의 관심 직군(하나일 때만)
    career_bucket     text,                                 -- 점검하던 때의 경력 구간(하나일 때만)
    created_at        timestamptz NOT NULL DEFAULT now(),
    started_at        timestamptz,
    finished_at       timestamptz
);
CREATE INDEX IF NOT EXISTS app_review_job_user ON app_review_job (user_id, created_at DESC);
CREATE INDEX IF NOT EXISTS app_review_job_version ON app_review_job (version_id);
CREATE INDEX IF NOT EXISTS app_review_job_queue ON app_review_job (id) WHERE status IN ('queued', 'running');
-- 회원 한 명에 돌고 있는 점검은 하나.
CREATE UNIQUE INDEX IF NOT EXISTS app_review_job_one_active
    ON app_review_job (user_id) WHERE kind = 'review' AND status IN ('queued', 'running');
-- 같은 판·같은 프롬프트면 있던 결과를 돌려준다.
CREATE UNIQUE INDEX IF NOT EXISTS app_review_job_same_key
    ON app_review_job (version_id, kind, mode, coalesce(target_ref, ''), prompt_ver)
    WHERE status IN ('queued', 'running', 'done');

DO $$ BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'app_resume_version_from_review_fk') THEN
        ALTER TABLE app_resume_version ADD CONSTRAINT app_resume_version_from_review_fk
            FOREIGN KEY (from_review_id) REFERENCES app_review_job(id) ON DELETE SET NULL;
    END IF;
END $$;

CREATE TABLE IF NOT EXISTS app_review_item (
    id                 bigserial   PRIMARY KEY,
    job_id             bigint      NOT NULL REFERENCES app_review_job(id) ON DELETE CASCADE,
    user_id            bigint      NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
    seq                integer     NOT NULL,
    section            text        NOT NULL CHECK (section IN ('intro', 'career', 'project', 'skill', 'edu')),
    rubric_item        text        NOT NULL,
    kind               text        NOT NULL CHECK (kind IN ('check', 'rewrite', 'ask_fact', 'remove', 'move')),
    severity           text        NOT NULL CHECK (severity IN ('high', 'medium', 'low')),
    span_start         integer     NOT NULL DEFAULT 0,
    span_end           integer     NOT NULL DEFAULT 0,
    quote              text        NOT NULL DEFAULT '',     -- 그 칸 본문의 [span_start:span_end] 그대로
    suggestion         text,
    reason             text        NOT NULL DEFAULT '',
    grounded           boolean     NOT NULL DEFAULT false,  -- 코드가 쓴다(모델이 말한 값이 아니다)
    suggestion_sha256  text,
    shown_at           timestamptz,
    features_json      jsonb       NOT NULL DEFAULT '{}'::jsonb,  -- 내보낼 때의 특징 값. id·숫자만
    rank_model         integer     NOT NULL DEFAULT 0,      -- 모델이 낸 순서(코드 점검은 0)
    rank_shown         integer,                             -- 화면에서 몇 번째(안 보인 것은 NULL)
    drop_reason        text        CHECK (drop_reason IN ('g1', 'g5', 'g6', 'cut')),   -- NULL = 보인다
    score              real,
    scorer_ver         text,
    policy             text        NOT NULL DEFAULT 'rule' CHECK (policy IN ('rule', 'model', 'explore')),
    CONSTRAINT app_review_item_seq_uniq UNIQUE (job_id, seq),
    CONSTRAINT app_review_item_span CHECK (span_start >= 0 AND span_end >= span_start)
);
CREATE INDEX IF NOT EXISTS app_review_item_user ON app_review_item (user_id);

CREATE TABLE IF NOT EXISTS app_review_reaction (
    id                  bigserial   PRIMARY KEY,
    item_id             bigint      REFERENCES app_review_item(id) ON DELETE CASCADE,   -- NULL = 점검 전체(엄지)
    job_id              bigint      NOT NULL REFERENCES app_review_job(id) ON DELETE CASCADE,
    user_id             bigint      NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
    action              text        NOT NULL
                        CHECK (action IN ('accepted', 'edited', 'rejected', 'thumb_up', 'thumb_down')),
    reason_code         text        CHECK (reason_code IN ('not_true', 'too_generic', 'not_my_voice',
                                                           'already_there', 'other')),
    edit_bucket         text,
    event_key           uuid        NOT NULL,               -- 누름 한 번에 하나(두 번 눌려도 한 줄)
    applied_version_id  bigint      REFERENCES app_resume_version(id) ON DELETE SET NULL,
    applied_span_start  integer,
    applied_span_end    integer,
    created_at          timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT app_review_reaction_event_uniq UNIQUE (user_id, event_key)
);
CREATE INDEX IF NOT EXISTS app_review_reaction_job ON app_review_reaction (job_id, id);
CREATE INDEX IF NOT EXISTS app_review_reaction_item ON app_review_reaction (item_id, id);

CREATE TABLE IF NOT EXISTS app_consent (
    user_id         bigint      NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
    kind            text        NOT NULL CHECK (kind IN ('resume_notice', 'improve', 'gold_text')),
    version         text        NOT NULL,
    wording_sha256  text        NOT NULL,
    agreed_at       timestamptz NOT NULL DEFAULT now(),
    withdrawn_at    timestamptz,
    PRIMARY KEY (user_id, kind)
);

CREATE TABLE IF NOT EXISTS app_worker_beat (
    name           text        PRIMARY KEY,
    seen_at        timestamptz NOT NULL DEFAULT now(),
    model_ok       boolean     NOT NULL DEFAULT false,
    model_seen_at  timestamptz
);

ALTER TABLE app_application
    ADD COLUMN IF NOT EXISTS resume_version_id bigint REFERENCES app_resume_version(id) ON DELETE SET NULL,
    ADD COLUMN IF NOT EXISTS resume_version_seq integer,
    ADD COLUMN IF NOT EXISTS resume_body_sha256 text;

COMMIT;
