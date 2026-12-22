/**
 * 내 이력서 · AI 점검 요청 — backend `features/resume_review`(`/api/account/*`, 회원 API 와 같은 길).
 *
 * 회원 API 와 같은 규칙: **상대 주소**, 쿠키는 같은 오리진, 쓰기는 늘 `Content-Type: application/json` + 본문.
 * 이력서 글·점검 결과는 **메모리에만** 둔다 — localStorage·주소·console·track() 어디에도 싣지 않는다.
 * 적는 중인 폼의 자동 저장도 브라우저가 아니라 서버(`/resumes/{id}/draft`, `/resume-drafts/new`, 027)에 둔다.
 * 모델이 쓴 글은 화면에서 React 글자로만 그린다(HTML 로 넣지 않는다).
 *
 * 서버 응답 모양은 `backend/app/features/resume_review/service.py` 가 내는 그대로다
 * (`_meetings/resume-ai-review/20_build_contract.md` §3, `30_api_for_frontend.md`).
 * 응답을 읽는 자리는 아래 `to*` 함수들뿐이다 — 모양이 바뀌면 여기만 고친다.
 *
 * 개발 전용: `?mockReview=1`(DEV 빌드에서만)이면 서버 대신 `mock.ts` 의 지어낸 예시로 답한다. 기본은 꺼져 있다.
 */
import { normalizeSections, SECTION_KEYS, type SectionKey, type Sections } from './utils/sections'

export type JobStatus = 'queued' | 'running' | 'done' | 'failed' | 'refused' | 'cancelled'
export type JobStep = 'checks' | 'reading' | 'verifying'
export type ItemKind = 'check' | 'rewrite' | 'ask_fact' | 'remove' | 'move'
export type ReactionAction = 'accepted' | 'edited' | 'rejected'
export type ReasonCode = 'not_true' | 'too_generic' | 'not_my_voice' | 'already_there' | 'other'
export type ConsentKind = 'resume_notice' | 'improve' | 'gold_text'

export type VersionMeta = { id: number; seq: number; char_count: number | null; created_at: string | null }
export type VersionBody = VersionMeta & { sections: Sections; contact: string }
/** 안내·동의 한 가지 — 문구와 판(version)은 서버가 준다. `active` = 지금 문구에 동의(확인)한 상태. */
export type ConsentView = { current_version: string; wording: string; active: boolean }
export type Consents = Partial<Record<ConsentKind, ConsentView>>
export type Quota = { limit: number; used: number; left: number; retry_after_s: number }
export type ResumeDetail = {
  id: number
  title: string
  /** 서버가 '대표'를 알려 줄 때만 true/false. 모르면 null — 배지를 그리지 않는다(지금 서버에는 이 값이 없다). */
  primary: boolean | null
  latest: VersionBody | null
  versions: VersionMeta[]
  consents: Consents
  /** 좁힌 모드(기본 점검 + 사실 묻기만, 고친 글 없음)인가. */
  narrowed: boolean
}
export type ReviewList = {
  jobs: ReviewJob[]
  /** 24시간 횟수. 서버가 안 주면 null. */
  quota: Quota | null
  /** 지금 점검을 받을 수 있나(공급자 켜짐 + 일꾼 살아 있음). 모르면 true. */
  ready: boolean
}
export type ResumeRow = { id: number; title: string; url: string | null; note: string | null }

