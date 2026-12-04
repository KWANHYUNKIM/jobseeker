-- 025 — 관심 분야: 회원이 원하는 직군·경력·지역·회사 규모·기술을 적어 두면 공고가 어디서든 그쪽으로 보인다.
--
-- 왜. 대표 요청(2026-12-04): "로그인하고 채용에 하고싶은 분야하고 이런거 작성을 하면 그쪽으로 전부 보이도록" /
-- "공고가 이제 그쪽으로 보이도록 하는거지 전부다". 잡 리스트·홈·모집 캘린더가 이 값을 처음 필터로 쓴다.
-- 값은 뷰어 필터와 같은 낱말이다(직군 11개 · 경력 구간 · 지역 · 대기업/중견기업/중소기업 · 기술 이름).
-- apply_default=false 면 저장만 하고 화면에는 걸지 않는다(사용자가 끌 수 있다).
--
-- 적용:  docker exec -i jobseeker-db psql -U jobseeker -d jobseeker -v ON_ERROR_STOP=1 < db/migrations/025_preferences.sql

BEGIN;

CREATE TABLE IF NOT EXISTS app_preference (
    user_id        bigint      PRIMARY KEY REFERENCES app_user(id) ON DELETE CASCADE,
    roles          text[]      NOT NULL DEFAULT '{}',
    careers        text[]      NOT NULL DEFAULT '{}',
    regions        text[]      NOT NULL DEFAULT '{}',
    sizes          text[]      NOT NULL DEFAULT '{}',
    stacks         text[]      NOT NULL DEFAULT '{}',
    apply_default  boolean     NOT NULL DEFAULT true,
    updated_at     timestamptz NOT NULL DEFAULT now(),
    CHECK (cardinality(roles) <= 11 AND cardinality(careers) <= 6 AND cardinality(regions) <= 19
           AND cardinality(sizes) <= 3 AND cardinality(stacks) <= 20)
);

COMMIT;
