-- 038 LLM 이 찾은 회사 근무지 주소(공고 본문 → 브이월드 장소 검색) — 채용 지도가 구 단위 대략 핀 대신 정확 핀을 찍게 한다.
--
-- 왜: 지도 주소는 근무지 칸의 도로명 → 본문 정규식(jobs.repository.BODY_ADDR) → 회사 사실 주소 순으로 찾는데,
--     정규식은 '시도 시군구 도로명 번호' 꼴만 잡아 지번('가산동 371-28')·앞이 잘린 주소·OCR 로 깨진 글자 사이의
--     주소를 놓쳤다. 국내 회사 절반 가까이가 상세 주소 없이 찍혔다.
-- 쓰는 쪽: backend `python -m app.features.geo.addr_llm`(로컬 Ollama). source='jd' 는 근거 구절이 본문에 그대로 있고
--     번지가 그 구절에 있고 공고의 시군구가 주소에 있을 때, source='vworld' 는 본문에 주소가 없어 브이월드
--     장소 검색에서 회사명이 같고 공고의 시군구에 있는 등록 장소를 골랐을 때(지도는 '회사 주소'로 보인다).
--     둘 다 브이월드가 좌표를 찾을 때만 address 를 채운다. 못 찾으면 address 를 비워 남기고,
--     seen 에 없는 새 공고가 생길 때만 다시 묻는다. 읽는 쪽: backend `/api/jobs/map`.
-- 적용:  docker exec -i jobseeker-db psql -U jobseeker -d jobseeker -v ON_ERROR_STOP=1 < db/migrations/038_company_addr.sql
--        (두 번 돌려도 안전하다)

CREATE TABLE IF NOT EXISTS company_addr (
    company_key text PRIMARY KEY,                     -- company_fact 와 같은 회사명 정규화(co_norm)
    address     text,                                 -- NULL = 읽은 공고에서 못 찾았다
    source      text,                                 -- 'posting'(공고 원본 근무지 칸) | 'company_page'(사람인 기업정보) | 'jd' | 'kakao' | 'vworld'
    quote       text,                                 -- jd: 주소가 적힌 본문 구절(그대로), vworld: 고른 등록 장소 이름·업종
    seen        text[]      NOT NULL DEFAULT '{}',    -- 읽은 공고 '<사이트>-<pid>'
    model       text        NOT NULL,
    updated_at  timestamptz NOT NULL DEFAULT now()
);
