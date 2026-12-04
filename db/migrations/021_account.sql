-- 021 — 회원(가입·로그인 세션)과 '내 정보'(내 지원 기록·이력서별 성과).
--
-- 왜. 뷰어는 공고·IT 알바·공모전·외주를 모아 보여 주기만 했다. 실제로 지원한 뒤에는
-- "어디까지 갔나(서류·과제·면접·최종)", "어떤 이력서로 냈을 때 붙었나"를 따로 적어 두는 곳이
-- 없었다. 회원 한 명이 자기 지원 기록을 모으고, 단계가 바뀐 순간을 남기고, 이력서별로 센다.
--
-- 이 표들만은 backend(`features/account`)가 **쓴다** — backend 가 읽기만 한다는 규칙의 유일한
-- 예외다. 쓰는 범위는 app_* 표뿐이고 정본(job·project…)은 건드리지 않는다. 공고와는
-- 느슨하게 잇는다(ref_kind + ref_id, 외래키 없음) — 공고가 지워지거나 id 가 바뀌어도 기록은 남는다.
--
--   app_user                회원. 비밀번호는 scrypt 해시만 둔다.
--   app_session             로그인 세션. 쿠키 토큰의 sha256 만 둔다(토큰 원문 없음).
--   app_resume              내 이력서(버전 이름·메모·링크). 파일은 받지 않는다.
--   app_application         지원 한 건 — 무엇에(공고/알바/공모전/외주/직접), 어떤 이력서로, 지금 단계.
--   app_application_event   단계가 바뀐 순간(언제 서류 합격했나…) — '어디까지 도달' 의 근거.
--
-- 적용:  docker exec -i jobseeker-db psql -U jobseeker -d jobseeker -v ON_ERROR_STOP=1 < db/migrations/021_account.sql
--        (두 번 돌려도 안전하다)

BEGIN;

CREATE TABLE IF NOT EXISTS app_user (
    id          bigserial   PRIMARY KEY,
    email       text        NOT NULL,
    name        text        NOT NULL,
    pw_hash     text        NOT NULL,
    created_at  timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT app_user_email_lower CHECK (email = lower(btrim(email)))
);
CREATE UNIQUE INDEX IF NOT EXISTS app_user_email_uniq ON app_user (email);

CREATE TABLE IF NOT EXISTS app_session (
    token_hash  text        PRIMARY KEY,
    user_id     bigint      NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
    created_at  timestamptz NOT NULL DEFAULT now(),
    expires_at  timestamptz NOT NULL
);
CREATE INDEX IF NOT EXISTS app_session_user ON app_session (user_id);

CREATE TABLE IF NOT EXISTS app_resume (
    id          bigserial   PRIMARY KEY,
    user_id     bigint      NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
    title       text        NOT NULL CHECK (btrim(title) <> ''),
    url         text,
    note        text,
    created_at  timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS app_resume_user ON app_resume (user_id);

CREATE TABLE IF NOT EXISTS app_application (
    id          bigserial   PRIMARY KEY,
    user_id     bigint      NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
    ref_kind    text        NOT NULL DEFAULT 'manual'
                CHECK (ref_kind IN ('job', 'alba', 'contest', 'freelance', 'manual')),
    ref_id      text,                                  -- 뷰어의 키(공고 site-pid, 알바 id …)
    title       text        NOT NULL CHECK (btrim(title) <> ''),
    company     text,
    url         text,
    resume_id   bigint      REFERENCES app_resume(id) ON DELETE SET NULL,
    stage       text        NOT NULL DEFAULT 'applied'
                CHECK (stage IN ('applied', 'doc_pass', 'test', 'interview', 'offer', 'rejected', 'withdrawn')),
    reached     text        NOT NULL DEFAULT 'applied'  -- 떨어지기 전까지 가장 멀리 간 단계
                CHECK (reached IN ('applied', 'doc_pass', 'test', 'interview', 'offer')),
    applied_on  date        NOT NULL DEFAULT CURRENT_DATE,
    note        text,
    created_at  timestamptz NOT NULL DEFAULT now(),
    updated_at  timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS app_application_user ON app_application (user_id, applied_on DESC);
-- 같은 공고를 두 번 담지 않는다(직접 적은 것은 ref_id 가 없어 걸리지 않는다).
CREATE UNIQUE INDEX IF NOT EXISTS app_application_ref_uniq
    ON app_application (user_id, ref_kind, ref_id) WHERE ref_id IS NOT NULL;

CREATE TABLE IF NOT EXISTS app_application_event (
    id              bigserial   PRIMARY KEY,
    application_id  bigint      NOT NULL REFERENCES app_application(id) ON DELETE CASCADE,
    stage           text        NOT NULL,
    on_date         date        NOT NULL DEFAULT CURRENT_DATE,
    note            text,
    created_at      timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS app_application_event_app ON app_application_event (application_id, on_date);

COMMIT;
