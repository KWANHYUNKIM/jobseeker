# 프로젝트 가이드

채용 사이트(wanted/jumpit/jobkorea/saramin/devocean) 크롤링 → 통합/분류 → 대시보드/뷰어 시각화 시스템.

- `catch_capture/` : 채용 크롤 파이프라인 (기능별 패키지, `catch_capture` 를 import 루트로 `python -m <패키지>.<모듈>`)
  - `core/` : 공통 기반 — `paths`(경로·데이터 위치의 단일 소스. 런타임 데이터는 코드 폴더 밖 `var/`,
    옛 위치에 남은 데이터는 `adopt()` 가 처음 쓰일 때 옮긴다) · `sites`(아래) · `normalize`(회사명) ·
    `classifier`(규모·직군·역량 규칙 + `companies.json`, 정렬은 `python -m core.sort_companies`)
  - `crawlers/` : 사이트별 크롤러(crawl_*.py) + 공통(jobs_common)
    **빈 본문은 회차마다 다시 받는다** — 크롤러는 처음 본 공고만 상세를 받아서, 그때 본문이 비면(그림 공고 OCR 실패·
    목록 API 에 본문 없음) 영영 비었다. 통합 직전에 `crawl_all.refill_bodies` 가 `crawlers.refetch_bodies all --limit 30`
    (사람인·잡코리아·캐치·게임잡·인크루트·슈퍼루키·토스)를 돌리고, 못 채운 공고는 `var/refetch_bodies.json` 에 적어 24시간 뒤에 다시 묻는다.
    OCR 은 tesseract 실행 파일(TESSERACT_CMD → PATH → `C:\Program Files\Tesseract-OCR`)과 kor·eng 데이터(TESSDATA_PREFIX →
    설치 폴더 → `%LOCALAPPDATA%\tessdata`)가 다 있어야 켜진다(`jobs_common.OCR_AVAILABLE`, 없으면 경고를 찍는다). OCR 을 고치면
    `refetch_bodies <사이트> --reocr` 로 이미 읽은 공고를 다시 읽는다. 칸 나누기 규칙(`split_jd_sections` — 머리말은 한·영·독·포·스·
    우크라이나어, 머리말 없는 영어 공고는 줄 단위 `_EN_LINE_LEADS`)을 고치면 `refetch_bodies <사이트> --resplit` 로 저장된 본문을 다시 나눈다. 뷰어는 세 칸이 다 비고 본문만 있으면 '공고 본문' 한 절로 보여 준다.
    **5대 보드 밖의 공고**도 받는다(2026-10, 광고 마이크로사이트 → skcareers 로 이어지던 공고를
    놓친 데서 시작). `ats` 는 회사 채용페이지 — Greenhouse·Lever·Ashby 에 더해 SK Careers 와
    `kr_portals.py` 의 그룹·IT 포털(토스·카카오·LINE·NHN·CJ·넥슨·스마일게이트·LG·현대차·기아·
    한화·신세계·네이버·KT·카카오뱅크·넷마블·삼성·KB금융·신한투자증권·엔씨소프트·펄어비스·시프트업·
    롯데·현대모비스·한국투자금융·더존, 건설·제조는 현대건설·KCC·코오롱·두산·HD현대)이 `ats_boards.json` 의 provider 로 붙는다. **그리팅은 회사마다 robots 가 달라**
    (무신사·컬리·카카오페이 허용, 토스·롯데카드·카카오뱅크 차단) 회차마다 그 회사 호스트의 robots 를
    읽고 허용된 곳만 받는다(`kr_portals.GREETING` 표).
    `boards`(`crawl_boards.py`)는 국내 기타 보드·공공 — 랠릿·슈퍼루키·인크루트·잡알리오·
    나라일터(공무원 전산직)·금융투자협회 채용안내(증권사 공고가 모인다)·게임잡(게임사 공고가 모인다). 회사 포털은 목록 대조로, boards 는 출처별
    판정기로 close_check 가 닫는다. **일부러 뺀 곳**: 리멤버·로켓펀치·나인하이어·flex(약관),
    POSCO·마이다스 recruiter API(신한은행·하나은행·케이뱅크·현대카드·두산건설·GS건설·현대위아·
    한국타이어·효성·안랩 등)·우아한형제들 `/w1/`·대우건설·HDC·부영·농심·롯데이노베이트 자체 사이트
    (robots), G마켓·위메이드·요기요(나인하이어 약관), 잡플래닛(잡코리아 미러), 링커리어(약관 회색).
    HD현대·더존·한국투자는 본문이 이미지(HD현대는 recruiter 호스트)라 공고명·모집 직무만 싣는다.
    건설사는 IT 공고가 드물어 실제로 IT 공고가 있던 곳만 붙였다. IT 공고가 가끔만 나오는 곳(범농협·
    교보생명·IBK·DL이앤씨 현채직·호반)도 붙여 두었다 — 평소에는 개발직 판정이 다 거르고, 나오면 받는다.
    `crawl_freelance` 는 채용 공고가 아니라 **외주·프리랜서 프로젝트**(SI/SM 상주·도급·부업)를
    모은다 — 원티드 긱스(API)·프리모아(목록 JSON, 의뢰인 이메일 필드는 버린다)·이랜서(사이트맵 →
    상세 JSON-LD)·잡코리아(jobtype=6)·사람인(job_type=9)·아임잡·SISM(약관상 목록 요약과 링크만).
    all_jobs 와 섞지 않고 `public/freelance.json` 에 누적하며, 사이클 끝의 별도 단계로 돈다
    (crawl_all `--no-freelance` 로 끈다). 뷰어 `/freelance` 탭이 읽는다. **본문은 우리 화면에서 읽는다** — 목록을 누르면 원본으로 나가던 것을 `/freelance/<사이트>-<번호>`
    상세로 바꿨다. 크롤러가 모집중 프로젝트의 상세 본문(연락처 지움)을 `var/freelance/bodies.json`·DB `project_body`(017)에
    두고(잡코리아·사람인·아임잡은 회차당 60건씩 상세를 더 받는다, SISM 은 약관상 받지 않는다) `GET /api/freelance/projects/{site}/{pid}`
    가 붙여 준다. 지원은 원문에서만 한다. DB 는 `project` 계열
    (`db/migrations/005`, `store/market/freelance.py` 로 이중 쓰기) — job 과 따로 두되 tech 사전은 공유한다.
    **사람을 구하면 닫힌다** — 목록에서 빠진 모집중 프로젝트를 회차당 60건씩 원본에 다시 묻는다
    (긱스 상세 API·이랜서 JSON-LD·잡코리아/사람인은 close_check 판정기·아임잡 상세 상태·SISM 은
    이틀 안 보이면 게재 종료). **단가 이력**: 단가·상태·기간이 바뀐 순간만 프로젝트의 `history`
    와 DB `project_version`(006)에 쌓고, 주별 월 단가 중앙값·기술별 단가·단가를 바꾼 프로젝트를
    `trend` 로 미리 세어 둔다. 추이는 '올라올 때 단가'로 센다.
    **단가 분석은 따로 뺀 페이지다**(`/freelance/rates`, 목록 위에 얹지 않는다). 몸값은 중간값
    하나가 아니라 등급(초·중·고·특급 — 표기 우선, 없으면 경력으로 추정)과 SI/SM·분야·직무로
    갈린다 — `pipeline/freelance_rates.py` 가 분류(classify)·분석(analyze)·요약 문장(insights)을
    만들어 `analysis` 에 싣고, DB 는 007(`project_pay_by_grade`)이 같은 값을 낸다.
    분석 페이지의 첫 화면은 **현재 단가표**(최근 90일에 본 개발 프로젝트, 등급 × 전체·SI·SM)이고
    칸을 누르면 그 숫자를 만든 프로젝트(원문·등급 근거)와 CSV 가 나온다 — 칸의 id 목록을 분석
    모듈이 같이 실어서 표와 근거가 어긋날 수 없다. **기록은 매일, 보기는 월별**: 크롤마다 그날의
    단가표를 `rate_history`(JSON)·`project_rate_snapshot`(DB 008)에 쌓고, 추이는 그 기간에
    올라온 자리로 다시 센다. **추이는 늘 등급별로 긋는다** — 전체 중앙값 하나로는 등급 구성이
    바뀐 것과 단가가 바뀐 것을 가를 수 없다. 주별·월별 코호트를 '분야|유형' 조합마다 미리 세어
    (`analysis.cohorts`) 화면이 분야·유형을 골라 본다(표본 3건 미만인 점은 선에 올리지 않는다).
    위시켓(약관 금지)·OKKY(robots 전면 차단)·크몽(스크래핑 금지)은 일부러 뺐다.
    `crawl_alba` 는 **컴퓨터 알바 모음**이다 — 알바 공고 중 컴퓨터로 하는 일(웹·앱 제작·개발·코딩 강사·
    디자인/영상·쇼핑몰 운영·엑셀/AI 사무·PC 설치)만, 출처 다섯 곳: 당근알바(사이트맵 → 슬러그로 1차, 상세의
    공고 데이터로 2차) · 알바천국(업직종 IT·인터넷/디자인 목록 + 상세 JSON-LD. robots 가 `Disallow: /` 위에
    Allow 로 여는 꼴이라 **가장 긴 규칙이 이기는** `common.Robots` 로 회차마다 다시 읽는다) · 알바몬(업직종
    IT·기술 전체·웹/그래픽/CAD/캐릭터 디자인·동영상편집·데이터수집 목록의 `__NEXT_DATA__` + 상세 viewData) ·
    사람인(직무 IT·디자인 × 아르바이트·파트) · 잡코리아(검색 jobtype=7 × 컴퓨터 일 낱말). 출처 모듈은
    `crawlers/alba/<출처>.py`, 분류 규칙·누적·마감 반영은 `crawlers/alba/common.py` 하나를 같이 쓴다
    (`RULES_VERSION` 을 올리면 출처마다 '아니다' 기록을 비우고 다시 본다 — 3판이 보드 제목에 맞춘 판이고,
    보드가 단 직종(프로그래머·웹디자인…)은 전부 컴퓨터 일일 때만 보조 신호로 쓴다). **요약과 링크만** —
    제목·급여·시/도·시/군/구·고용 형태·근무 시간·등록일·마감일·원문 주소·우리 분류만 `public/alba.json` 에
    쌓는다(본문·상호·연락처·번지 없음 — 알바몬 목록에 실려 오는 담당자 휴대폰은 읽지도 않는다, 테스트가 지킨다).
    수집 거부 표시(당근 `webCrawlNotAllowed`·알바몬 `crawlingBlock`)가 켜진 공고는 싣지 않는다. id 는
    `<출처>-<원본 번호>`(당근 옛 id 는 처음 한 번 옮겼다). 출처마다 스레드 하나로 따로 돌고(호스트마다 초당 한 번,
    브라우저 UA — 알바몬·잡코리아 robots 는 AI 학습 수집기·Scrapy 만 통째로 막는다), 한 출처가 실패해도 나머지는
    끝까지 간다(실패 출처는 `source.failed`·8770 단계 칸에 남는다). 제목+지역이 같은 공고는 지우지 않고 `dup_of`
    (대표 id)만 단다. **마감**: 원본 상태(당근 closed·hidden·status, 알바천국 화면 상태·삭제 안내, 알바몬
    postStatus·closeStat, 사람인·잡코리아는 close_check 판정기를 그대로 쓴다), 404·삭제, 그리고 원본이 준 마감일
    (`deadline` — 당근은 JSON-LD validThrough 가 유료 노출 끝이라 안 쓴다)이 지나면 묻지 않고 닫는다. 목록을 끝까지
    보는 출처(당근·알바천국·알바몬)는 목록에서 빠지면 그 회차에 바로 다시 묻고(직전의 절반 밑으로 줄면 보류),
    검색 앞쪽만 보는 사람인·잡코리아는 오래 안 물어본 것부터 묻는다. 마감한 공고도 목록에 남긴다(뷰어가 빨간
    '마감'을 붙인다). 외주 다음 단계로 돌고(`--no-alba`), 뷰어 `/alba`(noindex, 출처 칩) 가 읽는다. 회차 사이에는
    launchd `com.jobseeker.albacheck`(30분마다 출처당 60건, `crawl_alba --check` — 새 공고 없이 마감만, 목록은 당근
    사이트맵만)가 돌고 결과를 viewer_doc 에도 바로 옮긴다. 회차 쪽과 `var/alba/alba.lock` 을 나눠 써서 겹치면 뒤에
    온 쪽이 건너뛴다. 옛 입구 `crawl_daangn_alba` 는 이미 깔린 plist 때문에 crawl_alba 로 넘기는 껍데기로 남겼다.
    `crawl_contests` 는 **컴퓨터로 하는 공모전**이다(개발·AI·데이터·해커톤·앱·게임, UI·웹툰·포스터 같은
    디자인과 영상 — 손으로 하는 미술·건축·공간·패션 '디자인'과 사진·e스포츠·서포터즈는 분류가 거른다).
    씽굿(목록 JSON)·위비티·콘테스트코리아(목록 + 상세 HTML)에서 **요약과 링크만** — 씽굿 약관 24조가 영리 복제를
    막아서 제목·주최·우리 분류·상금(짧게)·접수 기간·참가 대상·원문 주소만 `public/contests.json` 에 쌓는다
    (요강·포스터·담당자 연락처는 받아도 버린다). **마감한 것도 지우지 않고** 마감일이 지나거나 원문이 지워지면
    `closed` 로 남긴다(뷰어 `/contests`(noindex)가 빨간 '마감'을 단다). 세 곳에 같이 올라온 공모전은 정규화 제목 +
    마감일로 `dup_of` 를 달아 한 줄로 묶는다. 하루 한 번이면 돼서 직전 성공이 12시간 안이면 회차가 건너뛴다
    (`--force`, `--check` 는 목록 없이 마감만, `--no-contests`). 잠금은 `var/contests/contests.lock`.
    `crawl_hardware` 는 PC 부품 가격이다(`hw-engine/` 참조).
  - `pipeline/` : 통합/중복제거/마감분류(aggregate, job_status), 수동보정(overrides)
    마감 판정은 두 겹이다 — 공고가 들고 온 텍스트(`job_status`)와, 원본 사이트에
    다시 물어보는 재확인(`close_check` → `job_closures.json` 원장). 원장이 우선한다.
    크롤은 "지금 올라온 공고"만 알려주므로 재확인이 없으면 마감이 영영 안 닫힌다
    (특히 목록에 마감일 표기가 없는 wanted). auto_crawl 이 사이클마다 400건, 그와 별개로
    launchd `com.jobseeker.closecheck` 가 10분마다 100건씩 돌린다(`setup-crawler.sh` 가
    깐다 — 운영 크롤은 `once` 라 auto_crawl 의 대기 중 루프는 안 돈다). 둘이 겹치면
    원장 잠금(`job_closures.lock`)을 못 잡은 쪽이 그 회차를 건너뛴다.
    뷰어도 `deadline_date` 가 지난 공고는 받은 status 와 무관하게 닫는다(`useJobs`) —
    파이프라인이 멈춰 데이터가 낡아도 날짜 지난 공고는 모집중에 안 남는다.
    다시 묻는 주기는 공고마다 다르다 — 처음 보는 것·목록에서 사라진 것은 즉시,
    마감일 모름 1일, 마감일 있음 3일(조기 마감), 지난번 답 못 얻음 7일.
    재확인은 **등록일도 같이 받아 온다** — 어느 크롤러도 수집하지 않던 값인데
    원본이 이미 주고 있었다(JSON-LD `datePosted`, jumpit `publishedAt`).
    wanted 는 chaos API 가 아니라 **공고 페이지 JSON-LD** 에 `datePosted`·
    `validThrough` 가 둘 다 있다 — "wanted 는 마감일이 없다"는 API 얘기였다.
    등록일이 없는 곳은 saramin 하나뿐이고 그 자리는 `first_seen_at` 이 대신한다
    (추정값이라 화면이 구분해 보여준다). 출처표는 `db/README.md` 의 "3-1".
  - `automation/` : 크롤 오케스트레이션(crawl_all) + 자동화 데몬(auto_crawl) + 단계 상태 기록(orchestration →
    run_state.json·run_events.jsonl)
    + **반복 작업 등록부(`loops.py`)** — launchd 작업·크롤 회차의 단계·Claude `/loop` 조사 엔진(역설계·브리핑·
    백과사전·하드웨어)을 한 표로 모았다. `/loop` 엔진의 실행 프롬프트는 여기에만 있다 —
    다시 시작할 때 `python -m automation.loops prompt <키>` 출력을 `/loop` 에 준다. 상태는 산출물의 나이로 보고
    8770 대시보드 '반복 작업' 칸(`/api/loops`)에 뜬다. **새 반복 작업은 먼저 여기 한 줄을 더한다.**
    **세션을 키우지 않는다** — 열어 둔 세션의 `/loop` 는 반복마다 대화가 쌓여 한없이 커진다. 대신
    `python -m automation.loops repeat <키> --every 20m`(한 번은 `run <키>`)이 회차마다 새 `claude -p` 를 띄우고 끝나면 버린다
    (`automation/loop_runner.py` — 잠금·시간 제한·`git push` 금지, 기록은 `var/loops/<키>/`).
  - `core/sites.py` : 채용 사이트 등록부 — 사이트 목록의 단일 소스(순서 = 중복 대표 순서). 새 사이트는
    여기 한 줄 + DB enum·close_check 판정기·뷰어 `Site` 타입 — `tests/test_sites.py` 가 넷을 대조한다.
  - `servers/` : 사람·에이전트가 붙는 서버 — 서버마다 `server.py`(+ 화면은 `static/`).
    `ops`(8770, 크롤 운영) · `stats`(8765, 통계 — 공고는 정본 DB 모집중, 직군·규모는 뷰어 칩과 같은
    `job_facet`) · `collect`(8772, 방문 기록 수집 → `var/engagement/events.jsonl` + DB) · `admin`(8910,
    개인 이력 — 데이터는 `var/admin/`) · `agent_mcp`(8790). admin·agent_mcp 는 공고·브리핑·역설계·외주를
    뷰어 API 로 읽는다(`core/api.py` — TTL·ETag 캐시, API 가 없으면 public 파일; 공고 전량은 `/api/jobs/all`). 헬스 이력은 ops·stats 가 같이
    `pipeline.health.history`(DB 우선, 없으면 jsonl)로 읽는다.
  - `pipeline/` 에는 통합·마감 외에 `health`(헬스 기록·이상탐지)와 `engagement_score`(방문 기록 → engagement.json)도 있다.
  - `store/` : 정본 DB(PostgreSQL) 접근 계층 — **이관 중이다.** 지금까지 원본은
    `all_jobs_enriched.json` 한 덩어리였고 키도 제약도 없어서 회사 표기가 갈리고
    (`(주)클로봇` ≠ `클로봇`) `status` 가 계산 시점에 박제됐다. 스키마와 설계 근거는
    `db/schema.sql` · `db/README.md`. 기능별 하위 패키지로 나뉜다(테스트: `catch_capture/tests`,
    `python -m pytest` — DB·node 가 없으면 해당 테스트만 건너뛴다):
    · `db/` — `conn`(DSN) / `slug`(주소 슬러그 — 규칙 원본은
      `jd-viewer/src/utils/companySlug.js` 이고 여기서 읽어 쓴다) / `docs`(빌더가 계산한 화면용
      문서를 `viewer_doc`(011)에 쓴다 — 회사 프로필·외주 분석 등) / `upsert`(쓰기 경로 —
      백필과 크롤이 같은 함수를 쓴다) / `ledgers`(파일로 쌓이던 원장 — `trends_history.jsonl`→
      `trend_day`/`trend_metric`, `job_history.jsonl`→`job_version`, `var/engagement/events.jsonl`→
      `engagement_event`. 지난 일은 다시 계산할 수 없는데 머신마다 따로 놀거나(트렌드가 로컬
      54일/운영 23일) 조용히 회전돼 버려지고 있었다. `build_trends`·`build_reposts`·
      `pipeline.engagement_score` 가 여기서 읽고, 씨앗 뿌리기는 `python -m store.db.ledgers seed`)
    · `ingest/` — `crawl`(크롤 사이클→DB, aggregate 가 매번 부른다 — 회사 표기 재선정과
      `mv_company_stack`·`job_facet` 갱신도 여기서 한다) / `posts`(블로그 글 — 크롤 회차마다
      crawl_all 이 부른다) / `engines`(엔진 산출물) / `docs`(public 의 빌더 산출물·엔진 원고 → viewer_doc,
      `/api/docs` 가 읽는다) / `backfill`(JSON→DB — 이관·복구용 일회성)
    · `jobs/` — `facets`(필터 축 — 지역·직군·경력·규모·스택을 `job_facet` 에 채운다. **규칙
      원본은 뷰어 TS**(`features/jobs/utils/region.ts`·`career.ts`, `utils/classify.ts`)이고 여기는
      그 파이썬 판이다. 한쪽을 고치면 `python -m store.jobs.facets --parity` 와 backend 의
      `tests/features/jobs/test_parity.py` 로 대조한다) / `export`(DB→`all_jobs_enriched.json`.
      공고 매핑은 `backend/app/features/jobs/mapping.py` 를 import 해 쓴다 — API 와 한 벌.
      refresh-data.sh 가 회차마다 **한 번만** 쓰고, DB 에 못 붙을 때만 스냅샷으로 굽는다)
    · `vectors/` — 벡터는 **pgvector 하나**다(예전 SQLite `semantic/` 은 지웠다). `embed`(Ollama
      bge-m3 증분 → job/post_embedding) / `similar`(top-K → job/post_similar, `--dump` 로 정적
      JSON 도) / `search`(FTS+벡터 RRF — agent-mcp 가 쓴다) / `load`(커리어 맵·블로그 가이드용 행렬) /
      `config`·`text`(모델·임베딩 입력 텍스트). 마감 공고는 색인에 남기되 추천·검색에서 뺀다
      (`job_state` 조인).
    · `market/` — `freelance`(외주 프로젝트)·`hardware`(PC 부품 가격)
    **status 는 컬럼이 아니라 `job_state` 뷰다** — 저장하지 않으면 낡을 수 없다.
    사이트 간 중복도 지우지 않고 `job_dup` 뷰가 대표를 가리킨다(모집중 → 사이트 순서).
    `store.jobs.export`·backend 가 사본을 걸러 뷰어·빌더에는 한 건만 간다.
    `posted_on`(등록일)은 close_check 만 쓴다 — `JOB_COLUMNS` 에 없어서 크롤이
    NULL 로 덮지 못한다. 스키마를 고칠 때는 `db/migrations/` 에 번호순 ALTER 를
    남긴다(돌고 있는 DB 는 `schema.sql` 을 다시 못 돌린다).
    이중 쓰기는 실패해도 사이클을 죽이지 않는다(`DB_DUAL_WRITE=0` 으로 끈다).
    크롤러 폴더의 `jobs.json` 은 **누적본**이라 "지금 올라와 있나"를 모른다. 그래서
    크롤러가 회차마다 목록에서 본 pid 를 `listed.json` 에 따로 남기고, DB 는 거기
    있던 공고만 `last_seen_at` 을 갱신한다. 사라짐(`gone_at`)은 **목록을 끝까지 본
    범위** — ats 의 받아 온 보드 — 에서만 찍는다. 검색 앞 몇 쪽만 보는 사이트는
    안 보였다고 내려간 게 아니라서 close_check 가 원본에 물어 닫는다. 받아 온
    보드들에서 절반 넘게 안 보이면(`DB_GONE_MIN_RATIO`) 사이트째 보류한다 —
    파서가 깨진 것과 공고가 내려간 것은 다르다. 지우지는 않는다.
