"""이력서 첨삭 모음(학습 › 이력서 첨삭, /resume-clinic) — 사람 손 없이 모으고, 거르고, 왜 그랬는지 남긴다.

흐름: 수집(유튜브 채널 따라가기·API / 인스타 캡션만) → 규칙(rules) → 직군 분류(facets 감싸기)
→ 로컬 qwen3:14b 판정(judge) → 공개 관문(gates, 실패하면 닫힌다) → 공개 파일(publish) → 연도판(edition).
결정 하나하나는 `var/resume_clinic/decisions/<연도>.jsonl` 에 이유 코드로 남고, 관리 화면(8774)이 읽는다.

설계는 IT_Company 회의(Desktop/IT_Company/_meetings/resume-clinic-content/11_plan_v2.md, 20_build_contract.md).
"""
