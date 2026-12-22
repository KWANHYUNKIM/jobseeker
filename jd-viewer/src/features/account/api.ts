/**
 * 회원·내 정보 요청 — backend `features/account`(`/api/account/*`).
 *
 * 다른 화면과 달리 **상대 주소**로 부른다. 로그인 쿠키가 같은 오리진에서만 오가야 해서다 —
 * 개발 땐 vite 가 `/api/account` 를 8771 로 넘기고(vite.config.ts), 운영은 nginx 가 `/api/` 를 넘긴다.
 * 정적 파일로 물러설 곳이 없다(내 기록은 파일로 굽지 않는다).
 *
 * 쓰기 요청은 늘 `Content-Type: application/json` + 본문(없으면 `{}`)을 붙인다 — backend 가 그렇지 않은 쓰기를
 * CSRF 로 거절한다(403). 403 은 로그아웃이 아니다(`reauth_required` 면 재인증 창을 띄운다).
 * 로그인 토큰은 HttpOnly 쿠키에만 있다 — JS 는 만지지 않는다(localStorage 금지).
 */
import type { Provider } from './utils/auth'

export type Stage = 'applied' | 'doc_pass' | 'test' | 'interview' | 'offer' | 'rejected' | 'withdrawn'
export type Kind = 'job' | 'alba' | 'contest' | 'freelance' | 'manual'

export type User = { id: number; email: string | null; name: string; created_at: string }
export type Identity = { provider: Provider; email: string | null; created_at: string }
export type Me = {
  user: User & { has_password: boolean; identities: Identity[] }
  session: { sid: string; auth_fresh: boolean; method: string }
}
export type DeviceSession = {
  sid: string
  current: boolean
  method: string
  created_at: string
  last_seen_at: string
  ua_label: string
  ip_prefix: string | null
}
export type Pending = { provider: Provider; name: string; email: string | null; email_verified: boolean; hint_existing: boolean }
export type Resume = { id: number; title: string; url: string | null; note: string | null; created_at: string }
export type StageEvent = { stage: Stage; on_date: string; note: string | null }
export type Application = {
  id: number
  ref_kind: Kind
  ref_id: string | null
  title: string
  company: string | null
  url: string | null
  resume_id: number | null
  stage: Stage
  reached: Stage
  applied_on: string
  note: string | null
  events: StageEvent[]
}
export type FunnelStep = { stage: Stage; label: string; count: number; rate: number }
export type ResumeStat = {
  resume_id: number | null
  title: string
  sent: number
  doc_pass: number
  interview: number
  offer: number
  decided: number
  doc_rate: number
  offer_rate: number
}
export type MyPage = {
  applications: Application[]
  resumes: Resume[]
  summary: {
    total: number
    active: number
    furthest: Stage | null
    funnel: FunnelStep[]
    by_resume: ResumeStat[]
    by_kind: { kind: Kind; sent: number; doc_pass: number; offer: number }[]
  }
  labels: Record<Stage, string>
}

export const STAGES: Stage[] = ['applied', 'doc_pass', 'test', 'interview', 'offer', 'rejected', 'withdrawn']
export const STAGE_LABEL: Record<Stage, string> = {
  applied: '지원',
  doc_pass: '서류 합격',
  test: '과제·코테',
  interview: '면접',
  offer: '최종 합격',
  rejected: '불합격',
  withdrawn: '포기',
}
export const KIND_LABEL: Record<Kind, string> = {
  job: '채용공고',
  alba: 'IT 알바',
  contest: '공모전',
  freelance: '외주·프리',
  manual: '직접 적음',
}

export class AccountError extends Error {
  readonly status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
  /** 민감한 작업 전 재인증이 필요하다(403 reauth_required). */
  get needsReauth(): boolean {
    return this.status === 403 && this.message === 'reauth_required'
  }
}

const BASE = '/api/account'

async function call<T>(method: string, path: string, body?: unknown): Promise<T> {
  let r: Response
  try {
    const write = method !== 'GET'
    r = await fetch(BASE + path, {
      method,
      credentials: 'same-origin',
      headers: write ? { 'Content-Type': 'application/json' } : undefined,
      body: write ? JSON.stringify(body ?? {}) : undefined,
    })
  } catch {
    throw new AccountError(0, '서버에 연결할 수 없어요')
  }
  const isJson = (r.headers.get('content-type') ?? '').includes('json')
  const data = isJson ? await r.json() : null
  if (!r.ok || !isJson) {
    throw new AccountError(r.ok ? 404 : r.status, errorText(r.status, data))
  }
  return data as T
}