- `backend/` : **뷰어 API(8771, FastAPI)** — 정본 DB 를 **읽기만** 한다(쓰는 쪽은 catch_capture).
  `app/main.py`(라우터 등록·실행 `python -m app.main`) · `core/`(config·exceptions) · `db/`(session·
  viewer_doc 읽기) · `features/<기능>/{router,service,repository,schemas}.py` · `utils/` · `tests/`.
  기능: jobs(목록·칩 건수·상세) · search · similar · companies(목록 요약·회사 상세) · posts ·
  freelance · hardware(가격) · docs(`/api/docs/<경로>` — 역설계·브리핑·도서·레이더·트렌드·캘린더·재공고·
  마인드맵·학습 경로·부품 스펙·데이터센터 등 그 밖의 화면 문서 전부) · health. **뷰어의 모든 화면이 API 로
  먼저 읽는다.** docs 는 파이프라인 `store.ingest.docs` 가 회차 끝·git 동기화 때 public 문서를
  `viewer_doc`(kind='file')로 옮긴 사본이다(바뀐 것만, 012 의 content_hash). 응답은 각 정적 파일과 같은 모양이고 상태는 읽는 순간의 것.
  **backend 는 catch_capture 를 import 하지 않는다**(반대 방향만 — export 가 mapping 을 쓴다).
  ORM 없음(SQL 은 repository 에만), 스키마 원본은 루트 `db/`(파이프라인과 같이 쓴다).
  DB 에 못 붙어도 죽지 않고 503 — 뷰어는 정적 파일로 물러선다. 크롤러와 같은 venv, launchd 작업
  폴더 `backend/`. 자세한 건 `backend/README.md`.
  **예외 하나 — 회원(`features/account` 로그인·세션·간편로그인, `features/mypage` 내 기록, 021)**: 가입·로그인 세션(HttpOnly 쿠키, scrypt 해시)과 '내 정보'
  (`/me` — 내가 지원한 공고·IT 알바·공모전·외주, 단계 이력 지원→서류→과제·코테→면접→최종, 이력서별 성과)는
  backend 가 `app_*` 표에만 **쓴다**. 뷰어는 `/api/account` 를 상대 주소로 부른다(개발 땐 vite 프록시) — 화면마다
  '내 지원에 담기' 가 붙는다. **관심 분야(025 `app_preference`, `/api/account/preferences`)** — `/me?tab=prefs` 에 직군·경력·지역·규모·기술을
  적는다. **맞춤순(`features/fit`, `/api/account/fit`·`/api/account/fit/jobs`)** — 기준은 관심 분야 + 가장 최근 이력서(app_resume 제목·메모)를
  문장으로 만든 bge-m3 벡터와 공고 벡터(job_embedding)의 유사도 + 칩 일치 가산점. 공고를 **숨기지 않고 순서만** 바꾼다 — 잡 리스트(서버가 sem_ids
  로 정렬, 검색어가 있으면 검색 순서가 이긴다)·홈(주목 회사·인기 TOP·직무별 탭·추천공고)·잡 리스트 위 주목 공고·모집 캘린더·재공고. 프로필 문장 해시로
  캐시하므로 이력서를 새로 쓰면 다음 요청부터 알아서 그 이력서 쪽으로 바뀐다. '기본 순서로'는 이번 방문만 끈다. 다른 사이트의 지원 내역을 로그인해서 긁어 오지는 않는다(약관·비밀번호).
