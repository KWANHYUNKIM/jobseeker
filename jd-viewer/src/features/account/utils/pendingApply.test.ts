import { beforeEach, describe, expect, it } from 'vitest'
import { dueOnReturn, forget, markAsked, promptOff, readPending, rememberLeave, setPromptOff, siteOf } from './pendingApply'

const mem = new Map<string, string>()
beforeEach(() => {
  mem.clear()
  Object.assign(globalThis, {
    localStorage: { getItem: (k: string) => mem.get(k) ?? null, setItem: (k: string, v: string) => void mem.set(k, v), removeItem: (k: string) => void mem.delete(k) },
    window: { dispatchEvent: () => true },
  })
})

const URL1 = 'https://jobs.daangn.com/job-posts/%EC%97%91%EC%85%80-7novieaiynx7/apply'

describe('pendingApply', () => {
  it('출처 이름', () => {
    expect(siteOf(URL1)).toBe('당근')
    expect(siteOf('https://www.albamon.com/jobs/detail/1')).toBe('알바몬')
    expect(siteOf('not a url')).toBe('원문')
  })
  it('5초 안에 돌아오면 묻지 않고, 그 뒤엔 한 번만 묻는다', () => {
    const t = Date.now()
    rememberLeave({ kind: 'alba', refId: 'daangn-7novieaiynx7', title: '엑셀 도와 주실분', url: URL1 }, t)
    expect(dueOnReturn(t + 3000)).toEqual([])
    expect(dueOnReturn(t + 6000).map((p) => p.site)).toEqual(['당근'])
    markAsked(['daangn-7novieaiynx7'])
    expect(dueOnReturn(t + 9000)).toEqual([])
    expect(readPending(t + 9000)).toHaveLength(1) // /me 목록에는 남는다
  })
  it('같은 공고는 하나로, 답하면 지운다, 7일 지나면 사라진다', () => {
    const t = Date.now()
    rememberLeave({ kind: 'alba', refId: 'a', title: 'A', url: URL1 }, t)
    rememberLeave({ kind: 'alba', refId: 'a', title: 'A', url: URL1 }, t + 1000)
    expect(readPending(t + 2000)).toHaveLength(1)
    expect(readPending(t + 8 * 86400_000)).toHaveLength(0)
    forget('a')
    expect(readPending(t + 2000)).toHaveLength(0)
  })
})

describe('묻기 끄기', () => {
  it('끄면 나가도 기억하지 않는다', () => {
    setPromptOff(true)
    expect(promptOff()).toBe(true)
    rememberLeave({ kind: 'alba', refId: 'z', title: 'Z', url: URL1 })
    expect(readPending()).toHaveLength(0)
    setPromptOff(false)
    rememberLeave({ kind: 'alba', refId: 'z', title: 'Z', url: URL1 })
    expect(readPending()).toHaveLength(1)
  })
})