export type ReviewItem = {
  id: number
  seq: number
  section: SectionKey
  kind: ItemKind
  severity: 'high' | 'medium' | 'low' | null
  span_start: number | null
  span_end: number | null
  quote: string
  suggestion: string
  reason: string
  /** 점검 항목 id(예: T0-AITONE-01 = AI 말투). 이름표에만 쓴다. */
  rubric_item?: string
}
export type Reaction = { item_id: number; action: ReactionAction; reason_code: ReasonCode | null }
/** 답변 기반 고쳐 쓰기 — 사실 확인 카드에 적은 답으로 AI 가 다시 쓴 문장(서버 검증을 넘은 것만 온다). */
export type Compose = {
  id: number
  status: 'queued' | 'running' | 'done' | 'failed'
  /** 검증을 넘은 문장. 못 넘었거나 아직이면 null. */
  sentence: string | null
  /** 끝났는데 문장을 못 만들었다(지어낸 사실·빠진 답 등으로 버렸다). */
  dropped: boolean
  /** 못 만든 이유 코드(c1_number … c7_math). c7_math = 내 답의 비율이 전·후 값과 맞지 않는다. */
  reason: string | null
  poll_after_s: number | null
}
export type ComposeOutcome = 'accepted' | 'edited' | 'fallback' | 'rejected'

export function toCompose(data: unknown): Compose | null {
  const c = obj(obj(data).compose)
  const id = num(c.id)
  const status = str(c.status)
  if (id == null || !['queued', 'running', 'done', 'failed'].includes(status)) return null
  return { id, status: status as Compose['status'], sentence: str(c.sentence) || null, dropped: c.dropped === true,
    reason: str(c.reason) || null, poll_after_s: num(c.poll_after_s) }
}
export type ReviewJob = {
  id: number
  version_id: number | null
  version_seq: number | null
  status: JobStatus
  ahead: number
  step: JobStep | null
  sections_done: number
  sections_total: number
  model_ok: boolean
  poll_after_s: number | null
  stale: boolean
  partial: boolean
  narrowed: boolean
  error_code: string | null
  created_at: string | null
  finished_at: string | null
  items: ReviewItem[]
  reactions: Reaction[]
  /** AI 문체 지표(숫자만, 끝난 점검에만). */
  style?: StyleSignals | null
}
export type StyleSignals = {
  enough: boolean
  n_sentences: number
  comma_sentence_pct?: number
  clause_comma_pct?: number
  connective_comma?: number
  sentence_len_cv?: number
  level?: 'low' | 'mid' | 'high'
}

/** AI 글 검사(따로 누르는 점검 — 횟수 안 씀) — backend `resume_review/aicheck.py`. 참고 지표이고 판정이 아니다. */
export type AiLevel = 'low' | 'mid' | 'high'
export type AiSignal = {
  id: string
  label: string
  unit: 'pct' | 'ratio'
  /** 문장이 모자라면 null. */
  value: number | null
  threshold: number
  /** ge = 클수록 AI 쪽, le = 작을수록 AI 쪽. */
  direction: 'ge' | 'le'
  /** 보정에서 가려 내지 못한 지표는 false — 수준에 넣지 않는다. */
  used: boolean
  hit: boolean
  ref: { human: number | null; ai: number | null; source: string }
}
export type AiFinding = {
  section: SectionKey
  span_start: number
  span_end: number
  /** 본문 그대로의 부분 문자열. */
  quote: string
  rule: string
  cues: string[]
  label: string
  matched: string
  reason: string
  hint: string
}
export type AiCheck = {
  enough: boolean
  n_sentences: number
  min_sentences: number
  level: AiLevel | null
  n_hits: number
  signals: AiSignal[]
  findings: AiFinding[]
  calibration: { source: 'paper' | 'calibrated'; date: string | null; n_docs: number | null }
  note: string
  sources: string[]
  version_seq: number | null
}

export class ReviewError extends Error {
  readonly status: number
  readonly code: string
  /** 429 의 `Retry-After`(초). 없으면 null. */
  readonly retryAfterS: number | null
  /** 409 `conflict` 가 알려 주는 지금 최신 버전 번호. */
  readonly currentSeq: number | null
  /** 자동 저장 409 가 알려 주는 서버 초안의 rev(초안이 지워졌으면 0). */
  readonly currentRev: number | null
  constructor(status: number, code: string, message: string, extra: { retryAfterS?: number | null; currentSeq?: number | null; currentRev?: number | null } = {}) {
    super(message)
    this.status = status
    this.code = code
    this.retryAfterS = extra.retryAfterS ?? null
    this.currentSeq = extra.currentSeq ?? null
    this.currentRev = extra.currentRev ?? null
  }
}

