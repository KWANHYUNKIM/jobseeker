import { afterEach, describe, expect, it } from 'vitest'
import { GapError } from './api'
import { entryFor, resetEntryCache } from './entry'

describe('문지기 답 보관', () => {
  afterEach(() => resetEntryCache())
  it('성공은 1분 들고, 회원이 바뀌면 다시 묻는다', async () => {
    let calls = 0
    const f = async () => ({ resumeId: ++calls })
    expect(await entryFor(1, f, 0)).toEqual({ resumeId: 1 })
    expect(await entryFor(1, f, 30_000)).toEqual({ resumeId: 1 })
    expect(await entryFor(2, f, 30_000)).toEqual({ resumeId: 2 })
    expect(await entryFor(2, f, 120_000)).toEqual({ resumeId: 3 })                 // 1분 지나면 새로(첫 이력서를 쓴 뒤)
  })
  it('네트워크 오류는 들고 있지 않고, 꺼짐(404)은 안 보임으로 들고 있는다', async () => {
    let calls = 0
    const down = async () => {
      calls++
      throw new GapError(0, 'network')
    }
    expect(await entryFor(1, down, 0)).toBeNull()
    expect(await entryFor(1, down, 1)).toBeNull()
    expect(calls).toBe(2)
    resetEntryCache()
    let n404 = 0
    const off = async () => {
      n404++
      throw new GapError(404, 'not_found')
    }
    await entryFor(1, off, 0)
    await entryFor(1, off, 1)
    expect(n404).toBe(1)
  })
})
