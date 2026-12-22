/**
 * 맞는 회사 카드 요청 — backend `features/resume_fit`(`/api/account/fit/*`, 이력서 기능과 같은 문지기).
 *
 * 회원 API 와 같은 규칙: 상대 주소, 같은 오리진 쿠키, 쓰기는 늘 `Content-Type: application/json` + 본문.
 * 응답에 실린 내 이력서 줄(resume_lines)은 **메모리에만** 둔다 — localStorage·주소·console 에 싣지 않는다.
 * 응답을 읽는 자리는 `toFitList` 하나뿐이다(모양을 믿지 않는다).
 */

export type Band = 'high' | 'mid' | 'some'
export type FitStatus = 'ok' | 'empty' | 'cold' | 'no_version'
export type FitAction = 'click' | 'dismiss' | 'apply'

export type FitLine = { text: string; kind: 'required' | 'preferred'; stacks: string[]; detail: string }
export type FitCard = {
  position: number
  company: { id: number; name: string; slug: string }
  posting: { key: string; title: string; deadline: string | null; dday: number | null }
  postingPath: string
  also: { key: string; title: string } | null
  coverage: { requiredTotal: number; requiredMet: number; requiredMissing: number; preferredTotal: number; preferredMet: number }
  coverageText: string
  band: Band
  bandLabel: string
  matched: FitLine[]
  missing: FitLine[]
  unknown: FitLine[]
  stacksMet: string[]
  stacksMissing: string[]
  resumeLines: { section: string; text: string }[]
  nudge: boolean
  nudgeText: string | null
}
export type FitList = {
  listId: number | null
  versionId: number | null
  status: FitStatus
  cached: boolean
  embedded: boolean
  nPassed: number
  cold: string[]
  compared: string
  filtersOn: string[]
  cards: FitCard[]
}

export class FitError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

const BASE = '/api/account/fit'

async function post(path: string, body: unknown): Promise<unknown> {
  let r: Response
  try {
    r = await fetch(BASE + path, { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
  } catch {
    throw new FitError(0, 'network')
  }
  const isJson = (r.headers.get('content-type') ?? '').includes('json')
  const data: unknown = isJson ? await r.json().catch(() => null) : null
  if (!r.ok || !isJson) throw new FitError(r.ok ? 404 : r.status, 'request failed')
  return data
}

// ── 응답 읽기 ───────────────────────────────────────────

function obj(v: unknown): Record<string, unknown> {
  return v && typeof v === 'object' && !Array.isArray(v) ? (v as Record<string, unknown>) : {}
}
function arr(v: unknown): unknown[] {
  return Array.isArray(v) ? v : []
}
function num(v: unknown): number | null {
  return typeof v === 'number' && Number.isFinite(v) ? v : null
}
function str(v: unknown): string {
  return typeof v === 'string' ? v : ''
}
function strs(v: unknown): string[] {
  return arr(v).filter((x): x is string => typeof x === 'string')
}

function toLine(v: unknown): FitLine | null {
  const o = obj(v)
  const text = str(o.text)
  if (!text) return null
  return { text, kind: o.kind === 'preferred' ? 'preferred' : 'required', stacks: strs(o.stacks), detail: str(o.detail) }
}
function lines(v: unknown): FitLine[] {
  return arr(v).map(toLine).filter((x): x is FitLine => !!x)
}

const BANDS: readonly Band[] = ['high', 'mid', 'some']
/** 주소는 우리 공고 화면만 — `/jobs/<사이트>-<번호>` 모양이 아니면 버린다(공고 글이 주소를 바꾸지 못하게). */
export const POSTING_PATH = /^\/jobs\/[a-z]+-[A-Za-z0-9_.-]{1,80}$/

export function toCard(v: unknown): FitCard | null {
  const o = obj(v)
  const company = obj(o.company)
  const posting = obj(o.posting)
  const cov = obj(o.coverage)
  const position = num(o.position)
  const path = str(o.posting_path)
  if (position == null || !str(company.name) || !str(posting.title) || !POSTING_PATH.test(path)) return null
  const also = obj(o.also)
  return {
    position,
    company: { id: num(company.id) ?? 0, name: str(company.name), slug: str(company.slug) },
    posting: { key: str(posting.key), title: str(posting.title), deadline: str(posting.deadline) || null, dday: num(posting.dday) },
    postingPath: path,
    also: str(also.title) && POSTING_PATH.test(`/jobs/${str(also.key)}`) ? { key: str(also.key), title: str(also.title) } : null,
    coverage: {
      requiredTotal: num(cov.required_total) ?? 0,
      requiredMet: num(cov.required_met) ?? 0,
      requiredMissing: num(cov.required_missing) ?? 0,
      preferredTotal: num(cov.preferred_total) ?? 0,
      preferredMet: num(cov.preferred_met) ?? 0,
    },
    coverageText: str(o.coverage_text),
    band: BANDS.includes(o.band as Band) ? (o.band as Band) : 'some',
    bandLabel: str(o.band_label),
    matched: lines(o.matched),
    missing: lines(o.missing),
    unknown: lines(o.unknown),
    stacksMet: strs(o.stacks_met),
    stacksMissing: strs(o.stacks_missing),
    resumeLines: arr(o.resume_lines)
      .map((x) => ({ section: str(obj(x).section), text: str(obj(x).text) }))
      .filter((x) => !!x.text),
    // 권유는 서버가 규칙으로 정한 것만 — 문구가 없으면 권유도 없다.
    nudge: o.nudge === true && !!str(o.nudge_text),
    nudgeText: o.nudge === true ? str(o.nudge_text) || null : null,
  }
}

const STATUSES: readonly FitStatus[] = ['ok', 'empty', 'cold', 'no_version']

export function toFitList(data: unknown): FitList {
  const o = obj(data)
  const applied = obj(obj(o.filters).applied)
  return {
    listId: num(o.list_id),
    versionId: num(o.version_id),
    status: STATUSES.includes(o.status as FitStatus) ? (o.status as FitStatus) : 'empty',
    cached: o.cached === true,
    embedded: o.embedded === true,
    nPassed: num(o.n_passed) ?? 0,
    cold: strs(o.cold),
    compared: str(o.compared),
    filtersOn: Object.keys(applied).filter((k) => applied[k] === true),
    cards: arr(o.cards)
      .map(toCard)
      .filter((x): x is FitCard => !!x)
      .sort((a, b) => a.position - b.position)
      .slice(0, 5),
  }
}

export const fitApi = {
  async companies(resumeId: number, surface: 'resume_workspace' | 'resume_list' = 'resume_workspace'): Promise<FitList> {
    return toFitList(await post('/companies', { resume_id: resumeId, surface }))
  },
  async event(listId: number, position: number, action: FitAction): Promise<{ applicationId: number | null; created: boolean }> {
    const o = obj(await post('/events', { list_id: listId, position, action }))
    return { applicationId: num(o.application_id), created: o.created === true }
  },
}
