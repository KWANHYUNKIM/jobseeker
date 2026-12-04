import { describe, expect, it } from 'vitest'
import type { Application } from '../api'
import { applyFilter, fmtDay, quietDays, sortApps, statusText, trackCells, trackLabel, withRo } from './myFormat'

const NOW = new Date(2026, 10, 29) // 2026-11-29
const app = (p: Partial<Application>): Application => ({
  id: 1, ref_kind: 'job', ref_id: null, title: 't', company: 'c', url: null, resume_id: null,
  stage: 'applied', reached: 'applied', applied_on: '2026-11-20', note: null,
  events: [{ stage: 'applied', on_date: '2026-11-20', note: null }], ...p,
})

describe('fmtDay', () => {
  it('올해는 월.일, 다른 해는 연도까지', () => {
    expect(fmtDay('2026-11-20', NOW)).toBe('11.20')
    expect(fmtDay('2025-12-31', NOW)).toBe('2025.12.31')
    expect(fmtDay('2027-01-01', NOW)).toBe('2027.01.01')
  })
})

describe('statusText · quietDays', () => {
  it('진행 중은 마지막 변화부터 N일째', () => {
    const a = app({ stage: 'doc_pass', reached: 'doc_pass', events: [
      { stage: 'applied', on_date: '2026-11-20', note: null }, { stage: 'doc_pass', on_date: '2026-11-24', note: null }] })
    expect(statusText(a, NOW)).toEqual({ text: '서류 합격 11.24 · 5일째', quiet: false })
  })
  it('오늘 바뀌었으면 0일째가 아니라 오늘', () => {
    const a = app({ stage: 'interview', reached: 'interview', events: [{ stage: 'interview', on_date: '2026-11-29', note: null }] })
    expect(statusText(a, NOW).text).toBe('면접 11.29 · 오늘')
  })
  it('14일 경계 — 13일은 아니고 14일부터 변화 없음', () => {
    expect(quietDays(app({ events: [{ stage: 'applied', on_date: '2026-11-16', note: null }] }), NOW)).toBeNull()
    const a = app({ applied_on: '2026-11-15', events: [{ stage: 'applied', on_date: '2026-11-15', note: null }] })
    expect(quietDays(a, NOW)).toBe(14)
    expect(statusText(a, NOW).text).toBe('지원 11.15 · 14일째 변화 없음')
  })
  it('끝난 건은 어디까지 갔는지만', () => {
    const a = app({ stage: 'rejected', reached: 'doc_pass', events: [
      { stage: 'applied', on_date: '2026-11-01', note: null }, { stage: 'doc_pass', on_date: '2026-11-05', note: null },
      { stage: 'rejected', on_date: '2026-11-10', note: null }] })
    expect(statusText(a, NOW).text).toBe('불합격 11.10 · 서류 합격 후')
    expect(quietDays(a, NOW)).toBeNull()
  })
})

describe('trackCells', () => {
  it('건너뛴 단계는 skip, 도달 뒤는 todo', () => {
    const a = app({ reached: 'interview', events: [
      { stage: 'applied', on_date: '2026-11-01', note: null }, { stage: 'interview', on_date: '2026-11-09', note: null }] })
    expect(trackCells(a)).toEqual(['done', 'skip', 'skip', 'done', 'todo'])
  })
  it('읽어 주는 글', () => {
    expect(trackLabel({ reached: 'doc_pass', stage: 'rejected' })).toBe('지원부터 서류 합격까지 진행, 불합격')
  })
})

describe('sortApps · applyFilter', () => {
  it('최신 지원순, 같은 날이면 id 큰 것 먼저', () => {
    const r = sortApps([app({ id: 1, applied_on: '2026-11-01' }), app({ id: 2, applied_on: '2026-11-20' }), app({ id: 3, applied_on: '2026-11-20' })])
    expect(r.map((a) => a.id)).toEqual([3, 2, 1])
  })
  it('변화 없음 필터는 진행 중 + 14일 이상만', () => {
    const apps = [
      app({ id: 1, applied_on: '2026-11-01', events: [{ stage: 'applied', on_date: '2026-11-01', note: null }] }),
      app({ id: 2 }),
      app({ id: 3, stage: 'rejected', applied_on: '2026-10-01', events: [{ stage: 'applied', on_date: '2026-10-01', note: null }] }),
    ]
    expect(applyFilter(apps, { kind: 'all', status: 'quiet', resume: 'all' }, NOW).map((a) => a.id)).toEqual([1])
  })
})

describe('withRo', () => {
  it('받침에 따라 으로/로', () => {
    expect(['면접', '포기', '과제·코테', '최종 합격', '지원'].map(withRo)).toEqual(['면접으로', '포기로', '과제·코테로', '최종 합격으로', '지원으로'])
  })
})
