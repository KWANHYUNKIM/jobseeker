import { useCallback, useEffect, useState } from 'react'
import { fetchAlba } from '../../alba/api'
import { SiteConnections } from './SiteConnections'
import { currentEndpoint, PUSH_SUPPORT_TEXT, pushSupport, sendTest, subscribeThisDevice, unsubscribeDevice } from '../utils/push'

// 연동 관리 — 휴대폰·PC 알림(웹 푸시, 무료) · Gmail 지원 메일 가져오기 · 카카오톡 알림. 연동마다 켜기/끄기(연결은 유지)와 해제(권한 반납 + 토큰 삭제)를 고른다.
// API: backend features/integrations (`/api/account/integrations`). 다른 사이트 비밀번호는 받지 않는다.

type Status = 'none' | 'active' | 'paused'
type Item = {
  provider: 'web_push' | 'gmail' | 'kakao_talk'
  name: string
  what: string
  available: boolean
  status: Status
  status_label: string
  account_label: string | null
  connected_at: string | null
  last_sync_at: string | null
  last_error: string | null
  settings: { notify?: Record<string, boolean>; alba_filter?: AlbaFilter }
  imported: number | null
  devices?: { endpoint: string; label: string; created_at: string | null; last_ok_at: string | null }[]
}
type AlbaFilter = { sido?: string[]; category?: string[] }
type Overview = { items: Item[]; notify_kinds: Record<string, string> }

const BASE = '/api/account/integrations'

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

const when = (iso: string | null) => (iso ? new Date(iso).toLocaleString('ko-KR', { month: 'numeric', day: 'numeric', hour: '2-digit', minute: '2-digit' }) : '')

function StatusPill({ status, label }: { status: Status; label: string }) {
  const cls =
    status === 'active'
      ? 'bg-(--color-navy) text-white border-(--color-navy)'
      : status === 'paused'
        ? 'bg-white text-[#272727] border-[#272727]'
        : 'bg-[#f4f4f4] text-[#666] border-[#f4f4f4]'
  return <span className={`inline-flex h-6 items-center rounded-full border px-2.5 text-xs font-medium ${cls}`}>{label}</span>
}

function Switch({ on, onChange, label, disabled }: { on: boolean; onChange: (v: boolean) => void; label: string; disabled?: boolean }) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={on}
      aria-label={label}
      disabled={disabled}
      onClick={() => onChange(!on)}
      className={`relative h-6 w-11 shrink-0 rounded-full transition disabled:opacity-50 ${on ? 'bg-(--color-navy)' : 'bg-[#cfcfcf]'}`}
    >
      <span className={`absolute top-0.5 h-5 w-5 rounded-full bg-white shadow left-0.5 transition-[translate] ${on ? 'translate-x-5' : 'translate-x-0'}`} />
    </button>
  )
}

