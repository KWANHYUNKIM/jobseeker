import { expect, it } from 'vitest'
import { parseStars } from './useStars'

it('keeps valid legacy bookmarks once in the saved order', () => {
  expect(parseStars('["wanted-22","wanted-22","dev-issue:7",null,"https://example.org"]')).toEqual(['wanted-22','dev-issue:7'])
})
it('handles empty and broken browser storage', () => {
  for (const v of [null, '{}', 'not json']) expect(parseStars(v)).toEqual([])
})
