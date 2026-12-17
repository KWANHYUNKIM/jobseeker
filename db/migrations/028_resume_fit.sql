SET lock_timeout = '3s';
-- 028 — 이력서로 맞는 회사 찾기(fit 카드)와 지원 권유 — 이력서 프로필·벡터·보여 준 목록(노출 기록)·지원 연결.
--
-- 왜. 대표 요청(2026-12-09): "이력서 전부 다 작성하게되면 내 이력서로 일단은 어떤 회사에 지원했을때 가장 적합한지
-- 찾아주는 기능도 만들어주라." / "어떤 회사 지원했을때 맞을지도 찾아주고, 지원해보라고 권유도 해줬으면 좋겠다."
-- / "자동으로 나오도록해주면 된다 내 경험으로 해서 얼마나 비슷한지에 대해서". 머신러닝(C3 fit ranker)은 정해진
-- 방향이라 무엇을 몇 번째에 보여 줬고 무엇을 눌렀나를 첫날부터 남긴다(나중에 채울 수 없다).
-- 설계는 IT_Company 회의(_meetings/resume-ai-review/10_plan.md §2.5, R1_ranking §2–§11, R1_analyst S10–S12).
--
--   app_resume_profile    이력서 판 하나에서 **코드로** 뽑은 값 — 기술(공고 기술 사전과 맞춘 이름), 경력 연수(경력 칸의
--                         기간), 신입 여부, 직군(관심 분야에서). 모델이 만든 값이 아니다. 연락처 칸은 읽지 않는다.
--   app_resume_vector     같은 판의 bge-m3 벡터 ≤5개(프로필 한 줄 + 경력·프로젝트 묶음 ≤4). 로컬 Ollama 로만 만든다.
--   app_fit_list          카드 목록을 한 번 보여 준 기록(노출 한 번) — 판·후보 수·필터별로 빠진 수·레시피 판.
--   app_fit_list_item     카드 한 장 — 자리(position), 세 목록의 순위·합친 순위, 이유 코드·근거 줄, 권유 여부,
--                         그리고 눌렀나·관심 없음·지원함(S11·S12). 점수·확률은 저장도 표시도 하지 않는다.
--   app_application       + from_list_id·from_position — 카드에서 지원 기록을 만들었을 때 어느 목록의 몇 번째였나.
--
-- 보관: 목록·카드 줄은 shown_at(만든 때)에서 1년(대표 결정 D-20) — `python -m app.features.resume_fit.cleanup` 이
-- 하루 한 번 지운다. 프로필·벡터는 판과 같이 간다(판을 지우면 CASCADE). 전부 app_user 에서 CASCADE — 탈퇴하면
-- 한 트랜잭션에 다 지워진다. 카드 줄의 근거(reasons)에는 공고 줄과 이력서 줄 **번호**만 있고 이력서 글은 없다.
--
-- 정합 쿼리(기대 0행):
--   SELECT count(*) FROM app_application a JOIN app_fit_list l ON l.id = a.from_list_id WHERE l.user_id <> a.user_id;
--   SELECT count(*) FROM app_fit_list_item i JOIN app_fit_list l ON l.id = i.list_id WHERE l.user_id <> i.user_id;
--
-- 적용:  docker exec -i jobseeker-db psql -U jobseeker -d jobseeker -v ON_ERROR_STOP=1 < db/migrations/028_resume_fit.sql
--        (두 번 돌려도 안전하다. 021·025·026 과 pgvector(vector 확장)가 먼저 있어야 한다)

BEGIN;

CREATE TABLE IF NOT EXISTS app_resume_profile (
    version_id     bigint      PRIMARY KEY REFERENCES app_resume_version(id) ON DELETE CASCADE,
    user_id        bigint      NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
    resume_id      bigint      NOT NULL REFERENCES app_resume(id) ON DELETE CASCADE,
    stacks         text[]      NOT NULL DEFAULT '{}',     -- 공고 기술 사전(job_facet.stacks)의 표기
    years          smallint,                              -- 경력 칸의 기간을 합친 햇수. 모르면 NULL
    entry          boolean,                               -- 신입(경력 칸이 비었음). 모르면 NULL
    role_groups    text[]      NOT NULL DEFAULT '{}',     -- app_preference.roles 를 그때 옮겨 둔 것
    n_chunks       smallint    NOT NULL DEFAULT 0,
    long_chunk     boolean     NOT NULL DEFAULT false,    -- 경력·프로젝트 글이 합쳐 200자 이상인가(콜드 스타트 판정)
    extractor_ver  text        NOT NULL,
    created_at     timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT app_resume_profile_sizes CHECK (cardinality(stacks) <= 80 AND cardinality(role_groups) <= 11
                                               AND (years IS NULL OR years BETWEEN 0 AND 60))
);
CREATE INDEX IF NOT EXISTS app_resume_profile_user ON app_resume_profile (user_id);

