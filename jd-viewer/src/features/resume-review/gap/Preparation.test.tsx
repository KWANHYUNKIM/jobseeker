import { describe, expect, it } from 'vitest'
import { renderToStaticMarkup } from 'react-dom/server'
import { Coverage } from './Preparation'
import type { GapLine } from './api'

describe('공고별 근거 비율', () => {
  it('보류 항목도 분모에 포함한다', () => {
    const lines = ['met', 'missing', 'unknown'].map(status => ({ status } as GapLine))
    const html = renderToStaticMarkup(<Coverage lines={lines} label="필수" />)
    expect(html).toContain('33%')
    expect(html).toContain('판단 보류 1')
  })
  it('요건이 없으면 0%로 표시하지 않는다', () => {
    const html = renderToStaticMarkup(<Coverage lines={[]} label="우대" />)
    expect(html).toContain('산정 보류')
    expect(html).not.toContain('0%')
  })
})
