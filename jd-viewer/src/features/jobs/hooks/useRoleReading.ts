import { useEffect, useState } from 'react'
import { apiGet, docFetch } from '../../../api/client'
import { setRoleKeySet } from '../utils/filter'

// 직무 역설계(공고 한 줄씩 읽기) — engine/roles 가 쓰는 public/roles/{index.json, items/<id>.json}.
// index 의 jobs 가 공고 키(site-pid) → 풀이 id 다. 같은 자리가 여러 사이트에 올라와도 풀이는 하나.

export type RoleSection = 'task' | 'qualification' | 'preference'

export interface RoleLine {
  section: RoleSection
  quote: string
  short: string
  why: string
  actually?: { intro?: string; items: string[] }
  /** 세 칸(기본·실무·이 팀) 또는 한 낱말 태그('실무' 같은) — 루프가 두 꼴을 다 쓴다. */
  level?: RoleLevel | string
  flows?: { caption: string; steps: string[]; mine_from?: number }[]
  examples?: { title: string; body: string; lang?: string; code?: string; output?: string }[]
  how_far?: string
  refs?: number[]
  study?: string[]
}

export interface RoleLevel {
  basic: string
  work: string
  team: string
}

export interface RoleResource {
  id: string
  title: string
  by?: string
  kind: 'book' | 'course' | 'doc' | 'video' | 'internal'
  url: string
  lang: 'ko' | 'en'
  free?: boolean
  level: '입문' | '실무' | '심화'
  why: string
}

export interface RoleStudyStep {
  title: string
  time?: string
  goal: string
  task: string
  resources: string[]
}

export interface RoleSource {
  n: number
  title: string
  url: string
  kind: 'company' | 'posting' | 'news' | 'reference' | 'community'
  date?: string
  note?: string
}

export interface RoleReading {
  id: string
  company: string
  role: string
  team?: string
  jobs: string[]
  researched_at: string
  tldr: { what: string; env: string; oneline: string }
  lines: RoleLine[]
  fit?: { good: string[]; hard: string[] }
  interview?: { q: string; a: string }[]
  sources: RoleSource[]
  resources?: RoleResource[]
  study_path?: RoleStudyStep[]
  pay?: RolePay
  benefits?: { items: { name: string; detail: string }[]; note?: string }
  location?: RoleLocation
  caveat?: string
}

export interface RolePay {
  summary: string
  /** amount — 만원 단위 숫자(막대 길이). peer — 다른 회사 비교 줄(회색 막대). */
  rows: { label: string; value: string; amount?: number; peer?: boolean; basis: string; note?: string }[]
  how?: string
}

export interface RoleLocation {
  name: string
  address: string
  postal?: string
  map_url?: string
  near?: string
  note?: string
}

interface RoleIndex {
  jobs: Record<string, string>
}

let indexPromise: Promise<RoleIndex> | null = null
const itemCache = new Map<string, Promise<RoleReading | null>>()

function loadIndex(): Promise<RoleIndex> {
  if (!indexPromise) {
    indexPromise = docFetch('/roles/index.json')
      .then((r) => {
        if (!r.ok) throw new Error(`roles index ${r.status}`)
        return r.json() as Promise<RoleIndex>
      })
      .then((ix) => {
        setRoleKeySet(new Set(Object.keys(ix.jobs ?? {})))
        return ix
      })
      .catch(() => {
        // 실패는 기억하지 않는다 — 다음 화면이 다시 받아 본다(한 번 실패로 새로고침 전까지 표시가 사라지지 않게)
        indexPromise = null
        return { jobs: {} } as RoleIndex
      })
  }
  return indexPromise
}

function loadItem(id: string): Promise<RoleReading | null> {
  let p = itemCache.get(id)
  if (!p) {
    p = docFetch(`/roles/items/${id}.json`)
      .then((r) => (r.ok ? (r.json() as Promise<unknown>) : null))
      .then((d) => (d && typeof d === 'object' ? normalizeReading(d) : null))
      .catch(() => null)
    itemCache.set(id, p)
  }
  return p
}

