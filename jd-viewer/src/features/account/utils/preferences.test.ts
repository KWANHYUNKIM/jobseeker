import { describe, expect, it } from 'vitest'
import { byFit } from '../hooks/usePreferences'
import { EMPTY_PREFS, hasPrefs, prefSummary } from './preferences'

const p = (over: Partial<typeof EMPTY_PREFS>) => ({ ...EMPTY_PREFS, ...over })

describe('preferences', () => {
  it('summary and presence', () => {
    expect(hasPrefs(EMPTY_PREFS)).toBe(false)
    expect(prefSummary(p({ roles: ['백엔드', '데이터'], careers: ['신입/무관'], regions: ['서울'] }))).toBe('백엔드·데이터 · 신입/무관 · 서울')
  })

  it('byFit orders by rank and keeps unranked items in original order at the end (nothing hidden)', () => {
    const rank: Record<string, number> = { c: 0, a: 1 }
    expect(byFit(['a', 'b', 'c', 'd'], (x) => rank[x])).toEqual(['c', 'a', 'b', 'd'])
  })
})