function Row({ it, kinds, busy, act }: { it: Item; kinds: Record<string, string>; busy: boolean; act: (fn: () => Promise<Overview | void>, ok?: string) => void }) {
  const [confirm, setConfirm] = useState(false)
  const [dropImported, setDropImported] = useState(false)
  const connected = it.status !== 'none'
  const notify = it.settings.notify ?? {}
  const push = it.provider === 'web_push'
  const [mine, setMine] = useState<string | null>(null)
  useEffect(() => {
    if (push) void currentEndpoint().then(setMine, () => setMine(null))
  }, [push, it.devices?.length])
  const support = push ? pushSupport() : 'ok'
  const thisDeviceOn = !!mine && !!it.devices?.some((d) => d.endpoint === mine)
  return (
    <li className="py-4 first:pt-0 last:pb-0">
      <div className="flex flex-wrap items-center gap-2">
        <h3 className="text-[15px] font-bold text-[#272727]">{it.name}</h3>
        <StatusPill status={it.status} label={it.status_label} />
        {connected && (
          <span className="ml-auto flex items-center gap-2 text-sm text-[#272727]">
            {it.status === 'active' ? '켜짐' : '꺼짐'}
            <Switch
              on={it.status === 'active'}
              disabled={busy}
              label={`${it.name} ${it.status === 'active' ? '끄기' : '켜기'}`}
              onChange={(v) => act(() => call<Overview>('POST', `/${it.provider}/${v ? 'resume' : 'pause'}`), v ? '다시 켰어요' : '껐어요. 연결은 그대로예요')}
            />
          </span>
        )}
      </div>
      <p className="mt-1 text-sm leading-6 text-[#666]">{it.what}</p>

      {!connected && (
        <div className="mt-3 flex flex-wrap items-center gap-3">
          <button
            type="button"
            disabled={busy || !it.available || (push && support !== 'ok')}
            onClick={() =>
              push
                ? act(() => subscribeThisDevice<Overview>(), '이 기기로 알림을 받아요')
                : act(() => call('POST', `/${it.provider}/connect`))
            }
            className="h-9 rounded-lg bg-(--color-navy) px-4 text-sm font-medium text-white disabled:opacity-50"
          >
            {push ? '이 기기에서 알림 받기' : '연결하기'}
          </button>
          {!it.available && <span className="text-[13px] text-[#666]">준비 중이에요. 관리자가 연결 키를 넣으면 열려요.</span>}
          {push && support !== 'ok' && <span className="text-[13px] text-[#666]">{PUSH_SUPPORT_TEXT[support]}</span>}
        </div>
      )}

      {connected && (
        <div className="mt-3 space-y-3">
          <p className="text-[13px] text-[#666]">
            {it.account_label && <>{it.account_label} · </>}
            {it.connected_at && <>연결 {when(it.connected_at)}</>}
            {it.last_sync_at && <> · 마지막 확인 {when(it.last_sync_at)}</>}
            {it.imported != null && <> · 가져온 지원 {it.imported}건</>}
          </p>
          {it.last_error && <p className="text-[13px] text-[#c0392b]">최근 오류: {it.last_error}</p>}

          {push && (
            <div className="rounded-lg border border-[#eeeeee] px-4 py-3">
              <p className="text-[13px] font-medium text-[#272727]">알림 받는 기기 {it.devices?.length ?? 0}대</p>
              <ul className="mt-2 space-y-2">
                {(it.devices ?? []).map((d) => (
                  <li key={d.endpoint} className="flex flex-wrap items-center gap-2 text-sm text-[#272727]">
                    {d.label}
                    {d.endpoint === mine && <span className="rounded-full bg-[#eef0f8] px-2 text-xs text-(--color-navy)">이 기기</span>}
                    {d.last_ok_at && <span className="text-[13px] text-[#666]">마지막 알림 {when(d.last_ok_at)}</span>}
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => act(() => unsubscribeDevice<Overview>(d.endpoint), '이 기기 알림을 끊었어요')}
                      className="ml-auto text-[13px] text-[#c0392b] underline-offset-2 hover:underline"
                    >
                      끊기
                    </button>
                  </li>
                ))}
              </ul>
              <div className="mt-3 flex flex-wrap gap-2">
                {!thisDeviceOn && support === 'ok' && (
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => act(() => subscribeThisDevice<Overview>(), '이 기기도 알림을 받아요')}
                    className="h-9 rounded-lg border border-(--color-navy) px-3 text-sm text-(--color-navy)"
                  >
                    이 기기도 추가
                  </button>
                )}
                <button
                  type="button"
                  disabled={busy || it.status !== 'active' || !it.devices?.length}
                  onClick={() => act(() => sendTest().then(() => undefined), '테스트 알림을 보냈어요. 기기를 확인해 보세요')}
                  className="h-9 rounded-lg border border-[#d8d8d8] px-3 text-sm text-[#272727] disabled:opacity-50"
                >
                  테스트 알림 보내기
                </button>
              </div>
              {support !== 'ok' && <p className="mt-2 text-[13px] text-[#666]">{PUSH_SUPPORT_TEXT[support]}</p>}
            </div>
          )}

          {(it.provider === 'kakao_talk' || push) && (
            <fieldset className="rounded-lg border border-[#eeeeee] px-4 py-3" disabled={busy || it.status !== 'active'}>
              <legend className="px-1 text-[13px] font-medium text-[#272727]">받을 알림</legend>
              <div className="grid gap-2 sm:grid-cols-2">
                {Object.entries(kinds).map(([k, label]) => (
                  <label key={k} className="flex items-center gap-2 text-sm text-[#272727]">
                    <input
                      type="checkbox"
                      checked={notify[k] ?? true}
                      onChange={(e) =>
                        act(() =>
                          call<Overview>('PUT', `/${it.provider}/settings`, {
                            notify: { ...notify, [k]: e.target.checked },
                            alba_filter: it.settings.alba_filter ?? {},
                          }),
                        )
                      }
                    />
                    {label}
                  </label>
                ))}
              </div>
              {push && notify.new_alba && (
                <AlbaFilterPicker
                  value={it.settings.alba_filter ?? {}}
                  onChange={(f) => act(() => call<Overview>('PUT', `/${it.provider}/settings`, { notify, alba_filter: f }))}
                />
              )}
              {it.status !== 'active' && <p className="mt-2 text-[13px] text-[#666]">꺼져 있는 동안은 어떤 알림도 보내지 않아요.</p>}
            </fieldset>
          )}

          {!confirm ? (
            <button type="button" onClick={() => setConfirm(true)} className="text-sm text-[#c0392b] underline underline-offset-4">
              연결 해제
            </button>
          ) : (
            <div className="rounded-lg border border-[#f3c7c2] bg-[#fdf3f2] px-4 py-3" role="alertdialog" aria-label={`${it.name} 연결 해제 확인`}>
              <p className="text-sm text-[#272727]">
                {it.name} 연결을 해제할까요? 받은 권한을 돌려주고 저장한 연결 정보를 지워요. 다시 쓰려면 처음부터 연결해야 해요.
              </p>
              {it.provider === 'gmail' && !!it.imported && (
                <label className="mt-2 flex items-center gap-2 text-sm text-[#272727]">
                  <input type="checkbox" checked={dropImported} onChange={(e) => setDropImported(e.target.checked)} />
                  가져온 지원 기록 {it.imported}건도 지우기
                </label>
              )}
              <div className="mt-3 flex gap-2">
                <button
                  type="button"
                  disabled={busy}
                  onClick={() =>
                    act(
                      () => call<Overview>('POST', `/${it.provider}/disconnect`, { delete_imported: dropImported }),
                      `${it.name} 연결을 해제했어요`,
                    )
                  }
                  className="h-9 rounded-lg bg-[#c0392b] px-4 text-sm font-medium text-white disabled:opacity-50"
                >
                  해제하기
                </button>
                <button type="button" onClick={() => setConfirm(false)} className="h-9 rounded-lg border border-[#d8d8d8] px-4 text-sm text-[#272727]">
                  취소
                </button>
              </div>
            </div>
          )}
        </div>
      )}
    </li>
  )
}