function errorText(status: number, data: unknown): string {
  const d = (data as { detail?: unknown } | null)?.detail
  if (d && typeof d === 'object' && 'error' in d) return String((d as { error: unknown }).error)
  // pydantic 검사 실패(422) — 어느 칸이 틀렸는지만 짧게.
  if (Array.isArray(d) && d.length) {
    const loc = (d[0] as { loc?: unknown[] }).loc?.slice(-1)[0]
    const names: Record<string, string> = {
      password: '비밀번호',
      new_password: '새 비밀번호',
      email: '이메일',
      name: '이름',
      title: '제목',
    }
    return `${names[String(loc)] ?? String(loc)} 칸을 확인해 주세요`
  }
  if (status === 503) return '데이터베이스에 연결할 수 없어요'
  if (status === 429) return '시도가 많아요. 잠시 뒤에 다시 해 주세요'
  if (status === 404) return '회원 기능이 아직 켜지지 않았어요(API 없음)'
  return `요청이 실패했어요(${status})`
}

/** 관심 분야(025) — 값은 잡 리스트 필터와 같은 낱말. 공고 화면들이 처음 필터로 쓴다. */
export interface Preferences {
  roles: string[]
  careers: string[]
  regions: string[]
  sizes: string[]
  stacks: string[]
  apply_default: boolean
  updated_at: string | null
}

/** 맞춤순 — items 는 [공고 키, url, 회사 slug, 점수, 맞은 칸] 를 순서대로. */
export interface Fit {
  basis: 'resume+prefs' | 'prefs' | 'resume' | 'none'
  embedded: boolean
  profile_hash: string
  generated_at: string
  n: number
  items: [string, string, string, number, string[]][]
}

