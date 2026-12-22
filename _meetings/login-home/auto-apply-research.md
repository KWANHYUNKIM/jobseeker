# 완전 자동 지원(대리 제출) 사전 조사

작성일 2026-12-22 · 코드 변경 없음 · 어떤 사이트에도 로그인하지 않음. 모두 공개 페이지만 fetch 했다.

## 요약표

| 출처 | 공식 API(제3자 대리 지원) | 약관 | 판정 | 근거 URL |
|---|---|---|---|---|
| 원티드 | 원티드 OpenAPI는 인증키 신청(접수 후 3일 내 발급)이 필요하고, 안내문에 "채용공고·기업정보·지원 현황"이 있다. 구직자 대신 지원을 넣는 API는 확인 못 함(기업용 연동으로 보임) | 제4장 이용자 의무: 사전 허락 없이 매크로·로봇·스파이더·스크래퍼로 가입, **로그인 시도/로그인**, 게시물 게재, 수집 금지. Captcha 우회·IP 변경도 금지 | **금지**(로그인 자동화 명시). 제휴로만 가능 | https://www.wanted.co.kr/terms , https://openapi.wanted.jobs/ , https://www.wanted.co.kr/robots.txt |
| 점핏 | 없음(확인 못 함) | 약관 URL 확인 불가(SPA, 본문 없음). robots: /resumes, /applications-status, /myjumpit, /auth 등 Disallow, GPTBot 전면 차단 | 확인 불가 → 사람인 계열이라 사람인 약관을 따른다고 보고 **금지로 취급** | https://jumpit.saramin.co.kr/robots.txt |
| 잡코리아 | 구직자 지원 API 없음(확인 못 함) | 약관 페이지 URL 추측 실패(404), 본문 못 읽음. robots는 AI 학습 수집기·Scrapy만 차단 | **확인 불가**(회색) | https://www.jobkorea.co.kr/robots.txt |
| 사람인 | 사람인 API는 "채용정보 데이터 제공"용이고 이용신청·승인이 필요하다. 지원 제출 API는 목록에 없음(공고 검색·공고번호 검색만) | 약관 서버 연결 시간 초과로 본문 못 읽음 | **확인 불가** (API는 읽기 전용 → 대리 지원 불가) | https://oapi.saramin.co.kr/ |
| 디보션(devocean) | 해당 없음(지원 접수 기능이 아니라 SK 기술 커뮤니티/채용 링크) | 도메인 접속 실패(ENOTFOUND) | **확인 불가** | - |
| Greenhouse | 있음. `POST https://boards-api.greenhouse.io/v1/boards/{board_token}/jobs/{id}` 는 **Basic Auth(회사의 Job Board API 키)** 필요. "키는 비밀이라 서버에서 프록시하라"고 명시 | 기술적으로 회사 키가 없으면 불가. 제3자는 키를 못 받음 | **공식 API 있으나 제3자 사용 불가**(고용주 키 필요) → 외부 지원은 사실상 회색/불가 | https://developers.greenhouse.io/job-board.html |
| Lever | 있음. `POST /v0/postings/SITE/POSTING-ID?key=APIKEY` 로 지원 생성. 회사 키 필요, 429 처리 필요, 자체 폼이면 hCaptcha 가능성 | 회사가 발급한 키 기준의 "자기 사이트용" API | **제3자 사용 불가** (회사 키 필요) | https://github.com/lever/postings-api |
| Ashby | 공개 Job Postings API(읽기 전용: jobUrl, applyUrl 제공). 지원 제출은 `applicationForm.submit`(API 키 인증 쪽 API) | 회사 API 키 필요 | **제3자 사용 불가** | https://developers.ashbyhq.com/docs/public-job-posting-api , https://developers.ashbyhq.com/reference/applicationformsubmit |
| SK Careers, 토스·카카오·LINE·NHN·네이버·삼성 등 자체 포털 | 공개 지원 API 없음(확인 못 함) | 개별 약관 미조사. 대부분 로그인+이력서 양식+개인정보 동의 필요 | **확인 불가**(회사별) | 각 포털 |
| greeting(그리팅) 호스팅 페이지 | 공개 지원 API 확인 못 함 | greetinghr.com robots는 전체 허용이나 회사 호스트마다 robots가 다름(토스·롯데카드·카카오뱅크 차단) | **회색**, 회사별 robots/약관 따름 | https://www.greetinghr.com/robots.txt |
| 당근알바 | 없음(프로젝트 기록) | 서비스 이용 약관의 '데이터베이스에 대한 보호'가 자동화 도구 수집 금지(프로젝트가 인용한 조항, 이번에 약관 본문은 SPA라 직접 못 읽음). robots는 AI 에이전트 UA 전면 차단 | **금지** | https://www.daangn.com/robots.txt , https://www.daangn.com/policy/terms/ |
| 알바천국 | 없음 | 약관 페이지 장애 응답으로 본문 못 읽음. robots는 `Disallow: /` 후 /job/, /recruit/ 등만 Allow | **확인 불가**(로그인 지원은 robots 허용 밖) | https://www.alba.co.kr/robots.txt |
| 알바몬 | 없음 | 약관 URL 404. robots는 AI 수집기·Scrapy만 차단 | **확인 불가** | https://www.albamon.com/robots.txt |

