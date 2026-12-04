-- 023 — 회원의 외부 연동(Gmail 지원 메일 가져오기 · 카카오톡 알림)과, 가져온 지원 기록의 출처.
--
-- 왜. 대표 요청(2026-11-29): 다른 사이트(사람인·원티드·잡코리아·알바몬·공모전)에 낸 지원과 그 진행 상황을
-- 자동으로 모으고, 알바 '이력서 열람' 같은 소식을 카카오톡으로 받는다. 그리고 **연동마다 켜고·끄고·해제할 수
-- 있어야 한다**. 다른 사이트 비밀번호는 받지 않는다(약관·보안 — CLAUDE.md 회원 항목) — 사이트들이 보내는
-- 지원·열람·합격 메일을 사용자가 허락한 Gmail 에서 읽고, 알림은 카카오 '나에게 보내기'로 보낸다.
--
--   app_integration     회원 × 연동 한 줄. 해제(취소)하면 행을 지운다(토큰도 같이 사라진다).
--                       status: active(켜짐) · paused(꺼짐 — 연결은 두고 가져오기·알림만 멈춤).
--                       토큰은 암호문만 둔다(앱 키 INTEGRATION_KEY 로 암호화, 원문 없음).
--                       settings: 알림 종류별 켜기/끄기 등 — 화면이 고르는 값.
--   app_push_subscription  웹 푸시 — 기기(브라우저)마다 한 줄. 우리 서버가 직접 보낸다(무료, 카카오·문자 회사 없음).
--                       연동 'web_push' 를 해제하면 모든 기기 구독을 지운다.
--   app_application     source(manual·gmail·extension)와 source_ref(메일 id 등)를 더한다. 같은 메일을 두 번
--                       가져오지 않고, 해제할 때 '가져온 기록도 지우기'를 고를 수 있게 한다.
--
-- 적용:  docker exec -i jobseeker-db psql -U jobseeker -d jobseeker -v ON_ERROR_STOP=1 < db/migrations/023_integrations.sql
--        (두 번 돌려도 안전하다. 021·022 뒤에 적용)

BEGIN;

CREATE TABLE IF NOT EXISTS app_integration (
    user_id           bigint      NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
    provider          text        NOT NULL CHECK (provider IN ('gmail', 'kakao_talk', 'web_push')),
    status            text        NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'paused')),
    account_label     text,                    -- 화면 표시용(연결한 Gmail 주소·카카오 닉네임)
    access_token_enc  text,
    refresh_token_enc text,
    token_expires_at  timestamptz,
    scopes            text[]      NOT NULL DEFAULT '{}',
    settings          jsonb       NOT NULL DEFAULT '{}',
    connected_at      timestamptz NOT NULL DEFAULT now(),
    updated_at        timestamptz NOT NULL DEFAULT now(),
    last_sync_at      timestamptz,
    last_error        text,
    PRIMARY KEY (user_id, provider)
);

CREATE TABLE IF NOT EXISTS app_push_subscription (
    id          bigserial   PRIMARY KEY,
    user_id     bigint      NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
    endpoint    text        NOT NULL UNIQUE,
    p256dh      text        NOT NULL,
    auth        text        NOT NULL,
    ua_label    text,
    created_at  timestamptz NOT NULL DEFAULT now(),
    last_ok_at  timestamptz,
    fail_count  int         NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS app_push_subscription_user ON app_push_subscription (user_id);

ALTER TABLE app_application ADD COLUMN IF NOT EXISTS source text NOT NULL DEFAULT 'manual';
ALTER TABLE app_application ADD COLUMN IF NOT EXISTS source_ref text;
DO $$ BEGIN
    ALTER TABLE app_application ADD CONSTRAINT app_application_source_chk
        CHECK (source IN ('manual', 'gmail', 'extension'));
EXCEPTION WHEN duplicate_object THEN NULL; END $$;
CREATE UNIQUE INDEX IF NOT EXISTS app_application_source_uniq
    ON app_application (user_id, source, source_ref) WHERE source_ref IS NOT NULL;

COMMIT;
