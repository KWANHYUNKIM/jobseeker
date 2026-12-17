SET lock_timeout = '3s';
-- 031 — 빈칸 화면의 목표에 '회사'를 더한다(회사 한 곳 × 직군).
--
-- 왜. 대표 요청(2026-12-09): "직무 선택 뿐만아니라 회사 에 그 직종 선택도 할수있도록해줘야한다." — 직무 전체·공고 한 건 말고도
-- 회사 하나와 그 회사의 직군(백엔드·데이터…)을 목표로 골라 견준다. 설계는 IT_Company 회의
-- (_meetings/resume-ai-review/R4_gap_ranking.md §2 — 그 회사의 모집중·묶은 공고를 합쳐 '공고 N건 중 k건', mv_company_stack 은 쓰지 않는다).
--
--   app_gap_target.kind   'job' | 'role' | **'company'**(ref = '<company_id>|<직군>', 직군 전체는 '<company_id>|*').
--                         표시(app_gap_mark)·기록(app_gap_event)은 029·030 그대로 — 회사 목표도 같은 줄 해시를 쓴다.
--
-- 새 표·새 칸은 없다. 029 의 이름 없는 CHECK(PostgreSQL 이 붙인 이름 app_gap_target_kind_check)를 넓힌 것으로 바꾼다.
--
-- 정합 쿼리(기대 0행):
--   SELECT count(*) FROM app_gap_target WHERE kind = 'company' AND ref !~ '^[0-9]+\|';
--
-- 적용:  docker exec -i jobseeker-db psql -U jobseeker -d jobseeker -v ON_ERROR_STOP=1 < db/migrations/031_gap_company.sql
--        (두 번 돌려도 안전하다. 029 가 먼저 있어야 한다)

BEGIN;

ALTER TABLE app_gap_target DROP CONSTRAINT IF EXISTS app_gap_target_kind_check;
ALTER TABLE app_gap_target ADD CONSTRAINT app_gap_target_kind_check CHECK (kind IN ('job', 'role', 'company'));

COMMIT;
