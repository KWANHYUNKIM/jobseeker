import type { Application, Kind, Stage } from '../api'

/** 단계 색 — 진행은 남색 계열, 합격은 초록, 불합격·포기는 회색. */
export const STAGE_TONE: Record<Stage, string> = {
  applied: 'bg-[#eef1f8] text-[#3a4a7a]',
  doc_pass: 'bg-[#e3ecff] text-[#1f4fd1]',
  test: 'bg-[#e3ecff] text-[#1f4fd1]',
  interview: 'bg-[#dfe6ff] text-[#1a3bb0]',
  offer: 'bg-[#e1f5e8] text-[#1e7a3c]',
  rejected: 'bg-[#f1f1f1] text-[#777]',
  withdrawn: 'bg-[#f1f1f1] text-[#999]',
}

export type MyFilter = { kind: Kind | 'all'; status: 'all' | 'active' | 'done'; resume: number | 'all' | 'none' }

export function isDone(a: Pick<Application, 'stage'>): boolean {
  return a.stage === 'offer' || a.stage === 'rejected' || a.stage === 'withdrawn'
}

export function filterApps(apps: Application[], f: MyFilter): Application[] {
  return apps.filter(
    (a) =>
      (f.kind === 'all' || a.ref_kind === f.kind) &&
      (f.status === 'all' || (f.status === 'done' ? isDone(a) : !isDone(a))) &&
      (f.resume === 'all' || (f.resume === 'none' ? a.resume_id == null : a.resume_id === f.resume)),
  )
}

/** 지원일부터 지금(끝났으면 끝난 날)까지 며칠. */
export function daysSince(from: string, to?: string): number {
  const a = new Date(from + 'T00:00:00').getTime()
  const b = to ? new Date(to + 'T00:00:00').getTime() : Date.now()
  return Math.max(0, Math.floor((b - a) / 86400000))
}

export function pct(r: number): string {
  return `${Math.round(r * 100)}%`
}

export function today(): string {
  const d = new Date()
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}