// ── 모양 맞추기 ──────────────────────────────────────────────────────────
// 역설계 루프가 schema.json 과 다른 꼴을 쓰기도 한다(R4_frontend FE-R4-1): flows 가 문자열 목록,
// 예시에 body 없이 output·note 만, actually 가 문자열, level 이 한 낱말. 받는 순간 한 번 맞춰서
// 화면은 언제나 타입대로의 모양만 본다 — 한 칸이 어긋났다고 페이지 전체가 하얗게 죽지 않게.
type Raw = Record<string, unknown>
const str = (v: unknown): string => (typeof v === 'string' ? v : '')
const arr = (v: unknown): unknown[] => (Array.isArray(v) ? v : [])
const obj = (v: unknown): Raw | null => (v && typeof v === 'object' && !Array.isArray(v) ? (v as Raw) : null)
const strs = (v: unknown): string[] => arr(v).filter((x): x is string => typeof x === 'string' && !!x)

function normalizeFlows(v: unknown): NonNullable<RoleLine['flows']> {
  const raw = arr(v)
  if (!raw.length) return []
  const loose = raw.filter((f): f is string => typeof f === 'string' && !!f)
  const out: NonNullable<RoleLine['flows']> = []
  if (loose.length) out.push({ caption: '', steps: loose })
  for (const f of raw) {
    const o = obj(f)
    if (!o) continue
    const steps = strs(o.steps)
    if (!steps.length) continue
    out.push({ caption: str(o.caption), steps, mine_from: typeof o.mine_from === 'number' ? o.mine_from : undefined })
  }
  return out
}

function normalizeExamples(v: unknown): NonNullable<RoleLine['examples']> {
  const out: NonNullable<RoleLine['examples']> = []
  for (const e of arr(v)) {
    if (typeof e === 'string') {
      if (e) out.push({ title: '예시', body: e })
      continue
    }
    const o = obj(e)
    if (!o) continue
    const title = str(o.title) || str(o.caption) || str(o.name)
    const body = str(o.body) || str(o.note) || str(o.text) || str(o.desc)
    const code = str(o.code) || undefined
    const output = str(o.output) || undefined
    if (!title && !body && !code) continue
    out.push({ title: title || '예시', body, lang: str(o.lang) || undefined, code, output })
  }
  return out
}

function normalizeLevel(v: unknown): RoleLine['level'] {
  if (typeof v === 'string') return v.trim() || undefined
  const o = obj(v)
  if (!o) return undefined
  const lv = { basic: str(o.basic), work: str(o.work), team: str(o.team) }
  return lv.basic || lv.work || lv.team ? lv : undefined
}

function normalizeActually(v: unknown): RoleLine['actually'] {
  if (typeof v === 'string') return v ? { intro: v, items: [] } : undefined
  if (Array.isArray(v)) {
    const items = strs(v)
    return items.length ? { items } : undefined
  }
  const o = obj(v)
  if (!o) return undefined
  const intro = str(o.intro) || undefined
  const items = strs(o.items)
  return intro || items.length ? { intro, items } : undefined
}

export function normalizeLine(raw: unknown): RoleLine {
  const l = obj(raw) ?? {}
  const sec = str(l.section)
  return {
    section: (sec === 'task' || sec === 'qualification' || sec === 'preference' ? sec : 'preference') as RoleSection,
    quote: str(l.quote),
    short: str(l.short),
    why: str(l.why),
    actually: normalizeActually(l.actually),
    level: normalizeLevel(l.level),
    flows: normalizeFlows(l.flows),
    examples: normalizeExamples(l.examples),
    how_far: str(l.how_far) || undefined,
    refs: arr(l.refs).filter((x): x is number => typeof x === 'number'),
    study: strs(l.study),
  }
}

/** 받은 JSON 을 RoleReading 모양으로 — 없는 칸은 비우고, 어긋난 꼴은 맞는 꼴로. */
export function normalizeReading(raw: unknown): RoleReading {
  const d = obj(raw) ?? {}
  const tl = obj(d.tldr) ?? {}
  const fit = obj(d.fit)
  return {
    ...(d as unknown as RoleReading),
    id: str(d.id),
    company: str(d.company),
    role: str(d.role),
    team: str(d.team) || undefined,
    jobs: strs(d.jobs),
    researched_at: str(d.researched_at),
    tldr: { what: str(tl.what), env: str(tl.env), oneline: str(tl.oneline) },
    lines: arr(d.lines).filter((l) => obj(l)).map(normalizeLine),
    fit: fit ? { good: strs(fit.good), hard: strs(fit.hard) } : undefined,
    interview: arr(d.interview)
      .map(obj)
      .filter((q): q is Raw => !!q && !!str(q.q))
      .map((q) => ({ q: str(q.q), a: str(q.a) })),
    sources: arr(d.sources)
      .map(obj)
      .filter((s): s is Raw => !!s && typeof s.n === 'number')
      .map((s) => s as unknown as RoleSource),
    resources: arr(d.resources).filter((x) => obj(x)) as RoleResource[],
    study_path: arr(d.study_path)
      .map(obj)
      .filter((x): x is Raw => !!x)
      .map((x) => ({ title: str(x.title), time: str(x.time) || undefined, goal: str(x.goal), task: str(x.task), resources: strs(x.resources) })),
    caveat: str(d.caveat) || undefined,
  }
}

