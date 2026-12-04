import { useCallback, useEffect, useState } from 'react'
import { navigate } from '../../../utils/navigation'
import { accountApi, AccountError } from '../api'
import { useAccount } from '../hooks/useAccount'
import { APPS_EVENT } from '../utils/messages'
import { dueOnReturn, forget, markAsked, PENDING_EVENT, readPending, type Pending } from '../utils/pendingApply'

/**
 * 원문(당근·알바천국…)에서 지원하고 돌아오면 묻는다 — "당근에서 지원하셨나요? 지원 기록에 담을까요?"
 * 다른 사이트의 로그인·지원 여부는 브라우저가 보여 주지 않아(교차 출처 보안) '지원 화면으로 나간 사실'만 기억한다.
 *  · ReturnPrompt: 어느 화면이든 돌아온 순간 오른쪽 아래에 한 번
 *  · PendingApplies: /me 지원 기록 위에 — 답하지 않은 것 모두
 */

function ago(at: number): string {
  const m = Math.round((Date.now() - at) / 60000)
  if (m < 1) return '방금'
  if (m < 60) return `${m}분 전`
  const h = Math.round(m / 60)
  return h < 24 ? `${h}시간 전` : `${Math.round(h / 24)}일 전`
}

/** 담기 — 로그인 전이면 로그인으로 보내고(기억은 남겨 /me 에서 다시 묻는다), 이미 담긴 공고면 그대로 지운다. */
function useConfirm() {
  const { user } = useAccount()
  const [busy, setBusy] = useState<string | null>(null)
  const [msg, setMsg] = useState<Record<string, string>>({})
  const confirm = useCallback(
    async (p: Pending) => {
      if (!user) {
        navigate('/login?next=/me')
        return
      }
      setBusy(p.refId)
      try {
        await accountApi.addApplication({ ref_kind: p.kind, ref_id: p.refId, title: p.title, company: p.company ?? null, url: p.url })
        forget(p.refId)
        window.dispatchEvent(new Event(APPS_EVENT))
      } catch (e) {
        const err = e as AccountError
        if (err.status === 409 || /이미/.test(err.message)) {
          forget(p.refId)
          window.dispatchEvent(new Event(APPS_EVENT))
        } else setMsg((m) => ({ ...m, [p.refId]: err.message || '담지 못했어요. 다시 시도해 주세요.' }))
      } finally {
        setBusy(null)
      }
    },
    [user],
  )
  return { user, busy, msg, confirm }
}

