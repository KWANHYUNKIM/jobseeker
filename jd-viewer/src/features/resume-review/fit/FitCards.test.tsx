import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'
import { toCard, toFitList, type FitCard } from './api'
import { FitCardsView, FitCardView } from './FitCards'
import { BANNED, EMPTY_TEXT } from './utils'

const card = (p: Partial<FitCard> = {}): FitCard => ({
  ...toCard({
    position: 1,
    company: { id: 7, name: '가나다', slug: 'ganada' },
    posting: { key: 'wanted-123', title: '서버 개발자', deadline: '2026-12-20', dday: 11 },
    posting_path: '/jobs/wanted-123',
    coverage: { required_total: 6, required_met: 5 },
    coverage_text: '자격요건 6줄 중 5줄이 내 경험과 맞아요',
    band: 'high',
    band_label: '경험이 많이 겹쳐요',
    matched: [{ text: 'Java 경험', kind: 'required', stacks: ['Java'] }],
    missing: [{ text: '경력 5년 이상', kind: 'required', detail: '공고 5년 이상 · 이력서 4년' }],
    unknown: [{ text: '원활한 협업', kind: 'required' }],
    stacks_met: ['Java'],
    stacks_missing: ['Go'],
    resume_lines: [{ section: 'career', text: 'Kafka 로 주문 이벤트를 처리했습니다' }],
    nudge: false,
    nudge_text: null,
  })!,
  ...p,
})

describe('FitCardView', () => {
  it('회사·공고·단계·개수·내 이력서 줄·맞는 점·안 보이는 점', () => {
    const html = renderToStaticMarkup(<FitCardView card={card()} />)
    expect(html).toContain('가나다')
    expect(html).toContain('href="/jobs/wanted-123"')
    expect(html).toContain('경험이 많이 겹쳐요')
    expect(html).toContain('자격요건 6줄 중 5줄이 내 경험과 맞아요')
    expect(html).toContain('Kafka 로 주문 이벤트를 처리했습니다')
    expect(html).toContain('공고 5년 이상 · 이력서 4년')
    expect(html).toContain('이력서에서 확인 못함')
    expect(html).toContain('마감 12-20')
    expect(html).toContain('aria-label="가나다 관심 없음"')
    expect(html).not.toContain('지원해 볼 만해요')
    expect(BANNED.test(html)).toBe(false)
  })
  it('권유는 서버가 허락한 카드에만', () => {
    const html = renderToStaticMarkup(<FitCardView card={card({ nudge: true, nudgeText: '필수 요건이 이력서에 모두 보여요 · 지원해 볼 만해요' })} />)
    expect(html).toContain('지원해 볼 만해요')
  })
  it('공고 글의 마크업은 글자로만 그린다', () => {
    const html = renderToStaticMarkup(<FitCardView card={card({ posting: { key: 'wanted-1', title: '<img src=x onerror=alert(1)>', deadline: null, dday: null } })} />)
    expect(html).not.toContain('<img')
    expect(html).toContain('&lt;img')
  })
})

describe('FitCardsView 상태', () => {
  it('불러오는 중', () => {
    expect(renderToStaticMarkup(<FitCardsView list={null} hidden={new Set()} />)).toContain('맞는 회사를 찾는 중')
  })
  it('빈 목록은 계획서 문구', () => {
    const html = renderToStaticMarkup(<FitCardsView list={toFitList({ status: 'empty', embedded: true, compared: '이력서 글과 공고 글을 비교했어요. 합격을 뜻하지 않아요.' })} hidden={new Set()} />)
    expect(html).toContain(EMPTY_TEXT)
  })
  it('콜드 스타트는 무엇을 더 적을지', () => {
    const html = renderToStaticMarkup(<FitCardsView list={toFitList({ status: 'cold', cold: ['few_stacks'] })} hidden={new Set()} />)
    expect(html).toContain('기술 이름을 3개 이상')
  })
  it('관심 없음으로 숨긴 카드는 안 그린다, 벡터 없이 고른 때는 말해 준다', () => {
    const raw = (position: number) => ({ ...card(), position, posting_path: '/jobs/wanted-123', company: { id: position, name: `회사${position}`, slug: 's' }, posting: { key: 'wanted-123', title: 't' } })
    const list = toFitList({ status: 'ok', embedded: false, cards: [raw(1), raw(2)] })
    const html = renderToStaticMarkup(<FitCardsView list={list} hidden={new Set([1])} />)
    expect(html).not.toContain('회사1')
    expect(html).toContain('회사2')
    expect(html).toContain('기술·자격요건 줄로만')
  })
})
