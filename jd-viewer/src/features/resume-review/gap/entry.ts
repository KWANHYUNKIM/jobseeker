import { GapError, gapApi } from './api'

type Entry = { resumeId: number | null } | null
const ENTRY_TTL_MS = 60_000

/**
 * 문지기 답 — 회원마다 1분 들고 있는다(공고를 여러 개 열어도 다시 묻지 않게). 실패는 들고 있지 않는다:
 * 404·401·403(이 계정에 안 열림)만 '안 보임'으로 잠깐 기억하고, 네트워크 오류는 다음 공고에서 다시 묻는다(R5 low).
 * 이력서를 처음 적은 뒤에도 1분 안에 '내 이력서와 견주기' 로 바뀐다.
 */
let cached: { uid: number; at: number; p: Promise<Entry> } | null = null
export function entryFor(uid: number, fetch: () => Promise<{ resumeId: number | null }> = gapApi.entry, now = Date.now()): Promise<Entry> {
  if (cached && cached.uid === uid && now - cached.at < ENTRY_TTL_MS) return cached.p
  const mine = { uid, at: now, p: Promise.resolve(null as Entry) }
  mine.p = fetch().then(
    (r) => r,
    (e: unknown) => {
      if (!(e instanceof GapError && [401, 403, 404].includes(e.status)) && cached === mine) cached = null
      return null
    },
  )
  cached = mine
  return mine.p
}
export function resetEntryCache() {
  cached = null
}