export function Integrations({ onNotice, onError }: { onNotice: (m: string) => void; onError: (m: string) => void }) {
  const [d, setD] = useState<Overview | null>(null)
  const [busy, setBusy] = useState(false)
  const load = useCallback(() => call<Overview>('GET').then(setD), [])
  useEffect(() => {
    load()
      .then(() => {
        if (location.hash === '#alerts') requestAnimationFrame(() => document.getElementById('alerts')?.scrollIntoView({ block: 'start' }))
      })
      .catch((e: Error) => onError(e.message))
  }, [load, onError])

  const act = (fn: () => Promise<Overview | void>, ok?: string) => {
    setBusy(true)
    onError('')
    fn()
      .then((r) => {
        if (r && 'items' in r) setD({ items: r.items, notify_kinds: r.notify_kinds ?? d?.notify_kinds ?? {} })
        else return load()
      })
      .then(() => ok && onNotice(ok))
      .catch((e: Error) => onError(e.message))
      .finally(() => setBusy(false))
  }

  return (
    <section id="alerts" className="scroll-mt-4 rounded-xl border border-[#e4e4e4] bg-white p-5">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-[17px] font-bold text-[#272727]">연동 관리</h2>
        <span className="text-[13px] text-[#666]">언제든 끄거나 해제할 수 있어요</span>
      </div>
      {!d ? (
        <p className="mt-4 text-sm text-[#666]">불러오는 중…</p>
      ) : (
        <ul className="mt-4 divide-y divide-[#eeeeee]">
          {d.items.map((it) => (
            <Row key={it.provider} it={it} kinds={d.notify_kinds} busy={busy} act={act} />
          ))}
        </ul>
      )}
      <SiteConnections />
    </section>
  )
}

/** 새 알바 알림의 지역·분야 — 비워 두면 전부. 선택지는 지금 모은 알바 공고에서 센다. */
function AlbaFilterPicker({ value, onChange }: { value: AlbaFilter; onChange: (f: AlbaFilter) => void }) {
  const [opts, setOpts] = useState<{ sido: [string, number][]; category: [string, number][] } | null>(null)
  useEffect(() => {
    let live = true
    fetchAlba().then(
      (d) => {
        if (!live) return
        const count = (key: 'sido' | 'category') => {
          const m = new Map<string, number>()
          for (const p of d.posts) if (p.status === 'open' && p[key]) m.set(p[key], (m.get(p[key]) ?? 0) + 1)
          return [...m].sort((x, y) => y[1] - x[1])
        }
        setOpts({ sido: count('sido'), category: count('category') })
      },
      () => live && setOpts({ sido: [], category: [] }),
    )
    return () => {
      live = false
    }
  }, [])
  if (!opts) return <p className="mt-3 text-[13px] text-[#666]">지역·분야를 불러오는 중…</p>
  const toggle = (key: 'sido' | 'category', v: string) => {
    const cur = value[key] ?? []
    onChange({ ...value, [key]: cur.includes(v) ? cur.filter((x) => x !== v) : [...cur, v] })
  }
  const group = (key: 'sido' | 'category', label: string) => (
    <div className="mt-3">
      <p className="text-[13px] font-medium text-[#272727]">
        {label} <span className="font-normal text-[#666]">{(value[key] ?? []).length ? `${(value[key] ?? []).length}개 고름` : '전체'}</span>
      </p>
      <div className="mt-1.5 flex flex-wrap gap-1.5">
        {opts[key].map(([v, n]) => {
          const on = (value[key] ?? []).includes(v)
          return (
            <button
              key={v}
              type="button"
              aria-pressed={on}
              onClick={() => toggle(key, v)}
              className={`h-8 rounded-full border px-3 text-[13px] ${on ? 'border-(--color-navy) bg-(--color-navy) text-white' : 'border-[#d8d8d8] text-[#272727]'}`}
            >
              {v} <span className={on ? 'text-white/80' : 'text-[#666]'}>{n}</span>
            </button>
          )
        })}
      </div>
    </div>
  )
  return (
    <div className="mt-3 border-t border-[#eeeeee] pt-1">
      {group('sido', '지역')}
      {group('category', '분야')}
      <p className="mt-2 text-[13px] text-[#666]">새 공고가 들어오면 바로 알려 드려요. 숫자는 지금 모집 중인 공고 수예요.</p>
    </div>
  )
}
