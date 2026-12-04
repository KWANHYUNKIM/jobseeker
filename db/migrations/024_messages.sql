-- 024 — 메시지함: 회원이 받은 연락·알림을 한곳에 모은다.
--
-- 왜. 대표 요청(2026-11-29): 알바는 당근·알바천국·문자로 연락이 와서 매번 앱을 열어 봐야 한다. 한곳에서 보고,
-- 어느 지원에 온 연락인지 이어 두고 싶다. 다른 사이트 비밀번호는 받지 않는다(약관·보안 — CLAUDE.md) —
-- 그래서 들어오는 길은 셋이다:
--   system   우리가 보낸 알림(웹 푸시) 사본 — 기기가 꺼져 있어 못 받은 것도 여기 남는다
--   gmail    Gmail 연동이 가져온 지원·열람·합격 메일(키가 오면)
--   paste    사용자가 당근 채팅·문자·알바천국 메시지를 붙여 넣은 것(보낸 곳을 고른다)
-- application_id 로 지원 기록에 잇는다(지원을 지우면 연결만 끊긴다).
--
-- 적용:  docker exec -i jobseeker-db psql -U jobseeker -d jobseeker -v ON_ERROR_STOP=1 < db/migrations/024_messages.sql

BEGIN;

CREATE TABLE IF NOT EXISTS app_message (
    id              bigserial   PRIMARY KEY,
    user_id         bigint      NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
    source          text        NOT NULL CHECK (source IN ('system', 'gmail', 'paste')),
    sender          text,                       -- 보낸 곳: 당근·알바천국·알바몬·문자·회사 이름 …
    kind            text,                       -- 알림 종류(viewed·stage·new_alba·test …) — system 만
    title           text        NOT NULL CHECK (btrim(title) <> ''),
    body            text,
    url             text,
    application_id  bigint      REFERENCES app_application(id) ON DELETE SET NULL,
    received_at     timestamptz NOT NULL DEFAULT now(),
    read_at         timestamptz,
    source_ref      text,                       -- gmail 메시지 id 등(중복 방지)
    post            jsonb,                      -- 짐작한 공고(크롤한 알바 공고 요약: id·제목·주소·지역·급여) — matcher.py
    match_why       text[]      NOT NULL DEFAULT '{}',   -- 왜 그렇게 짐작했나(화면에 보인다)
    auto_linked     boolean     NOT NULL DEFAULT false   -- 지원 연결을 사람이 아니라 짐작으로 했다
);
CREATE INDEX IF NOT EXISTS app_message_user ON app_message (user_id, received_at DESC);
CREATE INDEX IF NOT EXISTS app_message_unread ON app_message (user_id) WHERE read_at IS NULL;
CREATE UNIQUE INDEX IF NOT EXISTS app_message_source_uniq ON app_message (user_id, source, source_ref) WHERE source_ref IS NOT NULL;

COMMIT;
