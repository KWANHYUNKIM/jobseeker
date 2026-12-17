-- 040 고쳐 쓰기 예시 문장(RAG) — compose 가 문장을 다듬을 때 같은 종류의 결함을 잘 고친 남의 문장 몇 개를 '꼴'로 보여 준다.
--
-- 왜: 외부 채점에서 충실도는 높은데(2.85/3) 채용 가치가 낮았다(2.2/3). 규칙만으로는 사람이 쓴 이력서 문장의 꼴
--     (무엇을 → 어떻게 → 결과, 끝맺음, 길이)이 나오지 않는다. 사람이 쓴 문장을 보여 주면 AI 말투가 덜하다.
-- 예시의 사실·숫자·이름은 문장에 들어가면 안 된다 — C1·C2(지어냄)와 C10(베끼기, checks.copied)이 막는다.
-- 회원 글이 아니다(공개 자료에서 추리고 이름·연락처를 지운 문장). 회원 이력서는 이 표에 넣지 않는다.

CREATE TABLE IF NOT EXISTS app_review_exemplar (
    id           bigserial   PRIMARY KEY,
    rubric_id    text        NOT NULL,                    -- 이 문장이 잘 보여 주는 꼴(R-METRIC-01 · R-ROLE-01 …)
    role_group   text,                                    -- 백엔드·프론트엔드 … (없으면 공통)
    text         text        NOT NULL CHECK (char_length(text) BETWEEN 8 AND 300),
    source       text        NOT NULL,                    -- 어디서 왔나(github · career_post · curated …)
    source_ref   text,                                    -- 원본 위치(URL 등) — 지울 요청이 오면 이걸로 찾는다
    text_sha256  text        NOT NULL UNIQUE,
    embedding    vector(1024),                            -- bge-m3, L2 정규화(search.embedding 과 같다)
    created_at   timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS app_review_exemplar_rubric ON app_review_exemplar (rubric_id);
CREATE INDEX IF NOT EXISTS app_review_exemplar_trgm ON app_review_exemplar USING gin (text gin_trgm_ops);

-- 어떤 예시를 보여 줬는지(판끼리 비교·지울 요청), 베끼기 탈락(c10_copy).
ALTER TABLE app_review_compose ADD COLUMN IF NOT EXISTS exemplar_ids bigint[];
ALTER TABLE app_review_compose DROP CONSTRAINT IF EXISTS app_review_compose_drop_reason_check;
ALTER TABLE app_review_compose ADD CONSTRAINT app_review_compose_drop_reason_check CHECK (drop_reason IN (
    'c1_number', 'c2_name', 'c3_lost', 'c4_wording', 'c5_shape', 'c5_same', 'c5_empty', 'c6_puff', 'c7_math',
    'c8_thin', 'c9_grammar', 'c10_copy'));
