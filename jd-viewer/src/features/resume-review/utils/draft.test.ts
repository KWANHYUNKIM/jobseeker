import { describe, expect, it } from 'vitest'
import { decisionsFromReactions } from './draft'

describe('decisionsFromReactions', () => {
  it('마지막 반응을 제안별 선택으로 바꾸고, 이유가 없으면 비워 둔다', () => {
    expect(decisionsFromReactions([
      { item_id: 1, action: 'rejected', reason_code: 'not_true' },
      { item_id: 2, action: 'edited', reason_code: null },
    ])).toEqual({ 1: { action: 'rejected', reason: 'not_true' }, 2: { action: 'edited', reason: undefined } })
  })
})