export function ReturnPrompt() {
  const [items, setItems] = useState<Pending[]>([])
  const { user, busy, msg, confirm } = useConfirm()

  useEffect(() => {
    const check = () => {
      if (document.visibilityState !== 'visible') return
      const due = dueOnReturn()
      if (!due.length) return
      markAsked(due.map((p) => p.refId))
      setItems((cur) => [...due, ...cur.filter((c) => !due.some((d) => d.refId === c.refId))].slice(0, 2))
    }
    window.addEventListener('focus', check)
    document.addEventListener('visibilitychange', check)
    return () => {
      window.removeEventListener('focus', check)
      document.removeEventListener('visibilitychange', check)
    }
  }, [])
  useEffect(() => {
    const sync = () => setItems((cur) => cur.filter((c) => readPending().some((p) => p.refId === c.refId)))
    window.addEventListener(PENDING_EVENT, sync)
    return () => window.removeEventListener(PENDING_EVENT, sync)
  }, [])

  const close = (id: string) => setItems((cur) => cur.filter((c) => c.refId !== id))
  return (
    <>
      {items.map((p) => (
        <div key={p.refId} role="dialog" aria-label={`${p.site} 지원 확인`} className="pointer-events-auto animate-[toast-in_.2s_ease-out] rounded-xl border border-[#e4e4e4] bg-white p-4 shadow-[0_8px_28px_rgba(0,0,0,.14)]">
          <div className="flex items-start gap-3">
            <div className="min-w-0 flex-1">
              <p className="text-sm text-[#666]">{p.site} 지원 연동</p>
              <p className="mt-0.5 text-base font-bold text-[#272727] break-keep">{p.site}에서 지원하셨나요?</p>
              <p className="mt-1 line-clamp-2 text-sm text-[#272727] break-keep">'{p.title}'</p>
              <p className="mt-1 text-sm text-[#666] break-keep">지원 기록에 담으면 단계를 관리하고, 연락이 오면 메시지함으로 모아 볼 수 있어요.</p>
              <div className="mt-3 flex flex-wrap gap-2">
                <button
                  type="button"
                  disabled={busy === p.refId}
                  onClick={() => void confirm(p).then(() => close(p.refId))}
                  className="h-9 rounded-[18px] bg-(--color-navy) px-4 text-sm font-medium text-white disabled:opacity-40"
                >
                  {user ? '네, 지원 기록에 담기' : '로그인하고 담기'}
                </button>
                <button type="button" onClick={() => close(p.refId)} className="h-9 rounded-[18px] border border-[#d8d8d8] px-4 text-sm text-[#272727]">
                  나중에
                </button>
              </div>
              {msg[p.refId] && (
                <p role="alert" className="mt-2 text-sm text-[#c0392b]">
                  {msg[p.refId]}
                </p>
              )}
            </div>
            <button
              type="button"
              aria-label="지원 안 했어요"
              title="지원 안 했어요"
              onClick={() => {
                forget(p.refId)
                close(p.refId)
              }}
              className="-mt-1 -mr-1 grid h-8 w-8 shrink-0 place-items-center text-lg text-[#666]"
            >
              ×
            </button>
          </div>
        </div>
      ))}
    </>
  )
}

/** /me 지원 기록 위 — 원문으로 나갔지만 아직 답하지 않은 공고. */
export function PendingApplies() {
  const [list, setList] = useState<Pending[]>(() => readPending())
  const { busy, msg, confirm } = useConfirm()
  useEffect(() => {
    const sync = () => setList(readPending())
    window.addEventListener(PENDING_EVENT, sync)
    window.addEventListener('focus', sync)
    return () => {
      window.removeEventListener(PENDING_EVENT, sync)
      window.removeEventListener('focus', sync)
    }
  }, [])
  if (!list.length) return null
  return (
    <section aria-label="원문 지원 확인" className="rounded-xl border border-(--color-navy) bg-[#f7f7fb] px-4 py-3">
      <p className="text-base font-bold text-[#272727]">원문에서 지원하셨나요?</p>
      <p className="mt-0.5 text-sm text-[#666] break-keep">우리 화면에서 지원 페이지로 이동한 공고예요. 지원했다면 담아 두세요 — 연락이 오면 메시지함에서 이 지원으로 이어져요.</p>
      <ul className="mt-2 divide-y divide-[#e4e4ee]">
        {list.map((p) => (
          <li key={p.refId} className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-3 py-2.5">
            <div className="min-w-0">
              <p className="truncate text-base font-medium text-[#272727]">{p.title}</p>
              <p className="text-sm text-[#666]">
                {p.site} · {ago(p.at)} 지원 화면으로 이동
              </p>
              {msg[p.refId] && (
                <p role="alert" className="text-sm text-[#c0392b]">
                  {msg[p.refId]}
                </p>
              )}
            </div>
            <div className="flex shrink-0 gap-2">
              <button
                type="button"
                disabled={busy === p.refId}
                onClick={() => void confirm(p)}
                className="h-9 rounded-[18px] bg-(--color-navy) px-3 text-sm font-medium text-white disabled:opacity-40"
              >
                담기
              </button>
              <button type="button" onClick={() => forget(p.refId)} className="h-9 rounded-[18px] border border-[#d8d8d8] bg-white px-3 text-sm text-[#272727]">
                안 했어요
              </button>
            </div>
          </li>
        ))}
      </ul>
    </section>
  )
}
