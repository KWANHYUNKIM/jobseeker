import { describe, expect, it } from 'vitest'
import { renderToStaticMarkup } from 'react-dom/server'
import { PeerCard } from './Peers'
import { GAP_BANNED } from './utils'
import type { Peers } from './api'

const base: Peers = {
  scope: 'family_hire', label: 'IT·전산 · 신입', n: 49, years: [2015, 2018], stages: [['서류', 30]],
  gpa: { p25: 3.45, p50: 3.68, p75: 3.81, n: 37 }, toeic: { p25: 735, p50: 840, p75: 875, n: 30 },
  certs: [['정보처리기사', 26, 53], ['SQLD', 4, 8]], intern: 62,
  mine: { gpa: 3.2, gpaAbove: 3, toeic: 990, toeicAbove: 98, certs: ['정보처리기사'] },
}

describe('붙은 사람들의 스펙 카드', () => {
  it('범위·주된 연도·양 끝 자리를 말로 보이고 금지 낱말이 없다', () => {
    const html = renderToStaticMarkup(<PeerCard peers={base} />)
    expect(html).toContain('같은 직무군·채용 형태 (IT·전산 · 신입)')
    expect(html).toContain('주로 2015~2018년 글')
    expect(html).toContain('붙은 사람 대부분보다 낮아요')
    expect(html).toContain('붙은 사람 대부분보다 높아요')
    expect(html).toContain('내 이력서에 있음')
    expect(GAP_BANNED.test(html.replace(/<[^>]+>/g, ' '))).toBe(false)
  })

  it('가운데 자리는 10명 중 몇 명으로 말한다', () => {
    const html = renderToStaticMarkup(<PeerCard peers={{ ...base, mine: { ...base.mine, gpaAbove: 38 } }} />)
    expect(html).toContain('붙은 사람 10명 중 4명보다 높아요')
  })
})
