/**
 * 빈칸 화면 요청 — backend `features/resume_gap`(`/api/account/gap/*`, 이력서 기능과 같은 문지기).
 *
 * 회원 API 와 같은 규칙: 상대 주소, 같은 오리진 쿠키, 쓰기는 늘 `Content-Type: application/json` + 본문.
 * 응답에 실린 내 이력서 줄(quote)·증거 주소·메모는 **메모리에만** 둔다 — localStorage·주소·console 에 싣지 않는다.
 * 응답을 읽는 자리는 `toGapView`·`toRoleView`·`toCompanyView`·`toCompanyHits` 뿐이다(모양을 믿지 않는다).
 * 개발 전용: `?mockReview=1`(DEV)이면 `mock.ts` 의 지어낸 예시로 답한다.
 */
import { mockOn } from '../api'

export type LineStatus = 'met' | 'missing' | 'unknown'
export type LineKind = 'required' | 'preferred'
export type ItemKind = 'learn' | 'project' | 'line'
export type MarkStatus = 'todo' | 'doing' | 'done' | 'dropped'
export type DropReason = 'not_relevant' | 'too_big' | 'already_have' | 'wrong' | 'other'
export type GapStatus = 'ok' | 'none_missing' | 'no_lines' | 'cold' | 'no_version' | 'gone'

