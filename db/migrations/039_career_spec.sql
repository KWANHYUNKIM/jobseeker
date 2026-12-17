-- 039 — 합격·지원 스펙(독취사 카페 글에서 뽑은 칸 값): 같은 회사·직무에 붙은 사람들의 스펙 분포를 낸다.
--
-- 왜. `catch_capture/careers/dokchi.py` 가 모은 스펙은 `var/careers/dokchi_specs.jsonl` 파일로만 있었다.
-- 이력서 AI 검사(공고별)에서 '이 회사·직무에 서류를 붙은 사람들의 학점·어학·자격증'을 보여 주려면
-- 회사·직무군·채용 형태로 잘라 셀 수 있는 표가 필요하다.
--
-- 무엇을 담나. 글 한 편 = 한 줄. 원문·닉네임·학교 이름은 처음부터 받지 않았다(dokchi.py 머리말) —
-- 학교는 유형(전문대·4년제·대학원·고졸)과 국립 여부만. 화면에는 표본 5건 미만인 칸을 내지 않는다(backend).
--
-- 쓰는 쪽은 `python -m store.ingest.dokchi`(독취사 회차가 끝날 때마다 부른다). 같은 내용이면
-- content_hash 로 건너뛴다. 읽는 쪽은 backend `features/careers`(`/api/careers/specs`).
--
-- 적용:  docker exec -i jobseeker-db psql -U jobseeker -d jobseeker -v ON_ERROR_STOP=1 < db/migrations/039_career_spec.sql
--        (두 번 돌려도 안전하다)

BEGIN;

CREATE TABLE IF NOT EXISTS career_spec (
    article       text        PRIMARY KEY,            -- 카페 글 번호
    board         int         NOT NULL,               -- 카페 게시판(menuid)
    stage         text,                               -- 서류 · 필기 · 합격 · 서류탈락 · 평가요청
    period        text,                               -- 글에 적힌 지원 시기('2024년 하반기')
    year          int,                                -- period 에서 읽은 해(없으면 NULL)
    company       text,                               -- 대표 표기(별칭 정규화) 또는 글에 적힌 그대로
    company_key   text,                               -- core.normalize.company
    company_type  text,                               -- store.ingest.careers.company_type 과 같은 갈래
    grp           text,                               -- 그룹별 합격스펙 게시판의 그룹(삼성·SK…)
    role          text,
    job_family    text,                               -- IT·전산 · 품질 · 연구개발 · 설계·공정 · 생산·정비 · 영업·마케팅 · 서비스 · 사무·경영지원
    hire_type     text,                               -- 신입 · 경력 · 인턴 · 고졸·초대졸
    hire_guess    boolean     NOT NULL DEFAULT false, -- 상·하반기 공채라 신입으로 짐작했다
    school_type   text,                               -- 전문대 · 4년제 · 대학원 · 고졸
    national      boolean,
    major         text,
    gpa           numeric,                            -- 글에 적힌 학점(만점 표기 없으면 4.5 로 본다)
    toeic         int,
    speaking      text,                               -- 토스·오픽 등급
    certs         text[]      NOT NULL DEFAULT '{}',
    intern        boolean,
    abroad        boolean,
    activities    boolean,
    parttime      boolean,
    filled_by_llm text[]      NOT NULL DEFAULT '{}', -- 로컬 모델이 채운 칸(글에 그대로 있는 값만)
    opinions      jsonb,                              -- 스펙평가 게시판 댓글 집계(숫자만)
    collected_on  date,
    content_hash  text        NOT NULL,
    updated_at    timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS career_spec_company_idx ON career_spec (company_key);
CREATE INDEX IF NOT EXISTS career_spec_family_idx  ON career_spec (job_family, hire_type);
CREATE INDEX IF NOT EXISTS career_spec_type_idx    ON career_spec (company_type);

COMMIT;
