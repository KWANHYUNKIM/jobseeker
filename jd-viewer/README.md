# jd-viewer

채용 크롤 파이프라인(`catch_capture/`)이 만든 데이터를 시각화하는 React/Vite 뷰어.
`public/` 의 JSON 을 그대로 소비하며, 상단 탭으로 화면을 전환한다. 모든 화면은 진짜 경로를
가진다(`/jobs/wanted-364849`, `/companies/쿠팡`, `/radar/netflix`) — 새로고침·공유·뒤로가기가
그대로 되고, 빌드가 주소마다 정적 HTML 을 깔아 검색엔진이 색인할 수 있다.

## 실행

```bash
npm install
npm run dev        # 개발 서버(5173)
npm run build      # tsc -b + vite build (타입체크 포함, 배포 산출물 dist/)
npm run preview    # 빌드 결과 미리보기
```

## 폴더 구조

```
src/
  main.tsx · types.ts                시작점 · 공통 타입
  app/
    App.tsx                          껍데기(위쪽 탭 막대 + 주소에 맞는 페이지)
    router.tsx                       페이지 경로 설정 — 경로 첫 세그먼트 → 탭 → 페이지
    providers.tsx                    전역 상태(잡 리스트 — 헤더 건수와 JobsPage 가 같이 읽는다)
  pages/<경로>/XxxPage.tsx           주소 하나에 한 화면. 얇게 — 기능 컴포넌트를 조립만 한다
  features/<기능>/                   기능별 코드
    components/                      이 기능의 UI
    hooks/                           이 기능의 React 훅
    utils/                           이 기능의 보조 함수(필터 규칙 등)
    api.ts                           이 기능의 요청(뷰어 API → 안 되면 정적 파일)
  components/                        두 기능 이상이 쓰는 UI(ui·Md·ArchitectureDiagram)
  hooks/                             두 기능 이상이 쓰는 훅(useCompanies·useSimilar·usePaged …)
  utils/                             공통 함수(navigation·seo·urls·companySlug·classify …)
  api/client.ts                      공통 요청 설정 — API_BASE, getJson, apiOrFile
  styles/global.css                  전역 스타일(Tailwind + 색 변수)
```

기능: jobs(공고 목록·상세·필터) · companies · reveng · radar · blog · book(/wiki) · calendar ·
trend · career(마인드맵) · reposts · freelance · hardware.

규칙
- 새 파일은 쓰는 기능의 폴더에 둔다. 두 번째 기능이 가져다 쓰기 시작하면 그때 공통 폴더로 올린다.
  기능끼리는 서로 import 하지 않는다(페이지가 조립한다).
- 요청(fetch)은 `features/<기능>/api.ts` 나 `api/` 에만 둔다. 훅은 상태(로딩·취소·디바운스)만.
- 데이터는 **API 먼저, 안 되면 정적 파일**이다(`apiOrFile`). API(backend, 8771)는 정본 DB 를 읽는
  순간의 상태를 주고, `public/*.json` 은 사전 렌더링과 API 가 없는 배포를 위해 남는다.
- 테스트는 `npm test`(vitest), 대상 파일 옆에 `*.test.ts` 로 둔다.

| 화면 데이터 | API | 대체 파일 |
|---|---|---|
| 공고 목록·상세·검색 | `/api/jobs`, `/api/jobs/{key}`, `/api/search` | `all_jobs_enriched.json` |
| 유사 공고·관련 글 | `/api/similar?url=&kind=` | `similar_jobs.json`, `similar_posts.json` |
| 기업 기술스택 | `/api/companies`(목록 요약), `/api/companies/{norm}` | `company_stacks.json` |
| 기술블로그 글 목록 | `/api/posts` | `tech_blogs.json` |
| 외주·프리 | `/api/freelance` | `freelance.json` |
| 부품 가격 | `/api/hardware/prices` | `hardware/prices.json` |
| 그 밖의 문서 전부 — 역설계·취업 브리핑·기술도서·레이더·트렌드·캘린더·재공고·마인드맵·커리어 맵·학습 경로·부품 스펙·데이터센터·블로그 본문 | `/api/docs/<public 기준 경로>` (`docFetch`) | 같은 경로의 정적 파일 |

