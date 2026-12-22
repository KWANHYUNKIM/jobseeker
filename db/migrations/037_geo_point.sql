-- 037 주소 → 좌표 — 채용 지도의 회사 근무지와 실거래 단지 주소를 한 번 좌표로 바꿔 두고 다시 묻지 않는다.
--
-- 왜: 지도를 열 때마다 브라우저가 주소 100~200곳을 네이버 Geocoding 에 하나씩 물어(6~12개씩) 5~10초가 걸렸고,
--     같은 주소를 사람마다·브라우저마다 다시 물었다. 주소의 좌표는 거의 바뀌지 않으므로 서버가 한 번 묻고(브이월드)
--     여기에 두면 지도 API 가 좌표를 같이 내려준다. 못 찾은 주소도 lat·lng 를 비워 남긴다(다시 묻지 않게).
-- 키(address)는 backend app.features.geo.service.key() 로 다듬은 주소다(도로명은 건물 번호까지, 화면 버튼 글자 제거).

CREATE TABLE IF NOT EXISTS geo_point (
    address     text PRIMARY KEY,
    lat         double precision,                 -- NULL = 찾지 못했다
    lng         double precision,
    source      text        NOT NULL DEFAULT 'vworld',
    updated_at  timestamptz NOT NULL DEFAULT now()
);
