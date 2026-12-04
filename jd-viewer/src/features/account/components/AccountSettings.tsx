import { Integrations } from './Integrations'
import { useCallback, useEffect, useRef, useState, type FormEvent, type ReactNode } from 'react'
import { navigate, useRoute } from '../../../utils/navigation'
import { accountApi, AccountError, type DeviceSession, type Me } from '../api'
import { useAccount } from '../hooks/useAccount'
import { startOAuth, useProviders } from '../hooks/useProviders'
import { oauthErrorText, PROVIDER_LABEL, type Provider } from '../utils/auth'
import { PasswordField } from './PasswordField'
import { ProviderIcon, SocialButton } from './SocialButtons'

/**
 * `/me?tab=account` — 로그인 방법(간편로그인 연결·해제, 비밀번호 설정·변경) · 내 기기(다른 기기 로그아웃) · 회원탈퇴.
 * 민감한 작업은 서버가 10분 안의 재인증을 요구한다(403 reauth_required) — 그러면 재인증 창을 띄우고,
 * 끝나면 하려던 일을 다시 한다(AppSec spec_v1 §11).
 */
export function AccountSettings() {
  const { me, refresh } = useAccount()
  const route = useRoute()
  const [notice, setNotice] = useState(() => {
    const linked = route.query.get('linked') as Provider | null
    if (linked && linked in PROVIDER_LABEL) return `${PROVIDER_LABEL[linked]} 로그인을 연결했어요`
    if (route.query.get('reauth')) return '다시 확인했어요. 하려던 일을 이어서 해 주세요'
    return ''
  })
  const [error, setError] = useState(() => oauthErrorText(route.query.get('error')))
  const reauth = useReauth(me, refresh)

  useEffect(() => {
    void refresh()
  }, [refresh])

  if (!me) return <p className="py-10 text-center text-[#999]">불러오는 중…</p>
  return (
    <div className="space-y-6">
      {notice && <p className="rounded-md bg-[#e1f5e8] px-3 py-2 text-sm text-[#1e7a3c]">{notice}</p>}
      {error && <p className="rounded-md bg-[#fdecea] px-3 py-2 text-sm text-[#c0392b]">{error}</p>}
      <LoginMethods me={me} run={reauth.run} refresh={refresh} onNotice={setNotice} onError={setError} />
      <Integrations onNotice={setNotice} onError={setError} />
      <Devices run={reauth.run} onError={setError} />
      <DeleteAccount me={me} run={reauth.run} onError={setError} />
      {reauth.modal}
    </div>
  )
}

