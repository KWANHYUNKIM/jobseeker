-- 036 지원할 때의 서류 판정 사진 — AI 검사 화면에서 '이 공고에 지원했어요'를 누르면 그 순간의 판정·점수·판(채점 규칙)을 남긴다.
--
-- 왜: 서류 통과율(ai_check_learn/passrate.py)은 '지원할 때 점수 ↔ 서류 결과'의 짝이 있어야 보정할 수 있는데,
--     점수를 남기는 곳이 없었다(passrate.evaluate 가 늘 빈 목록을 받았다). 나중에 다시 계산하면 공고·이력서·채점 규칙이
--     바뀌어 '그때 본 점수'가 아니게 되므로 누른 순간의 값을 사진으로 둔다.
-- 판(resume_version_id·seq·키 있는 해시)은 이미 있는 칸을 같이 채운다. 결과(stage·reached)는 회원이 '내 지원'에서 바꾼다.
-- 회원이 지원 기록을 지우거나 탈퇴하면 같이 지워진다(행 자체가 지워진다).

ALTER TABLE app_application ADD COLUMN IF NOT EXISTS fit_score  smallint CHECK (fit_score BETWEEN 0 AND 100);
ALTER TABLE app_application ADD COLUMN IF NOT EXISTS fit_band   text     CHECK (fit_band IN ('high', 'mid', 'low', 'none'));
ALTER TABLE app_application ADD COLUMN IF NOT EXISTS fit_ver    text;            -- 판정 판(screen.SCREEN_VER) + '/' + 점수 판(score.SCORER_VER)
ALTER TABLE app_application ADD COLUMN IF NOT EXISTS fit_at     timestamptz;
