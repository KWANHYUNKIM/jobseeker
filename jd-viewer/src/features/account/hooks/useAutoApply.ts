import { useCallback, useEffect, useSyncExternalStore } from 'react'
import { accountApi, type AutoOverview } from '../api'
import { useAccount } from './useAccount'

/**
 * 자동 지원(`/api/account/auto-apply`) — 홈 ⑤ 구역·지원 준비 칸의 '자동으로 내기'·내 정보 탭이 같은 응답 하나를 같이 읽는다.
 * 바꾸면 AUTO_EVENT 로 다시 받고, 대기·진행 중인 일감이 있으면 도우미가 보고할 때까지 10초마다 다시 묻는다.
 */
export const AUTO_EVENT = 'auto-apply:changed'
const POLL_MS = 10_000
type State = { uid: number | null; data: AutoOverview | null; error: string }

let state: State = { uid: null, data: null, error: '' }
const listeners = new Set<() => void>()
const set = (next: Partial<State>) => {
  state = { ...state, ...next }
  listeners.forEach((l) => l())
}
const subscribe = (l: () => void) => {
  listeners.add(l)
  return () => listeners.delete(l)
}
const snapshot = () => state

function load(uid: number) {
  if (state.uid !== uid) set({ uid, data: null, error: '' })
  accountApi.autoApply().then(
    (data) => state.uid === uid && set({ data, error: '' }),
    (e: Error) => state.uid === uid && set({ error: e.message }),
  )
}

export function useAutoApply() {
  const { ready, user } = useAccount()
  const uid = user?.id ?? null
  const s = useSyncExternalStore(subscribe, snapshot, snapshot)
  const busy = !!s.data?.jobs.some((j) => j.status === 'queued' || j.status === 'running')

  useEffect(() => {
    if (!ready || uid == null) return
    load(uid)
    const again = () => load(uid)
    window.addEventListener(AUTO_EVENT, again)
    return () => window.removeEventListener(AUTO_EVENT, again)
  }, [ready, uid])

  useEffect(() => {
    if (uid == null || !busy) return
    const t = window.setInterval(() => load(uid), POLL_MS)
    return () => window.clearInterval(t)
  }, [uid, busy])

  /** 서버를 바꾸는 일 하나를 하고 다시 받는다(실패하면 오류 글을 돌려준다). */
  const act = useCallback(async (fn: () => Promise<unknown>): Promise<string> => {
    try {
      await fn()
      window.dispatchEvent(new Event(AUTO_EVENT))
      return ''
    } catch (e) {
      return e instanceof Error ? e.message : '요청이 실패했어요'
    }
  }, [])

  const mine = uid != null && s.uid === uid
  return { data: mine ? s.data : null, error: mine ? s.error : '', act }
}
