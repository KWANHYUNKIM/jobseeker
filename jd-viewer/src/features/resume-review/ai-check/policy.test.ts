import { describe, it, expect } from 'vitest'
import { tabQuery, accountTab, accountTabs } from '../../account/utils/accountTabs'
import { plan, coverage, advice } from './policy'
import type { GapLine } from '../gap/api'

describe('AI 검사 정책', () => {
  it('이력서 옆에 검사 탭을 두고 서로 이동할 때만 선택을 유지한다', () => {
    expect(accountTabs.slice(-2).map(([key]) => key)).toEqual(['resume', 'ai-check'])
    expect(accountTab('ai-check')[1]).toBe('AI 검사')
    expect(accountTab('bad')[0]).toBe('records')
    expect(tabQuery('resume', 'ai-check', '24')).toEqual({ tab: 'ai-check', id: '24', gap: null, view: null })
    expect(tabQuery('ai-check', 'resume', '24').id).toBe('24')
    expect(tabQuery('inbox', 'ai-check', '24').id).toBeNull()
  })
  it('보류 중인 필수 요건을 우대 사항보다 먼저 검토한다', () => {
    const lines = [
      { kind: 'preferred', status: 'missing', stacksMissing: ['Java'] },
      { kind: 'required', status: 'unknown', stacksMissing: ['SQL'] },
    ] as GapLine[]
    expect(plan({ lines, projects: [] }).topic).toBe('SQL')
    expect(plan({ lines: [], projects: [] }).focus).toBeUndefined()
  })
  it('자료가 없을 때와 근거가 없을 때를 구분한다', () => {
    expect(coverage([]).percent).toBeNull()
    expect(coverage([{ status: 'unknown' }]).percent).toBe(0)
  })
  it('전형의 종류와 선택한 기술을 반영한다', () => {
    expect(advice({ name: '과제', tests: [] }, 'Redis')).toContain('Redis')
    expect(advice({ name: '온라인 평가', tests: ['coding'] }, 'SQL')).toContain('복잡도')
    expect(advice({ name: '기타', tests: [] }, 'SQL')).toContain('원문')
  })
})
