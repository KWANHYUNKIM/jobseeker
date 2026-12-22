import { describe, expect, it } from 'vitest'
import { toCard, toFitList, type FitCard } from './api'
import { bandDots, BANNED, coldLines, deadlineText, EMPTY_TEXT, filtersText, summaryText, TITLE, visibleCards } from './utils'

const rawCard = (p: Record<string, unknown> = {}) => ({
  position: 1,
  company: { id: 7, name: '가나다', slug: 'ganada' },
  posting: { key: 'wanted-123', title: '서버 개발자', deadline: '2026-12-20', dday: 11 },
  posting_path: '/jobs/wanted-123',
  also: null,
  coverage: { required_total: 6, required_met: 5, required_missing: 0, preferred_total: 2, preferred_met: 1 },
  coverage_text: '자격요건 6줄 중 5줄이 내 경험과 맞아요',
  band: 'high',
  band_label: '경험이 많이 겹쳐요',
  matched: [{ text: 'Java 경험', kind: 'required', stacks: ['Java'] }],
  missing: [],
  unknown: [{ text: '원활한 협업', kind: 'required' }],
  stacks_met: ['Java'],
  stacks_missing: ['Go'],
  resume_lines: [{ section: 'career', text: 'Kafka 로 주문 이벤트를 처리했습니다' }],
  nudge: true,
  nudge_text: '필수 요건이 이력서에 모두 보여요 · 지원해 볼 만해요',
  ...p,
})

describe('toCard — 응답 모양을 믿지 않는다', () => {
  it('정상 카드', () => {
    const c = toCard(rawCard())!
    expect(c.company.name).toBe('가나다')
    expect(c.coverage.requiredTotal).toBe(6)
    expect(c.nudge).toBe(true)
    expect(c.resumeLines[0].section).toBe('career')
  })
  it('우리 공고 화면 주소가 아니면 카드를 버린다', () => {
    expect(toCard(rawCard({ posting_path: 'https://evil.example/x' }))).toBeNull()
    expect(toCard(rawCard({ posting_path: 'javascript:alert(1)' }))).toBeNull()
    expect(toCard(rawCard({ posting_path: '/jobs/../../admin' }))).toBeNull()
  })
  it('권유 문구가 없으면 권유도 없다, 모르는 단계는 some', () => {
    const c = toCard(rawCard({ nudge: true, nudge_text: '' , band: 'ultra' }))!
    expect(c.nudge).toBe(false)
    expect(c.band).toBe('some')
  })
})

describe('toFitList', () => {
  it('자리 순서, 최대 5장, 켜진 필터', () => {
    const cards = [3, 1, 2, 4, 5, 6].map((position) => rawCard({ position }))
    const l = toFitList({ list_id: 9, version_id: 2, status: 'ok', cards, filters: { applied: { career: true, role: true, region: false } } })
    expect(l.cards.map((c) => c.position)).toEqual([1, 2, 3, 4, 5])
    expect(l.filtersOn).toEqual(['career', 'role'])
  })
  it('엉뚱한 응답도 죽지 않는다', () => {
    const l = toFitList(null)
    expect(l.status).toBe('empty')
    expect(l.cards).toEqual([])
  })
})

describe('문구', () => {
  const card = toCard(rawCard()) as FitCard
  it('빈 목록 문구는 계획서 그대로', () => {
    expect(EMPTY_TEXT).toBe('지금 권할 공고가 없습니다')
    expect(summaryText(toFitList({ status: 'empty' }), 0)).toBe(EMPTY_TEXT)
    expect(summaryText(toFitList({ status: 'ok' }), 2)).toBe('맞는 회사 2곳을 찾았어요.')
    expect(summaryText(toFitList({ status: 'no_version' }), 0)).toBe('')
  })
  it('마감은 날짜만', () => {
    expect(deadlineText(card.posting)).toBe('마감 12-20')
    expect(deadlineText({ ...card.posting, deadline: null })).toBe('')
  })
  it('콜드 스타트는 무엇을 더 적으면 되는지', () => {
    expect(coldLines(['few_stacks', 'short_experience', 'zzz'])).toHaveLength(2)
  })
  it('필터 문구', () => {
    expect(filtersText(['career', 'role', 'open'])).toBe('모집중 공고 중 경력 · 관심 직군에 맞는 것에서 골랐어요.')
    expect(filtersText([])).toBe('모집중 공고에서 골랐어요.')
  })
  it('점수·퍼센트·합격 낱말이 없다', () => {
    const all = [TITLE, EMPTY_TEXT, filtersText(['career']), ...coldLines(['few_stacks', 'short_experience']), summaryText(toFitList({ status: 'cold' }), 0)]
    for (const t of all) expect(BANNED.test(t)).toBe(false)
  })
  it('단계 점과 숨긴 카드', () => {
    expect(bandDots('high')).toBe('●●●')
    expect(bandDots('some')).toBe('●○○')
    expect(visibleCards([card, { ...card, position: 2 }], new Set([1])).map((c) => c.position)).toEqual([2])
  })
})
