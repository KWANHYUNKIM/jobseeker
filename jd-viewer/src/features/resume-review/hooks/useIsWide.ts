import { useSyncExternalStore } from 'react'

const QUERY = '(min-width: 1280px)'

function subscribe(cb: () => void): () => void {
  const m = window.matchMedia(QUERY)
  m.addEventListener('change', cb)
  return () => m.removeEventListener('change', cb)
}

/** 1280 이상(2단)인가 — `/me` 지원 기록 탭과 같은 분기점(xl). 카드를 한 벌만 그리려고 CSS 가 아니라 여기서 가른다. */
export function useIsWide(): boolean {
  return useSyncExternalStore(
    subscribe,
    () => window.matchMedia(QUERY).matches,
    () => true,
  )
}
