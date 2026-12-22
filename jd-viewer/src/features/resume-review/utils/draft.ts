import type { ReasonCode } from '../api'

/** 점검 제안에 대한 내 선택 — 문서에서 직접 고쳤으면 edited, 제안대로 바꿨으면 accepted, 넘겼으면 rejected. */
export type Decision = {
  action: 'accepted' | 'edited' | 'rejected'
  reason?: ReasonCode
}
export type Decisions = Record<number, Decision | undefined>

/** 서버가 기억하는 내 마지막 반응 → 화면의 선택(처리한 제안은 검토 메모에서 빠진다). */
export function decisionsFromReactions(reactions: { item_id: number; action: Decision['action']; reason_code: ReasonCode | null }[]): Decisions {
  const out: Decisions = {}
  for (const r of reactions) out[r.item_id] = { action: r.action, reason: r.reason_code ?? undefined }
  return out
}