CREATE TABLE IF NOT EXISTS app_resume_vector (
    version_id   bigint      NOT NULL REFERENCES app_resume_version(id) ON DELETE CASCADE,
    user_id      bigint      NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
    chunk_no     smallint    NOT NULL CHECK (chunk_no BETWEEN 0 AND 4),
    kind         text        NOT NULL CHECK (kind IN ('profile', 'career', 'project')),
    n_chars      integer     NOT NULL,
    embedding    vector(1024) NOT NULL,
    model        text        NOT NULL,
    created_at   timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (version_id, chunk_no)
);
CREATE INDEX IF NOT EXISTS app_resume_vector_user ON app_resume_vector (user_id);

CREATE TABLE IF NOT EXISTS app_fit_list (
    id              bigserial   PRIMARY KEY,
    user_id         bigint      NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
    resume_id       bigint      NOT NULL REFERENCES app_resume(id) ON DELETE CASCADE,
    version_id      bigint      NOT NULL REFERENCES app_resume_version(id) ON DELETE CASCADE,
    surface         text        NOT NULL DEFAULT 'resume_workspace'
                    CHECK (surface IN ('resume_workspace', 'resume_list')),
    status          text        NOT NULL CHECK (status IN ('ok', 'empty', 'cold')),
    recipe_ver      text        NOT NULL,                 -- 필터·목록·합치기·권유 규칙의 판
    embed_model     text,
    embedded        boolean     NOT NULL DEFAULT false,
    profile_hash    text,                                 -- REVIEW_HMAC_KEY 로 만든 HMAC(맨 해시 아님), 키가 없으면 NULL
    n_candidates    integer     NOT NULL DEFAULT 0,       -- 필터 전 모집중 공고 수
    n_passed        integer     NOT NULL DEFAULT 0,       -- 필터를 통과한 공고 수
    filters         jsonb       NOT NULL DEFAULT '{}',    -- 건 필터와 필터마다 빠진 수(숫자·코드만)
    shown_at        timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS app_fit_list_user_version ON app_fit_list (user_id, version_id, shown_at DESC);
CREATE INDEX IF NOT EXISTS app_fit_list_shown ON app_fit_list (shown_at);

CREATE TABLE IF NOT EXISTS app_fit_list_item (
    id              bigserial   PRIMARY KEY,
    list_id         bigint      NOT NULL REFERENCES app_fit_list(id) ON DELETE CASCADE,
    user_id         bigint      NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
    position        smallint    NOT NULL CHECK (position BETWEEN 1 AND 20),
    company_id      bigint      NOT NULL,
    job_id          bigint      NOT NULL,
    group_job_ids   bigint[]    NOT NULL DEFAULT '{}',    -- 같은 공고로 묶인 사본들
    rank_vector     integer,                              -- 세 목록에서의 순위(없으면 NULL)
    rank_stack      integer,
    rank_coverage   integer,
    rank_fused      integer     NOT NULL,                 -- RRF(k=60)로 합친 순서
    band            text        NOT NULL CHECK (band IN ('high', 'mid', 'some')),
    reason_codes    text[]      NOT NULL DEFAULT '{}',
    reasons         jsonb       NOT NULL DEFAULT '{}',    -- 공고 줄(공개 글)·이력서 줄 번호·개수. 이력서 글은 없다
    nudge           boolean     NOT NULL DEFAULT false,
    nudge_trigger   text,
    clicked_at      timestamptz,
    dismissed_at    timestamptz,
    applied_at      timestamptz,
    application_id  bigint      REFERENCES app_application(id) ON DELETE SET NULL,
    CONSTRAINT app_fit_list_item_pos UNIQUE (list_id, position)
);
CREATE INDEX IF NOT EXISTS app_fit_list_item_user ON app_fit_list_item (user_id, company_id);

ALTER TABLE app_application
    ADD COLUMN IF NOT EXISTS from_list_id  bigint REFERENCES app_fit_list(id) ON DELETE SET NULL,
    ADD COLUMN IF NOT EXISTS from_position smallint;

COMMIT;