- `jd-viewer/` : React/Vite 기반 JD 뷰어 (5173). 화면 데이터는 **API 먼저, 안 되면 정적 파일**
  (`src/api/client.ts` 의 `apiOrFile`·`docFetch` — 정적 문서는 `fetch` 대신 `docFetch` 를 쓴다). 화면마다 진짜 경로를 쓴다(`/jobs/<사이트>-<번호>` 등) —
  `src/utils/navigation.ts`(pushState) + `src/utils/seo.ts`(라우트별 head) +
  `scripts/prerender.mjs`(빌드 때 주소별 정적 HTML·sitemap·robots). 자세한 건 뷰어 README.
  **폴더 규칙**: `app/`(App·router=경로→페이지·providers=전역 상태) · `pages/<경로>/XxxPage.tsx`
  (주소 하나에 한 화면, 얇게) · `features/<기능>/{components,hooks,utils}/` + `api.ts`(그 기능의
  요청) · 두 기능 이상이 쓰는 것만 `components/`·`hooks/`·`utils/`·`api/` 로 올린다 · `styles/`.
  테스트(`*.test.ts`, `npm test`)는 대상 파일 옆에 둔다.
  `src/dev/` 는 개발 전용 화면이다 — 루트의 두 번째 HTML(`ix-lab.html` = 커서 반응 A/B/C 실험실)이 읽고, `vite build`(index.html 만)·프리렌더에 안 들어간다(`tsc -b` 는 본다).