const BASE = '/api/account'

async function call(method: string, path: string, body?: unknown): Promise<{ status: number; data: unknown }> {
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
    throw new ReviewError(0, 'network', '서버에 연결할 수 없어요')
  }
  const isJson = (r.headers.get('content-type') ?? '').includes('json')
  const data: unknown = isJson ? await r.json().catch(() => null) : null
  if (!r.ok || !isJson) {
    const detail = obj(obj(data).detail)
    const code = typeof detail.code === 'string' ? detail.code : ''
    const ra = Number(r.headers.get('retry-after') ?? detail.retry_after_s)
    const cur = obj(detail.current)
    // 서버 문구(detail.error)는 고정 문장이다 — 입력을 되받아 적지 않는다(계약 §3). 그래도 화면 문구는 우리 쪽 표로 고른다.
    throw new ReviewError(r.ok ? 404 : r.status, code, typeof detail.error === 'string' ? detail.error : '', {
      retryAfterS: Number.isFinite(ra) && ra > 0 ? ra : null,
      currentSeq: num(cur.seq) ?? num(detail.current),
      currentRev: num(detail.current_rev),
    })
  }
  return { status: r.status, data }
}

// ── 응답 읽기(모양을 믿지 않는다) ────────────────────────────────────────────────

function obj(v: unknown): Record<string, unknown> {
  return v && typeof v === 'object' && !Array.isArray(v) ? (v as Record<string, unknown>) : {}
}
function num(v: unknown): number | null {
  return typeof v === 'number' && Number.isFinite(v) ? v : null
}
function str(v: unknown): string {
  return typeof v === 'string' ? v : ''
}
function oneOf<T extends string>(v: unknown, list: readonly T[]): T | null {
  return typeof v === 'string' && (list as readonly string[]).includes(v) ? (v as T) : null
}

function toVersionMeta(v: unknown): VersionMeta | null {
  const o = obj(v)
  const id = num(o.id)
  const seq = num(o.seq)
  if (id == null || seq == null) return null
  return { id, seq, char_count: num(o.char_count), created_at: str(o.created_at) || null }
}

export function toResumeDetail(data: unknown): ResumeDetail {
  const d = obj(data)
  const r = obj(d.resume ?? d)
  const lv = d.version ?? d.latest ?? d.latest_version ?? r.version ?? r.latest
  const meta = toVersionMeta(lv)
  const lo = obj(lv)
  const versions = (Array.isArray(d.versions) ? d.versions : Array.isArray(r.versions) ? r.versions : [])
    .map(toVersionMeta)
    .filter((v): v is VersionMeta => v != null)
    .sort((a, b) => b.seq - a.seq)
  const primary = r.is_primary ?? r.primary
  return {
    id: num(r.id) ?? 0,
    title: str(r.title),
    primary: typeof primary === 'boolean' ? primary : null,
    latest: meta ? { ...meta, sections: normalizeSections(lo.sections), contact: str(lo.contact) } : null,
    versions: versions.length || !meta ? versions : [meta],
    consents: toConsents(d.consents),
    narrowed: d.review_mode === 'narrowed',
  }
}

export function toConsents(data: unknown): Consents {
  const d = obj(data)
  const out: Consents = {}
  for (const kind of ['resume_notice', 'improve', 'gold_text'] as const) {
    const o = obj(d[kind])
    const ver = str(o.current_version)
    if (ver) out[kind] = { current_version: ver, wording: str(o.wording), active: o.active === true }
  }
  return out
}

function toQuota(v: unknown): Quota | null {
  const o = obj(v)
  const limit = num(o.limit)
  const used = num(o.used)
  if (limit == null || used == null) return null
  return { limit, used, left: num(o.left) ?? Math.max(0, limit - used), retry_after_s: num(o.retry_after_s) ?? 0 }
}

