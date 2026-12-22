import { useEffect, useLayoutEffect, useState } from 'react'
import { reviewApi, ReviewError, type DraftPut, type DraftTarget } from '../api'
import { AUTOSAVE_IDLE, Autosaver, type AutosaveState } from '../utils/autosave'

/**
 * 적는 중인 폼을 서버 초안(027)에 자동 저장한다 — 브라우저 저장소에는 두지 않는다.
 * `read` 는 보낼 때마다 지금 폼을 읽는다(글은 이 훅에 쌓이지 않는다).
 * 탭이 가려지면 바로 보내고, 잃을 것이 있을 때만(예약·보내는 중·실패·충돌) 창 닫기를 한 번 묻는다.
 */
export function useAutosave(target: DraftTarget, read: () => Omit<DraftPut, 'rev'>): { state: AutosaveState; saver: Autosaver } {
  const [state, setState] = useState<AutosaveState>(AUTOSAVE_IDLE)
  const [saver] = useState(
    () =>
      new Autosaver(
        async (rev, payload) => {
          try {
            return (await reviewApi.putDraft(target, { ...(payload as Omit<DraftPut, 'rev'>), rev })).rev
          } catch (e) {
            const err = e instanceof ReviewError ? e : new ReviewError(0, 'network', '')
            throw { status: err.status, code: err.status === 401 ? 'login' : err.code || 'network', currentRev: err.currentRev }
          }
        },
        setState,
      ),
  )

  // 보낼 때 읽을 지금 폼 — 렌더마다 바꿔 끼운다(자동 저장기는 한 번만 만든다).
  useLayoutEffect(() => {
    saver.setRead(read)
  })

  useEffect(() => {
    const hide = () => {
      if (document.visibilityState === 'hidden') void saver.flush()
    }
    const warn = (e: BeforeUnloadEvent) => {
      if (saver.unsafe) e.preventDefault()
    }
    document.addEventListener('visibilitychange', hide)
    window.addEventListener('beforeunload', warn)
    return () => {
      document.removeEventListener('visibilitychange', hide)
      window.removeEventListener('beforeunload', warn)
    }
  }, [saver])

  useEffect(() => () => saver.dispose(), [saver])
  return { state, saver }
}
