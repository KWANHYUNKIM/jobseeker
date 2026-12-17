SET lock_timeout = '3s';
-- 027 — 내 이력서 자동 저장 초안(app_resume_draft).
--
-- 왜. 대표 결정(2026-12-09, 입력 폼 시안 A + C): "자동저장 기능도 만들어두고". 이력서 글은 localStorage·
-- sessionStorage·IndexedDB·주소·console 어디에도 두지 않는다는 이 기능의 규칙 때문에 자동 저장은 서버에 둔다.
-- 설계는 IT_Company 회의(_meetings/resume-ai-review/R3_uiux_form.md, 30_api_for_frontend.md "Drafts").
--
--   app_resume_draft   적는 중인 폼 상태 한 벌. 판(app_resume_version)이 아니다 — 점검·지원·학습에 쓰지 않고,
--                      워커·모델·로그로 가지 않는다. 회원 한 명에 이력서마다 하나(resume_id) + 아직 만들지 않은
--                      '새 이력서'의 초안 하나(resume_id NULL) — 아래 부분 유일 색인 둘.
--                      form 은 화면이 정한 모양의 jsonb(블록·줄), 64KiB 까지. rev 는 낙관적 잠금 번호
--                      (낡은 rev 로 쓰면 API 가 409). 판을 저장하면 그 이력서의 초안은 같은 트랜잭션에서 지운다.
-- 이력서를 지우거나 탈퇴하면 CASCADE 로 같이 지워진다.
--
-- 적용:  docker exec -i jobseeker-db psql -U jobseeker -d jobseeker -v ON_ERROR_STOP=1 < db/migrations/027_resume_draft.sql
--        (두 번 돌려도 안전하다. 021·026 이 먼저 있어야 한다)

BEGIN;

CREATE TABLE IF NOT EXISTS app_resume_draft (
    id          bigserial   PRIMARY KEY,
    user_id     bigint      NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
    resume_id   bigint      REFERENCES app_resume(id) ON DELETE CASCADE,
    form        jsonb       NOT NULL,
    title       text        NOT NULL DEFAULT '',
    base_seq    integer,
    rev         integer     NOT NULL DEFAULT 1,
    updated_at  timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT app_resume_draft_form_size CHECK (octet_length(form::text) <= 65536),
    CONSTRAINT app_resume_draft_title_len CHECK (char_length(title) <= 80),
    CONSTRAINT app_resume_draft_base_seq CHECK (base_seq IS NULL OR base_seq >= 0),
    CONSTRAINT app_resume_draft_rev CHECK (rev >= 1)
);
CREATE UNIQUE INDEX IF NOT EXISTS app_resume_draft_resume_uniq
    ON app_resume_draft (user_id, resume_id) WHERE resume_id IS NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS app_resume_draft_new_uniq
    ON app_resume_draft (user_id) WHERE resume_id IS NULL;
CREATE INDEX IF NOT EXISTS app_resume_draft_resume ON app_resume_draft (resume_id);

COMMIT;