const STATUSES = ['queued', 'running', 'done', 'failed', 'refused', 'cancelled'] as const
const STEPS = ['checks', 'reading', 'verifying'] as const
const KINDS = ['check', 'rewrite', 'ask_fact', 'remove', 'move'] as const
const ACTIONS = ['accepted', 'edited', 'rejected'] as const
const REASONS = ['not_true', 'too_generic', 'not_my_voice', 'already_there', 'other'] as const

function toItem(v: unknown): ReviewItem | null {
  const o = obj(v)
  const id = num(o.id)
  const section = oneOf(o.section, SECTION_KEYS)
  const kind = oneOf(o.kind, KINDS)
  if (id == null || !section || !kind) return null
  return {
    id,
    seq: num(o.rank_shown) ?? num(o.seq) ?? 0,
    section,
    kind,
    severity: oneOf(o.severity, ['high', 'medium', 'low'] as const),
    span_start: num(o.span_start),
    span_end: num(o.span_end),
    quote: str(o.quote),
    suggestion: str(o.suggestion),
    reason: str(o.reason),
    ...(typeof o.rubric_item === 'string' ? { rubric_item: o.rubric_item } : {}),
  }
}

function toReaction(v: unknown, itemId?: number): Reaction | null {
  const o = obj(v)
  const id = itemId ?? num(o.item_id)
  const action = oneOf(o.action, ACTIONS)
  if (id == null || !action) return null
  return { item_id: id, action, reason_code: oneOf(o.reason_code, REASONS) }
}

export function toJob(data: unknown): ReviewJob | null {
  const d = obj(data)
  const j = obj(d.job ?? d)
  const id = num(j.id)
  const status = oneOf(j.status, STATUSES)
  if (id == null || !status) return null
  const summary = obj(j.summary)
  const rawItems = Array.isArray(d.items) ? d.items : Array.isArray(j.items) ? j.items : []
  const items = rawItems.map(toItem).filter((x): x is ReviewItem => x != null)
  // 내 반응은 목록으로 오거나(reactions) 항목마다 붙어 온다(item.reaction) — 둘 다 읽는다.
  const rawReactions = Array.isArray(d.reactions) ? d.reactions : Array.isArray(j.reactions) ? j.reactions : []
  const reactions = rawReactions.map((x) => toReaction(x)).filter((x): x is Reaction => x != null)
  for (const raw of rawItems) {
    const o = obj(raw)
    const id2 = num(o.id)
    const r = o.reaction ?? o.my_reaction
    if (id2 == null || !r) continue
    const one = toReaction(typeof r === 'string' ? { action: r, reason_code: o.reason_code } : r, id2)
    if (one && !reactions.some((x) => x.item_id === id2)) reactions.push(one)
  }
  return {
    id,
    version_id: num(j.version_id),
    version_seq: num(j.version_seq),
    status,
    ahead: Math.max(0, num(j.ahead) ?? 0),
    step: oneOf(j.step ?? summary.step, STEPS),
    sections_done: Math.max(0, num(j.sections_done) ?? num(summary.sections_done) ?? 0),
    sections_total: Math.max(0, num(j.sections_total) ?? num(summary.sections_total) ?? 0),
    model_ok: j.model_ok !== false && j.waiting_model !== true,
    poll_after_s: num(j.poll_after_s),
    stale: j.stale === true,
    partial: j.partial === true || summary.partial === true,
    narrowed: j.narrowed === true || summary.narrowed === true,
    error_code: str(j.error_code) || null,
    created_at: str(j.created_at) || null,
    finished_at: str(j.finished_at) || null,
    items: items.sort((a, b) => a.seq - b.seq),
    reactions,
    style: toStyle(j.style),
  }
}

function toStyle(v: unknown): StyleSignals | null {
  if (!v || typeof v !== 'object') return null
  const o = v as Record<string, unknown>
  const n = (x: unknown) => (typeof x === 'number' && Number.isFinite(x) ? x : undefined)
  const level = o.level === 'low' || o.level === 'mid' || o.level === 'high' ? o.level : undefined
  return {
    enough: o.enough === true,
    n_sentences: n(o.n_sentences) ?? 0,
    comma_sentence_pct: n(o.comma_sentence_pct),
    clause_comma_pct: n(o.clause_comma_pct),
    connective_comma: n(o.connective_comma),
    sentence_len_cv: n(o.sentence_len_cv),
    level,
  }
}

