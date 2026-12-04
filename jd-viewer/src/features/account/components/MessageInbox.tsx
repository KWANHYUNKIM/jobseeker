import { useCallback, useEffect, useRef, useState } from 'react'
import type { Application } from '../api'
import { MESSAGES_EVENT } from '../utils/messages'
import { fmtDay } from '../utils/myFormat'

/**
 * 메시지함 — 받은 연락·알림을 한곳에(backend features/messages, `/api/account/messages`).
 * 들어오는 길: 우리 알림 사본 · Gmail(연동되면) · 붙여넣기(당근 채팅·문자·알바천국 메시지).
 * 붙여 넣는 동안 서버가 '어디서 · 어느 공고 · 내 어느 지원'인지 짐작해 미리 채운다(사람이 바꿀 수 있다).
 * 다른 사이트 비밀번호로 로그인해 읽지 않는다.
 */

type Post = { id: string; title: string; url: string | null; sido?: string; sigungu?: string; category?: string; pay?: string | null }
type Msg = {
  id: number
  source: 'system' | 'gmail' | 'paste'
  sender: string | null
  kind: string | null
  title: string
  body: string | null
  url: string | null
  application_id: number | null
  application: { id: number; title: string; company: string | null } | null
  post: Post | null
  why: string[]
  auto_linked: boolean
  received_at: string
  read: boolean
}
type Inbox = { items: Msg[]; total: number; unread: number; next_before: number | null; senders: string[] }
type Guess = { site: string | null; sender: string | null; post: Post | null; application_id: number | null; why: string[]; title: string }

const BASE = '/api/account/messages'
async function call<T>(method: string, path = '', body?: unknown): Promise<T> {
  const write = method !== 'GET'
  const r = await fetch(BASE + path, {
    method,
    credentials: 'same-origin',
    headers: write ? { 'Content-Type': 'application/json' } : undefined,
    body: write ? JSON.stringify(body ?? {}) : undefined,
  }).catch(() => null)
  if (!r) throw new Error('서버에 연결할 수 없어요')
  const data = await r.json().catch(() => null)
  if (!r.ok) throw new Error(data?.detail?.error ?? `요청이 실패했어요(${r.status})`)
  return data as T
}

const when = (iso: string) => {
  const d = new Date(iso)
  const today = new Date()
  const same = d.toDateString() === today.toDateString()
  const hm = `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`
  return same ? hm : `${fmtDay(iso.slice(0, 10))} ${hm}`
}
const SOURCE_LABEL: Record<Msg['source'], string> = { system: '사이트 알림', gmail: 'Gmail', paste: '붙여넣음' }

function PostCard({ post }: { post: Post }) {
  return (
    <div className="mt-2 rounded-lg border border-[#e4e4e4] bg-white px-3 py-2">
      <p className="text-sm font-medium text-[#272727] break-keep">
        공고 ·{' '}
        {post.url ? (
          <a href={post.url} target="_blank" rel="noopener noreferrer nofollow" className="underline underline-offset-2">
            {post.title}
          </a>
        ) : (
          post.title
        )}
      </p>
      <p className="text-sm text-[#666]">{[post.sido && `${post.sido} ${post.sigungu ?? ''}`.trim(), post.category, post.pay].filter(Boolean).join(' · ')}</p>
    </div>
  )
}

function AppSelect({ apps, value, onChange, label }: { apps: Application[]; value: number | null; onChange: (v: number | null) => void; label: string }) {
  return (
    <label className="block min-w-0 text-sm text-[#272727]">
      {label}
      <select
        value={value ?? ''}
        onChange={(e) => onChange(e.target.value ? Number(e.target.value) : null)}
        className="mt-1 h-9 w-full rounded-lg border border-[#d8d8d8] bg-white px-2 text-sm text-[#272727]"
      >
        <option value="">연결 안 함</option>
        {apps.map((a) => (
          <option key={a.id} value={a.id}>
            {a.title}
            {a.company ? ` · ${a.company}` : ''}
          </option>
        ))}
      </select>
    </label>
  )
}