/** 홈 플랜(`GET /api/account/plan`, backend mypage/plan.py) — 홈 맨 위 '이번 주 서류 합격 플랜'. */
export type Band = 'high' | 'mid' | 'low' | 'none'
/** 모든 공고 판정 보기(`/verdicts`, 시안 v5) */
export type VerdictSort = 'band' | 'score' | 'deadline' | 'new' | 'fit'
export type VerdictGroup = 'band' | 'company' | 'adapter' | 'role' | 'none'
export type GoalSize = '대기업' | '중견기업' | '중소기업'
export interface VerdictQuery {
  scope: 'all' | 'star'
  bands: Band[]
  sort: VerdictSort
  group: VerdictGroup
  size?: GoalSize | null
  only?: string
  offset?: number
  limit?: number
}
export interface VerdictGroupOut {
  key: string
  label: string
  n: number
  bands: Record<Band, number>
  hint?: string
  items: PlanJob[]
}
export interface VerdictPage {
  counts: Record<Band, number>
  total: number
  shown: number
  groups: VerdictGroupOut[]
  n_groups: number
  judged_s: number | null
  version_seq: number | null
  /** 이 응답을 만든 묶기 — 설정을 바꾼 뒤 새 응답이 오기 전에도 묶음 키와 그리는 방식이 어긋나지 않게 */
  group: VerdictGroup
}
export interface GoalSim {
  key: 'project' | 'llm' | 'certs'
  title: string
  body: string
  bands: Record<Band, number>
  delta: { high: number; mid: number }
}
export interface GoalReport {
  size: GoalSize | null
  roles?: string[]
  n?: number
  n_mine?: number
  position?: Record<Band, number>
  blockers?: { code: string; label: string; n: number; fixed: boolean }[]
  gaps?: { stack: string; n: number }[]
  asks?: { label: string; share: number | null }[]
  n_texts?: number
  sims?: { n: number; base: Record<Band, number>; options: GoalSim[]; version_seq: number } | null
  sims_status?: 'none' | 'running' | 'done' | 'failed'
}
export interface PlanJob {
  key: string
  title: string
  url: string
  company: string
  company_slug: string
  logo: string | null
  size: string | null
  region: string | null
  district: string | null
  career_bucket: string | null
  dday: number | null
  deadline: string | null
  always_open: boolean
  starred: boolean
  why: string[]
  fit_rank: number | null
  /** 자동 지원 방식(backend auto_apply.adapters) */
  apply: { adapter: string; group: AutoGroup; risk: 'low' | 'mid' | 'high'; label: string }
  verdict: { band: Band; label: string | null; reason: string | null; gaps: string[]; gap_count: number } | null
}
export interface PlanFix {
  key: string
  name: string
  tier: string
  kind: 'missing' | 'evidence'
  count: number
  jobs: { key: string; company: string }[]
  project: string | null
}
export interface PlanProject {
  id: string
  source: string
  title: string
  build: string[]
  done_when: string
  stacks: string[]
  covers: { name: string; count: number; companies: string[] }[]
  jobs_covered: number
  job_keys: string[]
}
type Quartiles = { p25: number; p50: number; p75: number; n: number } | null
/** 같은 직무군·채용 형태에 서류 이상 붙은 사람들의 스펙 분포와 내 위치(backend careers.peers) */
export interface PlanPeers {
  label: string
  n: number
  gpa: Quartiles
  toeic: Quartiles
  certs: [string, number, number][]
  mine: { gpa: number | null; gpa_above: number | null; toeic: number | null; toeic_above: number | null; certs: string[] }
}
export interface AnswerDraft {
  id: number
  status: 'queued' | 'running' | 'done' | 'failed'
  answer: string | null
  dropped: boolean
  reason: string | null
  error_code: string | null
  limit: number | null
  poll_after_s: number | null
}
/** 자동 지원(043) — 설정의 사이트 묶음 */
export type AutoGroup = 'ats' | 'email' | 'saramin' | 'jobkorea' | 'portal' | 'wanted'
export type AutoStatus = 'queued' | 'running' | 'needs_answer' | 'needs_human' | 'submitted' | 'failed' | 'cancelled'
export interface AutoSettings {
  mode: 'confirm' | 'auto'
  sites: Record<AutoGroup, boolean>
  min_band: 'high' | 'mid'
  daily_max: number
  company_gap_days: number
  hour_from: number
  hour_to: number
  paused: boolean
}
export interface AutoJob {
  id: number
  job_key: string
  adapter: string
  url: string
  title: string
  company: string | null
  source: 'manual' | 'auto'
  submit: boolean
  status: AutoStatus
  question: { key: string; label: string; kind: string; options: string[] }[] | null
  error: string | null
  receipt: { url?: string; title?: string; confirm?: string } | null
  updated_at: string
  submitted_at: string | null
}
export interface AutoOverview {
  settings: AutoSettings
  sites: { group: AutoGroup; label: string; how: string; risk: 'low' | 'mid' | 'high' }[]
  agents: { id: number; name: string; created_at: string; last_seen_at: string | null }[]
  jobs: AutoJob[]
  today: { submitted: number; auto_added: number }
  answers: { q_key: string; label: string; answer: string; updated_at: string }[]
}
export interface PlanTip {
  key: 'resume' | 'timing' | 'size'
  enough: boolean
  title: string
  bars: { label: string; n: number; k: number }[]
  action: { label: string; href: string } | null
  basis: string
}
export interface PlanGain {
  jobs: number
  line: string
  to_high: number
  to_mid: number
}
export interface Plan {
  /** 뒤에서 도는 일(모든 공고 판정)의 상태와 빈칸별 효과(기술 → 한 줄 더하면 올라가는 곳) */
  background: { status: string; judged_s: number | null; version: number | null; jobs: number; gains: Record<string, PlanGain> } | null
  today: string
  week: { applied: number; goal: number; since: string }
  summary: MyPage['summary']
  next_event: { on_date: string; stage: Stage; label: string; title: string; company: string | null } | null
  no_reply: { id: number; title: string; company: string | null; days: number }[]
  no_reply_count: number
  urgent: { key: string; title: string; company: string; dday: number }[]
  badge: number
  basis: Fit['basis']
  prefs: Preferences | null
  onboarding: { prefs: boolean; resume: boolean; stars: number }
  screen: { status: 'ok' | 'off' | 'no_resume' | 'error'; resume_id: number | null; version: number | null; jobs: number }
  fixes: PlanFix[]
  fixes_total: number
  findings: {
    job_id: number
    open: number
    /** kind 'ask_fact' 은 suggestion 이 고친 문장이 아니라 사실 확인 물음(줄마다 하나) — 답하면 compose 가 문장을 쓴다 */
    items: { id: number; kind: string; section: string; severity: string; quote: string; suggestion: string; reason: string | null }[]
  } | null
  progress: {
    prev_version: number
    jobs: number
    high_before: number
    high_after: number
    gaps_before: number
    gaps_after: number
    filled: string[]
  } | null
  peers: PlanPeers | null
  peer_advice: { key: 'cert' | 'gpa' | 'project'; title: string; detail: string; action: 'project' | null } | null
  project: PlanProject | null
  queue: PlanJob[]
  tips: PlanTip[]
  companies: {
    company_id: number
    company: string
    company_slug: string
    logo: string | null
    source: 'applied' | 'star'
    count: number
    jobs: { key: string; title: string }[]
  }[]
}

