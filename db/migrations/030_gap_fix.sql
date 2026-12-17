SET lock_timeout = '3s';
-- 030 — 빈칸 화면 고침(IT_Company R5 리뷰 2026-12-09: Backend·Privacy·QA) + AI 프로젝트 초안(T-C) 대기열.
--
-- 1. 이력서를 지우면 그 이력서로 계산한 빈칸 판정도 지운다(PRV-10). app_gap_event.version_id 를 SET NULL → CASCADE.
--    (목표·표시는 029 그대로 남는다 — 목표의 resume_id 만 NULL.) 029 동안 이미 NULL 이 된 판정 기록도 지운다.
-- 2. 같은 판·같은 줄의 line_flip / no_material 은 한 줄만(BE-09) — 부분 유일 색인 + 코드는 ON CONFLICT DO NOTHING.
--    색인을 만들기 전에 겹친 줄을 지운다(먼저 쓴 줄을 남긴다).
-- 3. line_flip(학습 신호)은 선택 동의 'improve' 가 켜져 있을 때만 쓴다(PRV-03). 동의를 끄면 그 회원의 line_flip 을 지운다
--    — 트리거(app_consent 의 withdrawn_at 이 채워지는 순간). 지금 동의 없이 쌓인 line_flip 도 지운다.
-- 4. app_gap_idea — 공고 줄 묶음 하나에 대한 AI 프로젝트 초안(로컬 qwen3:14b, 공고 글만 — 이력서 글은 들어가지 않는다).
--    회원 칸이 없다(공개 글에서 나온 것). 줄 묶음 해시(set_hash)로 한 번만 만든다. 루프:
--    `python -m app.features.resume_gap.ideas` (8771 요청 안에서는 모델을 부르지 않는다). 90일 안 찾으면 cleanup 이 지운다.
-- 5. app_gap_idea_grade — 회원이 초안에 단 '쓸만해요 / 별로예요'(대표 판정 = D-L4 관문 재료). 판정한 초안 글을 같이 남긴다
--    (공개 글에서 나온 것이라 개인정보 없음). app_user 에서 CASCADE.
--
-- 정합 쿼리(기대 0행):
--   SELECT count(*) FROM app_gap_event WHERE event = 'line_flip' AND NOT EXISTS (SELECT 1 FROM app_consent c
--     WHERE c.user_id = app_gap_event.user_id AND c.kind = 'improve' AND c.withdrawn_at IS NULL);
--   SELECT target_id, version_id, line_hash, count(*) FROM app_gap_event WHERE event = 'line_flip'
--     GROUP BY 1, 2, 3 HAVING count(*) > 1;
--
-- 적용:  docker exec -i jobseeker-db psql -U jobseeker -d jobseeker -v ON_ERROR_STOP=1 < db/migrations/030_gap_fix.sql
--        (두 번 돌려도 안전하다. 029 가 먼저 있어야 한다)

BEGIN;

-- 1 ─ 이력서 삭제 → 판정 기록도
DELETE FROM app_gap_event WHERE version_id IS NULL AND event IN ('shown', 'line_flip', 'no_material');
ALTER TABLE app_gap_event DROP CONSTRAINT IF EXISTS app_gap_event_version_id_fkey;
ALTER TABLE app_gap_event ADD CONSTRAINT app_gap_event_version_id_fkey
    FOREIGN KEY (version_id) REFERENCES app_resume_version(id) ON DELETE CASCADE;

-- 2 ─ 겹친 줄 지우고 유일 색인
DELETE FROM app_gap_event a USING app_gap_event b
 WHERE a.event IN ('line_flip', 'no_material') AND a.event = b.event AND a.target_id = b.target_id
   AND a.version_id = b.version_id AND a.line_hash = b.line_hash AND a.id > b.id;
CREATE UNIQUE INDEX IF NOT EXISTS app_gap_event_flip_uniq ON app_gap_event (target_id, version_id, line_hash)
    WHERE event = 'line_flip';
CREATE UNIQUE INDEX IF NOT EXISTS app_gap_event_nomat_uniq ON app_gap_event (target_id, version_id, line_hash)
    WHERE event = 'no_material';