- `engine/` : 기업 기술 역설계 엔진 (크롤이 아니라 공개 자료 재구성).
  `PROMPT.md`(사이클 절차) / `schema.json`(형식) / `state/`(대기열·진행) /
  `validate.py`(커밋 전 검증). 산출물은 `jd-viewer/public/reveng/` 에 쌓이고
  뷰어의 `기술 역설계` 탭이 읽는다. 한 회사를 완주할 때까지 다음 회사로 안 넘어간다.
- `engine/roles/` : **직무 역설계 — 공고 한 줄씩 읽기**(2026-11-23, 역설계 엔진의 '직무' 레인). 공고의 주요업무·자격요건·우대사항
  모든 줄에 "쉽게 말하면(short, 공고 줄 밑에 늘 보임) · 왜 필요한가 · 실제로는 · 어디까지"를 붙인다. 근거는 회사 발표(영상은
  lecture-engine `fetch.py` 로 자막을 읽는다)·공고가 먼저, 공개 안 된 부분은 다른 곳의 공개 문서로 "보통 이런 것" — 문장마다 `[n]`,
  근거 없는 판단은 `{추론}`, 지어낸 1인칭 생각 금지(예전 역설계 thinking 칸이 이상했던 이유). 단위는 회사 × 직무
  (`jd-viewer/public/roles/items/<id>.json`, `jobs` 에 공고 키), `validate.py` 가 검사·`index.json`(공고 키 → 풀이)·`--gaps`.
  뷰어는 공고 상세의 공고 줄 밑에 한 줄 답 + 펼치는 풀이, 위에 30초 요약, 오른쪽에 맞는 사람·면접 질문·출처. 등록부 키 `role-engine` — **2026-12-17 자동 루프 중지·삭제**(토큰 과다), 기록·되살리는 법 `docs/archive/role-engine-직무역설계.md`. **사용자가 직접 켜달라고 할 때만, 켜기 전 확인을 받고 켠다 — 다른 작업 중에 되살리지 않는다.**
