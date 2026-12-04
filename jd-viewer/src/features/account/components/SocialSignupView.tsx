import { useEffect, useState, type FormEvent } from 'react'
import { navigate } from '../../../utils/navigation'
import { absUrl, useSeo } from '../../../utils/seo'
import { accountApi, AccountError, type Pending } from '../api'
import { useAccount } from '../hooks/useAccount'
import { PROVIDER_LABEL } from '../utils/auth'
import { Consents } from './Consents'

/**
 * `/signup/social` — 처음 간편로그인한 사람의 가입(동의) 화면(AppSec spec_v1 §5.5).
 * 이메일이 같아도 기존 계정과 자동으로 합치지 않는다 — 인증된 이메일이 이미 가입돼 있으면 안내만 한다(D8).
 */
export function SocialSignupView() {
  const { setUser } = useAccount()
  const [p, setP] = useState<Pending | null>(null)
  const [error, setError] = useState('')
  const [name, setName] = useState('')
  const [age14, setAge14] = useState(false)
  const [privacy, setPrivacy] = useState(false)
  const [busy, setBusy] = useState(false)
  useSeo({ title: '간편로그인으로 가입', description: '간편로그인 가입', robots: 'noindex, nofollow', canonical: absUrl('/signup/social') })

  useEffect(() => {
    let live = true
    accountApi.oauthPending().then(
      (r) => {
        if (!live) return
        setP(r)
        setName(r.name)
      },
      (e: AccountError) => live && setError(e.status === 404 ? '시간이 지났어요. 다시 해 주세요' : e.message),
    )
    return () => {
      live = false
    }
  }, [])

  const onSubmit = async (e: FormEvent) => {
    e.preventDefault()
    if (!age14 || !privacy) return setError('필수 항목에 동의해 주세요')
    setBusy(true)
    setError('')
    try {
      const r = await accountApi.oauthComplete({ name, agree_privacy: privacy, age14 })
      setUser(r.user)
      navigate('/me', { replace: true })
    } catch (err) {
      setError((err as AccountError).message)
    } finally {
      setBusy(false)
    }
  }

  const input =
    'mt-1 h-11 w-full rounded-lg border border-[#dcdcdc] bg-white px-3 text-[15px] text-[#272727] outline-none focus:border-(--color-navy)'
  return (
    <main className="flex-1 overflow-y-auto bg-[#f7f7f7]">
      <div className="mx-auto max-w-[420px] px-4 py-12">
        <div className="rounded-xl border border-[#dcdcdc] bg-white p-6">
          {!p ? (
            <>
              <p className="text-[15px] text-[#c0392b]">{error || '불러오는 중…'}</p>
              {error && (
                <button
                  type="button"
                  onClick={() => navigate('/login', { replace: true })}
                  className="mt-4 h-11 w-full rounded-lg bg-(--color-navy) text-[15px] font-bold text-white"
                >
                  로그인 화면으로
                </button>
              )}
            </>
          ) : (
            <form onSubmit={onSubmit}>
              <h1 className="text-xl font-bold text-[#272727]">{PROVIDER_LABEL[p.provider]} 계정으로 시작해요</h1>
              {p.hint_existing && (
                <div className="mt-4 rounded-md bg-[#eef1f8] p-3 text-[13px] leading-5 text-[#3a4a7a]">
                  이 이메일로 가입한 계정이 있다면 그 계정으로 로그인한 뒤 '로그인 방법'에서 연결할 수 있어요.
                  <div className="mt-2 flex gap-2">
                    <button
                      type="button"
                      onClick={() => navigate('/login?next=%2Fme%3Ftab%3Daccount')}
                      className="h-8 rounded-md border border-(--color-navy) px-3 text-(--color-navy)"
                    >
                      이메일로 로그인
                    </button>
                    <span className="self-center text-[#777]">또는 아래에서 새로 가입</span>
                  </div>
                </div>
              )}
              <label className="mt-5 block text-sm text-[#474747]">
                이름
                <input className={input} value={name} onChange={(e) => setName(e.target.value)} maxLength={40} required />
              </label>
              <div className="mt-3 text-sm text-[#474747]">
                이메일
                <div className="mt-1 rounded-lg bg-[#f7f7f7] px-3 py-2.5 text-[15px] text-[#666]">{p.email ?? '받지 않음'}</div>
              </div>
              <Consents social age14={age14} privacy={privacy} onAge14={setAge14} onPrivacy={setPrivacy} />
              {error && <p className="mt-4 rounded-md bg-[#fdecea] px-3 py-2 text-sm text-[#c0392b]">{error}</p>}
              <button
                type="submit"
                disabled={busy}
                className="mt-5 h-11 w-full rounded-lg bg-(--color-navy) text-[15px] font-bold text-white disabled:opacity-60"
              >
                {busy ? '잠시만요…' : '가입하고 시작하기'}
              </button>
            </form>
          )}
        </div>
      </div>
    </main>
  )
}