export const accountApi = {
  plan: () => call<Plan>('GET', '/plan'),
  verdicts: (q: VerdictQuery) => {
    const p = new URLSearchParams({ scope: q.scope, bands: q.bands.join(','), sort: q.sort, group: q.group })
    if (q.size) p.set('size', q.size)
    if (q.only != null) p.set('only', q.only)
    if (q.offset) p.set('offset', String(q.offset))
    if (q.limit) p.set('limit', String(q.limit))
    return call<VerdictPage>('GET', `/verdicts?${p}`)
  },
  goal: () => call<GoalReport>('GET', '/goal'),
  saveGoal: (size: GoalSize | null) => call<GoalReport>('PUT', '/goal', { size }),
  answerDraft: (b: { job_key: string; question: string; limit?: number }) => call<{ draft: AnswerDraft }>('POST', '/answer-drafts', b),
  getAnswerDraft: (id: number) => call<{ draft: AnswerDraft }>('GET', `/answer-drafts/${id}`),
  autoApply: () => call<AutoOverview>('GET', '/auto-apply'),
  saveAutoSettings: (s: AutoSettings) => call<AutoSettings>('PUT', '/auto-apply/settings', s),
  autoEnqueue: (job_key: string, submit: boolean) => call<AutoJob>('POST', '/auto-apply/jobs', { job_key, submit }),
  autoCancel: (id: number) => call<AutoJob>('POST', `/auto-apply/jobs/${id}/cancel`),
  autoResume: (id: number) => call<AutoJob>('POST', `/auto-apply/jobs/${id}/resume`),
  autoAnswer: (id: number, items: { label: string; answer: string }[]) => call<AutoJob>('POST', `/auto-apply/jobs/${id}/answer`, { items }),
  autoForgetAnswer: (key: string) => call<{ ok: true }>('DELETE', `/auto-apply/answers/${encodeURIComponent(key)}`),
  autoAddAgent: (name: string) => call<{ agent: AutoOverview['agents'][number]; token: string }>('POST', '/auto-apply/agents', { name }),
  autoRevokeAgent: (id: number) => call<{ ok: true }>('DELETE', `/auto-apply/agents/${id}`),
  stars: () => call<{ keys: string[] }>('GET', '/job-stars'),
  editStars: (keys: string[], saved: boolean) => call<{ ok: boolean }>('PUT', '/job-stars', { keys, saved }),
  me: () => call<Me>('GET', '/me'),
  providers: () => call<{ providers: Provider[] }>('GET', '/providers'),
  signup: (b: { email: string; name: string; password: string; agree_privacy: boolean; age14: boolean }) =>
    call<{ user: User }>('POST', '/signup', b),
  login: (b: { email: string; password: string }) => call<{ user: User }>('POST', '/login', b),
  logout: () => call<{ ok: true }>('POST', '/logout'),
  reauth: (password: string) => call<{ ok: true }>('POST', '/reauth', { password }),
  password: (b: { current_password?: string; new_password: string; email?: string }) =>
    call<{ ok: true }>('POST', '/password', b),
  sessions: () => call<{ sessions: DeviceSession[] }>('GET', '/sessions'),
  revokeSession: (sid: string) => call<{ ok: true }>('DELETE', `/sessions/${encodeURIComponent(sid)}`),
  logoutOthers: () => call<{ ok: true; ended: number }>('POST', '/sessions/logout-others'),
  oauthStart: (p: Provider, intent: 'login' | 'link' | 'reauth', next?: string) =>
    call<{ url: string }>('POST', `/oauth/${p}/start`, { intent, next }),
  oauthPending: () => call<Pending>('GET', '/oauth/pending'),
  oauthComplete: (b: { name: string; agree_privacy: boolean; age14: boolean }) =>
    call<{ user: User }>('POST', '/oauth/complete', b),
  unlink: (p: Provider) => call<{ ok: true }>('DELETE', `/identities/${p}`),
  deleteAccount: () => call<{ ok: true }>('POST', '/delete', { confirm: '탈퇴' }),
  my: () => call<MyPage>('GET', '/my'),
  preferences: () => call<Preferences>('GET', '/preferences'),
  fit: (limit = 3000) => call<Fit>('GET', `/fit?limit=${limit}`),
  savePreferences: (b: Omit<Preferences, 'updated_at'>) => call<Preferences>('PUT', '/preferences', b),
  addApplication: (b: {
    ref_kind: Kind
    ref_id?: string | null
    title: string
    company?: string | null
    url?: string | null
    resume_id?: number | null
    stage?: Stage
    applied_on?: string | null
    note?: string | null
  }) => call<Application>('POST', '/applications', b),
  editApplication: (
    id: number,
    b: Partial<{
      title: string
      company: string
      url: string
      resume_id: number
      clear_resume: boolean
      stage: Stage
      stage_on: string
      stage_note: string
      applied_on: string
      note: string
    }>,
  ) => call<Application>('PATCH', `/applications/${id}`, b),
  deleteApplication: (id: number) => call<{ ok: true }>('DELETE', `/applications/${id}`),
  addResume: (b: { title: string; url?: string | null; note?: string | null }) => call<Resume>('POST', '/resumes', b),
  editResume: (id: number, b: { title: string; url?: string | null; note?: string | null }) =>
    call<Resume>('PUT', `/resumes/${id}`, b),
  deleteResume: (id: number) => call<{ ok: true }>('DELETE', `/resumes/${id}`),
}