- `lecture-engine/` : 강의 노트 엔진(2026-11). 공개 강의 영상(Stanford CS229·CS336·CS25·CS329Z 부터, 국내외 개발
  강의로 넓힌다)을 **자막(말)과 30초 간격 장면(슬라이드·판서)으로 읽고** 우리 말로 다시 쓴다 — 요약·챕터(원본 시각 링크)·
  핵심 개념·업계 흐름·공부 순서·채용 기술. `fetch.py <영상id>` 가 yt-dlp + ffmpeg(imageio-ffmpeg)로 재료를
  `catch_capture/var/lectures/<id>/`(커밋 안 함, 공개 안 함)에 받고, 노트는 `jd-viewer/public/lectures/items/<id>.json`,
  `validate.py` 가 검사(긴 영어 원문 = 전재로 막는다)하고 `index.json` 을 굽는다. 대기열 `state/QUEUE.md`,
  등록부 키 `lecture-engine`. 뷰어 `기업정보 > 강의 노트`(`/lectures`).
- `guide-engine/` : 취업 브리핑 엔진. 역설계가 "이 회사가 어떻게 만들어졌나"라면
  여기는 "내가 저기 들어가려면 뭘 하나"다. 공고의 자격요건·우대사항 문장에서 학습
  항목을 뽑고 회사의 연봉 밴드·공개 인물·사업 도메인을 조사한다. 구조는 `engine/` 과
  같고(PROMPT/schema/state/validate) 큐·상태·산출물은 완전히 따로다. 산출물은
  `jd-viewer/public/guide/` 에 쌓여 공고 상세 화면 오른쪽 패널이 읽는다.
  대기열은 `all_jobs_enriched.json` 에서 나온다 — `validate.py --gaps` 가 브리핑 없는
  회사를 모집중 공고 수로 줄 세워 준다.
- `hw-engine/` : PC 하드웨어 조사 엔진. 역설계가 "그 회사가 무엇으로 만들어졌나"라면 여기는
  "내 책상 위 기계가 무엇으로 만들어졌고 무엇을 사면 무엇이 얼마나 돌아가나"다. 구조는 `engine/` 과
  같다(PROMPT/schema/state/validate). **두 겹이다** — 부품·스펙·성능 지수·게임/AI 기준값은 엔진이
  제조사 공식 자료로 조사해 `jd-viewer/public/hardware/{parts,index,bench}.json` 에 두고, 가격은
  크롤러 `crawl_hardware` 가 매일 다나와 통합검색에서 받아 `prices.json`·DB `hw_price_day`(009)에
  쌓는다(사이클 끝의 별도 단계, **하루 한 번만** 실제로 돈다 — robots Crawl-delay 10초. `--no-hardware`).
  **다나와에서는 가격·상품명·링크만 쓴다** — 콘진법 DB 보호 문구가 있어 스펙·이미지·설명은 안 받는다.
  다나와의 가격 차트는 robots 가 막아서 추이는 우리가 찍은 날부터만 있다.
  **등급은 부품에 적지 않는다** — `index.json` 의 문턱으로 `perf.index` 에서 계산한다(같은 성능 = 같은 등급).
  **같은 칩의 여러 제품**(5060 을 얹은 MSI·GALAX…): 크롤러가 매물마다 다나와 인기상품순 순위(`rank`)를 남기고,
  뷰어가 그 순서로 '대표 제품'(가장 많이 팔리는 것)·왜 많이 쓰나·판매처 링크(다나와 매물 + 네이버쇼핑·쿠팡
  검색 링크 — 긁지 않는다)를 보인다(성능 사다리의 ▾, 부품 상세). 제품별 지수는 칩 지수 × 제품 클럭 비(상한).
  **케이스**도 같은 방식이다 — 미니·미들·빅타워 급의 다나와 인기순 위부터 `models/case-*.json` 에 크기·기본 팬
  배치·팬 자리·흡기면(메시·틈새·막힘)을 공식 사양으로 적고, 뷰어가 부피와 '이 조합의 열을 빼나'(CPU 최대 + GPU TDP
  대 흡기·배기 팬 수 — 경험 규칙 `fansNeeded`, 측정값 아님)를 계산한다. 조립 점검에도 같은 규칙이 뜬다.
  **레인이 넷이다**(`loops.py` 의 `hw-engine` = 부품·벤치, `hw-models` = 제품 스펙 models/, `hw-datacenter` = AI 데이터센터, `hw-3d` = 3D 모양 shapes/). 루프는 제 레인 파일만
  고치고 커밋하며, 형식(schema·validate·PROMPT·뷰어 코드)은 `hw-engine/state/REQUESTS.md` 에 요청만 남긴다 —
  동시에 돈 세션들이 같은 파일을 고쳐 커밋이 섞이던 것을 막는다. 레인 표는 `hw-engine/PROMPT.md` 맨 앞.
  Ti·XT·X3D·F·OC·2X 같은 이름 읽는 법은 `guide.json` 의 `names`(출처 필수, validate 가 본다).
  **조립 화면의 3D**(`/hardware`, 2026-11-23): three.js(WebGL, 조립 화면에서만 늦게 받는다)로 부품을 **공식 치수 + 부착 규격**(ATX 슬롯
  20.32mm·PCIe·DIMM·M.2·팬 나사 간격)대로 깎고, 선을 **정리 함/안 함** 두 가지로 그린다(`features/hardware/utils/three/`). 크기는 대표 제품
  (다나와 인기순 1위)의 models/ 치수, 모양(팬 개수·지름·보조전원 자리·백플레이트·앞판)은 `shapes/<부품 id>.json` — 제품의 2D 공식 자료를
  읽고 숫자만 옮긴 것(이미지·메시는 싣지 않는다, 이미지→3D 로 만든 메시도 공개하지 않는다). 채우는 건 `hw-3d` 레인(`hw-engine/3D.md`,
  `--gaps` 12번), 렌더러가 못 그리는 모양은 REQUESTS 의 `[3D 렌더러]` 로 되먹인다. 담기 전 충돌(그래픽카드 길이·쿨러 높이·라디에이터·
  파워 길이)은 그 치수로 잰다(`utils/assembly.ts`). WebGL 이 없으면 CSS 상자 모형으로 물러선다.
  **조립 화면의 구매 안내**: 부품 줄마다 오늘 최저가·인기 1위 매물과 다나와·네이버쇼핑·쿠팡 링크(아이콘은 각 사이트가
  공개한 파비콘 `public/brands/`, 링크 표시에만 쓴다). 메인보드를 고르면 **메모리 슬롯** 칸 — 최저가 보드의 실제 슬롯
  수(models/ 의 `dimm_slots`, 모르면 규격으로 짐작)와 소켓별 최대 용량·꽂은 개수별 공식 속도(`guide.json`
  `memory_platforms`, 4장이면 느려진다). AI·개발 칸에는 '할 수 있는 일'과 VRAM 급·CPU 급별 선택 안내(같은 추정식).
  **AI 데이터센터**(`/hardware/datacenter`, noindex): 회사·기관 74곳의 칩 수 → H100 환산(출처 환산 → 칩 수 × 공식
  사양비(FP8 밀집, 없으면 BF16) → 공시 FP16 연산) → 연산·초당 토큰(H100 = MLPerf 70B 3,913)·동시 응대 인원.
  탭 셋: 보유 칩·성능 / 금액(Epoch 건설비 → 전력 × GW 당 비용 → 칩 수 × 단가, 공시 설비투자·약정, ECB 환율로 원화) /
  시장 조사(수익 구조·임대가·회수 계산기·감가상각·고장률). 원본은 `datacenter.json` — 숫자마다 출처와 공식·추정·계획,
  겹치는 행은 `in_total: false`, 정부 합계는 `national`. 공식 사양이 없는 칩(Ascend 910B·Kunlun·Intel GPU Max)은
  환산하지 않는다. validate 가 형식을 보고 `--gaps` 10번이 오래된 섹션·데이터센터를 `hw-datacenter` 레인 일감으로 올린다.
  **실무자 이야기**(`notes.json`): 고성능 그래픽카드를 AI·ML 에 쓰는 사람들의 실측·경험 요약 — 부품 상세와 조립 AI 칸에
  참고용 카드로 뜬다. **Reddit 은 robots.txt 가 모든 수집을 막아 쓰지 않는다** — GitHub 토론(llama.cpp 점수판 등)·Puget·
  Hugging Face·제조사 문서만, 원문은 옮기지 않고 요약, 근거(실측·경험담·공식)를 가른다. `--gaps` 11번 → `hw-datacenter` 레인.
  뷰어 `/hardware`(조립·성능 예측) · `/hardware/parts`(등급·스펙 비교) · `/hardware/prices`(가격 추이) · `/hardware/datacenter`.
  가격이 실리는 화면(추이·부품 상세)은 noindex 이고 프리렌더·sitemap 에서 뺐다.
  **완제품 조립PC**(`crawl_prebuilt`, 부품 가격 다음 단계): 다나와 통합검색의 조립PC 목록 + 상품 페이지
  JSON-LD 에서 **부품 모델명만** 뽑아 `prebuilt.json` 에 쌓고 우리 부품 id 에 잇는다. 리뷰 글은 싣지 않는다
  (별점·리뷰 수 숫자와 원문 링크만). 네이버는 공식 쇼핑 검색 API(`NAVER_CLIENT_ID/SECRET` 있을 때만),
  쿠팡은 robots 부터 막혀 빼고 컴퓨존은 약관이 무단 수집을 제재해 뺐다. '왜 잘 만들었나/가성비' 분석은
  뷰어 `lib/prebuilt.ts` 가 부품값 합계·조립 프리미엄·CPU–GPU 균형·파워 여유·예상 fps 로 계산한다
  (`/hardware/prebuilt`). 완제품이 쓰는데 목록에 없는 부품은 `validate.py --gaps` 8번이 엔진 일감으로 올린다.
