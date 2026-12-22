import { describe, expect, it } from 'vitest'
import { essayQuestions } from './essay'

describe('essayQuestions', () => {
  it('picks numbered essay prompts with limits and skips process lines', () => {
    const jd = [
      '[전형 절차]',
      '서류전형 → 코딩테스트 → 1차 면접 → 최종 합격',
      '[자기소개서 문항]',
      '1. 지원 동기와 입사 후 하고 싶은 일을 적어 주세요. (700자 이내)',
      '2) 가장 어려웠던 협업 경험과 해결 과정을 서술하십시오 (1000자)',
      '- 우대사항: Kotlin 경험',
      '1. 지원 동기와 입사 후 하고 싶은 일을 적어 주세요. (700자 이내)',
    ].join('\n')
    expect(essayQuestions(jd)).toEqual([
      '지원 동기와 입사 후 하고 싶은 일을 적어 주세요. (700자 이내)',
      '가장 어려웠던 협업 경험과 해결 과정을 서술하십시오 (1000자)',
    ])
  })

  it('returns nothing for postings without prompts', () => {
    expect(essayQuestions('주요 업무\n- 결제 API 개발\n자격 요건\n- Java 3년 이상 경험')).toEqual([])
    expect(essayQuestions(null)).toEqual([])
  })
})
