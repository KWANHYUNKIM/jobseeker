-- 034 — PC 부품 중고 시세
--
-- 왜. 다나와는 같은 검색 결과에 중고 항목('지포스 RTX 4070 D6X 12GB (중고)' 같은 중고 시세 상품,
-- '16GB 중고' 같은 상품 안의 중고 옵션)을 함께 싣는다. 새 가격과 섞으면 최저가가 늘 중고가 되므로
-- 크롤러(crawl_hardware)가 따로 골라 prices.json 의 used·used_history 에 남기고, 여기에 하루 한 줄씩 쌓는다.
-- 새 가격(009 의 hw_price_day·hw_offer_day)과 같은 모양이다.
--
-- hw_used_day       : 부품 × 날짜의 중고 최저·중앙·건수. 같은 날 다시 돌면 마지막 값으로 바꾼다.
-- hw_used_offer_day : 그날 그 부품으로 잡힌 중고 매물 — 상품명·가격·상품번호만.
--
-- 적용:  psql "$JOBSEEKER_DSN" -f db/migrations/034_hardware_used.sql   (두 번 돌려도 안전)
-- schema.sql 의 "18-1. PC 부품 중고 시세" 와 글자 그대로 같다.

BEGIN;

CREATE TABLE IF NOT EXISTS hw_used_day (
    day           date    NOT NULL,
    part_id       text    NOT NULL REFERENCES hw_part(id) ON DELETE CASCADE,
    min_price     integer NOT NULL,
    median_price  integer NOT NULL,
    n             integer NOT NULL,
    source        text    NOT NULL DEFAULT 'danawa',
    PRIMARY KEY (day, part_id)
);
CREATE INDEX IF NOT EXISTS hw_used_day_part ON hw_used_day (part_id, day);

CREATE TABLE IF NOT EXISTS hw_used_offer_day (
    day      date    NOT NULL,
    part_id  text    NOT NULL REFERENCES hw_part(id) ON DELETE CASCADE,
    pcode    text    NOT NULL,
    name     text    NOT NULL,
    price    integer NOT NULL,
    PRIMARY KEY (day, part_id, pcode)
);

COMMIT;
