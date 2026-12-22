import { describe, expect, it } from 'vitest'
import { toAiCheck, type AiCheck, type AiFinding } from '../api'
import { mockAiCheck } from '../mockAiCheck'
import { aiCheckErrorText, calibrationLine, levelLine, numberFindings, segments, signalRows } from './aicheck'

const finding = (p: Partial<AiFinding>): AiFinding => ({
  section: 'intro',
  span_start: 0,
  span_end: 0,
  quote: '',
  rule: 'opener',
  cues: ['opener'],
  label: '틀에 박힌 첫 문장',
  matched: '',
  reason: '이유',
  hint: '방향',
  ...p,
})

const RAW = {
  check: {
    enough: true,
    n_sentences: 9,
    min_sentences: 8,
    level: 'mid',
    n_hits: 2,
    signals: [
      { id: 'comma_sentence_pct', label: '쉼표가 든 문장', unit: 'pct', value: 55.6, threshold: 43.67, direction: 'ge', used: true, hit: true, ref: { human: 26.31, ai: 61.03, source: 'KatFishNet' } },
      { id: 'sentence_len_cv', label: '문장 길이 고르기', unit: 'ratio', value: 0.31, threshold: 0.25, direction: 'le', used: false, hit: false, ref: { human: null, ai: null, source: '자체' } },
      { id: 'broken' },
    ],
    findings: [
      { section: 'intro', span_start: 0, span_end: 5, quote: '또한, 글', rule: 'comma_connective', cues: ['comma_connective', 7], label: 'AI 상투어', matched: '또한,', reason: 'r', hint: 'h' },
      { section: 'contact', span_start: 0, span_end: 3, quote: 'x' },
      { section: 'career', span_start: 4, span_end: 2, quote: 'x' },
    ],
    calibration: { source: 'calibrated', date: '2026-12-20', n_docs: 900 },
    note: '참고 지표예요 · 판정이 아니에요.',
    sources: ['KatFishNet', 3],
    version_seq: 4,
  },
}

describe('toAiCheck — 응답 읽기', () => {
  it('모양이 맞는 것만 남긴다', () => {
    const c = toAiCheck(RAW)!
    expect(c.level).toBe('mid')
    expect(c.signals.map((s) => s.id)).toEqual(['comma_sentence_pct', 'sentence_len_cv'])
    expect(c.signals[1].used).toBe(false)
    expect(c.findings).toHaveLength(1)
    expect(c.findings[0].cues).toEqual(['comma_connective'])
    expect(c.sources).toEqual(['KatFishNet'])
    expect(c.calibration).toEqual({ source: 'calibrated', date: '2026-12-20', n_docs: 900 })
  })
  it('지표가 없으면 null', () => {
    expect(toAiCheck({ check: { n_sentences: 3 } })).toBeNull()
    expect(toAiCheck(null)).toBeNull()
  })
})

describe('문구', () => {
  const c = toAiCheck(RAW)!
  it('수준 한 줄 — 점수·확률 말 없음', () => {
    expect(levelLine(c)).toBe('AI 글 흔적 조금 있음 · 문장 9개 기준')
    const short: AiCheck = { ...c, enough: false, level: null, n_sentences: 3 }
    expect(levelLine(short)).toContain('판단하기에 짧아요')
    expect(levelLine(c) + levelLine(short)).not.toMatch(/점수|확률|합격|%/)
  })
  it('지표 줄 — 논문 값이 있으면 사람·AI, 없으면 자체 가정 문턱', () => {
    const rows = signalRows(c)
    expect(rows[0]).toMatchObject({ value: '55.6%', ref: '사람 26.3% · AI 61%', hit: true })
    expect(rows[1]).toMatchObject({ value: '0.31', ref: '0.25 이하면 AI 쪽(자체 가정)', used: false })
    expect(signalRows({ ...c, signals: [{ ...c.signals[0], value: null }] })[0].value).toBe('—')
  })
  it('보정 줄', () => {
    expect(calibrationLine(c)).toContain('900개')
    expect(calibrationLine({ ...c, calibration: { source: 'paper', date: null, n_docs: null } })).toContain('논문')
  })
  it('오류 문구', () => {
    expect(aiCheckErrorText('too_long', 400)).toContain('20,000자')
    expect(aiCheckErrorText('network', 0)).toContain('연결')
    expect(aiCheckErrorText('', 401)).toContain('로그인')
  })
})

describe('segments — 글 속 강조', () => {
  const text = '평범한 문장입니다. 또한, 다시 짰습니다.\n끝.'
  const f1 = finding({ span_start: 11, span_end: 23, quote: '또한, 다시 짰습니다.' })
  it('걸린 문장만 떼고 나머지는 그대로 — 이어 붙이면 원문', () => {
    const segs = segments(text, [f1], 'intro', numberFindings([f1]))
    expect(segs.map((s) => s.text).join('')).toBe(text)
    expect(segs.filter((s) => s.finding).map((s) => [s.text, s.n])).toEqual([['또한, 다시 짰습니다.', 1]])
  })
  it('자리가 글과 안 맞거나 겹치거나 다른 칸이면 강조하지 않는다', () => {
    const wrong = finding({ span_start: 0, span_end: 3, quote: '다른 글' })
    const overlap = finding({ span_start: 15, span_end: 23, quote: text.slice(15, 23) })
    const other = finding({ section: 'career', span_start: 0, span_end: 3, quote: '평범한' })
    const segs = segments(text, [f1, wrong, overlap, other], 'intro', numberFindings([f1, wrong, overlap, other]))
    expect(segs.filter((s) => s.finding)).toHaveLength(1)
    expect(segs.map((s) => s.text).join('')).toBe(text)
  })
})

describe('mockAiCheck(개발 전용)', () => {
  it('짧은 글은 수준 없이, 인용은 본문 그대로', () => {
    const s = { intro: '저는 성실한 백엔드 개발자입니다.\n또한, 배포를 맡았습니다.', career: '', project: '', skill: '', edu: '' }
    const c = mockAiCheck(s)
    expect(c.level).toBeNull()
    for (const f of c.findings) expect(s[f.section].slice(f.span_start, f.span_end)).toBe(f.quote)
    expect(c.findings.map((f) => f.rule)).toEqual(['opener', 'comma_connective'])
  })
})