- `study-engine/` : 기술 백과사전 엔진. 단위는 **낱말 하나**다 — ATmega128 핀맵·풀업
  저항부터 파이썬 자료구조 선택, 멱등성 같은 IT 용어까지. 구조는 `engine/` 과 같고
  산출물은 `jd-viewer/public/study/` 에 쌓인다.
  **2026-09-08 부터 뷰어 화면에서는 빠져 있다** — `/wiki` 를 책장이 가져갔다.
  데이터와 엔진은 그대로 살아 있고, 화면 코드만 `jd-viewer/archive/study-wiki/` 로
  옮겨 뒀다(되살리는 법은 그쪽 README).
- **책(`jd-viewer/public/book/`)** : `/wiki` 가 읽는 것. 낱말 사전이 아니라 **차례가
  있는 한 권**이다 — 위키독스처럼 왼쪽에 차례가 상주하고 이전/다음으로 이어 읽는다.
  차례의 뼈대는 인프런 커리큘럼에서 빌렸고 본문·예제·그림은 직접 쓴다.
  **매 절은 눈으로 확인할 수 있는 것으로 끝난다** — 책마다 그 '것' 이 다르다.
  ① 「자바 ORM 표준 JPA 프로그래밍 — 기본편」(12장 56절, 완결) — 실제로 나가는 SQL
  ② 「스프링 핵심 원리 — 기본편」(9장 61절, 완결) — 실행 결과·컨테이너 로그
  ③ 「스프링 MVC 1편」(9장 71절, 완결) — 실제로 오간 HTTP
  ④ 「스프링 MVC 2편」(13장 99절, 완결) — 오간 HTTP. 절반이 오류 응답이다
  ⑤ 「스프링 DB 1편」(8장 57절, 완결) — 나간 SQL 과 커넥션·트랜잭션 로그
  ⑥ 「스프링 DB 2편」(13장 83절, 완결) — 나간 SQL. 같은 SQL 을 다섯 기술이 만든다
  ⑦ 「스프링 부트와 JPA 활용 1편」(10장 64절, 완결) — 그 결정이 만든 것.
     DDL·SQL·HTTP·쿼리 개수 순으로 바뀐다
  ⑧ 「스프링 부트와 JPA 활용 2편」(7장 48절, 완결) — 나간 JSON 과 그것을
     만든 쿼리 개수. 같은 응답을 여섯 번 만들어 31 을 3 으로 줄인다
  ⑨ 「Practical Testing — 실용적인 테스트 가이드」(10장 72절, 완결) —
     실제로 돌린 테스트 결과. 절반이 빨간 막대다
  ⑩ 「스프링 시큐리티 완전 정복」(12장 90절, 완결) — 오간 HTTP 와
     그 요청이 지나간 필터 목록. 막힌 자리가 곧 고칠 자리다
  ⑪ 「개발자를 위한 도커」(11장 69절, 완결) — 실제로 친 명령과 그 출력.
     막힌 출력도 같이 싣는다
  ⑫ 「쿠버네티스 입문」(11장 67절, 완결) — kubectl 이 돌려준 것.
     Pending 과 CrashLoopBackOff 를 읽는 것이 절반이다
  ⑬ 「모든 개발자를 위한 HTTP 웹 기본 지식」(9장 64절, 완결) —
     와이어에 실제로 오간 요청·응답 원문
  ⑭ 「실전! 스프링 데이터 JPA」(8장 56절, 완결) — 구현을 한 줄도
     안 쓰고 받아 낸 SQL. 인터페이스만 적었는데 문장이 나온다
  ⑮ 「실전! Querydsl」(8장 61절, 완결) — 조립한 코드가 만든 JPQL 과,
     그 JPQL 이 만든 SQL. 이 책만 두 겹이다
  ⑯ 「스프링 부트 — 핵심 원리와 활용」(10장 80절, 완결) — 기동 로그와
     엔드포인트 응답. 부트가 대신한 일은 로그에 남는다
  ⑰ 「스프링 핵심 원리 — 고급편」(12장 85절, 완결) — 찍힌 로그와
     그 빈의 진짜 클래스 이름. 이름 끝에 붙은 글자가 주제다
  ⑱ 「아파치 카프카 애플리케이션 프로그래밍」(11장 72절, 완결) —
     실제로 친 명령과 오간 레코드. 보냈다는 것과 처리됐다는 것 사이가 주제다
  ⑲ 「실전 자바 — 멀티스레드와 동시성」(12장 74절, 완결) — 찍힌 스레드
     이름과 실행 순서. 같은 코드를 여러 번 돌린 결과를 같이 싣는다
  ⑳ 「자바 성능 튜닝 — JVM 과 GC」(12장 79절, 완결) — 찍힌 GC 로그와
     그 순간의 힙 스냅숏. 옵션을 바꿨으면 바꾸기 전 로그도 같이 싣는다
  ㉑ 「실전 자바 — I/O, 네트워크, 리플렉션」(11장 67절, 완결) —
     od 로 찍은 실제 바이트나 소켓에 오간 원문. 같은 일을 여러 방법으로
     하고 느린 쪽도 같이 싣는다
  **데이터·AI 서가(track `datasci`)는 루프가 쓴다** — `book-engine/`(PROMPT·curriculum.py·run.py·state/).
  인프런 강의의 공개 차례만 뼈대로 받고(영상·수업 본문은 robots·저작권으로 안 받는다) 본문·그림·예제는 직접 쓴다.
  절마다 초등학생 비유 → 그림(직접 그린 SVG·직접 돌린 차트, 3장 이상) → 손으로 해 보기 → 전문 용어 순서.
  유튜브·블로그·커뮤니티(국내·외국)는 `sources` 에 링크와 한 줄 요약으로만 단다. 등록부 키는 `book-engine`.
  **서가는 갈래(track)로 묶인다** — 기반 지식 · 스프링 · 데이터 접근 ·
  실전 프로젝트 · 품질과 보안 · 인프라와 배포. `index.json` 의 `tracks` 가
  원본이고 화면 왼쪽 차례가 이걸로 그린다. 새 책에 `track` 을 안 적으면
  '그 밖의' 로 모인다(사라지지는 않는다).
  **책 옆의 `학습 › 취업후기`(`/careers`, 예전 `/wiki/careers` 는 넘어온다)는 책이 아니다** — `catch_capture/careers/` 가 모은 합격·이직·전환
  후기를 정본 DB(`career_post` 원문 · `career_story` 경험담 · `career_roster` 합격자 명단, 019)에서 읽어 연도·회사·
  회사 유형별로 스펙·이직 경로·전형·지원 결과·서류를 센다(backend `features/careers`, `/api/careers`). 적재는
  `python -m store.ingest.careers`(careers.cycle 이 회차 끝에 부른다) — 회사 유형·경력직 출발지 판정은 여기에만 있다.
  원문은 남의 글이라 공개 API 로 안 나가고 `CAREERS_KEY` 열쇠(X-Careers-Key)를 아는 요청에만 붙는다. 정적 사본은 굽지 않는다.
  **사람 없이 계속 돈다** — GPU·DB 가 있는 윈도우 PC 의 작업 스케줄러가 로그온 때 `careers.cycle --forever`(수집 → 로컬 qwen3:14b
  추출 → 보고서 → DB)와 뷰어 API 를 띄운다(`careers/install-windows-tasks.ps1`, 등록부 키 `careers`·`careers-api`). 새 검색어는
  `cycle._auto_queries` 가 보고서 빈칸(후기 없는 회사)·직무·경로·연도 틀로 만든다 — 예전엔 루프 에이전트가 손으로 넣었다.
  **혼자 읽는 책이라 색인하지 않는다** — noindex + sitemap/prerender 제외 + robots
  Disallow. 형식과 집필 규칙(특히 ASCII 그림에서 한글을 테두리 왼쪽에 두지 않는 규칙)은
  `jd-viewer/public/book/README.md`.