function toSignal(v: unknown): AiSignal | null {
  const o = obj(v)
  const id = str(o.id)
  const threshold = num(o.threshold)
  if (!id || threshold == null) return null
  const ref = obj(o.ref)
  return {
    id,
    label: str(o.label) || id,
    unit: o.unit === 'ratio' ? 'ratio' : 'pct',
    value: num(o.value),
    threshold,
    direction: o.direction === 'le' ? 'le' : 'ge',
    used: o.used !== false,
    hit: o.hit === true,
    ref: { human: num(ref.human), ai: num(ref.ai), source: str(ref.source) },
  }
}

function toFinding(v: unknown): AiFinding | null {
  const o = obj(v)
  const section = oneOf(o.section, SECTION_KEYS)
  const s = num(o.span_start)
  const e = num(o.span_end)
  if (!section || s == null || e == null || e <= s) return null
  return {
    section,
    span_start: s,
    span_end: e,
    quote: str(o.quote),
    rule: str(o.rule),
    cues: Array.isArray(o.cues) ? o.cues.filter((x): x is string => typeof x === 'string') : [],
    label: str(o.label),
    matched: str(o.matched),
    reason: str(o.reason),
    hint: str(o.hint),
  }
}

export function toAiCheck(data: unknown): AiCheck | null {
  const c = obj(obj(data).check ?? data)
  const n = num(c.n_sentences)
  if (n == null || !Array.isArray(c.signals)) return null
  const cal = obj(c.calibration)
  return {
    enough: c.enough === true,
    n_sentences: n,
    min_sentences: num(c.min_sentences) ?? 8,
    level: oneOf(c.level, ['low', 'mid', 'high'] as const),
    n_hits: num(c.n_hits) ?? 0,
    signals: c.signals.map(toSignal).filter((x): x is AiSignal => x != null),
    findings: (Array.isArray(c.findings) ? c.findings : []).map(toFinding).filter((x): x is AiFinding => x != null),
    calibration: { source: cal.source === 'calibrated' ? 'calibrated' : 'paper', date: str(cal.date) || null, n_docs: num(cal.n_docs) },
    note: str(c.note),
    sources: Array.isArray(c.sources) ? c.sources.filter((x): x is string => typeof x === 'string') : [],
    version_seq: num(c.version_seq),
  }
}

export function toReviewList(data: unknown): ReviewList {
  const d = obj(data)
  return { jobs: toJobs(data), quota: toQuota(d.quota), ready: d.ready !== false }
}

/** `GET /reviews?resume_id=` — 그 이력서의 점검들(새것 먼저). 한 건만 와도, 목록으로 와도 읽는다. */
export function toJobs(data: unknown): ReviewJob[] {
  const d = obj(data)
  const list = Array.isArray(data) ? data : Array.isArray(d.jobs) ? d.jobs : Array.isArray(d.reviews) ? d.reviews : d.job || d.id ? [data] : []
  return list
    .map(toJob)
    .filter((x): x is ReviewJob => x != null)
    .sort((a, b) => b.id - a.id)
}

// ── 요청 ────────────────────────────────────────────────────────────────────

export type AppliedSpan = { item_id: number; span_start: number; span_end: number }
export type SaveBody = {
  sections: Sections
  contact: string
  source: 'paste' | 'form'
  base_seq?: number
  /** 이 버전이 어느 점검의 제안을 반영해 나왔나 + 반영한 제안이 새 글의 어디에 들어갔나(그 제안의 칸 안 자리). 글은 싣지 않는다. */
  from_review_id?: number
  applied?: AppliedSpan[]
}

