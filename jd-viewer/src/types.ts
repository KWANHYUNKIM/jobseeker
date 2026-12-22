export type Site = 'wanted' | 'jumpit' | 'jobkorea' | 'saramin' | 'dev' | 'remote' | 'ats' | 'boards'

export interface Job {
  /** 직무 풀이(engine/roles) — 목록 API 가 실어 준다. 없으면 null/없음. 파일 모드는 roles/index.json 으로 본다. */
  reading?: { id: string; oneline: string | null } | null
  site: Site
  idx: number
  pid: string
  company: string
  title: string
  url: string
  career: string
  location: string
  tech_stack: string[]
  main_tasks: string
  qualifications: string
  preferences: string
  benefits: string
  full_jd: string
  // 마감 여부. all_jobs_enriched.json 은 모집중과 마감을 함께 담는다 — 마감을 파일에서
  // 빼면 색인·유사공고·과거 조회가 통째로 사라지므로, 숨기지 않고 구분해서 싣는다.
  status?: 'active' | 'closed'
  // status 를 **무엇이 근거로** 정했나. 'unknown' 은 "모집중" 이 아니라 "마감을 알
  // 방법이 없어 열어둔 것" 이다 — 모집중 공고의 절반 이상이 여기 속한다. 둘을 같은
  // 얼굴로 보여주면, 두 달 전에 끝난 자리를 오늘 열린 자리와 나란히 놓게 된다.
  status_source?: 'override' | 'ledger' | 'deadline' | 'always_open' | 'unknown'
  closed_reason?: string
  deadline_date?: string
  // 원본이 말한 등록일(ISO). 크롤은 이 값을 모르고, 마감 재확인(close_check)이
  // 원본 JSON-LD 에서 받아 온다. saramin 은 원본에 표기가 없어 늘 빈 값이다.
  posted_date?: string
  // 등록일이 없을 때 쓰는 대타 — 우리가 그 공고를 처음 본 날(ISO).
  // **추정값이다.** 화면은 둘을 구분해서 보여줘야 한다.
  first_seen_at?: string
  // 해외 보드(remote) / 회사 자체 채용페이지(ats) 전용 (그 외 사이트는 undefined)
  region?: string
  source_board?: string
  overseas?: boolean
  // company_meta.json 에서 붙인 회사 규모. 공고 파일에는 없고 useJobs 가 이어 붙인다
  // (규모 판정은 dashboard/classifier 가 소유 — 화이트리스트 + 공고의 사원수·매출액).
  // 공고 API 는 서버가 같은 함수로 판정해 실어 보낸다.
  company_size?: CompanySize
  // 공고 API(store.api.main)가 서버에서 계산해 실어 보내는 필터 축. 목록 응답에는 본문
  // (qualifications 등)이 없어서 화면이 직접 계산할 수 없다. 파일 모드에서는 없다 —
  // 그때는 화면이 classifyRoles·placeOf 로 계산한다(규칙은 같다: store/jobs/facets.py).
  roles?: string[]
  place?: { region: string; district: string | null }
  // 전형에 있는 테스트(코딩테스트·과제·인적성…). 본문의 전형 절차에서 찾은 것이라 목록 응답에도
  // 실린다(backend/app/features/jobs/hiring_tests.py). 없으면 본문에 그런 말이 없던 공고다.
  hiring_tests?: HiringTest[]
  // 공고가 적은 전형 순서(상세 응답에만 — 목록에서는 본문과 함께 빠진다).
  hiring_process?: HiringStep[]
}

export interface HiringStep {
  name: string // 원문 그대로의 단계 이름('서류전형', '코딩테스트(온라인)')
  tests: HiringTestKind[] // 이 단계가 어떤 테스트인가(없으면 빈 배열)
  optional?: boolean // '필요 시'·'직무에 따라' 붙은 단계
  stages?: string[] // 준비 팁을 붙일 갈래(coding·culture·reference…) — public/prep/stages.json 의 열쇠
}

export type HiringTestKind =
  | 'coding' | 'assignment' | 'live' | 'aptitude' | 'written' | 'presentation' | 'english' | 'trial'

export interface HiringTest {
  kind: HiringTestKind
  evidence: string // 근거가 된 원문 한 토막
  maybe?: boolean // "직무에 따라 추가될 수 있습니다" 처럼 있을 수 있다고만 적힌 것
}

export type CompanySize = '대기업' | '중견기업' | '중소기업'

export const COMPANY_SIZES: CompanySize[] = ['대기업', '중견기업', '중소기업']