function Card({ title, hint, children }: { title: string; hint?: ReactNode; children: ReactNode }) {
  return (
    <section className="rounded-xl border border-[#e4e4e4] bg-white p-5">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-[17px] font-bold text-[#272727]">{title}</h2>
        {hint && <span className="text-[13px] text-[#999]">{hint}</span>}
      </div>
      <div className="mt-4">{children}</div>
    </section>
  )
}

type Run = (fn: () => Promise<unknown>) => Promise<void>

/** 재인증이 필요하면 창을 띄우고, 확인되면 같은 동작을 한 번 더 한다. */
function useReauth(me: Me | null, refresh: () => Promise<void>) {
  const pending = useRef<(() => Promise<unknown>) | null>(null)
  const [open, setOpen] = useState(false)
  const run: Run = useCallback(async (fn) => {
    try {
      await fn()
    } catch (e) {
      if (e instanceof AccountError && e.needsReauth) {
        pending.current = fn
        setOpen(true)
        return
      }
      throw e
    }
  }, [])
  const modal = open && me && (
    <ReauthModal
      me={me}
      onClose={() => {
        pending.current = null
        setOpen(false)
      }}
      onDone={async () => {
        setOpen(false)
        const fn = pending.current
        pending.current = null
        await refresh()
        if (fn) await fn()
      }}
    />
  )
  return { run, modal }
}

function ReauthModal({ me, onClose, onDone }: { me: Me; onClose: () => void; onDone: () => Promise<void> }) {
  const providers = useProviders() ?? []
  const linked = me.user.identities.map((i) => i.provider).filter((p) => providers.includes(p))
  const [pw, setPw] = useState('')
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)
  const onSubmit = async (e: FormEvent) => {
    e.preventDefault()
    setBusy(true)
    setErr('')
    try {
      await accountApi.reauth(pw)
      await onDone()
    } catch (e2) {
      setErr((e2 as AccountError).message)
    } finally {
      setBusy(false)
    }
  }
  return (
    <div role="dialog" aria-modal="true" aria-label="본인 다시 확인" className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 px-4">
      <div className="w-full max-w-[400px] rounded-xl bg-white p-6">
        <h2 className="text-[17px] font-bold text-[#272727]">본인인지 한 번 더 확인할게요</h2>
        <p className="mt-1 text-[13px] text-[#666]">중요한 변경이라 10분 안에 다시 확인한 사람만 할 수 있어요.</p>
        {me.user.has_password && (
          <form onSubmit={onSubmit}>
            <PasswordField label="비밀번호" value={pw} onChange={setPw} autoComplete="current-password" />
            <button type="submit" disabled={busy} className="mt-3 h-10 w-full rounded-lg bg-(--color-navy) text-sm font-bold text-white disabled:opacity-60">
              확인
            </button>
          </form>
        )}
        {linked.length > 0 && (
          <div className="mt-4 space-y-2">
            {linked.map((p) => (
              <SocialButton
                key={p}
                p={p}
                label={`${PROVIDER_LABEL[p]}로 다시 확인`}
                onClick={() => void startOAuth(p, 'reauth', '/me?tab=account&reauth=1').catch((e: AccountError) => setErr(e.message))}
              />
            ))}
          </div>
        )}
        {err && <p className="mt-3 text-xs text-[#c0392b]">{err}</p>}
        <button type="button" onClick={onClose} className="mt-4 w-full text-[13px] text-[#666] underline">
          그만두기
        </button>
      </div>
    </div>
  )
}

function LoginMethods({
  me,
  run,
  refresh,
  onNotice,
  onError,
}: {
  me: Me
  run: Run
  refresh: () => Promise<void>
  onNotice: (m: string) => void
  onError: (m: string) => void
}) {
  const providers = useProviders() ?? []
  const linked = new Map(me.user.identities.map((i) => [i.provider, i]))
  const all = [...new Set<Provider>([...providers, ...linked.keys()])]
  const safe = (fn: () => Promise<unknown>) =>
    run(fn).catch((e: AccountError) => {
      onError(e.message)
    })
  return (
    <Card title="로그인 방법" hint="이메일이 같아도 자동으로 합치지 않아요 — 여기서 직접 연결해요">
      <ul className="divide-y divide-[#f1f1f1]">
        {all.map((p) => {
          const i = linked.get(p)
          return (
            <li key={p} className="flex flex-wrap items-center gap-3 py-3 text-sm">
              <span className={`flex h-8 w-8 items-center justify-center rounded-full ${p === 'kakao' ? 'bg-[#FEE500]' : p === 'naver' ? 'bg-[#03C75A]' : 'border border-[#747775] bg-white'}`}>
                <ProviderIcon p={p} />
              </span>
              <span className="font-medium text-[#272727]">{PROVIDER_LABEL[p]}</span>
              <span className="text-[13px] text-[#999]">{i ? `연결됨${i.email ? ` · ${i.email}` : ''}` : '연결 안 됨'}</span>
              <span className="ml-auto">
                {i ? (
                  <button
                    type="button"
                    className="h-8 rounded-md border border-[#dcdcdc] px-3 text-[13px] text-[#666]"
                    onClick={() =>
                      void safe(async () => {
                        await accountApi.unlink(p)
                        await refresh()
                        onNotice(`${PROVIDER_LABEL[p]} 연결을 끊었어요. 다른 기기는 로그아웃됐어요`)
                      })
                    }
                  >
                    연결 해제
                  </button>
                ) : providers.includes(p) ? (
                  <button
                    type="button"
                    className="h-8 rounded-md border border-(--color-navy) px-3 text-[13px] text-(--color-navy)"
                    onClick={() => void safe(() => startOAuth(p, 'link', '/me?tab=account'))}
                  >
                    연결
                  </button>
                ) : null}
              </span>
            </li>
          )
        })}
        <PasswordRow me={me} run={run} refresh={refresh} onNotice={onNotice} />
      </ul>
    </Card>
  )
}

