/**
 * 점검 한 건(서버 job)과 요청 실패를 화면 상태 이름으로 옮긴다 — 이름은 계약서(20_build_contract §10)의 것.
 * 화면 문구도 여기 한곳에 둔다. 규칙: 점수·%·합격·확률·재촉하는 말을 쓰지 않는다.
 * 진행은 서버가 준 값(대기 순서·단계·읽은 칸 수)만 보여 준다 — 시간이나 %로 꾸미지 않는다.
 */
import type { ItemKind, JobStep, ReasonCode, ReviewError, ReviewItem, ReviewJob } from '../api'
import type { Decision } from './draft'

export type JobUi =
  | { name: 'queued'; ahead: number }
  | { name: 'waiting_model'; ahead: number }
  | { name: 'running'; step: JobStep; sections_done: number; sections_total: number }
  | { name: 'done' }
  | { name: 'partial' }
  | { name: 'stale'; partial: boolean }
  | { name: 'failed'; error_code: string | null }
  | { name: 'refused' }
  | { name: 'cancelled' }

export function jobUi(job: ReviewJob): JobUi {
  switch (job.status) {
    case 'queued':
      // '모델을 기다리는 중'은 저장된 상태가 아니다 — 대기 중인데 일꾼이 모델을 못 봤을 때(model_ok=false).
      return job.model_ok ? { name: 'queued', ahead: job.ahead } : { name: 'waiting_model', ahead: job.ahead }
    case 'running':
      return { name: 'running', step: job.step ?? 'checks', sections_done: job.sections_done, sections_total: job.sections_total }
    case 'done':
      if (job.stale) return { name: 'stale', partial: job.partial }
      return job.partial ? { name: 'partial' } : { name: 'done' }
    case 'failed':
      return { name: 'failed', error_code: job.error_code }
    case 'refused':
      return { name: 'refused' }
    case 'cancelled':
      return { name: 'cancelled' }
  }
}

export function isActive(job: ReviewJob | null | undefined): boolean {
  return !!job && (job.status === 'queued' || job.status === 'running')
}

/** 다시 물을 필요가 없는 끝 상태인가. */
export function isTerminal(job: ReviewJob): boolean {
  return !isActive(job)
}

export type RequestUi =
  | { name: 'login' }
  | { name: 'not_enabled' }
  | { name: 'consent_required' }
  | { name: 'rate_limited'; retry_after: number | null }
  | { name: 'not_ready' }
  | { name: 'conflict'; currentSeq: number | null }
  | { name: 'already_running' }
  | { name: 'invalid'; message: string }
  | { name: 'network' }
  | { name: 'error' }

/** 요청이 실패한 이유 → 화면 상태. 404 는 '이 계정에는 아직 안 켜짐'과 같은 답이다(서버가 일부러 구분하지 않는다). */
export function requestUi(e: Pick<ReviewError, 'status' | 'code' | 'retryAfterS' | 'currentSeq' | 'message'>): RequestUi {
  if (e.status === 0) return { name: 'network' }
  if (e.status === 401) return { name: 'login' }
  if (e.status === 404) return { name: 'not_enabled' }
  if (e.status === 403 && e.code === 'consent_required') return { name: 'consent_required' }
  if (e.status === 429) return { name: 'rate_limited', retry_after: e.retryAfterS }
  if (e.status === 503) return { name: 'not_ready' }
  if (e.status === 409) return e.code === 'conflict' ? { name: 'conflict', currentSeq: e.currentSeq } : { name: 'already_running' }
  // 400 의 문구는 서버가 고른 고정 문장이다(입력을 되받아 적지 않는다) — 그대로 보여 준다.
  if (e.status === 400) return { name: 'invalid', message: e.message || '저장할 수 없는 글이에요. 길이와 내용을 확인해 주세요.' }
  return { name: 'error' }
}

/** 다시 할 수 있을 때까지 — 초를 '약 5시간 뒤' 같은 말로. 모르면 빈 글. */
export function waitText(seconds: number | null): string {
  if (seconds == null || seconds <= 0) return ''
  const m = Math.ceil(seconds / 60)
  if (m < 60) return `약 ${m}분 뒤`
  const h = Math.floor(m / 60)
  const rest = m % 60
  return rest >= 5 ? `약 ${h}시간 ${rest}분 뒤` : `약 ${h}시간 뒤`
}

export function requestText(ui: RequestUi): string {
  switch (ui.name) {
    case 'login':
      return '로그인이 풀렸어요. 다시 로그인해 주세요.'
    case 'not_enabled':
      return '준비 중이에요.'
    case 'consent_required':
      return '처음 점검하기 전에 아래 안내를 확인해 주세요.'
    case 'rate_limited': {
      const w = waitText(ui.retry_after)
      return `점검은 24시간에 3회까지 할 수 있어요.${w ? ` ${w}에 다시 할 수 있어요.` : ''} 지난 점검 결과는 그대로 볼 수 있어요.`
    }
    case 'not_ready':
      return 'AI 점검이 지금 꺼져 있어요. 적어 둔 글은 그대로 있어요. 나중에 다시 눌러 주세요.'
    case 'conflict':
      return '다른 창에서 이미 새 버전을 저장했어요. 최신 글을 불러온 뒤 다시 저장해 주세요.'
    case 'already_running':
      return '이미 점검이 진행 중이에요. 한 번에 하나만 점검해요.'
    case 'invalid':
      return ui.message
    case 'network':
      return '서버에 연결할 수 없어요. 적은 글은 이 화면에 그대로 있어요.'
    case 'error':
      return '요청을 끝내지 못했어요. 잠시 뒤에 다시 해 주세요.'
  }
}

