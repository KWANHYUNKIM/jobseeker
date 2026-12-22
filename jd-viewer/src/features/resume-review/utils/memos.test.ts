import { describe, expect, it } from 'vitest'
import type { ReviewItem } from '../api'
import { buildMemos, firstBlockEnd, replaceQuote } from './memos'

const S = {
  intro: '백엔드 개발자입니다. 대시보드 첫 화면을 6~8초에서 0.15초로 줄였습니다.',
  career: 'A사 · 개발자 · 2025.07 ~ 재직 중\n- 주문 API 개발\nB사 · 사원 · 2024.03 ~ 2024.12\n- 로그 1억 건 조회 개선',
  project: '',
  skill: '언어: Java, Python',
  edu: '',
}
const item = (id: number, section: ReviewItem['section'], kind: ReviewItem['kind'], quote: string): ReviewItem => ({
  id, seq: id, section, kind, severity: 'high', span_start: null, span_end: null, quote, suggestion: '직접 한 부분은 무엇인가요?', reason: '본인이 직접 한 일이 보이지 않아요.',
})
const gains = { Linux: { jobs: 373, line: 'Linux 서버 운영', to_high: 7, to_mid: 89 }, Java: { jobs: 900, line: 'x', to_high: 9, to_mid: 9 }, AWS: { jobs: 446, line: 'AWS 배포', to_high: 1, to_mid: 53 } }

describe('검토 메모', () => {
  it('문서 순서로 번호를 달고, 잘된 점에는 번호를 달지 않는다', () => {
    const m = buildMemos(S, [item(2, 'career', 'ask_fact', '로그 1억 건 조회 개선'), item(1, 'career', 'ask_fact', '주문 API 개발')], gains)
    expect(m.map((x) => [x.type, x.n, x.section])).toEqual([
      ['good', null, 'intro'], ['fix', 1, 'career'], ['add', 2, 'career'], ['fix', 3, 'career'], ['add', 4, 'skill'],
    ])
  })
  it('이미 이력서에 적힌 기술은 추가 내용 메모로 만들지 않는다', () => {
    const keys = buildMemos(S, [], gains).map((x) => x.key)
    expect(keys).toContain('gLinux')
    expect(keys).not.toContain('gJava')
  })
  it('숨긴 메모는 빼고 번호를 다시 단다', () => {
    const m = buildMemos(S, [item(1, 'career', 'ask_fact', '주문 API 개발')], gains, new Set(['i1']))
    expect(m.filter((x) => x.type !== 'good').map((x) => [x.key, x.n])).toEqual([['gLinux', 1], ['gAWS', 2]])
  })
  it('고칠 메모가 붙은 줄은 잘된 점으로 고르지 않는다', () => {
    const m = buildMemos(S, [item(1, 'intro', 'ask_fact', '대시보드 첫 화면을 6~8초에서 0.15초로 줄였습니다.')], null)
    expect(m.some((x) => x.type === 'good')).toBe(false)
  })
  it('여러 줄 인용은 첫 줄만 칠한다', () => {
    const [x] = buildMemos(S, [item(1, 'career', 'check', 'B사 · 사원 · 2024.03 ~ 2024.12\n- 로그 1억 건 조회 개선')], null).filter((m) => m.type === 'fix')
    expect(x.quote).toBe('B사 · 사원 · 2024.03 ~ 2024.12')
  })
  it('첫 회사 블록 끝과 인용 바꾸기', () => {
    expect(S.career.slice(0, firstBlockEnd(S.career))).toBe('A사 · 개발자 · 2025.07 ~ 재직 중\n- 주문 API 개발\n')
    expect(replaceQuote('가\n- 나\n다', '나', '라')).toBe('가\n- 라\n다')
    expect(replaceQuote('가', '없음', '라')).toBeNull()
  })
})
