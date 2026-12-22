import { useCallback, useEffect, useRef, useState } from 'react'
import { reviewApi, ReviewError, type ReviewJob } from '../api'
import { nextDelayMs } from '../utils/polling'
import { isActive, requestUi, type RequestUi } from '../utils/reviewState'

/**
 * 진행 중인 점검을 다시 묻는다 — 간격은 서버의 `poll_after_s`(없으면 3 → 5 → 10초), 접수 15분 뒤에는 자동 확인을 멈춘다
 * (그 뒤로는 '지금 확인'을 누를 때마다 한 번 묻는다).
 * 탭이 가려지면 묻지 않고, 돌아오면 바로 한 번 묻고 이어 간다. 끝 상태가 되면 멈춘다.
 * 점검은 서버에서 돌기 때문에 이 화면을 떠나도 계속된다 — 여기서는 보여 주기만 한다.
 *
 * `seed` 는 목록에서 이미 받은 그 점검(같은 id 일 때만 쓴다). 끝난 점검이면 아무것도 묻지 않는다.
 */
export function useReviewJob(seed: ReviewJob | null, onSettled?: (job: ReviewJob) => void) {
  const [polled, setPolled] = useState<ReviewJob | null>(null)
  const [stopped, setStopped] = useState(false)
  const [error, setError] = useState<RequestUi | null>(null)
  const [round, setRound] = useState(0)
  const settled = useRef(onSettled)
  useEffect(() => {
    settled.current = onSettled
  })

  const seedId = seed?.id ?? null
  // 받은 것 중 이 점검의 것만 쓴다(다른 점검으로 바뀌면 옛 응답은 버린다).
  const job = polled && polled.id === seedId ? polled : seed
  const active = isActive(job)

  useEffect(() => {
    if (seedId == null || !active) return
    let live = true
    let timer: number | undefined
    // 15분은 점검을 접수한 때(created_at)부터 센다 — 나갔다 돌아와도 같은 기준. 시각을 못 읽으면 지금부터.
    const created = Date.parse(job?.created_at ?? '')
    const started = Number.isFinite(created) ? created : Date.now()

    const schedule = (pollAfter: number | null) => {
      const delay = nextDelayMs(Date.now() - started, pollAfter)
      if (delay == null) {
        setStopped(true)
        return
      }
      timer = window.setTimeout(() => void tick(), delay)
    }
    const tick = async () => {
      if (!live || document.hidden) return
      try {
        const j = await reviewApi.getReview(seedId)
        if (!live) return
        setPolled(j)
        setError(null)
        if (!isActive(j)) {
          settled.current?.(j)
          return
        }
        schedule(j.poll_after_s)
      } catch (e) {
        if (!live) return
        const ui: RequestUi = e instanceof ReviewError ? requestUi(e) : { name: 'error' }
        setError(ui)
        // 로그인이 풀렸거나 점검이 사라졌으면(이력서 삭제 등) 더 묻지 않는다. 그 밖의 실패는 같은 간격으로 다시 묻는다.
        if (ui.name === 'login' || ui.name === 'not_enabled') return
        schedule(null)
      }
    }
    const onVisible = () => {
      window.clearTimeout(timer)
      if (!document.hidden) void tick()
    }
    document.addEventListener('visibilitychange', onVisible)
    // '지금 확인'을 눌러 다시 건 것이면 바로 묻는다. 처음에는 방금 받은 값이 있으니 한 간격 뒤에 묻는다.
    if (round > 0) void tick()
    else schedule(job?.poll_after_s ?? null)
    return () => {
      live = false
      window.clearTimeout(timer)
      document.removeEventListener('visibilitychange', onVisible)
    }
    // job 의 다른 칸이 바뀔 때마다 다시 걸지 않는다 — 점검 id·진행 여부·'지금 확인' 횟수만 본다.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [seedId, active, round])

  /** 15분 뒤 멈춘 자동 확인을 사람이 다시 건다(한 번 묻고 이어 간다). */
  const checkNow = useCallback(() => {
    setStopped(false)
    setRound((n) => n + 1)
  }, [])

  return { job, stopped: stopped && active, error, checkNow }
}