`/api/docs` 는 파이프라인의 `store.ingest.docs` 가 public 의 문서를 DB(`viewer_doc`)에 옮겨 둔 것을
돌려준다. 빌더·조사 엔진이 파일을 쓰는 방식은 그대로이고, 화면이 읽는 길만 API 로 모았다.

## 주소와 검색 노출(SEO)

해시 라우팅(`#radar/netflix`)을 경로 라우팅으로 바꿨다. 해시 뒤는 서버도 검색엔진도
URL 의 일부로 보지 않아서, 공고가 1만 건이어도 색인되는 주소는 `/` 하나뿐이었다.

| 화면 | 주소 |
|------|------|
| 공고 목록 | `/` (검색어는 `?q=`, 색인 제외) |
| 공고 상세 | `/jobs/<사이트>-<공고번호>` |
| 기업 기술스택 | `/companies`, `/companies/<회사 슬러그>` (`coupang`) |
| 기술 레이더 | `/radar`, `/radar/<key>` |
| 기술 역설계 | `/reveng/<slug>`, `/reveng/docs/<slug>` |
| 기술블로그 | `/blog`, `/blog/<id>` (원문이 색인 주체 — noindex) |
| 그 외 탭 | `/mindmap` `/calendar` `/reposts` `/trend` |

구성 요소는 셋이다.

- `src/utils/navigation.ts` — pushState 라우터(60줄, 의존성 없음). 예전 해시 주소는
  진입 시 새 경로로 리다이렉트한다.
- `src/utils/companySlug.js` — 한글 회사 이름을 ASCII 주소로. 영문 브랜드명 매핑
  (`쿠팡` → `coupang`)이 먼저고, 없으면 국어의 로마자 표기법으로 옮긴다. 앱과
  프리렌더가 같은 파일을 읽어야 주소가 갈라지지 않는다(그래서 `.js`).
  눈에 걸리는 회사가 있으면 `BRAND_SLUGS` 에 한 줄 추가하면 된다.
- `src/utils/seo.ts` + `src/utils/urls.ts` — 라우트마다 제목·설명·정규 URL·오픈그래프·
  구조화 데이터(JobPosting/Organization)를 `<head>` 에 갈아끼운다.
- `scripts/prerender.mjs` — `npm run build` 끝에 주소별 정적 HTML 과 `sitemap.xml`,
  `robots.txt` 를 찍는다. 크롤러와 카카오톡·슬랙 미리보기 봇이 보는 게 이것이다.
  ```bash
  PRERENDER_JOBS=2000 npm run prerender    # 공고 페이지 수 제한(디스크 절약)
  ```
  현재 12,000쪽 남짓(공고 10.5k · 회사 2k · 레이더 100 · 역설계 60), `dist/` 기준 약 115MB.

### 배포 도메인

`canonical`·오픈그래프·`sitemap.xml`·`robots.txt` 의 기준 오리진은 `.env` 한 줄이다.
앱(`seo.ts`)과 프리렌더가 **같은 값**을 읽는다 — 예전에는 이름이 둘(`VITE_SITE_URL` /
`SITE_URL`)이라 한쪽만 고치면 화면은 새 도메인인데 sitemap 은 옛 도메인을 가리켰다.

```bash
cp .env.example .env      # VITE_SITE_URL=https://내도메인  (끝 슬래시 없이)
npm run build
SITE_URL=https://staging.example.com npm run build   # 한 번만 덮을 때(CI 등)
```

값이 없으면 `canonical` 은 상대경로로만 붙고 `sitemap.xml`·`robots.txt` 는 만들지
않는다(지난 빌드에 남아 있던 것도 지운다). 틀린 도메인이 박힌 색인 파일을
내보내느니 안 내보내는 쪽이 낫다 — 검색엔진에 "정본은 저기"라고 잘못 알려주는
값이기 때문이다.

서버는 `$uri → $uri/ → /index.html` 순으로 찾는다(`nginx.conf`, `bin/serve_viewer.py`).
프리렌더가 있으면 그걸, 없으면 앱 셸을 주고 브라우저에서 라우터가 이어받는다.

## 탭