const FAIL_CAUSE: Record<string, string> = {
  model_timeout: 'AI 서버가 제때 답하지 않았어요.',
  model_unavailable: 'AI 서버가 꺼져 있었어요.',
  schema_invalid: 'AI가 읽을 수 없는 답을 내서 버렸어요.',
  ungrounded: '이력서 글에서 근거를 찾을 수 있는 제안이 하나도 없었어요.',
  refused_input: '점검할 수 없는 글이었어요.',
  expired: '하루 넘게 시작하지 못해 닫았어요.',
}
export function failText(errorCode: string | null): string {
  return (errorCode && FAIL_CAUSE[errorCode]) || '점검 도중에 멈췄어요.'
}

// ── 진행 단계 목록 ───────────────────────────────────────────────────────────

export type StepState = 'done' | 'now' | 'todo'
export type StepRow = { key: 'received' | 'queue' | JobStep | 'end'; label: string; state: StepState; note: string }

const ORDER = ['received', 'queue', 'checks', 'reading', 'verifying', 'end'] as const

/** 접수 → 대기 N번째 → 기본 점검 → 글 읽기 a/b → 확인 → 끝. 문장 수·%·시간은 없다. */
export function stepRows(job: ReviewJob): StepRow[] {
  const ui = jobUi(job)
  const at: (typeof ORDER)[number] | null =
    ui.name === 'queued' || ui.name === 'waiting_model' ? 'queue' : ui.name === 'running' ? ui.step : ui.name === 'done' || ui.name === 'partial' || ui.name === 'stale' ? null : 'queue'
  const finished = at === null
  const idx = finished ? ORDER.length : ORDER.indexOf(at)
  const state = (k: (typeof ORDER)[number]): StepState => {
    const i = ORDER.indexOf(k)
    return i < idx ? 'done' : i === idx ? 'now' : 'todo'
  }
  const queueLabel = at === 'queue' && job.ahead > 0 ? `대기 ${job.ahead + 1}번째` : '대기'
  const queueNote =
    ui.name === 'waiting_model'
      ? 'AI 서버가 꺼져 있어 기다리는 중이에요'
      : at === 'queue'
        ? job.ahead > 0
          ? `앞에 ${job.ahead}건이 있어요`
          : '곧 시작해요'
        : ''
  const total = job.sections_total
  const readLabel = total > 0 && (at === 'reading' || idx > ORDER.indexOf('reading')) ? `글 읽기 ${Math.min(job.sections_done, total)}/${total}` : '글 읽기'
  return [
    { key: 'received', label: '접수', state: state('received'), note: '' },
    { key: 'queue', label: queueLabel, state: state('queue'), note: queueNote },
    { key: 'checks', label: '기본 점검', state: state('checks'), note: at === 'checks' ? '빈 칸 · 길이 · 날짜 · AI 말투를 보고 있어요' : '' },
    { key: 'reading', label: readLabel, state: state('reading'), note: at === 'reading' ? '칸마다 차례로 읽어요' : '' },
    { key: 'verifying', label: '확인', state: state('verifying'), note: at === 'verifying' ? '제안이 이력서 글에 근거가 있는지 봐요' : '' },
    { key: 'end', label: '끝', state: finished ? 'done' : 'todo', note: '' },
  ]
}

const STATE_WORD: Record<StepState, string> = { done: '끝남', now: '지금', todo: '아직' }
export function stepStateWord(s: StepState): string {
  return STATE_WORD[s]
}

/**
 * 화면 낭독기에 알릴 말 — **단계가 바뀔 때만** 달라지는 키와 문장.
 * 같은 단계 안에서 매번 묻는 것(예: 3초마다)은 키가 같아 다시 읽지 않는다. 읽은 칸 수는 키에 넣는다(칸 하나가 끝난 것은 진짜 진행이다).
 */