// ── 회사 기술스택 분석 (company_stacks.json) ───────────────────────────
export interface TechCount {
  name: string
  count: number
}

export interface CompanyDomain {
  name: string
  score: number
  evidence: string[]
}

export interface CompanyArch {
  label: string
  why: string
}

export interface CompanyPosting {
  title: string
  url: string
  site: string
  tests?: HiringTestKind[] // 전형에 있다고 적힌 테스트
  tests_maybe?: HiringTestKind[] // 있을 수 있다고만 적힌 테스트
}

export interface CareerRoadmapStage {
  stage: string
  goal: string
  techs: string[]
  tips: string[]
}

export interface CareerBlog {
  title: string
  url: string
  company: string
  country: string
  why: string
}

export interface CareerGuide {
  wants: string[]
  roadmap: CareerRoadmapStage[]
  tasks: string[]
  study_blogs: CareerBlog[]
}

export interface CompanyStack {
  name: string
  norm: string
  size: string
  size_alias: string | null
  posting_count: number
  sites: string[]
  roles: Record<string, number>
  top_tech: TechCount[]
  tech_categories: Record<string, TechCount[]>
  domains: CompanyDomain[]
  architecture: CompanyArch[]
  titles: string[]
  postings: CompanyPosting[]
  hiring_tests?: Partial<Record<HiringTestKind, number>> // 전형 테스트 종류별 공고 수(있다고 적힌 것)
  hiring_tests_maybe?: Partial<Record<HiringTestKind, number>> // 있을 수 있다고만 적힌 공고 수
  summary: string
  career_guide?: CareerGuide
  homepage?: string | null
  homepage_desc?: string | null
  homepage_tech?: string[]
}

export interface CompanyStacksFile {
  generated_at: string
  total_jobs: number
  company_count: number
  min_posting: number
  companies: CompanyStack[]
}

// ── 개발 트렌드 (trends.json) ──────────────────────────────────────────
export interface TrendDay {
  date: string
  total: number
  tech: Record<string, number> // 기술 → 그날 공고 중 언급 건수
}

export interface TrendMover {
  tech: string
  from_pct: number
  to_pct: number
  delta: number // 비중 변화(%p)
}

export interface TrendsFile {
  generated_at: string
  span: { from: string; to: string; days: number }
  tracked: string[]
  days: TrendDay[]
  movers: { up: TrendMover[]; down: TrendMover[] }
}

// ── 기술 관계·맥락 (tech_relations.json) ───────────────────────────────
export interface RelatedTech {
  name: string
  layer: string
  count: number
  pct: number // 이 기술 공고 중 함께 쓰인 비율
}

export interface TechRelation {
  name: string
  layer: string
  count: number
  pct_jobs: number
  related: RelatedTech[]
  context: string | null // LLM: 어디서·왜 쓰이는지(마크다운)
}

export interface DomainInsight {
  domain: string
  techs: string[]
  why: string // 마크다운
}

export interface TechRelationsFile {
  generated_at: string
  total_jobs: number
  techs: TechRelation[]
  domains: DomainInsight[]
}

// ── 모집 캘린더 (job_calendar.json) ────────────────────────────────────
export interface CalendarItem {
  company: string
  title: string
  url: string
  site: string
  career: string
  tech_stack: string[]
  start: string | null // 모집 시작일 ISO
  // start 가 원본 등록일/접수기간이 아니라 '우리가 처음 본 날'에서 온 추정값인가.
  // 추정값을 확정값처럼 보여주면 지원 시점을 잘못 짚게 된다.
  start_estimated?: boolean
  deadline: string | null // 마감일 ISO
  always_open: boolean // 상시채용
}

export interface CalendarFile {
  generated_at: string
  total: number
  dated: number
  always_open: number
  no_info: number
  // 모집중으로 남아 있지만 마감일이 이미 지나 캘린더에서 뺀 건수.
  // 계속 크면 마감 재확인이 못 따라가고 있다는 신호다.
  expired?: number
  items: CalendarItem[]
}

// ── 기술 블로그 (tech_blogs.json) ──────────────────────────────────────
export interface BlogPost {
  key: string
  company: string
  country: string
  title: string
  url: string
  published: string
  published_ts: number
  summary: string
  tech_stack: string[]
  categories: string[]
  tags: string[]
  lang: string
  content_id?: string
  /** 'blocked': 사이트 봇 차단 등으로 본문 수집이 반복 실패한 글 (크롤이 재시도를 늦춘 상태) */
  content_state?: 'blocked'
}

