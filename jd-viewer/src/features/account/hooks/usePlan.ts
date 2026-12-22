import { useEffect, useSyncExternalStore } from 'react'
import { accountApi, type Plan } from '../api'
import { APPS_EVENT } from '../utils/messages'
import { useAccount } from './useAccount'

/**
 * 홈 플랜(`/api/account/plan`) — 헤더의 숫자 배지와 홈 맨 위 플랜이 같은 응답 하나를 같이 읽는다(요청 한 번).
 * 지원 기록이 바뀌면(APPS_EVENT)·관심 공고를 담으면(jd-stars:changed)·창으로 돌아오면 다시 받는다.
 * 서버가 큐 앞쪽 공고를 판정하느라 몇 초 걸릴 수 있다 — 받는 동안 이전 값을 그대로 보인다.
 */
type State = { uid: number | null; plan: Plan | null; error: boolean; loading: boolean }

const STARS_EVENT = 'jd-stars:changed'
const REFRESH_GAP_MS = 30_000
let state: State = { uid: null, plan: null, error: false, loading: false }
let fetchedAt = 0
let seq = 0
const listeners = new Set<() => void>()

function set(next: Partial<State>) {
  state = { ...state, ...next }
  listeners.forEach((l) => l())
}

function load(uid: number, force = false) {
  if (!force && state.uid === uid && (state.loading || Date.now() - fetchedAt < REFRESH_GAP_MS)) return
  const my = ++seq
  set(state.uid === uid ? { loading: true } : { uid, plan: null, error: false, loading: true })
  accountApi.plan().then(
    (plan) => {
      if (my !== seq) return
      fetchedAt = Date.now()
      set({ plan, error: false, loading: false })
    },
    () => my === seq && set({ error: true, loading: false }),
  )
}

const subscribe = (l: () => void) => {
  listeners.add(l)
  return () => listeners.delete(l)
}
const snapshot = () => state

export function usePlan() {
  const { ready, user } = useAccount()
  const uid = user?.id ?? null
  const s = useSyncExternalStore(subscribe, snapshot, snapshot)

  useEffect(() => {
    if (!ready || uid == null) return
    load(uid)
    const again = () => load(uid, true)
    const soft = () => load(uid)
    window.addEventListener(APPS_EVENT, again)
    window.addEventListener(STARS_EVENT, again)
    window.addEventListener('focus', soft)
    return () => {
      window.removeEventListener(APPS_EVENT, again)
      window.removeEventListener(STARS_EVENT, again)
      window.removeEventListener('focus', soft)
    }
  }, [ready, uid])

  const mine = uid != null && s.uid === uid
  return {
    plan: mine ? s.plan : null,
    error: mine && s.error,
    loading: uid != null && (!mine || s.loading),
    reload: () => uid != null && load(uid, true),
  }
}
