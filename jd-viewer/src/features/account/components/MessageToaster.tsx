import { useCallback, useEffect, useRef, useState } from 'react'
import { navigate } from '../../../utils/navigation'
import { useAccount } from '../hooks/useAccount'
import { MESSAGES_EVENT } from '../utils/messages'

/**
 * 새 메시지 팝업 — 화면 오른쪽 아래. 로그인한 동안 어느 화면에서든 뜬다.
 * 언제 묻나: 처음엔 기준점(가장 새 id)만 잡고(옛 메시지로 팝업을 띄우지 않는다), 그 뒤로
 *  ① 웹 푸시가 오면 서비스 워커가 알려 줄 때 바로 ② 창으로 돌아올 때 ③ 보이는 동안 20초마다.
 * 새 메시지가 있으면 `messages:new` 이벤트도 쏴서 메시지함·배지가 같이 갱신된다.
 */
type Item = { id: number; sender: string | null; title: string; body: string | null; application: { title: string } | null }
type Since = { items: Item[]; unread: number; latest_id: number }

const POLL_MS = 20_000
const SHOW_MS = 10_000
const MAX = 3

export function MessageToaster() {
  const { ready, user } = useAccount()
  const [toasts, setToasts] = useState<Item[]>([])
  const last = useRef<number | null>(null)
  const busy = useRef(false)

  const check = useCallback(async () => {
    if (busy.current || last.current == null) return
    busy.current = true
    try {
      const r = await fetch(`/api/account/messages/since?after=${last.current}`, { credentials: 'same-origin' })
      if (!r.ok) return
      const d = (await r.json()) as Since
      if (d.items.length) {
        last.current = Math.max(last.current, ...d.items.map((i) => i.id))
        setToasts((t) => [...d.items.slice(0, MAX), ...t].slice(0, MAX))
        window.dispatchEvent(new CustomEvent(MESSAGES_EVENT, { detail: { unread: d.unread } }))
      }
    } catch {
      /* 다음 회차에 다시 */
    } finally {
      busy.current = false
    }
  }, [])

  // 기준점 잡기 — 로그인 사람이 바뀌면 다시
  useEffect(() => {
    last.current = null
    if (!ready || !user) return
    let live = true
    fetch('/api/account/messages/unread', { credentials: 'same-origin' })
      .then((r) => (r.ok ? r.json() : null))
      .then((d: { latest_id?: number } | null) => {
        if (live && d) last.current = d.latest_id ?? 0
      })
      .catch(() => {})
    return () => {
      live = false
    }
  }, [ready, user])

  // 20초마다(보일 때만) · 창으로 돌아올 때 · 푸시가 왔을 때 · 이 창에서 메시지를 저장했을 때
  useEffect(() => {
    if (!ready || !user) return
    const tick = () => document.visibilityState === 'visible' && void check()
    const id = window.setInterval(tick, POLL_MS)
    const onSw = (e: MessageEvent) => e.data?.type === 'push' && void check()
    window.addEventListener('focus', tick)
    document.addEventListener('visibilitychange', tick)
    navigator.serviceWorker?.addEventListener('message', onSw)
    return () => {
      window.clearInterval(id)
      window.removeEventListener('focus', tick)
      document.removeEventListener('visibilitychange', tick)
      navigator.serviceWorker?.removeEventListener('message', onSw)
    }
  }, [ready, user, check])

  if (!toasts.length) return null
  return (
    <div aria-live="polite" className="flex flex-col gap-2">
      {toasts.map((t) => (
        <Toast key={t.id} t={t} onClose={() => setToasts((x) => x.filter((y) => y.id !== t.id))} />
      ))}
    </div>
  )
}

/** 본문 미리보기 — 링크·꼬리표를 빼고, 제목과 같은 줄은 건너뛴다. */
function preview(t: Item): string {
  const lines = (t.body ?? '')
    .split(/\r?\n/)
    .map((l) => l.replace(/https?:\/\/\S+/g, '').replace(/^\s*(\[[^\]]{1,12}\]\s*)+/, '').trim())
    .filter((l) => l && l !== t.title.replace(/…$/, '') && !t.title.startsWith(l))
  return lines[0] ?? ''
}

function Toast({ t, onClose }: { t: Item; onClose: () => void }) {
  const [hover, setHover] = useState(false)
  useEffect(() => {
    if (hover) return
    const id = window.setTimeout(onClose, SHOW_MS)
    return () => window.clearTimeout(id)
  }, [hover, onClose])
  const open = () => {
    onClose()
    navigate('/me?tab=inbox')
  }
  return (
    <div
      role="status"
      onMouseEnter={() => setHover(true)}
      onMouseLeave={() => setHover(false)}
      className="pointer-events-auto animate-[toast-in_.2s_ease-out] rounded-xl border border-[#e4e4e4] bg-white p-4 shadow-[0_8px_28px_rgba(0,0,0,.14)]"
    >
      <div className="flex items-start gap-3">
        <span className="mt-1.5 h-2 w-2 shrink-0 rounded-full bg-(--color-navy)" aria-hidden />
        <div className="min-w-0 flex-1">
          <p className="truncate text-sm text-[#666]">
            새 메시지 · <span className="font-medium text-[#272727]">{t.sender ?? '알림'}</span>
            {t.application && <> → {t.application.title}</>}
          </p>
          <p className="mt-0.5 line-clamp-2 text-base font-bold text-[#272727] break-keep">{t.title}</p>
          {preview(t) && <p className="mt-0.5 line-clamp-1 text-sm text-[#666]">{preview(t)}</p>}
          <button type="button" onClick={open} className="mt-2 h-8 rounded-[16px] bg-(--color-navy) px-3 text-sm font-medium text-white">
            메시지함에서 보기
          </button>
        </div>
        <button type="button" onClick={onClose} aria-label="닫기" className="-mt-1 -mr-1 grid h-8 w-8 shrink-0 place-items-center text-lg text-[#666]">
          ×
        </button>
      </div>
    </div>
  )
}