| 탭 | 컴포넌트 | 데이터 |
|----|----------|--------|
| 잡 리스트 | `JobList`/`JobDetail` | `all_jobs_enriched.json` |
| 기업 기술스택 | `CompanyView` | `company_stacks.json` (채용공고 집계) |
| 기술스택 확장 | `ExpansionView` | 〃 |
| 커리어 마인드맵 | `CareerMap`/`FieldMatrix`(분야 × 직군)·`PathwayView`(이동 경로) | `career_matrix.json`·`career_map.json` |
| 기술 블로그 | `BlogView`/`BlogDetail` | `tech_blogs.json` |
| **기술 스택 레이더** | `RadarView` | `company_tech_radar.json` |

## 기술 스택 레이더

글로벌 IT 대기업 100개사(미국·한국·인도)가 **어떤 도메인에서 어떤 기술 스택·아키텍처·언어를
왜 쓰는지** 를 큐레이션 + LLM 리서치로 정리해 보여준다.

- **회사별 보기**: 국가·도메인·언어·콘텐츠(토론/공개코드/AI갱신) 필터 + 검색(이름·기술뿐
  아니라 '왜' 설명·심화 해설 본문까지 훑음) + 정렬. 카드 하단에 보유 자료(구조도·심화·토론·코드) 표시.
- **도메인별 보기**: 산업 도메인이 어떤 공통 스택으로 이루어지는지 집계. 기술 태그 클릭 시
  그 기술로 회사 검색.
- **회사 상세**(`RadarDetail`): 주요 언어·아키텍처(클릭 시 교차 검색), **Mermaid 아키텍처
  다이어그램**(노드별 기술스택, 전체화면 줌), '어떻게 작동하는가' 심화 해설(마크다운, 토픽별
  누적), **멀티 에이전트 아키텍처 토론**(설계자↔검토자+정리자: 후보 여러 개 + 토론 전사 +
  합의 결론), 검증된 공개 GitHub repo(star). ←/→ 로 회사 이동, `🔗 링크` 로 딥링크 공유.

### 데이터 생성/갱신 — `bin/build_company_tech_radar.py`

`company_tech_radar.json` 하나가 원본이자 산출물이다. 크롤에서 파생되는 다른 데이터와 달리
사람이 큐레이션한 시드를 in-place 로 키운다(추가 API 키 없이 로컬 `claude` CLI 로 리서치).

```bash
# 시드 JSON 배열 병합으로 최초 생성
python bin/build_company_tech_radar.py --init seed_us.json seed_kr.json seed_in.json

# {key, diagram, github, deep_dive, ...} 부분필드를 key 매칭 병합(누적)
python bin/build_company_tech_radar.py --patch patch_*.json

# 가장 오래된 N개사를 claude CLI 로 리서치·갱신(스택·다이어그램·심화 누적·github 검증)
python bin/build_company_tech_radar.py --refine 5

# N개사를 멀티 에이전트 토론(설계자↔검토자+정리자)으로 아키텍처 도출
python bin/build_company_tech_radar.py --debate 5 --rounds 2

# github repo 미검증 N개사를 GitHub API 로 검증·보강(star/lang, 환각 repo 제거)
GITHUB_TOKEN=$(gh auth token) python bin/build_company_tech_radar.py --github 100

# 무한 루프로 '이유'·다이어그램·심화를 계속 발전(증분)
python bin/build_company_tech_radar.py --refine 5 --loop --interval 1800
```

- **리파인/토론은 절대 내용을 줄이지 않는다.** 심화 해설(`deep_dive`)은 새 토픽을 덧붙이고
  기존 토픽은 더 긴 본문일 때만 갱신한다.
- 주기 갱신은 `bin/refresh-radar.sh`(+ `install-radar-cron.sh`)로 cron 등록. `gh` 로그인
  시 토큰을 실어 GitHub API 한도를 5000/h 로 올린다.

## 데이터 모델 요약 (`src/types.ts`)

`RadarFile { generated_at, total, countries[], domains[], domain_groups[], refined, companies[] }`,
`RadarCompany { key, name, country, domain, languages[], stack{backend,frontend,data,infra},
architecture[], diagram?, why_language, why_architecture, summary, deep_dive[], debate?, github?, ... }`.
토론: `Debate { architectures[], transcript[{round,role,text}], verdict{chosen,rationale,key_insights,open_questions} }`.
