import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { Autosaver, autosaveText, type AutosaveState } from './autosave'

function setup(put: (rev: number) => Promise<number>) {
  const seen: AutosaveState[] = []
  const s = new Autosaver(put, (x) => seen.push(x), 2000)
  return { s, seen }
}

describe('Autosaver', () => {
  beforeEach(() => vi.useFakeTimers())
  afterEach(() => vi.useRealTimers())

  it('debounces typing into one save 2 s after the last key', async () => {
    const put = vi.fn(async (rev: number) => rev + 1)
    const { s } = setup(put)
    s.touch()
    await vi.advanceTimersByTimeAsync(1500)
    s.touch()
    await vi.advanceTimersByTimeAsync(1500)
    expect(put).not.toHaveBeenCalled()
    expect(s.state.status).toBe('pending')
    expect(s.unsafe).toBe(true)
    await vi.advanceTimersByTimeAsync(600)
    expect(put).toHaveBeenCalledTimes(1)
    expect(put).toHaveBeenLastCalledWith(0, null)
    expect(s.state.status).toBe('saved')
    expect(s.unsafe).toBe(false)
    s.touch()
    await s.flush()                                   // 칸을 떠나면 바로
    expect(put).toHaveBeenLastCalledWith(1, null)
  })

  it('sends one at a time and follows up with what changed meanwhile', async () => {
    let release: (v: number) => void = () => {}
    const put = vi.fn((rev: number) => new Promise<number>((ok) => (release = () => ok(rev + 1))))
    const { s } = setup(put)
    s.touch()
    const first = s.flush()
    s.touch()                                          // 보내는 중에 고침
    await vi.advanceTimersByTimeAsync(2500)
    expect(put).toHaveBeenCalledTimes(1)
    release(0)
    await first
    expect(s.state.status).toBe('pending')
    await vi.advanceTimersByTimeAsync(2000)
    expect(put).toHaveBeenCalledTimes(2)
    expect(put).toHaveBeenLastCalledWith(1, null)
    release(0)
    await vi.advanceTimersByTimeAsync(0)
    expect(s.state.status).toBe('saved')
  })

  it('stops on 409 until the member overwrites with the server rev', async () => {
    const put = vi.fn(async (rev: number) => {
      if (rev === 0) throw { status: 409, code: 'conflict', currentRev: 7 }
      return rev + 1
    })
    const { s } = setup(put)
    s.touch()
    await s.flush()
    expect(s.state.status).toBe('conflict')
    expect(autosaveText(s.state)).toContain('다른 창')
    s.touch()
    await vi.advanceTimersByTimeAsync(5000)
    expect(put).toHaveBeenCalledTimes(1)              // 충돌 중에는 저절로 덮어쓰지 않는다
    expect(s.unsafe).toBe(true)
    await s.overwrite()
    expect(put).toHaveBeenLastCalledWith(7, null)
    expect(s.state.status).toBe('saved')
  })

  it('reports failure without retrying by itself, and retries on demand', async () => {
    let ok = false
    const put = vi.fn(async (rev: number) => {
      if (!ok) throw { status: 400, code: 'rrn', currentRev: null }
      return rev + 1
    })
    const { s } = setup(put)
    s.touch()
    await s.flush()
    expect(s.state).toMatchObject({ status: 'failed', reason: 'rrn' })
    expect(autosaveText(s.state)).toBe('자동 저장 못 함 — 주민등록번호처럼 보이는 숫자가 있어요')
    await vi.advanceTimersByTimeAsync(10000)
    expect(put).toHaveBeenCalledTimes(1)
    expect(s.unsafe).toBe(true)
    ok = true
    await s.retry()
    expect(s.state.status).toBe('saved')
    expect(autosaveText(s.state)).toMatch(/^자동 저장됨 \d{2}:\d{2}$/)
  })

  it('stop() waits for the save in flight and sends nothing after it', async () => {
    const put = vi.fn(async (rev: number) => rev + 1)
    const { s } = setup(put)
    s.setRev(4)
    s.touch()
    void s.flush()
    s.touch()
    await s.stop()
    await vi.advanceTimersByTimeAsync(5000)
    expect(put).toHaveBeenCalledTimes(1)
    expect(put).toHaveBeenLastCalledWith(4, null)
    expect(s.unsafe).toBe(false)
    s.resume()
    await vi.advanceTimersByTimeAsync(2000)
    expect(put).toHaveBeenCalledTimes(2)
  })
})
