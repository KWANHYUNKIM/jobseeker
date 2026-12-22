import { describe, expect, it } from 'vitest'
import { styleRows } from './style'

describe('styleRows — AI 문체 지표 줄', () => {
  it('문턱을 넘은 줄만 hit', () => {
    const rows = styleRows({ enough: true, n_sentences: 20, comma_sentence_pct: 61, clause_comma_pct: 3, connective_comma: 2, sentence_len_cv: 0.5, level: 'mid' })
    expect(rows.map((r) => r.hit)).toEqual([true, false, true, false])
    expect(rows[0].value).toBe('61%')
  })
  it('값이 없는 지표는 줄을 만들지 않는다', () => {
    expect(styleRows({ enough: false, n_sentences: 3 })).toEqual([])
  })
})