- `catch_capture/resume_clinic/` : **이력서 첨삭**(2026-12-04, 뷰어 `학습 › 이력서 첨삭` `/resume-clinic`, noindex). 개발 직군 이력서·포트폴리오 조언
  영상·게시물을 사람 손 없이 모으고 거른다 — 설계는 IT_Company 회의(Desktop/IT_Company/_meetings/resume-clinic-content, 11_plan_v2·20_build_contract).
  유튜브는 robots 가 `/results` 를 막아서 **검색 결과를 읽지 않는다** — 시드 채널(`var/resume_clinic/channels.json`)의 영상 탭을 따라가고,
  `YOUTUBE_API_KEY` 가 있으면 Data API 로 찾는다. 인스타는 `ig_caption.py` 가 careers 의 전용 크롬(9333)에서 **캡션·날짜·코드만** 읽는다
  (`careers.instagram.run` 은 카드 이미지를 받으므로 부르지 않는다 — 테스트가 막는다). 규칙(`rules.py`, 고정 id) → 직군(facets 감싸기)
  → 로컬 qwen3:14b(`judge.py`, 실패 = 보류, 바깥 모델로 넘어가지 않는다) → 공개 관문(`decide.py` G1~G8). 결정마다 이유를
  `var/resume_clinic/decisions/<연도>.jsonl` 에 남긴다. **출처마다 시험 관문**: `python -m resume_clinic eval` 이 정답셋(gold.json — 12-04 사람이 고른 것)에
  정밀도 ≥ 0.95·광고 0 을 넘겨야 자동 공개, 그 전엔 shadow(판정만). 연도판 `edition.py`("그해 회사가 찾은 개발자")은 카드·공고 자격요건/우대사항·
  취업후기를 따로 세어 둘 이상일 때만 문장을 싣고(취업후기 숫자는 10건 이상만), 지난해 판과 견줘 새로·유지·빠짐을 단다. 공개 파일은
  `jd-viewer/public/resume_clinic/`(docs 적재 DIRS 에 있다). `careers.cycle` 이 하루 한 번 `resume_clinic.run.maybe()` 를 부른다.
