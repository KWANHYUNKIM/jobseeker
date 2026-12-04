import { useEffect, useRef } from 'react'
import type { PreferencesState } from '../../account/hooks/usePreferences'
import type { CompanySize } from '../../../types'
import type { FilterState } from '../utils/filter'

type Board = { filter: FilterState; setFilter: (f: FilterState | ((f: FilterState) => FilterState)) => void }

const AXES = ['roles', 'careers', 'regions', 'sizes', 'stacks'] as const

function same(a: Set<string>, b: string[]): boolean {
  return a.size === b.length && b.every((x) => a.has(x))
}

/**
 * 관심 분야를 잡 리스트 필터의 처음 값으로 심는다 — 사람이 이미 고른 축이 있으면 건드리지 않는다.
 * '전체 보기'(active=false)로 끄면 우리가 심은 값만 걷어 낸다(사람이 그 뒤에 바꾼 축은 남긴다).
 */
export function usePreferenceSeed(board: Board, p: PreferencesState) {
  const seeded = useRef<Record<string, string[]> | null>(null)
  const { filter, setFilter } = board
  const prefs = p.prefs

  useEffect(() => {
    if (!p.loaded) return
    if (p.active && prefs && !seeded.current) {
      const untouched = AXES.every((k) => filter[k].size === 0)
      if (!untouched) return
      const seed = { roles: prefs.roles, careers: prefs.careers, regions: prefs.regions, sizes: prefs.sizes, stacks: prefs.stacks }
      seeded.current = seed
      setFilter((f) => ({
        ...f,
        roles: new Set(seed.roles),
        careers: new Set(seed.careers),
        regions: new Set(seed.regions),
        sizes: new Set(seed.sizes as CompanySize[]),
        stacks: new Set(seed.stacks),
      }))
      return
    }
    if (!p.active && seeded.current) {
      const seed = seeded.current
      seeded.current = null
      setFilter((f) => {
        const next = { ...f }
        for (const k of AXES) if (same(f[k] as Set<string>, seed[k])) (next as Record<string, unknown>)[k] = new Set()
        return next
      })
    }
    // filter 는 '처음 한 번'을 가리는 데만 본다 — 사람이 필터를 바꿀 때마다 다시 심지 않는다.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [p.loaded, p.active, prefs])

  // 관심 분야를 새로 저장하면 다시 심는다
  const savedAt = prefs?.updated_at ?? null
  const lastSaved = useRef(savedAt)
  useEffect(() => {
    if (lastSaved.current === savedAt) return
    lastSaved.current = savedAt
    if (p.active && prefs) {
      seeded.current = { roles: prefs.roles, careers: prefs.careers, regions: prefs.regions, sizes: prefs.sizes, stacks: prefs.stacks }
      setFilter((f) => ({
        ...f,
        roles: new Set(prefs.roles),
        careers: new Set(prefs.careers),
        regions: new Set(prefs.regions),
        sizes: new Set(prefs.sizes as CompanySize[]),
        stacks: new Set(prefs.stacks),
      }))
    }
  }, [savedAt, p.active, prefs, setFilter])
}