/** 자동 저장 초안 — form 은 화면이 정한 모양(`utils/resumeBlocks` 의 폼 상태). 판이 아니다. */
export type Draft = { form: unknown; title: string; base_seq: number | null; rev: number; updated_at: string | null }
export type DraftMeta = Omit<Draft, 'form'>
/** 초안 자리: 이력서 번호, 또는 아직 만들지 않은 '새 이력서'(null). */
export type DraftTarget = number | null
export type DraftPut = { form: unknown; title?: string; base_seq?: number | null; rev?: number | null }

function toDraftMeta(v: unknown): DraftMeta | null {
  const o = obj(v)
  const rev = num(o.rev)
  if (rev == null) return null
  return { rev, title: str(o.title), base_seq: num(o.base_seq), updated_at: str(o.updated_at) || null }
}
export function toDraft(data: unknown): Draft | null {
  const d = obj(obj(data).draft)
  const meta = toDraftMeta(d)
  return meta && d.form && typeof d.form === 'object' ? { ...meta, form: d.form } : null
}
const draftPath = (t: DraftTarget) => (t == null ? '/resume-drafts/new' : `/resumes/${t}/draft`)

export interface ReviewApi {
  /** 내 이력서 목록(이름만 — `GET /my` 는 글을 싣지 않는다). */
  listResumes(): Promise<ResumeRow[]>
  createResume(title: string): Promise<{ id: number }>
  getResume(rid: number): Promise<ResumeDetail>
  /** 새 버전을 만든다(덮어쓰지 않는다). 같은 글이면 서버가 있던 버전을 돌려준다. */
  saveBody(rid: number, body: SaveBody): Promise<void>
  startReview(versionId: number): Promise<ReviewJob>
  getReview(jid: number): Promise<ReviewJob>
  listReviews(rid: number): Promise<ReviewList>
  cancelReview(jid: number): Promise<void>
  markShown(itemIds: number[]): Promise<void>
  react(b: { event_key: string; item_id: number; job_id: number; action: ReactionAction; reason_code?: ReasonCode }): Promise<void>
  /** 사실 확인 답 → AI 문장 만들기(워커가 채운다 — 끝날 때까지 getCompose 로 다시 묻는다). 같은 답이면 있던 줄. */
  startCompose(itemId: number, answers: string[]): Promise<Compose>
  getCompose(cid: number): Promise<Compose>
  composeOutcome(cid: number, outcome: ComposeOutcome): Promise<void>
  /** 안내·동의 상태. 이 계정에 기능이 켜지지 않았으면 404 — 켜졌는지 묻는 자리로도 쓴다. */
  getConsents(): Promise<Consents>
  putConsent(kind: ConsentKind, version: string): Promise<void>
  deleteConsent(kind: ConsentKind): Promise<void>
  /** 자동 저장 초안 — 없으면 null. */
  getDraft(target: DraftTarget): Promise<Draft | null>
  /** 초안 쓰기. rev 가 서버 것과 다르면 409(`currentRev`). 돌려주는 것은 글 없는 메타. */
  putDraft(target: DraftTarget, body: DraftPut): Promise<DraftMeta>
  deleteDraft(target: DraftTarget): Promise<void>
  /** AI 글 검사 — 그 이력서의 가장 최근 버전. 점검 횟수를 쓰지 않고 결과를 저장하지 않는다. */
  aiCheckResume(rid: number): Promise<AiCheck>
  /** AI 글 검사 — 저장 전 폼의 글. 서버는 저장·기록하지 않는다. */
  aiCheckText(sections: Sections): Promise<AiCheck>
  /** 이력서 파일(PDF·docx·hwp·hwpx·그림·글)에서 글만 꺼낸다. data 는 base64. 서버는 파일을 저장하지 않는다. */
  readFile(name: string, data: string): Promise<FileRead>
}

export type FileKind = 'pdf' | 'docx' | 'hwp' | 'hwpx' | 'image' | 'text'
export type FileRead = { kind: FileKind; text: string; pages: number | null; ocr: boolean; lines: number; notes: string[] }

const FILE_KINDS: FileKind[] = ['pdf', 'docx', 'hwp', 'hwpx', 'image', 'text']