- `ai-job-search/` : [MadsLorentzen/ai-job-search](https://github.com/MadsLorentzen/ai-job-search)(MIT)를
  **git subtree 로 들인 것**. Claude Code 위의 구직 워크플로(`/scrape`·`/apply` 작성→검토→ATS·`/interview`).
  원본은 덴마크 사이트를 긁는데, 이걸 우리 MCP 서버(`catch_capture/servers/agent_mcp`, 8790)의 국내 공고·회사
  브리핑·단가 데이터로 바꿔 쓰려고 파일째 들였다(고칠 수 있게). 원본 갱신:
  `git subtree pull --prefix=ai-job-search https://github.com/MadsLorentzen/ai-job-search master --squash`.
  이 폴더 안의 CLAUDE.md·AGENTS.md·.claude/ 는 원본 것이다 — 그 폴더에서 작업할 때만 적용된다.
  원본 테스트: `cd ai-job-search && python -m pytest tests` (들인 시점 488개 통과).
- `design-lab/` : 공고 한 건을 한 장의 이미지로 접어 소셜에 올리는 실험실(8780).
  인스타에서 모은 상세페이지·채용포스터 캡처(`refs.json` — 읽은 것/훔칠 것/버릴 것)를
  템플릿으로 옮겨 놨다. **기획은 `planning/`** — 목표 → 조사(터진 릴스, 계속) → 형식(릴스 길이·구조·디자인) → 내용(일감) →
  제작 점검 → 발행 → 회고 순서이고, 만들기 전에 여기부터 본다. `poster/`(공고 색인 → 원고 → HTML → Playwright 렌더) →
  `publish/`(인스타·페북·링크드인 어댑터 + 발행 큐 원장). 발행은 언제나 dry-run 이
  기본이고 `--live` 를 줘야 실제로 나간다. 자세한 건 랩 README.
  **소셜 자동 발행**(인스타·페이스북): 사람은 `publish.cli approve`(윈도우) → `push` 까지만, 맥의
  `publish.daemon tick`(launchd 5분, `deploy/setup-publisher.sh`)이 12:30·19:30 슬롯에 한 건씩
  올린다. 올리는 단위는 공고 한 건(`approve`)과 **카테고리 묶음**(`approve-collection` —
  이번 주·마감임박·직군·회사규모·기술·신입, 키워드 표지 + 차례 표지 + 공고 판 8장까지를 한 게시물로;
  `poster/collection.py`)이다. 묶음은 **캐러셀이거나 릴스거나 하나**다 —
  `--as reel` 을 주면 같은 판을 9:16 으로 다시 찍어 장당 1.8초씩 이어 붙인 영상 한 편으로
  나간다(`poster/video.py`, ffmpeg). 둘 다 올리면 중복 게시로 보인다.
  영상은 무음이다 — API 로는 음원을 못 붙인다. 원장은 맥에만 있고, 결과는 8770 '인스타 발행' 칸(읽기 전용 — 8770 은 무인증 공개라
  버튼·토큰을 두지 않는다). `autopublish.live` 가 꺼져 있으면 연습 발행만 한다. 한 판이 인스타와 페이스북 페이지
  양쪽에 나가고(캡션은 플랫폼별로 따로), 한쪽만 실패하면 실패한 쪽만 다시 시도한다. `design-lab/SOCIAL.md`.

실행 예: `python -m automation.auto_crawl start 개발자 100 1800`,
`python -m pipeline.aggregate 개발자`, `python -m pipeline.close_check --limit 300`, `python -m pipeline.health report`,
`python -m store.vectors.embed && python -m store.vectors.similar --dump`,
`python -m store.vectors.search "재택 되는 백엔드"`, `cd backend && python -m app.main`

## 로컬 서버 포트
포트별 흐름·공개 범위·합칠지 따로 둘지 판단은 `deploy/PORTS.md` — 포트를 새로 만들 때 거기 줄을 먼저 쓴다.
8765 stats(통계) / 8770 ops(크롤 운영) / 8771 뷰어 API(backend — 공고·회사·글·외주·가격·검색, `/api/docs`) / 8910 admin(개인 이력, LAN 전용)
/ 8773 recsys(추천 품질 콘솔 — '비슷한 공고' 가 회차마다 잘 돌았나: 커버리지·점수 분포·규칙 위반·쏠림·직군 일치·CTR·사람 판정 precision. `store/vectors/quality.py` 가 재고 `auto_crawl.refresh_vectors` 가 similar 직후 `var/recsys/history.jsonl` 에 기록, 판정은 `var/recsys/labels.jsonl`. 127.0.0.1 만)
/ 8774 resume-clinic(이력서 첨삭 관리 — 수집·판정이 잘 도나, 왜 그렇게 정했나: 상태·흐름·연도판·주간 감사·항목별 결정 기록. `servers/resume_clinic/`, 127.0.0.1 만)
/ 8780 design-lab(레퍼런스·포스터 렌더·소셜 발행, 파이프라인과 분리된 실험용)
/ 8790 agent-mcp(사용자의 에이전트에 채용 데이터·절차를 붙이는 MCP 서버, `catch_capture/servers/agent_mcp/`).
뷰어 API 는 뷰어 nginx 가 `/api/` 로 프록시하므로 별도 터널이 필요 없다.
agent-mcp 는 뷰어 API 와 일부러 뗐다 — 외부 에이전트의 호출량이 뷰어 검색을 느리게 하면 안 된다.
**LLM 을 부르지 않는다** — 생각은 연결한 사람의 에이전트가 하고(토큰도 그쪽), 이 서버는 읽기 전용 도구
(공고·회사 브리핑·기술·외주 단가·직군별 현실 점검·연봉 시세)와 절차 프롬프트(현실 점검·적합도·지원서 작성→검토→ATS·면접·단가 협상)만 준다.
현실 점검(`market_check`)은 지원서를 쓰기 전에 "이 학력·지역·연차로 그 직군 문이 얼마나 열려 있나"를 직군끼리 견준다 —
ai-job-search 쪽 `/reality` 와 평가 관문이 이걸 부른다.
이력서는 이 서버로 오지 않는다(ATS 는 키워드만 내준다). 아직 인증·호출량 제한이 없어 공개하지 않는다.

## 운영 주의
- 이 머신은 8GB M1 이다. Playwright 크롤과 Ollama 임베딩이 동시에 뜨면 컨텍스트
  할당에 실패한다. 전량 임베딩이 필요하면 `auto_crawl stop` 후 돌린다.
- `screenshots/` 는 타임스탬프 스냅샷이 사이클마다 쌓인다(개당 ~250MB).
  `auto_crawl` 이 매 사이클 계열별 3개만 남기고 정리한다(`auto_crawl prune`으로 수동 실행).
- 새 공고·글의 임베딩은 크롤 사이클 끝의 `refresh_vectors()` 가 pgvector 에 증분으로 넣는다.
  그러려면 Ollama 가 늘 떠 있어야 한다 — `brew services start ollama`.
  꺼져 있으면 사이클은 그대로 돌고 임베딩만 건너뛴다(추천·검색이 낡아간다).
- **윈도우 PC 도 크롤을 돈다**(2026-11-23) — `deploy/install-windows-crawler.ps1` 이 작업 스케줄러에
  `jobseeker-crawler`(1시간)·`jobseeker-closecheck`(10분)·`jobseeker-albacheck`(30분)을 맥 launchd 와 같은 명령으로
  등록한다(로그 `catch_capture/var/crawler/`). 8770 은 launchctl 이 없으면 이 작업 이름으로 스케줄러 상태를 읽는다.
  맥과 둘 다 켜면 같은 사이트를 두 번 긁는다 — 한쪽만 켠다(`-Remove` 로 끈다).
- 뷰어 API(8771, backend)는 `./deploy/setup-dashboards.sh` 가 launchd 로 상시 등록한다.
  이게 없으면 뷰어의 `/api/` 는 502 이고, 뷰어는 화면마다 정적 파일로 물러선다(느리고, 파일이
  구워진 시점의 상태를 보여준다). DB 가 내려가 있어도 서버는 떠서 503 을 주다가 DB 가 살아나면
  그대로 답한다 — 예전의 SQLite 판 되돌리기는 없다.
- **스키마 변경은 운영 DB 에 손으로 적용한다** — `docker exec -i jobseeker-db psql -U jobseeker -d
  jobseeker -v ON_ERROR_STOP=1 < db/migrations/0NN_*.sql`. 새 코드가 새 표를 읽는데 마이그레이션이
  없으면 그 API 만 실패하고 뷰어는 파일로 물러선다.

## Git 워크플로
- 커밋 메시지는 Conventional Commits 형식을 따른다: `type(scope): subject`
- type은 다음 중 하나: `feat`, `fix`, `docs`, `style`, `refactor`, `test`, `chore`
- subject는 명령형, 50자 이내, 끝에 마침표 없음
- 한 커밋은 하나의 논리적 변경만 담는다. 관련 없는 변경은 나눠서 커밋한다
- 커밋 전 반드시 테스트와 타입체크를 통과시킨다
- **IMPORTANT: `git push`는 절대 자동으로 하지 말 것. 사용자가 명시적으로 "푸시해"라고 할 때만 푸시한다**