function PasswordRow({ me, run, refresh, onNotice }: { me: Me; run: Run; refresh: () => Promise<void>; onNotice: (m: string) => void }) {
  const has = me.user.has_password
  const [open, setOpen] = useState(false)
  const [cur, setCur] = useState('')
  const [pw, setPw] = useState('')
  const [pw2, setPw2] = useState('')
  const [email, setEmail] = useState('')
  const [err, setErr] = useState('')
  const onSubmit = async (e: FormEvent) => {
    e.preventDefault()
    if (pw !== pw2) return setErr('새 비밀번호 두 칸이 달라요')
    setErr('')
    try {
      await run(async () => {
        await accountApi.password(has ? { current_password: cur, new_password: pw } : { new_password: pw, email })
        setOpen(false)
        setCur('')
        setPw('')
        setPw2('')
        await refresh()
        onNotice(has ? '비밀번호를 바꿨어요. 다른 기기는 모두 로그아웃됐어요' : '비밀번호를 만들었어요. 이제 이메일로도 로그인할 수 있어요')
      })
    } catch (e2) {
      setErr((e2 as AccountError).message)
    }
  }
  return (
    <li className="py-3 text-sm">
      <div className="flex flex-wrap items-center gap-3">
        <span className="flex h-8 w-8 items-center justify-center rounded-full bg-[#f1f1f1] text-[13px]" aria-hidden>
          ✉
        </span>
        <span className="font-medium text-[#272727]">이메일·비밀번호</span>
        <span className="text-[13px] text-[#999]">{has ? (me.user.email ?? '') : '없음'}</span>
        <button
          type="button"
          onClick={() => setOpen((v) => !v)}
          className="ml-auto h-8 rounded-md border border-[#dcdcdc] px-3 text-[13px] text-[#666]"
        >
          {open ? '닫기' : has ? '비밀번호 변경' : '비밀번호 만들기'}
        </button>
      </div>
      {open && (
        <form onSubmit={onSubmit} className="mt-3 max-w-[420px] rounded-lg bg-[#f9f9f9] p-3">
          {has ? (
            <PasswordField label="현재 비밀번호" value={cur} onChange={setCur} autoComplete="current-password" />
          ) : (
            <label className="block text-sm text-[#474747]">
              로그인에 쓸 이메일
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                autoComplete="email"
                className="mt-1 h-11 w-full rounded-lg border border-[#dcdcdc] bg-white px-3 text-[15px]"
              />
            </label>
          )}
          <PasswordField label="새 비밀번호" value={pw} onChange={setPw} isNew autoComplete="new-password" />
          <PasswordField label="새 비밀번호 확인" value={pw2} onChange={setPw2} autoComplete="new-password" />
          {err && <p className="mt-2 text-xs text-[#c0392b]">{err}</p>}
          <button type="submit" className="mt-3 h-9 rounded-md bg-(--color-navy) px-4 text-[13px] font-bold text-white">
            저장
          </button>
        </form>
      )}
    </li>
  )
}