export type LearnKind = 'guide' | 'roles' | 'lecture' | 'book' | 'docs'
/** via='stack' = 이 공고가 아니라 빠진 기술로 찾은 것(다른 회사 공고의 학습 항목·비슷한 줄 풀이·공식 문서). company = 그 출처 회사. */
export type LearnItem = { ref: string; kind: LearnKind; title: string; check: string; drill: string; path: string | null; links: { title: string; url: string }[]; via: 'posting' | 'stack'; company: string }
export type GapTier = 'req' | 'req_partial' | 'evidence' | 'pref' | 'unknown' | 'met'
export type GapLine = {
  hash: string
  kind: LineKind
  text: string
  status: LineStatus
  partial: boolean
  stacksMet: string[]
  stacksMissing: string[]
  quote: { section: string; text: string } | null
  learn: LearnItem[]
  project: string | null
  noMaterial: boolean
  /** 예시·대안 기술(‘Java 또는 Kotlin’ 의 다른 쪽) — 빠진 것으로 보이지 않는다. */
  stacksAlt: string[]
  /** 이력서 기술 칸에만 있고 경력·프로젝트 줄에 근거가 없다 — ‘근거 적기’. */
  evidenceOnly: boolean
  tier: GapTier | null
  rank: number | null
  /** 줄 길잡이 — 필요한 것 · 내 경험에서 끄집어내기 · 이력서에 쓰는 법 · 경험이 없다면(공부). 옛 응답이면 null. */
  guide: LineGuide | null
  /** 영문 줄의 한국어 요약('Embedded systems · 필수 · 실무 경험'). */
  gist: string | null
  /** 줄 종류(ai_check_learn 분류기) — hard 확인 가능 요건 · soft 면접에서 확인 · info 요건 아님. */
  type: LineType | null
  /** 경험을 묻는데 가까운 내 줄이 없다 — 문장으로는 못 메운다. */
  blocked: boolean
  /** 근거 있음 줄의 강도 — strong 경력·프로젝트 문장 · weak 기술 칸·소개에만. */
  strength: 'strong' | 'weak' | null
  /** 깊이 요건(실행계획·튜닝)인데 기술 언급만 있는 경력 문장 — 그 깊이 낱말. */
  shallow: string | null
  /** 약하거나 빠진 줄의 시장 근거 — 내 직군·경력 구간 공고 n 건 중 nReq 건이 자격요건에 이 기술을 적었다. */
  market: LineMarket | null
}
export type LineMarket = { stack: string; nReq: number; n: number; companies: number; role: string; career: string }
export type LineType = 'hard' | 'soft' | 'info'
export type VerdictBand = 'high' | 'mid' | 'low' | 'none'
export type VerdictReason = { kind: 'knockout' | 'risk' | 'plus'; code: string; text: string; hash: string | null }
/** 서류 판정 — 요건 대조 추정(확률 아님). score 는 서류 준비 점수(100점), model 은 줄 분류 모델 판. */
export type Verdict = {
  band: VerdictBand
  label: string
  score: number | null
  required: { total: number; met: number; thin: number; weak: number }
  /** 자격요건 칸에 있었지만 면접 확인·안내로 분류돼 점수에서 빠진 줄. */
  excluded: { hash: string; type: LineType | null; text: string }[]
  roles: { posting: string[]; resume: string[]; match: boolean | null; guessed: boolean }
  reasons: VerdictReason[]
  basis: string
  ver: string
  model: string | null
}
export type InterviewKind = 'verify' | 'tech' | 'culture'
export type InterviewQ = { id: string; hash: string; lineKind: LineKind; kind: InterviewKind; q: string; tip: string; follow: string[] }
export type GuideQuestion = { id: string; q: string; hint: string; frame: string }
export type NearLine = { section: string; text: string; hits: string[] }
export type GuideStep = { kind: 'basics' | 'hands' | 'check' | 'more'; text: string; ref: string; path: string | null; links: { title: string; url: string }[] }
/** 줄 길잡이 AI 초안 — 공고 줄만 보고 로컬 모델이 쓴 질문·공부 걸음·문장. 늘 label 을 붙이고 판정(쓸만해요/별로예요)을 받는다. */
export type LineAi = { id: string; label: string; questions: string[]; study: string[]; sentence: string; grade: GapIdea['grade'] }
export type LineGuide = {
  kind: 'stack' | 'soft' | 'plain'
  need: string
  /** ✓ 줄을 증명하는 내 이력서 줄(그대로 인용). */
  proof: { section: string; text: string } | null
  /** 공고 줄과 가까운 내 이력서 줄(그대로 인용) + 왜 가까운지(겹친 기술·낱말). */
  near: NearLine[]
  questions: GuideQuestion[]
  write: { model: string; rewrite: string | null; from: { section: string; text: string } | null; stacks: string[] } | null
  study: { soft: boolean; steps: GuideStep[] }
  ai: LineAi | null
}
export type GapCondition = { hash: string; kind: 'years' | 'edu'; text: string; status: LineStatus; detail: string; unverified: boolean }
export type GapProject = { id: string; source: 'guide' | 'template'; title: string; build: string[]; doneWhen: string; stacks: string[]; covers: string[] }
export type IdeaVerdict = 'good' | 'bad'
export type IdeaReason = 'vague' | 'off_line' | 'too_big' | 'invented' | 'already_guide' | 'other'
/** AI 초안(T-C) — 공고 줄만 보고 로컬 모델이 만든 것. 화면에는 늘 label("AI 초안 · 검토 전")을 붙인다. */
export type GapIdea = { id: string; title: string; build: string[]; evidence: string[]; doneWhen: string; stacks: string[]; sizeDays: number | null; covers: string[]; grade: { verdict: IdeaVerdict; reason: IdeaReason | null } | null }
export type GapIdeas = { status: 'off' | 'queued' | 'running' | 'done' | 'failed'; label: string; items: GapIdea[] }
export type GapMark = { lineHash: string; lineKind: LineKind; itemKind: ItemKind; itemRef: string; status: MarkStatus; reason: DropReason | null; evidenceUrl: string | null; note: string | null }
/** met = 경력·프로젝트 문장으로 보인 줄, ev = 기술 칸에만 있는 줄(근거 약함). */
export type Counts = { total: number; met: number; ev: number; missing: number; unknown: number }
export type GapView = {
  targetId: number | null
  status: GapStatus
  posting: { key: string; path: string; title: string; company: string; deadline: string | null; open: boolean; companyId: number | null } | null
  version: { id: number; seq: number } | null
  compared: string
  cold: string[]
  lines: GapLine[]
  conditions: GapCondition[]
  projects: GapProject[]
  chipOnly: string[]
  counts: { required: Counts; preferred: Counts }
  marks: GapMark[]
  /** cold 이어도 원래 판정(none_missing 이면 '모두 보여요' 문장을 같이 보인다). */
  baseStatus: GapStatus | null
  /** 빈칸 순서(서버가 정한 것) — 앞 gapsTop 개만 펴 보이고 나머지는 '외 N개'. */
  gaps: { hash: string; tier: GapTier; rank: number }[]
  gapsTop: number
  market: { role: string; career: string; n: number | null } | null
  ideas: GapIdeas
  /** 줄 길잡이 AI 초안의 상태(초안은 줄마다 guide.ai 에 붙는다). */
  lineAi: { status: GapIdeas['status']; label: string }
  verdict: Verdict | null
  interview: InterviewQ[]
  /** 이 공고의 내 지원 기록 — '이 공고에 지원했어요'를 누르면 생긴다(그때의 판정을 사진으로 남긴다). */
  application: GapApplication | null
  /** 이 회사(없으면 같은 직무군·채용 형태)에 서류 이상 붙은 사람들의 스펙 분포 — 독취사 글에서 뽑은 칸 값. 표본이 적으면 null. */
  peers: Peers | null
}
export type PeerQuart = { p25: number; p50: number; p75: number; n: number }
export type Peers = {
  scope: 'company' | 'family_hire' | 'family'
  label: string
  n: number
  years: [number, number] | null
  stages: [string, number][]
  gpa: PeerQuart | null
  toeic: PeerQuart | null
  certs: [string, number, number][]
  intern: number | null
  mine: { gpa: number | null; gpaAbove: number | null; toeic: number | null; toeicAbove: number | null; certs: string[] }
}
export type GapApplication = { id: number; stage: string; appliedOn: string | null; fitBand: VerdictBand | null }
export type RoleSkill = {
  key: string
  name: string
  n: number
  nReq: number
  nPref: number
  nChip: number
  companies: number
  /** 분모 n(읽은 공고) · shareReq 분모 nLines(줄이 있던 공고) · shareChip 분모 nChips(칩이 있던 공고). 30건 미만이면 null. */
  share: number | null
  shareReq: number | null
  shareChip: number | null
  mine: boolean
  /** ○ 기술의 옆 카드 — 표시 열쇠(16 hex)·배울 것·근거가 될 프로젝트(틀). */
  hash: string
  learn: LearnItem[]
  project: GapProject | null
}
export type RoleView = {
  targetId: number | null
  role: string
  career: string
  status: 'ok' | 'few' | 'hidden'
  n: number
  nTotal: number
  nUnreadable: number
  nUnknownCareer: number
  asOf: string
  skills: RoleSkill[]
  compared: string
  nLines: number
  nChips: number
  marks: GapMark[]
  /** 이력서 경력 햇수(없으면 관심 분야)로 정한 내 경력 구간 · 관심 분야의 첫 직군 — 직무 화면의 기본값. */
  myCareer: string | null
  roleDefault: string | null
}
/** 회사 화면의 줄 — 공고 화면 줄 + 그 회사 공고 중 몇 건이 이 줄을 적었나(k = 어디든, kReq = 자격요건). */
export type CompanyLine = GapLine & { k: number; kReq: number; kPref: number; postings: string[] }
export type CompanySkill = { key: string; name: string; k: number; kReq: number; kPref: number; mine: boolean; hash: string; learn: LearnItem[]; project: GapProject | null }
export type CompanyPosting = { key: string; path: string; title: string; deadline: string | null; open: boolean }
export type CompanyStatus = GapStatus | 'no_postings'
export type CompanyView = {
  targetId: number | null
  status: CompanyStatus
  baseStatus: CompanyStatus | null
  company: { id: number; name: string; slug: string }
  /** null = 그 회사의 개발 공고 전부. */
  role: string | null
  /** 그 회사가 지금 모집 중인 직군(공고 많은 순) — 고르기 칩. */
  roles: { role: string; n: number }[]
  /** 견준 공고 수(분모 N) · 그 직군 모집 중 전부(마감 가까운 것부터 N건만 견준다) · 줄을 읽은 공고 · 기술을 읽은 공고. */
  n: number
  nTotal: number
  nLines: number
  nRead: number
  asOf: string
  postings: CompanyPosting[]
  version: { id: number; seq: number } | null
  compared: string
  cold: string[]
  lines: CompanyLine[]
  conditions: (GapCondition & { k: number })[]
  projects: GapProject[]
  gaps: { hash: string; tier: GapTier; rank: number }[]
  gapsTop: number
  skills: CompanySkill[]
  marks: GapMark[]
  ideas: GapIdeas
}
/** 회사 고르기 결과 — 모집 중 개발 공고가 있는 회사. */
export type CompanyHit = { id: number; name: string; slug: string; norm: string; open: number }
/** GET /gap/targets 의 한 줄 — 다른 목표의 표시 개수(내 표시 칸의 '다른 공고 N곳'). */
export type GapTargetRow = { id: number; kind: 'job' | 'role' | 'company'; ref: string; title: string; closed: boolean; doing: number; done: number; marks: number }
export type MarkInput = { target_id: number; line_hash: string; line_kind: LineKind; item_kind: ItemKind; item_ref: string; status: MarkStatus; reason?: DropReason | null; evidence_url?: string | null; note?: string | null }

