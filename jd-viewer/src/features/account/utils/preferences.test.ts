import { describe, expect, it } from 'vitest'
import { EMPTY_PREFS, hasPrefs, matchesPrefs, prefSummary } from './preferences'

const p = (over: Partial<typeof EMPTY_PREFS>) => ({ ...EMPTY_PREFS, ...over })

describe('preferences matching', () => {
  it('empty axes do not filter', () => {
    expect(matchesPrefs({ roles: ['게임'] }, p({ careers: ['신입/무관'] }))).toBe(false)
    expect(matchesPrefs({ roles: ['게임'], career_bucket: '신입/무관' }, p({ careers: ['신입/무관'] }))).toBe(true)
  })

  it('any value on an axis matches (same meaning as the job list filter)', () => {
    const prefs = p({ roles: ['백엔드', '데이터'], sizes: ['대기업'] })
    expect(matchesPrefs({ roles: ['데이터', 'AI/ML'], size: '대기업' }, prefs)).toBe(true)
    expect(matchesPrefs({ roles: ['데이터'], size: '중소기업' }, prefs)).toBe(false)
  })

  it('stacks compare case-insensitively', () => {
    expect(matchesPrefs({ tech_stack: ['java', 'Spring'] }, p({ stacks: ['Java'] }))).toBe(true)
    expect(matchesPrefs({ tech_stack: ['Go'] }, p({ stacks: ['Java'] }))).toBe(false)
  })

  it('summary and presence', () => {
    expect(hasPrefs(EMPTY_PREFS)).toBe(false)
    expect(prefSummary(p({ roles: ['백엔드', '데이터'], careers: ['신입/무관'], regions: ['서울'] }))).toBe('백엔드·데이터 · 신입/무관 · 서울')
  })
})
