import { KIND_LABEL, STAGE_LABEL, type Application, type Resume, type Stage } from '../api'
import { filterApps, isDone, type MyFilter } from './my'

/**
 * '내 지원 기록' 화면 글자 만들기 — 회의 `_meetings/my-applications-readability/10_plan.md`.
 * 날짜는 한 형식(올해 `11.20`, 다른 해 `2025.11.20`), 단계 이름은 api.ts STAGE_LABEL 그대로.
 */

/** 진행 중인데 이만큼 변화가 없으면 '2주 넘게 변화 없음'(대표 결정 D-5: 모든 종류 14일). */
export const QUIET_DAYS = 14
export const PROGRESS: Stage[] = ['applied', 'doc_pass', 'test', 'interview', 'offer']

export type ListFilter = Omit<MyFilter, 'status'> & { status: MyFilter['status'] | 'quiet' }
export const NO_FILTER: ListFilter = { kind: 'all', status: 'all', resume: 'all' }

const day0 = (iso: string) => new Date(iso.slice(0, 10) + 'T00:00:00')

export function fmtDay(iso: string, now: Date = new Date()): string {
  const [y, m, d] = iso.slice(0, 10).split('-')
  const md = `${m}.${d}`
  return Number(y) === now.getFullYear() ? md : `${y}.${md}`
}

export function daysBetween(fromIso: string, now: Date = new Date()): number {
  const today = new Date(now.getFullYear(), now.getMonth(), now.getDate())
  return Math.max(0, Math.round((today.getTime() - day0(fromIso).getTime()) / 86400000))
}

/** 마지막으로 단계가 바뀐 때(이력이 없으면 지원일). */
export function lastChange(a: Pick<Application, 'events' | 'stage' | 'applied_on'>): { stage: Stage; on: string } {
  const e = a.events[a.events.length - 1]
  return e ? { stage: e.stage, on: e.on_date } : { stage: a.stage, on: a.applied_on }
}

export function quietDays(a: Application, now: Date = new Date()): number | null {
  if (isDone(a)) return null
  const n = daysBetween(lastChange(a).on, now)
  return n >= QUIET_DAYS ? n : null
}

/** 행 셋째 줄 — `서류 합격 11.24 · 5일째` / `지원 11.05 · 24일째 변화 없음` / `불합격 11.10 · 서류 합격 후`. */
export function statusText(a: Application, now: Date = new Date()): { text: string; quiet: boolean } {
  const last = lastChange(a)
  const head = `${STAGE_LABEL[a.stage]} ${fmtDay(last.on, now)}`
  if (a.stage === 'rejected' || a.stage === 'withdrawn') {
    return { text: a.reached !== 'applied' ? `${head} · ${STAGE_LABEL[a.reached]} 후` : head, quiet: false }
  }
  if (a.stage === 'offer') return { text: head, quiet: false }
  const n = daysBetween(last.on, now)
  const quiet = n >= QUIET_DAYS
  return { text: `${head} · ${n === 0 ? '오늘' : `${n}일째`}${quiet ? ' 변화 없음' : ''}`, quiet }
}

export type Cell = 'done' | 'skip' | 'todo'
/** 5점 트랙 — `reached` 까지 채우고, 이력에 없이 건너뛴 칸은 'skip'(테두리만). */
export function trackCells(a: Pick<Application, 'reached' | 'events'>): Cell[] {
  const upto = PROGRESS.indexOf(a.reached)
  const seen = new Set(a.events.map((e) => e.stage))
  return PROGRESS.map((s, i) => (i > upto ? 'todo' : i === 0 || i === upto || seen.has(s) ? 'done' : 'skip'))
}

export function trackLabel(a: Pick<Application, 'reached' | 'stage'>): string {
  const base = a.reached === 'applied' ? '지원' : `지원부터 ${STAGE_LABEL[a.reached]}까지 진행`
  return a.stage === 'rejected' || a.stage === 'withdrawn' ? `${base}, ${STAGE_LABEL[a.stage]}` : base
}

/** 기본 정렬: 최신 지원순(대표 결정 D-4), 같은 날이면 나중에 담은 것 먼저. */
export function sortApps(apps: Application[]): Application[] {
  return [...apps].sort((x, y) => y.applied_on.localeCompare(x.applied_on) || y.id - x.id)
}

export function applyFilter(apps: Application[], f: ListFilter, now: Date = new Date()): Application[] {
  if (f.status === 'quiet') return filterApps(apps, { ...f, status: 'active' }).filter((a) => quietDays(a, now) != null)
  return filterApps(apps, f as MyFilter)
}

export function isFiltered(f: ListFilter): boolean {
  return f.kind !== 'all' || f.status !== 'all' || f.resume !== 'all'
}

/** 행 둘째 줄 조각 — 종류(채용공고는 생략)·회사 / 이력서(없으면 null) / 지원일. */
export function metaParts(a: Application, resumes: Resume[], now: Date = new Date()) {
  const head = [a.ref_kind === 'job' ? null : KIND_LABEL[a.ref_kind], a.company].filter(Boolean).join(' · ')
  const resume = a.resume_id == null ? null : (resumes.find((r) => r.id === a.resume_id)?.title ?? null)
  return { head, resume, date: `${fmtDay(a.applied_on, now)} 지원` }
}

/** `지원 11.20 → 서류 합격 11.24` */
export function historyText(a: Application, now: Date = new Date()): string {
  return a.events.map((e) => `${STAGE_LABEL[e.stage]} ${fmtDay(e.on_date, now)}`).join(' → ')
}

/** `면접으로` · `포기로` · `과제·코테로` — 받침(ㄹ 제외)이 있으면 '으로'. */
export function withRo(word: string): string {
  const c = word.charCodeAt(word.length - 1) - 0xac00
  const jong = c >= 0 && c < 11172 ? c % 28 : 0
  return word + (jong && jong !== 8 ? '으로' : '로')
}
