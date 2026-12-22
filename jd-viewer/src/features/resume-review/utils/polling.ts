/**
 * 점검 진행을 다시 묻는 간격 — 서버가 `poll_after_s` 를 주면 그것을 따르고, 없으면 같은 표를 쓴다:
 * 3초 → 30초 지나면 5초 → 2분 지나면 10초, 15분이 되면 자동 확인을 멈춘다(사람이 '지금 확인'을 누른다).
 * 화면에 보이는 진행은 늘 서버가 준 값이다 — 여기서 시간을 재서 진행을 꾸미지 않는다.
 */
export const POLL_STOP_MS = 15 * 60 * 1000
const MIN_S = 1
const MAX_S = 60

/** 기본 표 — 묻기 시작한 뒤 지난 시간(ms)으로 다음 간격(초). */
export function scheduleSeconds(elapsedMs: number): number {
  if (elapsedMs < 30_000) return 3
  if (elapsedMs < 120_000) return 5
  return 10
}

/** 다음에 물을 때까지의 ms. 15분이 지났으면 null(자동 확인 끝). */
export function nextDelayMs(elapsedMs: number, serverPollAfterS?: number | null): number | null {
  if (elapsedMs >= POLL_STOP_MS) return null
  const s =
    typeof serverPollAfterS === 'number' && Number.isFinite(serverPollAfterS) && serverPollAfterS > 0
      ? Math.min(MAX_S, Math.max(MIN_S, serverPollAfterS))
      : scheduleSeconds(elapsedMs)
  return Math.round(s * 1000)
}
