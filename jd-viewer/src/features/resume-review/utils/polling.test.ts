import { describe, expect, it } from 'vitest'
import { nextDelayMs, POLL_STOP_MS, scheduleSeconds } from './polling'

describe('scheduleSeconds — 3초 → 30초 뒤 5초 → 2분 뒤 10초', () => {
  it.each([
    [0, 3],
    [29_999, 3],
    [30_000, 5],
    [119_999, 5],
    [120_000, 10],
    [14 * 60_000, 10],
  ])('%i ms 뒤에는 %i초', (elapsed, s) => {
    expect(scheduleSeconds(elapsed)).toBe(s)
  })
})

describe('nextDelayMs', () => {
  it('서버가 준 poll_after_s 를 먼저 따른다', () => {
    expect(nextDelayMs(0, 5)).toBe(5000)
    expect(nextDelayMs(200_000, 3)).toBe(3000)
  })
  it('서버 값이 없거나 이상하면 같은 표로 간다', () => {
    expect(nextDelayMs(0, null)).toBe(3000)
    expect(nextDelayMs(40_000, undefined)).toBe(5000)
    expect(nextDelayMs(130_000, 0)).toBe(10_000)
    expect(nextDelayMs(0, Number.NaN)).toBe(3000)
    expect(nextDelayMs(0, -4)).toBe(3000)
  })
  it('서버 값은 1~60초로 가둔다', () => {
    expect(nextDelayMs(0, 0.2)).toBe(1000)
    expect(nextDelayMs(0, 3600)).toBe(60_000)
  })
  it('15분이 되면 자동 확인을 멈춘다(null) — 서버가 간격을 줘도', () => {
    expect(nextDelayMs(POLL_STOP_MS - 1, null)).toBe(10_000)
    expect(nextDelayMs(POLL_STOP_MS, null)).toBeNull()
    expect(nextDelayMs(POLL_STOP_MS + 5000, 3)).toBeNull()
  })
})