// 글별 본문/번역 (blog_content/<id>.json)
export interface BlogContent {
  url: string
  title: string
  lang: string
  format?: string
  content: string
  content_ko: string
  translated: boolean
  chars: number
}

export interface BlogSource {
  company: string
  country: string
  count: number
}

export interface BlogFile {
  generated_at: string
  total: number
  sources: BlogSource[]
  categories: string[]
  tag_categories: Record<string, string>
  posts: BlogPost[]
}

// ── 기술 스택 레이더 (company_tech_radar.json) ─────────────────────────
export interface RadarStack {
  backend: string[]
  frontend: string[]
  data: string[]
  infra: string[]
}

export interface GithubRepo {
  name: string
  url: string
  desc: string
  lang: string
  stars?: number
}

export interface Github {
  org: string
  repos?: GithubRepo[]
}

// 회사 기술이 '실제로 어떻게 작동하는지' 심화 해설 — 토픽별 누적(loop 가 계속 덧붙임).
export interface DeepDiveSection {
  topic: string
  body: string // 마크다운
}

// ── 아키텍처 토론 (멀티 에이전트: 설계자↔검토자 + 정리자) ──────────────
export interface ArchCandidate {
  name: string // "변형 A: 이벤트 소싱 중심"
  summary: string
  diagram?: string // mermaid (선택)
  pros: string[]
  cons: string[]
}

export interface DebateTurn {
  round: number
  role: 'architect' | 'critic' | 'synthesizer'
  text: string // 마크다운
}

export interface DebateVerdict {
  chosen: string // 어떤 후보/하이브리드로 합의했는지
  rationale: string // 마크다운
  key_insights: string[]
  open_questions: string[]
}

export interface Debate {
  generated_at: string
  rounds: number
  architectures: ArchCandidate[] // 여러 아키텍처 후보
  transcript: DebateTurn[] // 에이전트 대화 전사
  verdict: DebateVerdict // 합의 결론
}

// ── 채용 전형 가이드 (공개 절차·일반 패턴 기반, 사적 후기 스크래핑 아님) ──
export interface InterviewStage {
  name: string
  format?: string
  duration?: string
  detail: string
}

// 공개 블로그/커리어 페이지의 면접 후기(링크+요약). 사적 후기 사이트는 수집하지 않음.
export interface InterviewReview {
  title: string
  url: string
  summary: string
  source: string // 블로그/플랫폼 이름(예: velog, tistory)
  date?: string
}

export interface Interview {
  process: InterviewStage[]
  focus: string[] // 이 회사가 보는 핵심 역량
  tips: string[] // 지원자 준비 팁
  difficulty?: string
  sources: string[]
  reviews?: InterviewReview[] // 공개 면접 후기(크롤 루프가 누적)
}

export interface RadarCompany {
  key: string
  name: string
  country: string
  domain: string
  languages: string[]
  stack: RadarStack
  architecture: string[]
  diagram?: string
  why_language: string
  why_architecture: string
  summary: string
  deep_dive?: DeepDiveSection[]
  debate?: Debate
  interview?: Interview
  github?: Github
  sources: string[]
  research_status: 'seed' | 'llm-refined'
  updated_at: string
}

export interface RadarCount {
  code?: string
  name?: string
  count: number
}

// 도메인별 공통 기술 집계 — 한 산업 도메인을 대표하는 기술 빈도
export interface RadarTechCount {
  name: string
  count: number
}

// 상위 산업 도메인 그룹 — 그 도메인이 어떤 기술스택으로 이루어지는지 집계
export interface DomainGroup {
  name: string
  count: number
  companies: string[]
  subdomains: string[]
  languages: RadarTechCount[]
  stack: {
    backend: RadarTechCount[]
    frontend: RadarTechCount[]
    data: RadarTechCount[]
    infra: RadarTechCount[]
  }
  architecture: RadarTechCount[]
}

export interface RadarFile {
  generated_at: string
  total: number
  countries: RadarCount[]
  domains: RadarCount[]
  refined: number
  domain_groups: DomainGroup[]
  companies: RadarCompany[]
}

export type CareerBucket =
  | '신입/무관'
  | '1-2년'
  | '3-4년'
  | '5-7년'
  | '8년+'
  | '정보없음'

export const CAREER_BUCKETS: CareerBucket[] = [
  '신입/무관',
  '1-2년',
  '3-4년',
  '5-7년',
  '8년+',
  '정보없음',
]