export function toFileRead(data: unknown): FileRead | null {
  const d = obj(data)
  const kind = FILE_KINDS.find((k) => k === d.kind)
  if (!kind || typeof d.text !== 'string') return null
  return {
    kind,
    text: d.text,
    pages: typeof d.pages === 'number' ? d.pages : null,
    ocr: d.ocr === true,
    lines: typeof d.lines === 'number' ? d.lines : d.text.split('\n').length,
    notes: Array.isArray(d.notes) ? d.notes.filter((n): n is string => typeof n === 'string') : [],
  }
}

const real: ReviewApi = {
  listResumes: async () => {
    const d = obj((await call('GET', '/my')).data)
    return (Array.isArray(d.resumes) ? d.resumes : []).map((r) => {
      const o = obj(r)
      return { id: num(o.id) ?? 0, title: str(o.title), url: str(o.url) || null, note: str(o.note) || null }
    })
  },
  createResume: async (title) => ({ id: num(obj((await call('POST', '/resumes', { title })).data).id) ?? 0 }),
  getResume: async (rid) => toResumeDetail((await call('GET', `/resumes/${rid}`)).data),
  saveBody: async (rid, body) => {
    await call('PUT', `/resumes/${rid}/body`, body)
  },
  startReview: async (versionId) => {
    const job = toJob((await call('POST', '/reviews', { version_id: versionId, mode: 'general' })).data)
    if (!job) throw new ReviewError(502, 'bad_shape', '')
    return job
  },
  getReview: async (jid) => {
    const job = toJob((await call('GET', `/reviews/${jid}`)).data)
    if (!job) throw new ReviewError(502, 'bad_shape', '')
    return job
  },
  listReviews: async (rid) => toReviewList((await call('GET', `/reviews?resume_id=${rid}`)).data),
  cancelReview: async (jid) => {
    await call('POST', `/reviews/${jid}/cancel`, {})
  },
  markShown: async (itemIds) => {
    if (itemIds.length) await call('POST', '/reviews/items/shown', { item_ids: itemIds.slice(0, 50) })
  },
  react: async (b) => {
    await call('POST', '/reviews/reactions', b)
  },
  startCompose: async (itemId, answers) => {
    const c = toCompose((await call('POST', `/reviews/items/${itemId}/compose`, { answers })).data)
    if (!c) throw new ReviewError(502, 'bad_shape', '')
    return c
  },
  getCompose: async (cid) => {
    const c = toCompose((await call('GET', `/reviews/compose/${cid}`)).data)
    if (!c) throw new ReviewError(502, 'bad_shape', '')
    return c
  },
  composeOutcome: async (cid, outcome) => {
    await call('POST', `/reviews/compose/${cid}/outcome`, { outcome })
  },
  getConsents: async () => toConsents(obj((await call('GET', '/consents')).data).consents),
  putConsent: async (kind, version) => {
    await call('PUT', `/consents/${kind}`, { version })
  },
  deleteConsent: async (kind) => {
    await call('DELETE', `/consents/${kind}`, {})
  },
  getDraft: async (t) => toDraft((await call('GET', draftPath(t))).data),
  putDraft: async (t, body) => {
    const meta = toDraftMeta(obj((await call('PUT', draftPath(t), body)).data).draft)
    if (!meta) throw new ReviewError(502, 'bad_shape', '')
    return meta
  },
  deleteDraft: async (t) => {
    await call('DELETE', draftPath(t), {})
  },
  aiCheckResume: async (rid) => {
    const c = toAiCheck((await call('POST', `/resumes/${rid}/ai-check`, {})).data)
    if (!c) throw new ReviewError(502, 'bad_shape', '')
    return c
  },
  aiCheckText: async (sections) => {
    const c = toAiCheck((await call('POST', '/ai-check/text', { sections })).data)
    if (!c) throw new ReviewError(502, 'bad_shape', '')
    return c
  },
  readFile: async (name, data) => {
    const r = toFileRead((await call('POST', '/resume-files/read', { name, data })).data)
    if (!r) throw new ReviewError(502, 'bad_shape', '')
    return r
  },
}