function Devices({ run, onError }: { run: Run; onError: (m: string) => void }) {
  const [list, setList] = useState<DeviceSession[] | null>(null)
  const load = useCallback(
    () =>
      accountApi.sessions().then(
        (r) => setList(r.sessions),
        (e: AccountError) => onError(e.message),
      ),
    [onError],
  )
  useEffect(() => {
    void load()
  }, [load])
  const others = (list ?? []).filter((s) => !s.current).length
  return (
    <Card title="내 기기" hint="7일 동안 안 쓰면 저절로 로그아웃돼요 · 최대 30일">
      {!list ? (
        <p className="text-sm text-[#999]">불러오는 중…</p>
      ) : (
        <ul className="divide-y divide-[#f1f1f1]">
          {list.map((s) => (
            <li key={s.sid} className="flex flex-wrap items-center gap-3 py-2.5 text-sm">
              <span className="font-medium text-[#272727]">{s.ua_label}</span>
              {s.current && <span className="rounded bg-[#e3ecff] px-[7px] text-[12px] leading-[22px] text-[#1f4fd1]">이 기기</span>}
              <span className="text-[13px] text-[#999]">
                {s.method === 'password' ? '이메일' : PROVIDER_LABEL[s.method as Provider] ?? s.method} · 마지막 사용 {fmt(s.last_seen_at)}
                {s.ip_prefix ? ` · ${s.ip_prefix}` : ''}
              </span>
              {!s.current && (
                <button
                  type="button"
                  className="ml-auto text-[13px] text-[#c0392b]"
                  onClick={() => void accountApi.revokeSession(s.sid).then(load, (e: AccountError) => onError(e.message))}
                >
                  로그아웃
                </button>
              )}
            </li>
          ))}
        </ul>
      )}
      {others > 0 && (
        <button
          type="button"
          className="mt-3 h-9 rounded-md border border-[#e0b4b4] px-3 text-[13px] text-[#c0392b]"
          onClick={() =>
            void run(async () => {
              await accountApi.logoutOthers()
              await load()
            }).catch((e: AccountError) => onError(e.message))
          }
        >
          다른 기기 모두 로그아웃 ({others})
        </button>
      )}
    </Card>
  )
}

function DeleteAccount({ me, run, onError }: { me: Me; run: Run; onError: (m: string) => void }) {
  const { setUser } = useAccount()
  const [typed, setTyped] = useState('')
  const naver = me.user.identities.some((i) => i.provider === 'naver')
  const google = me.user.identities.some((i) => i.provider === 'google')
  return (
    <Card title="회원탈퇴">
      <p className="text-sm leading-6 text-[#474747]">
        탈퇴하면 <b>지원 기록·단계 이력·이력서 메모·로그인 방법·모든 기기의 로그인</b>이 바로 지워지고 되돌릴 수 없어요.
        보안 기록은 계정과의 연결을 끊은 채(익명) 1년 뒤 지워져요.
      </p>
      {(naver || google) && (
        <p className="mt-2 text-[13px] text-[#777]">
          {naver && '네이버는 "네이버 내정보 > 연결된 서비스 관리"에서, '}
          {google && 'Google 은 "Google 계정 > 타사 앱 연결"에서 '}
          연결도 끊어 주세요.
        </p>
      )}
      <label className="mt-3 block text-sm text-[#474747]">
        확인을 위해 <b>탈퇴</b>라고 적어 주세요
        <input
          value={typed}
          onChange={(e) => setTyped(e.target.value)}
          className="mt-1 h-10 w-full max-w-[240px] rounded-lg border border-[#dcdcdc] bg-white px-3 text-[15px] sm:ml-2 sm:inline-block"
        />
      </label>
      <button
        type="button"
        disabled={typed !== '탈퇴'}
        className="mt-3 h-9 rounded-md bg-[#c0392b] px-4 text-[13px] font-bold text-white disabled:opacity-40"
        onClick={() =>
          void run(async () => {
            await accountApi.deleteAccount()
            setUser(null)
            navigate('/', { replace: true })
          }).catch((e: AccountError) => onError(e.message))
        }
      >
        탈퇴하기
      </button>
    </Card>
  )
}

function fmt(iso: string): string {
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return ''
  const mins = Math.round((Date.now() - d.getTime()) / 60000)
  if (mins < 10) return '방금'
  if (mins < 60 * 24) return `${Math.round(mins / 60) || 1}시간 전`
  return `${d.getMonth() + 1}월 ${d.getDate()}일`
}
