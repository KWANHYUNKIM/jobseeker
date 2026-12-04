import { describe, expect, it } from 'vitest'
import type { AlbaPost } from '../../alba/utils/alba'
import type { Application, MyPage } from '../api'
import { areaPayMedian, diagnose, followUpMessage, needsCheck } from './noReply'

const NOW = new Date(2026, 10, 29)
const app = (p: Partial<Application> = {}): Application => ({
  id: 1, ref_kind: 'alba', ref_id: 'daangn-1', title: '쇼핑몰 상품 등록', company: null, url: null, resume_id: null,
  stage: 'applied', reached: 'applied', applied_on: '2026-11-20', note: null,
  events: [{ stage: 'applied', on_date: '2026-11-20', note: null }], ...p,
})
const post = (p: Partial<AlbaPost> = {}): AlbaPost => ({
  id: 'daangn-1', url: '', title: '쇼핑몰 상품 등록', category: '사무', pay: { amount: 12000, unit: '시급', text: '' },
  sido: '서울', sigungu: '마포구', employment: '', hours: '', posted_at: '2026-11-19', first_seen_at: '', last_seen_at: '',
  status: 'open', ...p,
})
const keys = (r: { key: string }[]) => r.map((x) => x.key)

describe('needsCheck', () => {
  it('알바는 3일, 그 밖은 7일부터 · 서류 합격 뒤에는 안 띄운다', () => {
    expect(needsCheck(app({ applied_on: '2026-11-27', events: [{ stage: 'applied', on_date: '2026-11-27', note: null }] }), NOW)).toBe(false)
    expect(needsCheck(app(), NOW)).toBe(true)
    expect(needsCheck(app({ ref_kind: 'job', applied_on: '2026-11-25', events: [{ stage: 'applied', on_date: '2026-11-25', note: null }] }), NOW)).toBe(false)
    expect(needsCheck(app({ stage: 'doc_pass' }), NOW)).toBe(false)
  })
})

describe('diagnose', () => {
  it('마감된 공고면 정리하라고 하고, 문의는 권하지 않는다', () => {
    const r = diagnose(app(), { post: post({ status: 'closed', closed_at: '2026-11-22' }) }, NOW)
    expect(keys(r)).toContain('closed')
    expect(keys(r)).not.toContain('follow_up')
  })
  it('올라온 지 3일 넘어 내면 늦은 지원', () => {
    expect(keys(diagnose(app(), { post: post({ posted_at: '2026-11-15' }) }, NOW))).toContain('late')
    expect(keys(diagnose(app(), { post: post({ posted_at: '2026-11-19' }) }, NOW))).not.toContain('late')
  })
  it('같은 지역·단위 중간값보다 20% 넘게 높으면 급여 후보', () => {
    const others = [10000, 10000, 10030, 10500, 9900].map((a, i) => post({ id: `x${i}`, pay: { amount: a, unit: '시급', text: '' } }))
    expect(areaPayMedian(post(), others)).toBe(10000)
    expect(keys(diagnose(app(), { post: post(), posts: others }, NOW))).toContain('pay')
  })
  it('같은 이력서로 3곳 넘게 소식이 없고 더 잘 된 이력서가 있으면 바꾸라고', () => {
    const summary = { by_resume: [
      { resume_id: 1, title: 'A', sent: 4, doc_pass: 0, interview: 0, offer: 0, decided: 0, doc_rate: 0, offer_rate: 0 },
      { resume_id: 2, title: 'B', sent: 3, doc_pass: 2, interview: 0, offer: 0, decided: 0, doc_rate: 0.66, offer_rate: 0 },
    ] } as unknown as MyPage['summary']
    const r = diagnose(app({ resume_id: 1 }), { summary }, NOW)
    expect(r.find((x) => x.key === 'resume')?.detail).toContain("'B'")
  })
  it('문의 메시지에 날짜·공고 이름·이름이 들어간다', () => {
    const m = followUpMessage(app(), '김관현', NOW)
    expect(m).toContain("11.20에 '쇼핑몰 상품 등록' 공고에 지원한 김관현입니다.")
  })
})
