import { useCallback, useEffect, useSyncExternalStore } from 'react'
import { accountApi, type GoalReport, type GoalSize } from '../api'
import { useAccount } from './useAccount'

/** 내 목표(`/api/account/goal`) — ⑥ 목표 구역과 ③ 보기 설정(목표 규모만)이 같은 응답 하나를 읽는다.
 *  다시 판정 시뮬레이션이 도는 동안(sims_status running)만 3초마다 다시 묻는다. */
const POLL_MS = 3000
type State = { uid: number | null; data: GoalReport | null; error: string }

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
  accountApi.goal().then(
    (data) => state.uid === uid && set({ data, error: '' }),
    (e: Error) => state.uid === uid && set({ error: e.message }),
  )
}

export function useGoal() {
  const { ready, user } = useAccount()
  const uid = user?.id ?? null
  const s = useSyncExternalStore(subscribe, snapshot, snapshot)
  const running = s.data?.sims_status === 'running'

  useEffect(() => {
    if (ready && uid != null && state.uid !== uid) load(uid)
  }, [ready, uid])

  useEffect(() => {
    if (uid == null || !running) return
    const t = window.setInterval(() => load(uid), POLL_MS)
    return () => window.clearInterval(t)
  }, [uid, running])

  const choose = useCallback(async (size: GoalSize | null) => {
    try {
      set({ data: await accountApi.saveGoal(size), error: '' })
    } catch (e) {
      set({ error: e instanceof Error ? e.message : '목표를 저장하지 못했어요' })
    }
  }, [])

  const mine = uid != null && s.uid === uid
  return { goal: mine ? s.data : null, error: mine ? s.error : '', choose }
}