export function announce(job: ReviewJob): { key: string; text: string } {
  const ui = jobUi(job)
  switch (ui.name) {
    case 'queued':
      return { key: `queued:${ui.ahead}`, text: ui.ahead > 0 ? `대기 ${ui.ahead + 1}번째예요.` : '접수했어요. 곧 시작해요.' }
    case 'waiting_model':
      return { key: 'waiting_model', text: 'AI 서버가 꺼져 있어 기다리는 중이에요.' }
    case 'running':
      if (ui.step === 'checks') return { key: 'checks', text: '기본 점검을 하고 있어요.' }
      if (ui.step === 'reading')
        return { key: `reading:${ui.sections_done}`, text: ui.sections_total > 0 ? `글을 읽고 있어요. ${ui.sections_total}칸 중 ${ui.sections_done}칸을 읽었어요.` : '글을 읽고 있어요.' }
      return { key: 'verifying', text: '제안을 확인하고 있어요.' }
    case 'done':
      return { key: 'done', text: `점검이 끝났어요. 제안 ${job.items.length}개가 있어요.` }
    case 'partial':
      return { key: 'partial', text: `일부 칸만 점검하고 끝났어요. 제안 ${job.items.length}개가 있어요.` }
    case 'stale':
      return { key: 'stale', text: '이 점검 뒤에 새 버전이 저장됐어요.' }
    case 'failed':
      return { key: 'failed', text: `점검을 끝내지 못했어요. ${failText(ui.error_code)}` }
    case 'refused':
      return { key: 'refused', text: '이 글은 점검하지 않았어요.' }
    case 'cancelled':
      return { key: 'cancelled', text: '점검을 취소했어요.' }
  }
}

// ── 제안 이름·건수 ───────────────────────────────────────────────────────────

export const KIND_LABEL: Record<ItemKind, string> = {
  rewrite: '고쳐쓰기',
  ask_fact: '사실 확인',
  remove: '빼기',
  move: '옮기기',
  check: '기본 점검',
}
/** 점검 항목마다 따로 붙이는 이름 — 없으면 종류 이름(KIND_LABEL). */
const RUBRIC_LABEL: Record<string, string> = { 'T0-AITONE-01': 'AI 말투' }
export function itemLabel(item: { kind: ItemKind; rubric_item?: string }): string {
  return (item.rubric_item && RUBRIC_LABEL[item.rubric_item]) || KIND_LABEL[item.kind]
}
/** 카드의 셋째 줄 이름 — 고쳐쓰기는 '고친 글', 사실 확인은 '물음', 나머지는 '제안'. */
export const SUGGESTION_LABEL: Record<ItemKind, string> = {
  rewrite: '고친 글',
  ask_fact: '물음',
  remove: '제안',
  move: '제안',
  check: '제안',
}
export const REASON_LABEL: Record<ReasonCode, string> = {
  not_true: '사실과 달라요',
  too_generic: '너무 일반적',
  not_my_voice: '내 말투 아님',
  already_there: '이미 있음',
  other: '그 밖',
}
export const REASON_CODES: ReasonCode[] = ['not_true', 'too_generic', 'not_my_voice', 'already_there', 'other']

const KIND_ORDER: ItemKind[] = ['rewrite', 'ask_fact', 'remove', 'move', 'check']

/** 머리줄의 건수 — 종류별 개수만. 점수도 %도 없다. */
export function counts(items: ReviewItem[], decisions: Record<number, Decision | undefined>) {
  const handled = items.filter((it) => decisions[it.id]).length
  const byKind = KIND_ORDER.map((k) => ({ kind: k, label: KIND_LABEL[k], n: items.filter((it) => it.kind === k).length })).filter((x) => x.n > 0)
  return { total: items.length, handled, left: items.length - handled, byKind }
}

export function decisionWord(d: Decision, kind: ItemKind): string {
  if (d.action === 'rejected') return d.reason ? `넘김 · ${REASON_LABEL[d.reason]}` : '넘김'
  if (d.action === 'edited') return '고쳐서 반영'
  return kind === 'check' ? '확인함' : '반영'
}

/** `2026-12-08T10:42:00+09:00` → `12-08 10:42`(시각이 없으면 날짜만). 못 읽으면 빈 글. */
export function shortDate(iso: string | null | undefined, withTime = false): string {
  if (!iso) return ''
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return ''
  const p = (n: number) => String(n).padStart(2, '0')
  const day = `${p(d.getMonth() + 1)}-${p(d.getDate())}`
  return withTime ? `${day} ${p(d.getHours())}:${p(d.getMinutes())}` : day
}

/**
 * 이 이력서의 점검들(새것 먼저) 중 화면에 쓸 것을 고른다.
 * · current — 지금 글(최신 버전)을 점검한 것. 진행 중인 것이 있으면 그것, 없으면 가장 최근 것.
 * · previous — 지금 글은 아직 점검하지 않았을 때 보여 줄, 앞 버전의 끝난 점검(읽기만).
 * 서버가 version_id 를 주지 않으면 `stale` 로 가른다.
 */
export function pickJobs(jobs: ReviewJob[], latestVersionId: number | null): { current: ReviewJob | null; previous: ReviewJob | null } {
  const forLatest = (j: ReviewJob) => (j.version_id != null && latestVersionId != null ? j.version_id === latestVersionId : !j.stale)
  const mine = jobs.filter(forLatest)
  const current = mine.find((j) => isActive(j)) ?? mine.find((j) => j.status === 'done') ?? mine[0] ?? null
  const previous = current?.status === 'done' || isActive(current) ? null : (jobs.find((j) => j.status === 'done' && !forLatest(j)) ?? null)
  return { current, previous }
}
