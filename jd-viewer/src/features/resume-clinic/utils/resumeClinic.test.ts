import { describe, expect, it } from 'vitest'
import { durationLabel, filterItems, groupCounts, type ClinicItem } from './resumeClinic'

const item = (id: string, groups: string[], topic: ClinicItem['topic'] = 'resume'): ClinicItem => ({
  id, source: 'youtube', url: `https://www.youtube.com/watch?v=${id}`, title: id, channel: null,
  published_on: '2026-10-01', duration_s: 600, groups, topic, takeaway: null, takeaway_basis: null,
})

describe('resume clinic filters', () => {
  const items = [item('a', ['백엔드']), item('b', ['공통']), item('c', ['데이터'], 'portfolio')]

  it('a job group shows its own cards plus common cards', () => {
    expect(filterItems(items, '백엔드', null).map((i) => i.id)).toEqual(['a', 'b'])
    expect(filterItems(items, '공통', null).map((i) => i.id)).toEqual(['b'])
  })

  it('topic is a separate axis', () => {
    expect(filterItems(items, null, 'portfolio').map((i) => i.id)).toEqual(['c'])
  })

  it('empty groups stay with 0', () => {
    const c = groupCounts(items)
    expect(c['게임']).toBe(0)
    expect(c['백엔드']).toBe(1)
  })

  it('formats durations', () => {
    expect(durationLabel(779)).toBe('12:59')
    expect(durationLabel(3725)).toBe('1:02:05')
    expect(durationLabel(null)).toBeNull()
  })
})
