-- 022 — 로그인·세션 강화와 간편로그인(카카오·네이버·구글). AppSec spec_v1(11_Authentication_Session_Login) §9.
--
-- 왜. 021 의 회원 기능은 실패 제한이 프로세스 메모리에 프록시 IP 하나로 묶여(8번 틀리면 전원 잠김),
-- 세션은 30일 고정이라 유휴 만료·기기 목록·다른 기기 로그아웃·재인증이 없었고, 탈퇴와 동의 기록,
-- 인증 이벤트(감사)도 없었다. 사용자는 버튼 한 번(간편로그인)으로 들어오고 이메일·비밀번호는 두 번째 길이다.
--
--   app_user        소셜 전용 회원은 email·pw_hash 가 없다(NULL). 동의(버전·시각·만 14세)와 비밀번호 바꾼 때·마지막 로그인.
--   app_session     공개 sid(기기 목록·개별 종료용 — 쿠키 토큰은 어디에도 안 싣는다), 유휴 만료(last_seen_at),
--                   재인증 시각(auth_at), 로그인 방법, 기기 표시(ua 앞 200자, ip /24·/48).
--   app_identity    소셜 신원 — (provider, subject) 가 열쇠. 이메일로 자동 병합하지 않는다(D8). 이메일은 참고용.
--   app_oauth_flow  진행 중인 간편로그인(10분, 1회용). 열쇠는 브라우저 쿠키 값의 sha256.
--   app_auth_fail   로그인 실패 제한(키는 이메일·IP 의 해시 — 원문 없음). 1일 지나면 지운다.
--   app_auth_event  인증 이벤트. user_id 에 외래키가 없다 — 탈퇴 뒤에는 NULL 로 바꿔 익명으로 1년 남긴다.
--                   비밀번호·토큰·OAuth code/state·쿠키·이메일 원문은 남기지 않는다.
--
-- 적용(021 다음):  docker exec -i jobseeker-db psql -U jobseeker -d jobseeker -v ON_ERROR_STOP=1 < db/migrations/022_auth_hardening.sql
--                  (두 번 돌려도 안전하다)

BEGIN;

-- 회원: 소셜 전용이면 이메일·비밀번호가 없다. 동의 기록.
ALTER TABLE app_user ALTER COLUMN email   DROP NOT NULL;
ALTER TABLE app_user ALTER COLUMN pw_hash DROP NOT NULL;
ALTER TABLE app_user ADD COLUMN IF NOT EXISTS consent_version text;
ALTER TABLE app_user ADD COLUMN IF NOT EXISTS consent_at      timestamptz;
ALTER TABLE app_user ADD COLUMN IF NOT EXISTS age14_at        timestamptz;
ALTER TABLE app_user ADD COLUMN IF NOT EXISTS pw_changed_at   timestamptz;
ALTER TABLE app_user ADD COLUMN IF NOT EXISTS last_login_at   timestamptz;
-- app_user_email_uniq(021)는 NULL 을 여럿 허용한다(PostgreSQL 기본) — 그대로 둔다.

-- 세션: 공개 sid, 유휴·재인증 시각, 기기 표시용 정보.
ALTER TABLE app_session ADD COLUMN IF NOT EXISTS sid          text;
UPDATE app_session SET sid = md5(random()::text || token_hash) WHERE sid IS NULL;
ALTER TABLE app_session ALTER COLUMN sid SET NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS app_session_sid ON app_session (sid);
ALTER TABLE app_session ADD COLUMN IF NOT EXISTS last_seen_at timestamptz NOT NULL DEFAULT now();
ALTER TABLE app_session ADD COLUMN IF NOT EXISTS auth_at      timestamptz NOT NULL DEFAULT now();
ALTER TABLE app_session ADD COLUMN IF NOT EXISTS method       text NOT NULL DEFAULT 'password'
    CHECK (method IN ('password', 'kakao', 'naver', 'google'));
ALTER TABLE app_session ADD COLUMN IF NOT EXISTS ua           text;      -- 앞 200자
ALTER TABLE app_session ADD COLUMN IF NOT EXISTS ip_prefix    text;      -- /24, /48

-- 소셜 신원: (provider, subject)가 유일한 열쇠. 이메일은 참고용.
CREATE TABLE IF NOT EXISTS app_identity (
    id              bigserial   PRIMARY KEY,
    user_id         bigint      NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
    provider        text        NOT NULL CHECK (provider IN ('kakao', 'naver', 'google')),
    subject         text        NOT NULL CHECK (subject <> ''),
    email           text,
    email_verified  boolean     NOT NULL DEFAULT false,
    created_at      timestamptz NOT NULL DEFAULT now(),
    last_login_at   timestamptz,
    UNIQUE (provider, subject),
    UNIQUE (user_id, provider)
);

-- OAuth 진행 중 상태(10분, 1회용). id_hash = sha256(dg_oauth 쿠키 값).
CREATE TABLE IF NOT EXISTS app_oauth_flow (
    id_hash        text        PRIMARY KEY,
    provider       text        NOT NULL CHECK (provider IN ('kakao', 'naver', 'google')),
    intent         text        NOT NULL CHECK (intent IN ('login', 'link', 'reauth')),
    stage          text        NOT NULL DEFAULT 'start' CHECK (stage IN ('start', 'signup')),
    state          text        NOT NULL,
    nonce          text        NOT NULL,
    code_verifier  text        NOT NULL,
    user_id        bigint      REFERENCES app_user(id) ON DELETE CASCADE,
    next_path      text        NOT NULL DEFAULT '/me',
    profile        jsonb,                       -- stage='signup': subject·email·email_verified·name
    created_at     timestamptz NOT NULL DEFAULT now(),
    expires_at     timestamptz NOT NULL
);
CREATE INDEX IF NOT EXISTS app_oauth_flow_exp ON app_oauth_flow (expires_at);

-- 실패 제한(키는 해시). 1일 지나면 지운다.
CREATE TABLE IF NOT EXISTS app_auth_fail (
    key_hash  text        NOT NULL,
    at        timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS app_auth_fail_key ON app_auth_fail (key_hash, at);

-- 인증 이벤트(감사). user_id 에 외래키를 두지 않는다 — 탈퇴 뒤에도 익명으로 남긴다.
CREATE TABLE IF NOT EXISTS app_auth_event (
    id          bigserial   PRIMARY KEY,
    at          timestamptz NOT NULL DEFAULT now(),
    user_id     bigint,
    kind        text        NOT NULL,
    method      text,
    ok          boolean     NOT NULL DEFAULT true,
    ip_prefix   text,
    ua          text,
    email_hash  text,
    detail      text
);
CREATE INDEX IF NOT EXISTS app_auth_event_user ON app_auth_event (user_id, at DESC);
CREATE INDEX IF NOT EXISTS app_auth_event_at   ON app_auth_event (at);

COMMIT;