// 개발 전용 목(mock) — DEV 빌드에서 주소에 `?mockReview=1` 이 한 번 보이면 이 탭이 닫힐 때까지 켠다(메모리에만).
// 운영 빌드에서는 `import.meta.env.DEV` 가 false 로 굳어 이 가지와 mock.ts 가 통째로 빠진다.
let mockLatched = false
export function mockOn(): boolean {
  if (!import.meta.env.DEV || typeof window === 'undefined') return false
  if (!mockLatched && new URLSearchParams(window.location.search).get('mockReview') === '1') mockLatched = true
  return mockLatched
}

async function impl(): Promise<ReviewApi> {
  if (import.meta.env.DEV && mockOn()) return (await import('./mock')).mockApi
  return real
}

export const reviewApi: ReviewApi = {
  listResumes: async () => (await impl()).listResumes(),
  createResume: async (t) => (await impl()).createResume(t),
  getResume: async (rid) => (await impl()).getResume(rid),
  saveBody: async (rid, b) => (await impl()).saveBody(rid, b),
  startReview: async (vid) => (await impl()).startReview(vid),
  getReview: async (jid) => (await impl()).getReview(jid),
  listReviews: async (rid) => (await impl()).listReviews(rid),
  cancelReview: async (jid) => (await impl()).cancelReview(jid),
  markShown: async (ids) => (await impl()).markShown(ids),
  react: async (b) => (await impl()).react(b),
  startCompose: async (i, a) => (await impl()).startCompose(i, a),
  getCompose: async (c) => (await impl()).getCompose(c),
  composeOutcome: async (c, o) => (await impl()).composeOutcome(c, o),
  getConsents: async () => (await impl()).getConsents(),
  putConsent: async (k, v) => (await impl()).putConsent(k, v),
  deleteConsent: async (k) => (await impl()).deleteConsent(k),
  getDraft: async (t) => (await impl()).getDraft(t),
  putDraft: async (t, b) => (await impl()).putDraft(t, b),
  deleteDraft: async (t) => (await impl()).deleteDraft(t),
  aiCheckResume: async (rid) => (await impl()).aiCheckResume(rid),
  aiCheckText: async (s) => (await impl()).aiCheckText(s),
  readFile: async (n, d) => (await impl()).readFile(n, d),
}

/** AI 문장 만들기를 요청하고 끝날 때까지 기다린다(서버가 알려 준 간격으로 다시 묻는다). 끝나지 않으면 마지막 상태를 돌려준다. */
export async function composeAndWait(itemId: number, answers: string[], signal?: AbortSignal, tries = 40,
  sleep: (ms: number) => Promise<void> = (ms) => new Promise((r) => setTimeout(r, ms))): Promise<Compose> {
  let c = await reviewApi.startCompose(itemId, answers)
  for (let i = 0; i < tries && (c.status === 'queued' || c.status === 'running') && !signal?.aborted; i += 1) {
    await sleep((c.poll_after_s ?? 2) * 1000)
    c = await reviewApi.getCompose(c.id)
  }
  return c
}

/** 누를 때마다 새 키 — 서버가 `(user_id, event_key)` 로 같은 요청의 재전송을 한 번으로 센다. */
export function newEventKey(): string {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') return crypto.randomUUID()
  // 안전하지 않은 오리진(http LAN 주소)에는 randomUUID 가 없다 — getRandomValues 로 v4 를 만든다.
  const b = crypto.getRandomValues(new Uint8Array(16))
  b[6] = (b[6] & 0x0f) | 0x40
  b[8] = (b[8] & 0x3f) | 0x80
  const h = Array.from(b, (x) => x.toString(16).padStart(2, '0'))
  return `${h.slice(0, 4).join('')}-${h.slice(4, 6).join('')}-${h.slice(6, 8).join('')}-${h.slice(8, 10).join('')}-${h.slice(10).join('')}`
}