export class GapError extends Error {
  status: number
  code: string
  constructor(status: number, code: string) {
    super(code)
    this.status = status
    this.code = code
  }
}

const BASE = '/api/account/gap'

async function call(method: 'GET' | 'POST' | 'PUT' | 'DELETE', path: string, body?: unknown): Promise<unknown> {
  let r: Response
  try {
    r = await fetch(BASE + path, {
      method,
      credentials: 'same-origin',
      ...(method === 'GET' ? {} : { headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body ?? {}) }),
    })
  } catch {
    throw new GapError(0, 'network')
  }
  const isJson = (r.headers.get('content-type') ?? '').includes('json')
  const data: unknown = isJson ? await r.json().catch(() => null) : null
  // 200 인데 JSON 이 아니면(SPA 대체 HTML 등) 꺼진 것이 아니라 오류다 — '다시 견주기'를 보인다.
  if (!r.ok || !isJson) throw new GapError(r.ok ? 502 : r.status, r.ok ? 'bad_response' : str(obj(obj(data).detail).code) || 'error')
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
function oneOf<T extends string>(v: unknown, all: readonly T[], fallback: T): T {
  return all.includes(v as T) ? (v as T) : fallback
}

const HASH = /^[0-9a-f]{16}$/
/** 우리 화면 주소만 — 공고 글이 주소를 바꾸지 못하게. */
export const INNER_PATH = /^\/(?:jobs|lectures|wiki)\/[A-Za-z0-9_.:%\-/]{1,160}$/
const SAFE_URL = /^https?:\/\/[^\s<>"']{3,400}$/
const STATUSES = ['met', 'missing', 'unknown'] as const
const MARKS = ['todo', 'doing', 'done', 'dropped'] as const
const REASONS = ['not_relevant', 'too_big', 'already_have', 'wrong', 'other'] as const

const LEARN_KINDS = ['guide', 'roles', 'lecture', 'book', 'docs'] as const
const TIERS = ['req', 'req_partial', 'evidence', 'pref', 'unknown', 'met'] as const
export const LEARN_MAX = 5

function toLearn(v: unknown): LearnItem | null {
  const o = obj(v)
  const ref = str(o.ref)
  const title = str(o.title)
  if (!ref || !title) return null
  const path = str(o.path)
  return {
    ref,
    kind: oneOf(o.kind, LEARN_KINDS, 'guide'),
    via: o.via === 'stack' ? 'stack' : 'posting',
    company: str(o.company).slice(0, 60),
    title,
    check: str(o.check),
    drill: str(o.drill),
    path: INNER_PATH.test(path) ? path : null,
    links: arr(o.links)
      .map((x) => ({ title: str(obj(x).title), url: str(obj(x).url) }))
      .filter((x) => x.title && SAFE_URL.test(x.url))
      .slice(0, 3),
  }
}

const STEP_KINDS = ['basics', 'hands', 'check', 'more'] as const
const GUIDE_KINDS = ['stack', 'soft', 'plain'] as const
const QID = /^[a-z]{1,20}$/

function toQuote(v: unknown): { section: string; text: string } | null {
  const q = obj(v)
  return str(q.text) ? { section: str(q.section), text: str(q.text).slice(0, 200) } : null
}

function toGrade(v: unknown): GapIdea['grade'] {
  const g = obj(v)
  return g.verdict === 'good' || g.verdict === 'bad' ? { verdict: g.verdict, reason: g.reason == null ? null : oneOf(g.reason, IDEA_REASONS, 'other') } : null
}

/** 줄 길잡이 — 모양을 믿지 않는다(주소는 우리 화면·http(s)만, 길이 자름). */
export function toGuide(v: unknown): LineGuide | null {
  const o = obj(v)
  if (!str(o.need)) return null
  const d = obj(o.draw)
  const w = obj(o.write)
  const st = obj(o.study)
  const ai = obj(o.ai)
  return {
    kind: oneOf(o.kind, GUIDE_KINDS, 'plain'),
    need: str(o.need),
    proof: toQuote(o.proof),
    near: arr(d.lines)
      .map((x) => {
        const q = toQuote(x)
        return q ? { ...q, hits: strs(obj(x).hits).slice(0, 4) } : null
      })
      .filter((x): x is NearLine => !!x)
      .slice(0, 3),
    questions: arr(d.questions)
      .map((x) => {
        const q = obj(x)
        const frame = str(q.frame)
        return QID.test(str(q.id)) && str(q.q) ? { id: str(q.id), q: str(q.q).slice(0, 160), hint: str(q.hint).slice(0, 120), frame: frame.includes('{a}') ? frame.slice(0, 80) : '{a}' } : null
      })
      .filter((x): x is GuideQuestion => !!x)
      .slice(0, 5),
    write: str(w.model) ? { model: str(w.model), rewrite: str(w.rewrite) || null, from: toQuote(w.from), stacks: strs(w.stacks).slice(0, 4) } : null,
    study: {
      soft: st.soft === true,
      steps: arr(st.steps)
        .map((x): GuideStep | null => {
          const s = obj(x)
          const path = str(s.path)
          return str(s.text)
            ? {
                kind: oneOf(s.kind, STEP_KINDS, 'basics'),
                text: str(s.text).slice(0, 600),
                ref: str(s.ref),
                path: INNER_PATH.test(path) ? path : null,
                links: arr(s.links)
                  .map((l) => ({ title: str(obj(l).title), url: str(obj(l).url) }))
                  .filter((l) => l.title && SAFE_URL.test(l.url))
                  .slice(0, 2),
              }
            : null
        })
        .filter((x): x is GuideStep => !!x)
        .slice(0, 4),
    },
    ai:
      IDEA_ID.test(str(ai.id)) && str(ai.sentence)
        ? { id: str(ai.id), label: str(ai.label) || 'AI 초안 · 검토 전', questions: strs(ai.questions).slice(0, 4), study: strs(ai.study).slice(0, 4), sentence: str(ai.sentence).slice(0, 200), grade: toGrade(ai.grade) }
        : null,
  }
}

function toLine(v: unknown): GapLine | null {
  const o = obj(v)
  const hash = str(o.hash)
  const text = str(o.text)
  if (!HASH.test(hash) || !text) return null
  const q = obj(o.quote)
  return {
    hash,
    kind: o.kind === 'preferred' ? 'preferred' : 'required',
    text,
    status: oneOf(o.status, STATUSES, 'unknown'),
    partial: o.partial === true,
    stacksMet: strs(o.stacks_met),
    stacksMissing: strs(o.stacks_missing),
    quote: str(q.text) ? { section: str(q.section), text: str(q.text) } : null,
    learn: arr(o.learn).map(toLearn).filter((x): x is LearnItem => !!x).slice(0, LEARN_MAX),
    project: str(o.project) || null,
    noMaterial: o.no_material === true,
    stacksAlt: strs(o.stacks_alt),
    evidenceOnly: o.evidence_only === true,
    tier: TIERS.includes(o.tier as GapTier) ? (o.tier as GapTier) : null,
    rank: num(o.rank),
    guide: toGuide(o.guide),
    gist: str(o.gist) || null,
    type: LINE_TYPES.includes(o.type as LineType) ? (o.type as LineType) : null,
    blocked: o.blocked === true,
    strength: o.strength === 'strong' || o.strength === 'weak' ? o.strength : null,
    shallow: str(o.shallow) || null,
    market: toLineMarket(o.market),
  }
}

function toLineMarket(v: unknown): LineMarket | null {
  const m = obj(v)
  const nReq = num(m.n_req)
  const n = num(m.n)
  if (!str(m.stack) || nReq == null || n == null || nReq <= 0 || n <= 0) return null
  return { stack: str(m.stack), nReq, n, companies: num(m.companies) ?? 0, role: str(m.role), career: str(m.career) }
}

const LINE_TYPES: LineType[] = ['hard', 'soft', 'info']
const BANDS: VerdictBand[] = ['high', 'mid', 'low', 'none']

export function toVerdict(v: unknown): Verdict | null {
  const o = obj(v)
  if (!BANDS.includes(o.band as VerdictBand)) return null
  const r = obj(o.required)
  const ro = obj(o.roles)
  return {
    band: o.band as VerdictBand,
    label: str(o.label),
    score: num(o.score),
    required: { total: num(r.total) ?? 0, met: num(r.met) ?? 0, thin: num(r.thin) ?? 0, weak: num(r.weak) ?? 0 },
    excluded: arr(o.excluded)
      .map((x) => {
        const e = obj(x)
        return HASH.test(str(e.hash)) && str(e.text) ? { hash: str(e.hash), type: LINE_TYPES.includes(e.type as LineType) ? (e.type as LineType) : null, text: str(e.text) } : null
      })
      .filter((x): x is Verdict['excluded'][number] => !!x),
    roles: { posting: strs(ro.posting), resume: strs(ro.resume), match: typeof ro.match === 'boolean' ? ro.match : null, guessed: ro.guessed === true },
    reasons: arr(o.reasons)
      .map((x) => {
        const e = obj(x)
        const hash = str(e.hash)
        return str(e.text) ? { kind: oneOf(e.kind, ['knockout', 'risk', 'plus'] as const, 'risk'), code: str(e.code), text: str(e.text), hash: HASH.test(hash) ? hash : null } : null
      })
      .filter((x): x is VerdictReason => !!x),
    basis: str(o.basis),
    ver: str(o.ver),
    model: str(o.model) || null,
  }
}

export function toInterview(v: unknown): InterviewQ[] {
  return arr(v)
    .map((x) => {
      const q = obj(x)
      const hash = str(q.hash)
      return /^[0-9a-f]{12}$/.test(str(q.id)) && HASH.test(hash) && str(q.q)
        ? { id: str(q.id), hash, lineKind: q.line_kind === 'preferred' ? ('preferred' as const) : ('required' as const), kind: oneOf(q.kind, ['verify', 'tech', 'culture'] as const, 'tech'), q: str(q.q), tip: str(q.tip), follow: strs(q.follow).slice(0, 4) }
        : null
    })
    .filter((x): x is InterviewQ => !!x)
}

function toProject(x: unknown): GapProject | null {
  const c = obj(x)
  if (!str(c.id) || !str(c.title)) return null
  return {
    id: str(c.id),
    source: c.source === 'guide' ? 'guide' : 'template',
    title: str(c.title),
    build: strs(c.build).slice(0, 3),
    doneWhen: str(c.done_when),
    stacks: strs(c.stacks),
    covers: strs(c.covers).filter((h) => HASH.test(h)),
  }
}

const IDEA_ID = /^ai:[0-9a-f]{32}:[0-9]$/
const IDEA_REASONS = ['vague', 'off_line', 'too_big', 'invented', 'already_guide', 'other'] as const

function toIdeas(v: unknown): GapIdeas {
  const o = obj(v)
  return {
    status: oneOf(o.status, ['off', 'queued', 'running', 'done', 'failed'] as const, 'off'),
    label: str(o.label) || 'AI 초안 · 검토 전',
    items: arr(o.items)
      .map((x): GapIdea | null => {
        const c = obj(x)
        if (!IDEA_ID.test(str(c.id)) || !str(c.title)) return null
        const g = obj(c.grade)
        return {
          id: str(c.id),
          title: str(c.title),
          build: strs(c.build).slice(0, 6),
          evidence: strs(c.evidence).slice(0, 4),
          doneWhen: str(c.done_when),
          stacks: strs(c.stacks).slice(0, 6),
          sizeDays: num(c.size_days),
          covers: strs(c.covers).filter((h) => HASH.test(h)),
          grade: g.verdict === 'good' || g.verdict === 'bad' ? { verdict: g.verdict, reason: g.reason == null ? null : oneOf(g.reason, IDEA_REASONS, 'other') } : null,
        }
      })
      .filter((x): x is GapIdea => !!x)
      .slice(0, 3),
  }
}

function toCounts(v: unknown): Counts {
  const o = obj(v)
  return { total: num(o.total) ?? 0, met: num(o.met) ?? 0, ev: num(o.ev) ?? 0, missing: num(o.missing) ?? 0, unknown: num(o.unknown) ?? 0 }
}

export function toMark(v: unknown): GapMark | null {
  const o = obj(v)
  if (!HASH.test(str(o.line_hash)) || !str(o.item_ref)) return null
  return {
    lineHash: str(o.line_hash),
    lineKind: o.line_kind === 'preferred' ? 'preferred' : 'required',
    itemKind: oneOf(o.item_kind, ['learn', 'project', 'line'] as const, 'learn'),
    itemRef: str(o.item_ref),
    status: oneOf(o.status, MARKS, 'todo'),
    reason: o.reason == null ? null : oneOf(o.reason, REASONS, 'other'),
    evidenceUrl: SAFE_URL.test(str(o.evidence_url)) ? str(o.evidence_url) : null,
    note: str(o.note) || null,
  }
}

const GAP_STATUSES = ['ok', 'none_missing', 'no_lines', 'cold', 'no_version', 'gone'] as const

export function toApplication(v: unknown): GapApplication | null {
  const a = obj(v)
  const id = num(a.id)
  if (id == null) return null
  return { id, stage: str(a.stage) || 'applied', appliedOn: str(a.applied_on) || null,
    fitBand: BANDS.includes(a.fit_band as VerdictBand) ? (a.fit_band as VerdictBand) : null }
}

const PEER_SCOPES = ['company', 'family_hire', 'family'] as const
function toQuart(v: unknown): PeerQuart | null {
  const q = obj(v)
  const [a, b, c, n] = [num(q.p25), num(q.p50), num(q.p75), num(q.n)]
  return a != null && b != null && c != null && n != null ? { p25: a, p50: b, p75: c, n } : null
}
export function toPeers(v: unknown): Peers | null {
  const o = obj(v)
  const n = num(o.n)
  if (n == null || !PEER_SCOPES.includes(o.scope as Peers['scope'])) return null
  const ys = arr(o.years).map(num)
  const m = obj(o.mine)
  return {
    scope: o.scope as Peers['scope'], label: str(o.label), n,
    years: ys.length === 2 && ys[0] != null && ys[1] != null ? [ys[0], ys[1]] : null,
    stages: arr(o.stages).map(x => arr(x)).filter(x => str(x[0]) && num(x[1]) != null).map(x => [str(x[0]), num(x[1])!] as [string, number]),
    gpa: toQuart(o.gpa), toeic: toQuart(o.toeic),
    certs: arr(o.certs).map(x => arr(x)).filter(x => str(x[0]) && num(x[1]) != null && num(x[2]) != null)
      .map(x => [str(x[0]), num(x[1])!, num(x[2])!] as [string, number, number]),
    intern: num(o.intern),
    mine: { gpa: num(m.gpa), gpaAbove: num(m.gpa_above), toeic: num(m.toeic), toeicAbove: num(m.toeic_above), certs: strs(m.certs) },
  }
}

export function toGapView(data: unknown): GapView {
  const o = obj(data)
  const p = obj(o.posting)
  const v = obj(o.version)
  const counts = obj(o.counts)
  const path = str(p.path)
  return {
    targetId: num(o.target_id),
    status: oneOf(o.status, GAP_STATUSES, 'no_lines'),
    posting: str(p.key)
      ? { key: str(p.key), path: INNER_PATH.test(path) ? path : '', title: str(p.title), company: str(p.company), deadline: str(p.deadline) || null, open: p.open !== false, companyId: num(p.company_id) }
      : null,
    version: num(v.id) != null && num(v.seq) != null ? { id: num(v.id)!, seq: num(v.seq)! } : null,
    compared: str(o.compared),
    cold: strs(o.cold),
    verdict: toVerdict(o.verdict),
    interview: toInterview(o.interview),
    application: toApplication(o.application),
    peers: toPeers(o.peers),
    lines: arr(o.lines).map(toLine).filter((x): x is GapLine => !!x),
    conditions: arr(o.conditions)
      .map((x) => {
        const c = obj(x)
        return HASH.test(str(c.hash)) && str(c.text)
          ? { hash: str(c.hash), kind: c.kind === 'edu' ? ('edu' as const) : ('years' as const), text: str(c.text), status: oneOf(c.status, STATUSES, 'unknown'), detail: str(c.detail), unverified: c.unverified === true }
          : null
      })
      .filter((x): x is GapCondition => !!x),
    projects: arr(o.projects)
      .map(toProject)
      .filter((x): x is GapProject => !!x)
      .slice(0, 3),
    chipOnly: strs(o.chip_only),
    counts: { required: toCounts(counts.required), preferred: toCounts(counts.preferred) },
    marks: arr(o.marks).map(toMark).filter((x): x is GapMark => !!x),
    baseStatus: GAP_STATUSES.includes(o.base_status as GapStatus) ? (o.base_status as GapStatus) : null,
    gaps: arr(o.gaps)
      .map((x) => {
        const g = obj(x)
        const rank = num(g.rank)
        return HASH.test(str(g.hash)) && rank != null ? { hash: str(g.hash), tier: oneOf(g.tier, TIERS, 'req'), rank } : null
      })
      .filter((x): x is { hash: string; tier: GapTier; rank: number } => !!x),
    gapsTop: num(o.gaps_top) ?? 5,
    market: str(obj(o.market).role) ? { role: str(obj(o.market).role), career: str(obj(o.market).career), n: num(obj(o.market).n) } : null,
    ideas: toIdeas(o.ideas),
    lineAi: { status: oneOf(obj(o.line_ai).status, ['off', 'queued', 'running', 'done', 'failed'] as const, 'off'), label: str(obj(o.line_ai).label) || 'AI 초안 · 검토 전' },
  }
}

export function toTargets(data: unknown): GapTargetRow[] {
  return arr(obj(data).targets)
    .map((x): GapTargetRow | null => {
      const t = obj(x)
      const id = num(t.id)
      if (id == null || !str(t.ref)) return null
      return { id, kind: t.kind === 'role' || t.kind === 'company' ? t.kind : 'job', ref: str(t.ref), title: str(t.title).slice(0, 120), closed: t.closed === true, doing: num(t.doing) ?? 0, done: num(t.done) ?? 0, marks: num(t.marks) ?? 0 }
    })
    .filter((x): x is GapTargetRow => !!x)
}

export function toRoleView(data: unknown): RoleView {
  const o = obj(data)
  const status = oneOf(o.status, ['ok', 'few', 'hidden'] as const, 'hidden')
  return {
    targetId: num(o.target_id),
    role: str(o.role),
    career: str(o.career),
    status,
    n: num(o.n) ?? 0,
    nTotal: num(o.n_total) ?? 0,
    nUnreadable: num(o.n_unreadable) ?? 0,
    nUnknownCareer: num(o.n_unknown_career) ?? 0,
    asOf: str(o.as_of),
    compared: str(o.compared),
    nLines: num(o.n_lines) ?? 0,
    nChips: num(o.n_chips) ?? 0,
    marks: arr(o.marks).map(toMark).filter((x): x is GapMark => !!x),
    myCareer: str(o.my_career) || null,
    roleDefault: str(o.role_default) || null,
    skills:
      status === 'hidden'
        ? []
        : arr(o.skills)
            .map((x) => {
              const s = obj(x)
              const n = num(s.n)
              if (!str(s.key) || !str(s.name) || n == null) return null
              // 비율은 서버가 분모 30건 이상일 때만 준다 — 'ok' 가 아니면 숫자가 와도 버린다.
              const ok = status === 'ok'
              const mine = s.mine === true
              return {
                key: str(s.key),
                name: str(s.name),
                n,
                nReq: num(s.n_req) ?? 0,
                nPref: num(s.n_pref) ?? 0,
                nChip: num(s.n_chip) ?? 0,
                companies: num(s.companies) ?? 0,
                share: ok ? num(s.share) : null,
                shareReq: ok ? num(s.share_req) : null,
                shareChip: ok ? num(s.share_chip) : null,
                mine,
                hash: HASH.test(str(s.hash)) ? str(s.hash) : '',
                learn: mine ? [] : arr(s.learn).map(toLearn).filter((x): x is LearnItem => !!x).slice(0, LEARN_MAX),
                project: mine ? null : toProject(s.project),
              }
            })
            .filter((x): x is RoleSkill => !!x)
            .slice(0, 20),
  }
}

const COMPANY_STATUSES = [...GAP_STATUSES, 'no_postings'] as const

export function toCompanyView(data: unknown): CompanyView {
  const o = obj(data)
  const g = toGapView({ ...o, posting: null })
  const co = obj(o.company)
  const byHash = new Map(arr(o.lines).map((x) => [str(obj(x).hash), obj(x)]))
  const count = (v: unknown) => Math.max(0, num(v) ?? 0)
  return {
    targetId: g.targetId,
    status: oneOf(o.status, COMPANY_STATUSES, 'no_lines'),
    baseStatus: COMPANY_STATUSES.includes(o.base_status as CompanyStatus) ? (o.base_status as CompanyStatus) : null,
    company: { id: num(co.id) ?? 0, name: str(co.name).slice(0, 80), slug: str(co.slug) },
    role: (ROLE_NAMES as readonly string[]).includes(str(o.role)) ? str(o.role) : null,
    roles: arr(o.roles)
      .map((x) => ({ role: str(obj(x).role), n: count(obj(x).n) }))
      .filter((r) => (ROLE_NAMES as readonly string[]).includes(r.role)),
    n: count(o.n),
    nTotal: count(o.n_total),
    nLines: count(o.n_lines),
    nRead: count(o.n_read),
    asOf: str(o.as_of),
    postings: arr(o.postings)
      .map((x): CompanyPosting | null => {
        const p = obj(x)
        const path = str(p.path)
        return str(p.key) && INNER_PATH.test(path) ? { key: str(p.key), path, title: str(p.title).slice(0, 160), deadline: str(p.deadline) || null, open: p.open !== false } : null
      })
      .filter((x): x is CompanyPosting => !!x)
      .slice(0, 50),
    version: g.version,
    compared: g.compared,
    cold: g.cold,
    lines: g.lines.map((l) => {
      const r = byHash.get(l.hash) ?? {}
      return { ...l, k: count(r.k), kReq: count(r.k_req), kPref: count(r.k_pref), postings: strs(r.postings).slice(0, 50) }
    }),
    conditions: g.conditions.map((c) => ({ ...c, k: count(arr(o.conditions).map(obj).find((x) => str(x.hash) === c.hash && (x.kind === 'edu' ? 'edu' : 'years') === c.kind)?.k) })),
    projects: g.projects,
    gaps: g.gaps,
    gapsTop: g.gapsTop,
    marks: g.marks,
    ideas: g.ideas,
    skills: arr(o.skills)
      .map((x): CompanySkill | null => {
        const s = obj(x)
        if (!str(s.key) || !str(s.name)) return null
        const mine = s.mine === true
        return {
          key: str(s.key),
          name: str(s.name),
          k: count(s.k),
          kReq: count(s.k_req),
          kPref: count(s.k_pref),
          mine,
          hash: HASH.test(str(s.hash)) ? str(s.hash) : '',
          learn: mine ? [] : arr(s.learn).map(toLearn).filter((y): y is LearnItem => !!y).slice(0, LEARN_MAX),
          project: mine ? null : toProject(s.project),
        }
      })
      .filter((x): x is CompanySkill => !!x)
      .slice(0, 20),
  }
}

export function toCompanyHits(data: unknown): CompanyHit[] {
  return arr(obj(data).companies)
    .map((x): CompanyHit | null => {
      const c = obj(x)
      const id = num(c.id)
      return id != null && id > 0 && str(c.name) ? { id, name: str(c.name).slice(0, 80), slug: str(c.slug), norm: str(c.norm), open: num(c.open) ?? 0 } : null
    })
    .filter((x): x is CompanyHit => !!x)
    .slice(0, 20)
}

/** 서버가 받는 직군 이름(utils.ROLES 와 같은 것 — 순환 import 를 피해 여기 둔다). */
export const ROLE_NAMES = ['백엔드', '프론트엔드', '풀스택', '데이터', 'AI/ML', 'DevOps/인프라', '모바일', '펌웨어/임베디드', '보안', 'QA', '게임'] as const

async function impl() {
  if (import.meta.env.DEV && mockOn()) return (await import('../mock')).mockGap
  return null
}

export const gapApi = {
  async checked(rid: number, version: number) {
    if (await impl()) return []
    const d = obj(await call('GET', '/checked?resume_id=' + rid))
    if (num(d.version) !== version) throw new Error('version')
    return arr(d.items).map(obj).map(r => ({
      key: str(r.key), total: num(r.total) ?? 0, met: num(r.met) ?? 0, ev: num(r.ev) ?? 0,
      band: BANDS.includes(r.band as VerdictBand) ? str(r.band) : undefined, label: str(r.label) || undefined, reason: str(r.reason) || undefined, stale: r.stale === true,
    }))
  },
  /** 문지기 통과 + 기본 이력서 id. 통과 못 하면(404·401) GapError. */
  async entry(): Promise<{ resumeId: number | null }> {
    const m = await impl()
    if (m) return m.entry()
    return { resumeId: num(obj(await call('GET', '/entry')).resume_id) }
  },
  async view(resumeId: number, jobKey: string): Promise<GapView> {
    const m = await impl()
    if (m) return toGapView(await m.view(jobKey))
    return toGapView(await call('POST', '/view', { resume_id: resumeId, target: `job:${jobKey}` }))
  },
  /** '이 공고에 지원했어요' — 지원 기록을 만들거나 잇고 지금 판정을 사진으로 남긴다. */
  async applied(resumeId: number, jobKey: string): Promise<GapApplication | null> {
    const m = await impl()
    if (m) return toApplication(await m.applied())
    return toApplication(obj(await call('POST', '/applied', { resume_id: resumeId, target: `job:${jobKey}` })).application)
  },
  async role(resumeId: number, role: string, career: string): Promise<RoleView> {
    const m = await impl()
    if (m) return toRoleView(await m.role(role, career))
    return toRoleView(await call('POST', '/role', { resume_id: resumeId, role, career }))
  },
  /** 회사 한 곳 × 직군(role 이 '' 이면 그 회사의 개발 공고 전부). */
  async company(resumeId: number, companyId: number, role: string): Promise<CompanyView> {
    const m = await impl()
    if (m) return toCompanyView(await m.company(companyId, role))
    return toCompanyView(await call('POST', '/company', { resume_id: resumeId, company_id: companyId, ...(role ? { role } : {}) }))
  },
  /** 회사 고르기 — 이름 일부(q) 또는 회사 화면의 norm. */
  async companies(by: { q: string } | { norm: string }): Promise<CompanyHit[]> {
    const m = await impl()
    if (m) return toCompanyHits(await m.companies(by))
    const qs = 'q' in by ? `q=${encodeURIComponent(by.q.slice(0, 40))}` : `norm=${encodeURIComponent(by.norm.slice(0, 120))}`
    return toCompanyHits(await call('GET', `/companies?${qs}`))
  },
  async mark(b: MarkInput): Promise<GapMark | null> {
    const m = await impl()
    if (m) return toMark(await m.mark(b))
    return toMark(obj(await call('PUT', '/marks', b)).mark)
  },
  async event(b: { target_id: number; event: 'link_click' | 'insert_to_resume'; line_hash?: string; item_kind?: ItemKind; item_ref?: string }): Promise<void> {
    const m = await impl()
    if (m) return
    await call('POST', '/events', b)
  },
  /** AI 초안 판정 — 쓸만해요 / 별로예요(+ 이유) / null = 지우기. */
  async gradeIdea(b: { target_id: number; idea_id: string; verdict: IdeaVerdict | null; reason?: IdeaReason | null }): Promise<GapIdea['grade']> {
    const m = await impl()
    if (m) return m.gradeIdea(b)
    const g = obj(obj(await call('PUT', '/ideas/grade', b)).grade)
    return g.verdict === 'good' || g.verdict === 'bad' ? { verdict: g.verdict, reason: g.reason == null ? null : oneOf(g.reason, IDEA_REASONS, 'other') } : null
  },
  /** 내 목표 전부(표시 개수와 함께) — 화면의 '다른 공고 N곳에도 표시가 있어요'. */
  async targets(): Promise<GapTargetRow[]> {
    const m = await impl()
    if (m) return toTargets(await m.targets())
    return toTargets(await call('GET', '/targets'))
  },
  async deleteTarget(targetId: number): Promise<void> {
    const m = await impl()
    if (m) return
    await call('DELETE', `/targets/${targetId}`, {})
  },
}