## 확인된 핵심 근거

1. **원티드 약관 이용자 의무 7항**: "사전 허락 없이 자동화된 수단(예: 매크로 프로그램, 로봇(봇), 스파이더, 스크래퍼 등)을 이용하여 서비스 회원으로 가입을 시도 또는 가입하거나, 서비스에 로그인을 시도 또는 로그인하거나, 각 사이트에 게시물을 게재하거나 … 수집하거나 …" 그리고 "Captcha를 외부 솔루션 등을 통해 우회하거나 무력화하는 행위"를 금지. → 사용자 대신 로그인해서 지원 버튼을 누르는 방식은 이 조항에 직접 걸린다.
2. **Greenhouse**: "Only the application submission endpoint (POST …/jobs/{id}) requires Basic Auth. The Job Board API Key must be Base64 encoded", "Any form posts should be proxied by your own servers" → 키는 고용주 비밀이다.
3. **Lever**: "POST /v0/postings/SITE/POSTING-ID?key=APIKEY", 429 처리 안내. 자기 회사 사이트용 API.
4. **Ashby**: 공개 API는 읽기 전용이고 지원 폼 제출은 고용주 키 기반. (Ashby 제출 문서에서 인증 방식 문구를 직접 발췌하지 못했다. API 키 인증 API 군이라는 점은 Ashby 일반 구조 기준이며 미확정.)
5. **사람인 API**: 채용정보 제공 API이며 이용신청·승인 필요. 지원 제출 기능 없음.
6. 프로젝트 기존 결론(`SiteConnections.tsx`): 당근·알바천국·알바몬은 외부용 API가 없고 당근 약관이 자동화 수집을 금지 → '직접 기록'(원문 지원 후 돌아오면 묻기, 받은 연락 붙여넣기)으로 설계. "다른 사이트 비밀번호는 받지 않아요." CLAUDE.md 도 "다른 사이트의 지원 내역을 로그인해서 긁어 오지는 않는다(약관·비밀번호)"고 못박았고, 리멤버·로켓펀치·나인하이어·flex·링커리어는 약관 때문에 크롤에서 뺐다.

## 실무 장벽(공통)

- 로그인 필요: 원티드·점핏·잡코리아·사람인·알바 3사 모두 회원 이력서로 지원. 서비스가 로그인 세션을 쥐려면 비밀번호/쿠키 보관이 필요하다.
- CAPTCHA/봇 탐지: 원티드 약관이 우회 자체를 금지. Lever 자체 폼은 hCaptcha 가능.
- 공고별 커스텀 질문, 파일 업로드(이력서 PDF), 개인정보 수집·제3자 제공 동의 체크가 공고마다 다르다. 자동 제출은 오답·누락 위험이 크다.
- ATS 지원 API는 회사 키가 있어야 해서 구조적으로 제3자 서비스는 호출 불가.

## 권고 설계

**진짜 자동(대리 제출)은 어떤 출처에도 권하지 않는다.** 공식 API로 가능한 곳이 없고(ATS는 고용주 키 전용), 국내 플랫폼은 약관이 로그인 자동화를 막는다(원티드 명시). 계정 정지·법적 분쟁 위험이 이득보다 크다.

- **반자동(권장)**: 공고별로 지원서 초안(이력서 선택, 커스텀 질문 답변 초안, 포트폴리오 링크)을 준비 → 원문 지원 페이지를 새 탭으로 열기(Greenhouse/Lever/Ashby는 applyUrl 사용) → 사용자가 직접 제출 → 돌아오면 "지원하셨나요?"로 기록. 이미 있는 pendingApply 흐름 확장으로 충분.
- **제휴 협상 후에만 자동 검토**: 원티드 OpenAPI·사람인 API 쪽에 "구직자 위임 지원" 제휴 문의. 승인 전에는 하지 않는다.
- **ATS**: 회사가 우리 서비스에 키를 줄 일은 없으니 반자동으로 고정.

법무·보안 요건(훗날 자동화를 하게 된다면 최소):
- 사이트 비밀번호는 저장하지 않는다(현 방침 유지). OAuth 위임이 공식 제공될 때만 토큰 보관(암호화·KMS, 최소 권한, 즉시 폐기 가능).
- 건별 명시 동의: 어느 공고에, 어떤 이력서/답변으로, 누구에게 개인정보가 전달되는지 제출 직전 사용자가 확인. 포괄 위임 금지.
- 감사 로그: 제출 시각, 대상 공고, 제출 내용 해시, 동의 기록, 응답 상태를 변경 불가 형태로 보존. 사용자가 열람·삭제 가능.
- 개인정보보호법상 제3자 제공·위탁 고지, 처리방침 갱신. 사이트별 kill switch와 robots/약관 재확인 주기.

## 한계

- 사람인·잡코리아·알바천국·알바몬·당근·점핏·디보션 약관 본문은 접속 실패/404/SPA로 이번에 직접 읽지 못했다. 해당 칸은 '확인 불가'이며 법무 확인이 필요하다.
- 기업별 커리어 포털(토스·카카오·LINE·NHN·네이버·삼성·SK)은 개별 조사하지 않았다.
