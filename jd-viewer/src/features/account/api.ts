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

export const accountApi = {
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