CREATE INDEX IF NOT EXISTS app_gap_event_user ON app_gap_event (user_id, created_at);

-- 3 ─ line_flip 은 improve 동의가 있을 때만
DELETE FROM app_gap_event e WHERE e.event = 'line_flip' AND NOT EXISTS (
    SELECT 1 FROM app_consent c WHERE c.user_id = e.user_id AND c.kind = 'improve' AND c.withdrawn_at IS NULL);

CREATE OR REPLACE FUNCTION app_gap_improve_withdrawn() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    DELETE FROM app_gap_event WHERE user_id = NEW.user_id AND event = 'line_flip';
    RETURN NEW;
END $$;
DROP TRIGGER IF EXISTS app_gap_improve_withdrawn ON app_consent;
CREATE TRIGGER app_gap_improve_withdrawn AFTER UPDATE OF withdrawn_at ON app_consent FOR EACH ROW
    WHEN (NEW.kind = 'improve' AND NEW.withdrawn_at IS NOT NULL AND OLD.withdrawn_at IS NULL)
    EXECUTE FUNCTION app_gap_improve_withdrawn();

-- 4 ─ AI 프로젝트 초안 대기열·결과(회원 칸 없음)
CREATE TABLE IF NOT EXISTS app_gap_idea (
    set_hash        text        PRIMARY KEY CHECK (set_hash ~ '^[0-9a-f]{32}$'),
    job_key         text        NOT NULL CHECK (char_length(job_key) BETWEEN 3 AND 130),
    role_group      text,
    lines           jsonb       NOT NULL,                 -- [{n, h, text}] 공고 줄(공개 글)만
    stacks          text[]      NOT NULL DEFAULT '{}',    -- 공고 기술 칩
    company_names   text[]      NOT NULL DEFAULT '{}',    -- P3(회사 사실 금지) 검사용 — 공고의 회사 표기
    status          text        NOT NULL DEFAULT 'queued' CHECK (status IN ('queued', 'running', 'done', 'failed')),
    attempt         int         NOT NULL DEFAULT 0,
    leased_until    timestamptz,
    ideas           jsonb,                                -- 검증(P1~P6)을 통과한 초안 ≤3
    dropped         jsonb,                                -- 걸러진 초안 + drop_reason(평가 재료)
    flagged         int         NOT NULL DEFAULT 0,       -- 지시문처럼 보여 입력에서 뺀 공고 줄 수
    error_code      text,
    prompt_ver      text        NOT NULL,
    validator_ver   text,
    model           text,
    model_digest    text,
    tokens_in       int,
    tokens_out      int,
    latency_ms      int,
    created_at      timestamptz NOT NULL DEFAULT now(),
    finished_at     timestamptz,
    last_wanted_at  timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS app_gap_idea_queue ON app_gap_idea (created_at) WHERE status IN ('queued', 'running');
CREATE INDEX IF NOT EXISTS app_gap_idea_wanted ON app_gap_idea (last_wanted_at);

-- 5 ─ 초안 판정(쓸만해요 / 별로예요)
CREATE TABLE IF NOT EXISTS app_gap_idea_grade (
    id          bigserial   PRIMARY KEY,
    user_id     bigint      NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
    idea_id     text        NOT NULL CHECK (idea_id ~ '^ai:[0-9a-f]{32}:[0-9]$'),
    set_hash    text        NOT NULL,
    idx         int         NOT NULL,
    verdict     text        NOT NULL CHECK (verdict IN ('good', 'bad')),
    reason      text        CHECK (reason IS NULL OR reason IN ('vague', 'off_line', 'too_big', 'invented',
                                                                'already_guide', 'other')),
    idea        jsonb,                                    -- 판정한 초안 글(공개 글에서 나온 것)
    prompt_ver  text,
    created_at  timestamptz NOT NULL DEFAULT now(),
    updated_at  timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT app_gap_idea_grade_uniq UNIQUE (user_id, idea_id),
    CONSTRAINT app_gap_idea_grade_reason CHECK (verdict = 'bad' OR reason IS NULL)
);

COMMIT;
