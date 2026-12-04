import { describe, expect, it } from 'vitest'
import { HIRING_TEST_KINDS, knownKinds } from './hiringTests'

describe('knownKinds', () => {
  it('정해 둔 순서로, 한 번씩, 모르는 종류는 뺀다', () => {
    expect(knownKinds(['assignment', 'coding', 'coding', 'unknown'])).toEqual(['coding', 'assignment'])
    expect(knownKinds(undefined)).toEqual([])
  })
  it('종류는 서버(hiring_tests.py)와 같은 여덟 가지', () => {
    expect(HIRING_TEST_KINDS).toEqual(['coding', 'assignment', 'live', 'aptitude', 'written', 'presentation', 'english', 'trial'])
  })
})
