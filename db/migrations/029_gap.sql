SET lock_timeout = '3s';
-- 029 — 빈칸 화면(이 공고에 필요한 것) — 회원이 고른 목표(공고·직무), 항목마다 표시(할 것·하는 중·끝냄·안 함), 화면 기록.
--
-- 왜. 대표 요청(2026-12-09): "만약에 내가 원하는 공고나 회사를 클릭하고 그리고 아니면 직무가 있다면 내가 이력서 쓰고
-- 경험까지 작성했을때 못갈거 아니야 그럴때 어떤 기술이나 어떤 사이트 프로젝트가 필요한지 그런것도 IT_COMPANY 통해서
-- 작업할수있도록해주라." 같은 날 결정: 목표와 표시는 서버에 둔다(G-1/G-D5 = yes), 직무 숫자는 건수 + 비율(30건 미만은
-- 건수만, 10건 미만은 숨김). 설계는 IT_Company 회의(_meetings/resume-ai-review/41_gap_plan.md, R4_gap_*.md).
--
--   app_gap_target   회원이 본 목표 하나 — kind 'job'(ref = '<사이트>-<번호>') | 'role'(ref = '<직군>|<경력 구간>').
--                    resume_id 는 마지막으로 견준 이력서(이력서를 지우면 NULL — 목표와 표시는 남는다).
--                    closed = 회원이 이 목표를 접었다(지우지 않고 목록에서 내린다).
--   app_gap_mark     목표의 항목 하나에 단 표시 — 공고 줄(line_hash = 정규화한 공고 줄 sha256 앞 16자, 공고 글은 공개 글)
--                    × 항목(learn: 배울 것 · project: 근거가 될 프로젝트 · line: 줄 자체('이미 있어요')).
--                    상태 todo → doing → done, 또는 dropped(+ 이유 코드). 증거 주소(블로그·GitHub) 하나와 200자 메모 —
--                    **모델에 보내지 않는다**(이 기능은 모델을 부르지 않는다). 끝냄은 표시일 뿐 '맞음'이 아니다 —
--                    다음 판의 글이 그 줄을 보여 줄 때만(코드가 다시 판정) 맞는 줄이 된다.
--   app_gap_event    화면 기록(숫자·코드만, 이력서 글 없음) — shown(줄 해시·상태 목록) · link_click · mark ·
--                    insert_to_resume · line_flip(앞 판에서 ○ 였던 줄이 새 판에서 ✓ — 코드가 계산하는 학습 신호) ·
--                    no_material(연결된 자료가 없는 줄 — 엔진 대기열 후보).
--
-- 보관: 목표·표시는 회원이 지울 때까지(DELETE /api/account/gap/targets/{id} → 표시·기록 CASCADE). 기록은 created_at 에서
-- 1년 — `python -m app.features.resume_gap.cleanup` 이 하루 한 번 지운다. 전부 app_user 에서 CASCADE — 탈퇴하면 한
-- 트랜잭션에 다 지워진다. 연락처 칸은 어느 표에도 없다.
--
-- 정합 쿼리(기대 0행):
--   SELECT count(*) FROM app_gap_mark m JOIN app_gap_target t ON t.id = m.target_id WHERE t.user_id <> m.user_id;
--   SELECT count(*) FROM app_gap_target t JOIN app_resume r ON r.id = t.resume_id WHERE r.user_id <> t.user_id;
--
-- 적용:  docker exec -i jobseeker-db psql -U jobseeker -d jobseeker -v ON_ERROR_STOP=1 < db/migrations/029_gap.sql
--        (두 번 돌려도 안전하다. 021·026·028 이 먼저 있어야 한다)

BEGIN;

CREATE TABLE IF NOT EXISTS app_gap_target (
    id              bigserial   PRIMARY KEY,
    user_id         bigint      NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
    kind            text        NOT NULL CHECK (kind IN ('job', 'role')),
    ref             text        NOT NULL CHECK (char_length(ref) BETWEEN 3 AND 200),
    resume_id       bigint      REFERENCES app_resume(id) ON DELETE SET NULL,
    title           text,                                   -- 공고 제목·직무 이름(공개 글) — 공고가 내려가도 목록에 보이게
    closed          boolean     NOT NULL DEFAULT false,
    created_at      timestamptz NOT NULL DEFAULT now(),
    last_viewed_at  timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT app_gap_target_uniq UNIQUE (user_id, kind, ref)
);
CREATE INDEX IF NOT EXISTS app_gap_target_user ON app_gap_target (user_id, last_viewed_at DESC);

CREATE TABLE IF NOT EXISTS app_gap_mark (
    id            bigserial   PRIMARY KEY,
    target_id     bigint      NOT NULL REFERENCES app_gap_target(id) ON DELETE CASCADE,
    user_id       bigint      NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
    line_hash     text        NOT NULL CHECK (line_hash ~ '^[0-9a-f]{16}$'),
    line_kind     text        NOT NULL CHECK (line_kind IN ('required', 'preferred')),
    item_kind     text        NOT NULL CHECK (item_kind IN ('learn', 'project', 'line')),
    item_ref      text        NOT NULL CHECK (char_length(item_ref) BETWEEN 1 AND 200),
    status        text        NOT NULL CHECK (status IN ('todo', 'doing', 'done', 'dropped')),
    reason        text        CHECK (reason IN ('not_relevant', 'too_big', 'already_have', 'wrong', 'other')),
    evidence_url  text        CHECK (evidence_url IS NULL OR (char_length(evidence_url) <= 300
                                                              AND evidence_url ~ '^https?://')),
    note          text        CHECK (note IS NULL OR char_length(note) <= 200),
    created_at    timestamptz NOT NULL DEFAULT now(),
    updated_at    timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT app_gap_mark_uniq UNIQUE (target_id, line_hash, item_kind, item_ref),
    CONSTRAINT app_gap_mark_reason CHECK (status = 'dropped' OR reason IS NULL)
);
CREATE INDEX IF NOT EXISTS app_gap_mark_user ON app_gap_mark (user_id);

CREATE TABLE IF NOT EXISTS app_gap_event (
    id          bigserial   PRIMARY KEY,
    user_id     bigint      NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
    target_id   bigint      NOT NULL REFERENCES app_gap_target(id) ON DELETE CASCADE,
    version_id  bigint      REFERENCES app_resume_version(id) ON DELETE SET NULL,
    event       text        NOT NULL CHECK (event IN ('shown', 'link_click', 'mark', 'insert_to_resume',
                                                      'line_flip', 'no_material')),
    line_hash   text        CHECK (line_hash IS NULL OR line_hash ~ '^[0-9a-f]{16}$'),
    item_kind   text,
    item_ref    text        CHECK (item_ref IS NULL OR char_length(item_ref) <= 200),
    status      text,
    lines       jsonb,                                      -- shown 만: [{h, k, s}] 줄 해시·종류·상태 코드(글 없음)
    gap_ver     text,
    created_at  timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS app_gap_event_target ON app_gap_event (target_id, event, created_at DESC);
CREATE INDEX IF NOT EXISTS app_gap_event_created ON app_gap_event (created_at);

COMMIT;
