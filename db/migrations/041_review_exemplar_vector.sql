-- 공개 예문 수백 개. 한 리스트 전체를 읽어 직군·루브릭 필터 전 근사 탐색으로 후보가 사라지지 않게 한다.
-- 목록 수를 늘리려면 probes와 필터 뒤 상위 20개 재현을 함께 검증한다.
CREATE INDEX IF NOT EXISTS app_review_exemplar_cosine
    ON app_review_exemplar USING ivfflat (embedding vector_cosine_ops)
    WITH (lists = 1) WHERE embedding IS NOT NULL;
