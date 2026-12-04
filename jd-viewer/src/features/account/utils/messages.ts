/** 메시지함 안 읽은 수 — 탭 배지(`/api/account/messages/unread`). */
export async function fetchUnread(): Promise<number> {
  const r = await fetch('/api/account/messages/unread', { credentials: 'same-origin' })
  if (!r.ok) throw new Error(String(r.status))
  return ((await r.json()) as { unread: number }).unread
}

/** 새 메시지가 들어왔다(팝업이 쏜다) — 메시지함·탭 배지가 듣고 다시 읽는다. detail: { unread } */
export const MESSAGES_EVENT = 'messages:new'

/** 지원 기록이 바뀌었다(원문 지원 확인으로 담음 등) — /me 가 다시 읽는다. */
export const APPS_EVENT = 'applications:changed'