/** 붙여넣기 — 쓰는 동안 짐작을 보여 주고, 저장은 고른 대로. */
function PasteBox({ apps, senders, onSaved }: { apps: Application[]; senders: string[]; onSaved: (d: Inbox) => void }) {
  const [text, setText] = useState('')
  const [guess, setGuess] = useState<Guess | null>(null)
  const [sender, setSender] = useState<string | null>(null) // null = 짐작 그대로
  const [appId, setAppId] = useState<number | null | undefined>(undefined) // undefined = 짐작 그대로
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  const timer = useRef<number | undefined>(undefined)

  useEffect(() => {
    window.clearTimeout(timer.current)
    if (!text.trim()) return
    timer.current = window.setTimeout(() => {
      call<Guess>('POST', '/preview', { text }).then(setGuess, () => setGuess(null))
    }, 400)
    return () => window.clearTimeout(timer.current)
  }, [text])

  const shownGuess = text.trim() ? guess : null
  const effSender = sender ?? shownGuess?.sender ?? '기타'
  const effApp = appId === undefined ? (shownGuess?.application_id ?? null) : appId
  const save = async () => {
    setBusy(true)
    setErr('')
    try {
      const d = await call<Inbox>('POST', '', { text, sender: effSender, application_id: effApp })
      setText('')
      setGuess(null)
      setSender(null)
      setAppId(undefined)
      onSaved(d)
    } catch (e) {
      setErr((e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="rounded-xl border border-[#e4e4e4] p-4">
      <label className="block text-sm font-bold text-[#272727]" htmlFor="paste-msg">
        받은 연락 붙여넣기
      </label>
      <p className="mt-0.5 text-sm text-[#666]">당근 채팅·문자·알바천국 메시지를 복사해 붙여 넣으면 어디서 온 어떤 공고인지 찾아 줘요.</p>
      <textarea
        id="paste-msg"
        value={text}
        onChange={(e) => setText(e.target.value)}
        rows={3}
        maxLength={4000}
        placeholder="예: [당근알바] 사장님: 내일 2시에 면접 보러 오실 수 있나요?"
        className="mt-2 w-full rounded-lg border border-[#d8d8d8] bg-white p-2 text-sm text-[#272727]"
      />
      {text.trim() && (
        <div className="mt-2 space-y-2">
          {shownGuess?.post && <PostCard post={shownGuess.post} />}
          {!!shownGuess?.why.length && <p className="text-sm text-[#666]">찾은 근거: {shownGuess.why.join(' · ')}</p>}
          {shownGuess && !shownGuess.post && !shownGuess.application_id && (
            <p className="text-sm text-[#666]">모아 둔 공고·내 지원에서 맞는 것을 못 찾았어요. 아래에서 직접 골라 주세요.</p>
          )}
          <div className="grid gap-3 sm:grid-cols-[160px_minmax(0,1fr)]">
            <label className="block text-sm text-[#272727]">
              보낸 곳
              <select
                value={effSender}
                onChange={(e) => setSender(e.target.value)}
                className="mt-1 h-9 w-full rounded-lg border border-[#d8d8d8] bg-white px-2 text-sm text-[#272727]"
              >
                {senders.map((s) => (
                  <option key={s}>{s}</option>
                ))}
              </select>
            </label>
            <AppSelect apps={apps} value={effApp} onChange={setAppId} label={appId === undefined && shownGuess?.application_id ? '내 지원 (자동으로 찾았어요)' : '내 지원'} />
          </div>
          <div className="flex gap-2">
            <button type="button" disabled={busy} onClick={() => void save()} className="h-9 rounded-[18px] bg-(--color-navy) px-4 text-sm font-medium text-white disabled:opacity-40">
              {busy ? '저장 중…' : '메시지함에 저장'}
            </button>
            <button type="button" onClick={() => setText('')} className="h-9 rounded-[18px] border border-[#d8d8d8] px-4 text-sm text-[#272727]">
              지우기
            </button>
          </div>
        </div>
      )}
      {err && (
        <p role="alert" className="mt-2 text-sm text-[#c0392b]">
          {err}
        </p>
      )}
    </section>
  )
}

function Row({ m, apps, onChange }: { m: Msg; apps: Application[]; onChange: (fn: () => Promise<unknown>) => void }) {
  const [open, setOpen] = useState(false)
  const toggle = () => {
    setOpen((v) => !v)
    if (!m.read) onChange(() => call('POST', '/read', { ids: [m.id], read: true }))
  }
  return (
    <li className={`py-3 ${m.read ? '' : 'bg-[#f7f7fb] -mx-3 px-3'}`}>
      <button type="button" onClick={toggle} aria-expanded={open} className="grid w-full grid-cols-[minmax(0,1fr)_auto] gap-x-3 text-left">
        <span className="min-w-0">
          <span className="flex min-w-0 items-center gap-2 text-sm text-[#666]">
            {!m.read && <span className="h-2 w-2 shrink-0 rounded-full bg-(--color-navy)" aria-label="안 읽음" />}
            <span className="shrink-0 font-medium text-[#272727]">{m.sender ?? SOURCE_LABEL[m.source]}</span>
            {m.application && <span className="min-w-0 truncate">→ {m.application.title}</span>}
          </span>
          <span className={`mt-0.5 block text-base text-[#272727] ${open ? 'break-keep' : 'truncate'} ${m.read ? '' : 'font-bold'}`}>{m.title}</span>
        </span>
        <span className="shrink-0 text-sm text-[#666]">{when(m.received_at)}</span>
      </button>
      {open && (
        <div className="mt-2">
          {m.body && <p className="whitespace-pre-wrap break-keep text-sm text-[#272727]">{m.body}</p>}
          {m.post && <PostCard post={m.post} />}
          {m.url && !m.post && (
            <a href={m.url} target="_blank" rel="noopener noreferrer nofollow" className="mt-2 inline-block text-sm text-(--color-navy) underline underline-offset-2">
              원문 열기
            </a>
          )}
          {m.auto_linked && !!m.why.length && <p className="mt-2 text-sm text-[#666]">자동 연결 근거: {m.why.join(' · ')}</p>}
          <div className="mt-3 grid gap-3 sm:grid-cols-[minmax(0,1fr)_auto] sm:items-end">
            <AppSelect apps={apps} value={m.application_id} label="내 지원" onChange={(v) => onChange(() => call('PUT', `/${m.id}/link`, { application_id: v }))} />
            <div className="flex gap-2">
              <button type="button" onClick={() => onChange(() => call('POST', '/read', { ids: [m.id], read: false }))} className="h-9 rounded-[18px] border border-[#d8d8d8] px-3 text-sm text-[#272727]">
                안 읽음으로
              </button>
              <button
                type="button"
                onClick={() => window.confirm('이 메시지를 삭제할까요?') && onChange(() => call('DELETE', `/${m.id}`))}
                className="h-9 px-1 text-sm text-[#c0392b] underline-offset-2 hover:underline"
              >
                삭제
              </button>
            </div>
          </div>
        </div>
      )}
    </li>
  )
}

export function MessageInbox({ apps, onUnread }: { apps: Application[]; onUnread: (n: number) => void }) {
  const [d, setD] = useState<Inbox | null>(null)
  const [unreadOnly, setUnreadOnly] = useState(false)
  const [err, setErr] = useState('')
  const load = useCallback(
    () =>
      call<Inbox>('GET', unreadOnly ? '?unread=true' : '').then(
        (x) => {
          setD(x)
          setErr('')
          onUnread(x.unread)
        },
        (e: Error) => setErr(e.message),
      ),
    [unreadOnly, onUnread],
  )
  useEffect(() => {
    void load()
    const on = () => void load()
    window.addEventListener(MESSAGES_EVENT, on)
    return () => window.removeEventListener(MESSAGES_EVENT, on)
  }, [load])
  const run = (fn: () => Promise<unknown>) => {
    fn().then(load, (e: Error) => setErr(e.message))
  }
  const more = () => {
    if (!d?.next_before) return
    call<Inbox>('GET', `?before=${d.next_before}${unreadOnly ? '&unread=true' : ''}`).then((x) => setD({ ...x, items: [...d.items, ...x.items] }))
  }

  return (
    <div className="mx-auto max-w-[880px] space-y-6">
      <PasteBox apps={apps} senders={d?.senders ?? ['기타']} onSaved={(x) => (setD(x), onUnread(x.unread))} />
      <section>
        <div className="flex flex-wrap items-center gap-x-1 gap-y-2 border-b border-[#eee]">
          {(
            [
              [false, `전체 ${d?.total ?? ''}`],
              [true, `안 읽음 ${d?.unread ?? ''}`],
            ] as const
          ).map(([k, label]) => (
            <button
              key={String(k)}
              type="button"
              aria-pressed={unreadOnly === k}
              onClick={() => setUnreadOnly(k)}
              className={`-mb-px border-b-2 px-2 py-2 text-sm ${unreadOnly === k ? 'border-(--color-navy) font-bold text-[#272727]' : 'border-transparent text-[#666]'}`}
            >
              {label}
            </button>
          ))}
          {!!d?.unread && (
            <button type="button" onClick={() => run(() => call('POST', '/read', { read: true }))} className="ml-auto px-2 text-sm text-(--color-navy) underline underline-offset-2">
              모두 읽음
            </button>
          )}
        </div>
        {err && (
          <p role="alert" className="py-6 text-center text-sm text-[#c0392b]">
            {err}{' '}
            <button type="button" onClick={() => void load()} className="text-(--color-navy) underline">
              다시 시도
            </button>
          </p>
        )}
        {!d && !err ? (
          <p className="py-10 text-center text-sm text-[#666]">불러오는 중…</p>
        ) : d && !d.items.length ? (
          <p className="py-10 text-center text-sm text-[#666] break-keep">
            {unreadOnly ? '안 읽은 메시지가 없어요.' : '아직 메시지가 없어요. 받은 연락을 위에 붙여 넣거나, 계정 탭에서 알림을 켜 두면 여기 모여요.'}
          </p>
        ) : (
          <ul className="divide-y divide-[#eee]">
            {d?.items.map((m) => (
              <Row key={m.id} m={m} apps={apps} onChange={run} />
            ))}
          </ul>
        )}
        {d?.next_before && (
          <button type="button" onClick={more} className="mt-3 h-9 w-full rounded-[18px] border border-[#d8d8d8] text-sm text-[#272727]">
            더 보기
          </button>
        )}
      </section>
    </div>
  )
}
