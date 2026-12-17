-- 035 답변 기반 고쳐 쓰기(compose) — 사실 확인 카드(ask_fact)에 회원이 답을 적으면, 원문 + 그 답으로 한 문장을 다시 쓴다.
--
-- 왜: 답을 적어도 '원문 (답, 답)' 으로 괄호에 붙일 뿐이었고, 답은 화면에만 있다가 사라졌다.
--     답은 회원이 준 사실이다 — 다음 판·다른 공고에서 다시 쓰고, 고쳐 쓰기 품질을 재는 재료가 된다.
-- 모델은 8771 요청 안에서 부르지 않는다: 8771 은 줄만 넣고 워커(resume_review.worker)가 채운다(026 과 같은 길).
-- 회원·항목이 지워지면 같이 지워진다(ON DELETE CASCADE). 글은 이 표와 app_resume_version 밖으로 나가지 않는다.
--
-- 재는 것: 검증 통과율·탈락 이유(drop_reason, C1~C9) · 반영률(outcome) · 판끼리 비교(prompt_ver·model_digest).

CREATE TABLE IF NOT EXISTS app_review_compose (
    id             bigserial   PRIMARY KEY,
    item_id        bigint      NOT NULL REFERENCES app_review_item(id) ON DELETE CASCADE,
    user_id        bigint      NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
    qa             jsonb       NOT NULL,                  -- [{q, a}] 질문(우리가 낸 글)과 회원 답
    qa_sha256      text        NOT NULL,                  -- HMAC(item_id, qa) — 같은 답이면 다시 돌리지 않는다
    status         text        NOT NULL DEFAULT 'queued' CHECK (status IN ('queued', 'running', 'done', 'failed')),
    attempt        int         NOT NULL DEFAULT 0,
    lease_until    timestamptz,
    sentence       text,                                  -- 검증(C1~C9)을 통과한 문장. 못 넘었으면 NULL
    drop_reason    text        CHECK (drop_reason IN ('c1_number', 'c2_name', 'c3_lost', 'c4_wording', 'c5_shape',
                                                      'c5_same', 'c5_empty', 'c6_puff', 'c7_math', 'c8_thin', 'c9_grammar')),
    dropped_text   text,                                  -- 검증에서 버린 모델 문장(회원에게 안 나간다) — 프롬프트를 고치는 재료
    error_code     text        CHECK (error_code IN ('model_timeout', 'schema_invalid')),
    outcome        text        CHECK (outcome IN ('accepted', 'edited', 'fallback', 'rejected')),
    outcome_at     timestamptz,
    prompt_ver     text        NOT NULL,
    model          text,
    model_digest   text,
    tokens_in      int,
    tokens_out     int,
    latency_ms     int,
    created_at     timestamptz NOT NULL DEFAULT now(),
    finished_at    timestamptz,
    CONSTRAINT app_review_compose_qa_uniq UNIQUE (user_id, qa_sha256, prompt_ver)
);

CREATE INDEX IF NOT EXISTS app_review_compose_queue ON app_review_compose (id) WHERE status IN ('queued', 'running');
CREATE INDEX IF NOT EXISTS app_review_compose_item ON app_review_compose (item_id);
