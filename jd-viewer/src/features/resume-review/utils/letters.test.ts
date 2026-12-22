import { describe, expect, it } from 'vitest'
import { blankLetter, findJobs, letterText, readLetter } from './letters'

describe('자기소개서', () => {
  it('회사별 답변을 분리하고 초안에는 질문과 글자 제한도 보관한다', () => {
    const first = blankLetter('회사 A')
    const second = blankLetter('회사 B')
    first.answers[1] = { question: '맡은 일', body: '데이터 검증', limit: '500' }
    expect(second.answers[1].body).toBe('')
    expect(readLetter(JSON.stringify(first))).toEqual(first)
    expect(letterText(first)).toBe('회사 A\n\n맡은 일\n데이터 검증')
  })
  it('형식이 다르면 현재 글에 덮어쓰지 않는다', () => {
    expect(() => readLetter('{"name":"글","answers":[]}')).toThrow()
  })
  it('회사와 직무를 함께 검색한다', () => {
    const row = { company: '가나다', title: 'Web 개발자', id: 'test-1', hints: [], deadline: '' }
    expect(findJobs([row], '가나 WEB')).toEqual([row])
    expect(findJobs([row], '다른 회사')).toHaveLength(0)
  })
})