let keysCache: Set<string> | null = null

/**
 * 풀이가 있는 공고 키(site-pid) 묶음 — 목록·홈 카드가 '직무 풀이' 표시를 달 때 쓴다.
 * index.json 을 한 번만 받아 모든 카드가 같이 쓴다. 받기 전에는 빈 묶음(표시 없음).
 */
export function useRoleKeys(): Set<string> {
  const [keys, setKeys] = useState<Set<string>>(() => keysCache ?? new Set())
  useEffect(() => {
    if (keysCache) return
    let alive = true
    loadIndex().then((ix) => {
      keysCache = new Set(Object.keys(ix.jobs))
      if (alive) setKeys(keysCache)
    })
    return () => {
      alive = false
    }
  }, [])
  return keys
}

/**
 * 이 공고에 풀이가 있나. 목록 API 는 j.reading 을 실어 보내고, 그 밖(홈 보드·파일 모드)은
 * roles/index.json 의 키로 본다.
 */
export function useHasReading(): (j: { site: string; pid: string | number; reading?: unknown }) => boolean {
  const keys = useRoleKeys()
  return (j) => j.reading != null || keys.has(`${j.site}-${j.pid}`)
}

/** 공고 키(site-pid)의 풀이. 없으면 null — 화면은 풀이 없이 원래대로 그린다. */
export function useRoleReading(jobKey: string | null): RoleReading | null {
  const [state, setState] = useState<{ key: string | null; data: RoleReading | null }>({ key: null, data: null })
  useEffect(() => {
    if (!jobKey) return
    let alive = true
    loadIndex()
      .then((ix) => (ix.jobs[jobKey] ? loadItem(ix.jobs[jobKey]) : null))
      .then((data) => {
        if (alive) setState({ key: jobKey, data })
      })
    return () => {
      alive = false
    }
  }, [jobKey])
  return state.key === jobKey ? state.data : null
}

// 회사 사실(크롤러가 AI 없이 모은 것 — catch_capture/crawlers/crawl_company_facts.py → DB company_fact·company_posting_salary).
// 뷰어 API `/api/company-facts` 가 표에서 화면 모양을 만든다. 정적 파일은 없다(크롤 산출물을 git 에 싣지 않는다) —
// API 가 안 되면 이 칸만 비운다. 풀이가 없는 공고도 연봉(공고 값·국민연금·원티드 집계)·복지 태그·위치를 보인다.
export interface CompanyFacts {
  company: string
  sources: RoleSource[]
  employees?: number
  industry?: string
  founded?: number
  pay?: RolePay
  benefits?: { items: { name: string; detail: string }[]; note?: string }
  location?: RoleLocation
}

const factsCache = new Map<string, Promise<CompanyFacts | null>>()

/** 회사 사실 한 건 — 같은 회사는 한 번만 물는다(채용 지도가 한 쪽의 회사들을 한꺼번에 읽는다) */
export function loadCompanyFacts(company: string): Promise<CompanyFacts | null> {
  let p = factsCache.get(company)
  if (!p) {
    p = apiGet<CompanyFacts>(`/api/company-facts?name=${encodeURIComponent(company)}`).catch(() => null)
    factsCache.set(company, p)
  }
  return p
}

export function useCompanyFacts(company: string | null | undefined): CompanyFacts | null {
  const key = company?.trim() || null
  const [state, setState] = useState<{ key: string | null; data: CompanyFacts | null }>({ key: null, data: null })
  useEffect(() => {
    if (!key) return
    let alive = true
    loadCompanyFacts(key).then((data) => {
      if (alive) setState({ key, data })
    })
    return () => {
      alive = false
    }
  }, [key])
  return state.key === key ? state.data : null
}

/** 회사 사실을 RolePayBenefits·RoleLocation 이 그대로 그릴 수 있는 꼴로. */
export function factsAsReading(f: CompanyFacts): RoleReading {
  return {
    id: 'facts', company: f.company, role: '', jobs: [], researched_at: '', lines: [],
    tldr: { what: '', env: '', oneline: '' },
    sources: f.sources, pay: f.pay, benefits: f.benefits, location: f.location,
  }
}
