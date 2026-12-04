import { useState, type FormEvent } from 'react'
import { navigate, useRoute } from '../../../utils/navigation'
import { absUrl, useSeo } from '../../../utils/seo'
import { accountApi, AccountError } from '../api'
import { useAccount } from '../hooks/useAccount'
import { useProviders } from '../hooks/useProviders'
import { oauthErrorText, pwLength, PW_MAX, PW_MIN, safeNext } from '../utils/auth'
import { Consents } from './Consents'
import { PasswordField } from './PasswordField'
import { SocialButtons } from './SocialButtons'

/**
 * `/login`·`/signup` — 위에서부터 ① 간편로그인(카카오·네이버·구글, 켜진 것만) ② '또는 이메일로' ③ 이메일 폼.
 * 끝나면 `?next=` 로 돌아간다(우리 사이트 안의 경로만). 콜백 실패는 `?error=<사유 코드>` 로 와서 정해진 문구로 바꾼다.
 */
export function AuthView({ mode }: { mode: 'login' | 'signup' }) {
  const route = useRoute()
  const next = safeNext(route.query.get('next'))
  const { user, ready, setUser } = useAccount()
  const providers = useProviders()
  useSeo({
    title: mode === 'login' ? '로그인' : '회원가입',
    description: '내 지원 기록과 이력서별 성과를 모아 보는 내 정보',
    robots: 'noindex, nofollow',
    canonical: absUrl(mode === 'login' ? '/login' : '/signup'),
  })

  const [email, setEmail] = useState('')
  const [name, setName] = useState('')
  const [password, setPassword] = useState('')
  const [password2, setPassword2] = useState('')
  const [age14, setAge14] = useState(false)
  const [privacy, setPrivacy] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(() => oauthErrorText(route.query.get('error')))

  const switchTo = (m: 'login' | 'signup') => navigate(`/${m}${next !== '/me' ? `?next=${encodeURIComponent(next)}` : ''}`)

  const onSubmit = async (e: FormEvent) => {
    e.preventDefault()
    setError('')
    if (mode === 'signup') {
      const n = pwLength(password)
      if (n < PW_MIN || n > PW_MAX) return setError(`비밀번호는 ${PW_MIN}자 이상이에요`)
      if (password !== password2) return setError('비밀번호 두 칸이 달라요')
      if (!age14 || !privacy) return setError('필수 항목에 동의해 주세요')
    }
    setBusy(true)
    try {
      const r =
        mode === 'login'
          ? await accountApi.login({ email, password })
          : await accountApi.signup({ email, name, password, agree_privacy: privacy, age14 })
      setUser(r.user)
      navigate(next, { replace: true })
    } catch (err) {
      setError((err as AccountError).message)
    } finally {
      setBusy(false)
    }
  }

  if (ready && user) {
    return (
      <main className="flex-1 overflow-y-auto bg-[#f7f7f7]">
        <div className="mx-auto max-w-[420px] px-4 py-16 text-center">
          <p className="text-[15px] text-[#272727]">
            <b>{user.name}</b> 님으로 로그인되어 있어요.
          </p>
          <button
            type="button"
            onClick={() => navigate('/me')}
            className="mt-4 h-11 w-full rounded-lg bg-(--color-navy) text-[15px] font-bold text-white"
          >
            내 정보로 가기
          </button>
        </div>
      </main>
    )
  }

  const input =
    'mt-1 h-11 w-full rounded-lg border border-[#dcdcdc] bg-white px-3 text-[15px] text-[#272727] outline-none focus:border-(--color-navy)'
  const hasSocial = !!providers?.length

  return (
    <main className="flex-1 overflow-y-auto bg-[#f7f7f7]">
      <div className="mx-auto max-w-[420px] px-4 py-12">
        <div className="grid grid-cols-2 rounded-lg border border-[#dcdcdc] bg-white p-1 text-[15px] font-medium">
          {(['login', 'signup'] as const).map((m) => (
            <button
              key={m}
              type="button"
              onClick={() => switchTo(m)}
              className={`h-10 rounded-md ${mode === m ? 'bg-(--color-navy) text-white' : 'text-[#666]'}`}
            >
              {m === 'login' ? '로그인' : '회원가입'}
            </button>
          ))}
        </div>

        <div className="mt-6 rounded-xl border border-[#dcdcdc] bg-white p-6">
          <h1 className="text-xl font-bold text-[#272727]">{mode === 'login' ? '다시 오셨네요' : '내 지원 기록을 시작해요'}</h1>
          <p className="mt-1 text-sm text-[#666]">
            지원한 공고·IT 알바·공모전을 모아 어디까지 갔는지, 어떤 이력서가 통했는지 봐요.
          </p>

          {error && <p className="mt-4 rounded-md bg-[#fdecea] px-3 py-2 text-sm text-[#c0392b]">{error}</p>}

          {hasSocial && (
            <>
              <div className="mt-5">
                <SocialButtons next={next} onError={setError} />
              </div>
              {mode === 'signup' && (
                <p className="mt-2 text-[12px] text-[#999]">처음이면 간편로그인 뒤에 동의 화면이 한 번 나와요.</p>
              )}
              <div className="my-5 flex items-center gap-3 text-[13px] text-[#999]">
                <span className="h-px flex-1 bg-[#e4e4e4]" />
                또는 이메일로
                <span className="h-px flex-1 bg-[#e4e4e4]" />
              </div>
            </>
          )}

          <form onSubmit={onSubmit} className={hasSocial ? '' : 'mt-5'}>
            {mode === 'signup' && (
              <label className="block text-sm text-[#474747]">
                이름
                <input className={input} value={name} onChange={(e) => setName(e.target.value)} maxLength={40} required autoComplete="name" />
              </label>
            )}
            <label className={`${mode === 'signup' ? 'mt-3' : ''} block text-sm text-[#474747]`}>
              이메일
              <input
                className={input}
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                required
                autoComplete={mode === 'login' ? 'username' : 'email'}
              />
            </label>
            <PasswordField
              label="비밀번호"
              value={password}
              onChange={setPassword}
              isNew={mode === 'signup'}
              autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
            />
            {mode === 'signup' && (
              <>
                <PasswordField label="비밀번호 확인" value={password2} onChange={setPassword2} autoComplete="new-password" />
                <Consents social={false} age14={age14} privacy={privacy} onAge14={setAge14} onPrivacy={setPrivacy} />
              </>
            )}

            <button
              type="submit"
              disabled={busy}
              className="mt-5 h-11 w-full rounded-lg bg-(--color-navy) text-[15px] font-bold text-white disabled:opacity-60"
            >
              {busy ? '잠시만요…' : mode === 'login' ? '이메일로 로그인' : '가입하고 시작하기'}
            </button>
            {mode === 'login' && (
              <p className="mt-3 text-[12px] leading-5 text-[#999]">
                비밀번호를 잊었다면 연결한 간편로그인으로 들어오세요. (비밀번호 찾기는 아직 없어요)
              </p>
            )}
          </form>
        </div>
      </div>
    </main>
  )
}
