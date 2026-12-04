import { useState } from 'react'
import type { AccountError } from '../api'
import { startOAuth, useProviders } from '../hooks/useProviders'
import type { Provider } from '../utils/auth'

/**
 * 간편로그인 버튼 — 구성된 제공자만(서버 `/providers`). 각 사 버튼 가이드를 따른다:
 *  카카오 #FEE500 바탕·검정 85% 글자·말풍선 심볼 / 네이버 #03C75A·흰 글자·N 로고 / Google 흰 바탕·#747775 테두리·G 로고.
 * 누르면 서버가 flow(state·nonce·PKCE)를 만들고 준 제공자 주소로 최상위 이동한다(form 이 아님 — CSP form-action 과 무관).
 */

const BRAND: Record<Provider, { label: string; cls: string }> = {
  kakao: { label: '카카오 로그인', cls: 'bg-[#FEE500] text-black/85 rounded-[12px]' },
  naver: { label: '네이버 로그인', cls: 'bg-[#03C75A] text-white rounded-[8px]' },
  google: {
    label: 'Google 계정으로 로그인',
    cls: 'bg-white text-[#1F1F1F] border border-[#747775] rounded-[8px]',
  },
}

export function ProviderIcon({ p }: { p: Provider }) {
  if (p === 'kakao')
    return (
      <svg width="18" height="18" viewBox="0 0 18 18" aria-hidden>
        <path
          fill="#000"
          d="M9 1.5C4.58 1.5 1 4.32 1 7.8c0 2.24 1.5 4.2 3.74 5.31l-.95 3.47c-.08.3.26.54.52.37l4.13-2.73c.18.02.37.03.56.03 4.42 0 8-2.82 8-6.3S13.42 1.5 9 1.5z"
        />
      </svg>
    )
  if (p === 'naver')
    return (
      <svg width="14" height="14" viewBox="0 0 20 20" aria-hidden>
        <path fill="#fff" d="M13.56 10.7 6.17 0H0v20h6.44V9.3L13.83 20H20V0h-6.44z" />
      </svg>
    )
  return (
    <svg width="18" height="18" viewBox="0 0 48 48" aria-hidden>
      <path fill="#EA4335" d="M24 9.5c3.54 0 6.71 1.22 9.21 3.6l6.85-6.85C35.9 2.38 30.47 0 24 0 14.62 0 6.51 5.38 2.56 13.22l7.98 6.19C12.43 13.72 17.74 9.5 24 9.5z" />
      <path fill="#4285F4" d="M46.98 24.55c0-1.57-.15-3.09-.38-4.55H24v9.02h12.94c-.58 2.96-2.26 5.48-4.78 7.18l7.73 6c4.51-4.18 7.09-10.36 7.09-17.65z" />
      <path fill="#FBBC05" d="M10.53 28.59c-.48-1.45-.76-2.99-.76-4.59s.27-3.14.76-4.59l-7.98-6.19C.92 16.46 0 20.12 0 24c0 3.88.92 7.54 2.56 10.78l7.97-6.19z" />
      <path fill="#34A853" d="M24 48c6.48 0 11.93-2.13 15.89-5.81l-7.73-6c-2.15 1.45-4.92 2.3-8.16 2.3-6.26 0-11.57-4.22-13.47-9.91l-7.98 6.19C6.51 42.62 14.62 48 24 48z" />
    </svg>
  )
}

export function SocialButton({
  p,
  onClick,
  disabled,
  label,
}: {
  p: Provider
  onClick: () => void
  disabled?: boolean
  label?: string
}) {
  const b = BRAND[p]
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      className={`relative flex h-12 w-full items-center justify-center gap-2 text-[15px] font-medium disabled:opacity-60 ${b.cls}`}
    >
      <span className="absolute left-4 flex items-center">
        <ProviderIcon p={p} />
      </span>
      {label ?? b.label}
    </button>
  )
}

/** 로그인·가입 화면 맨 위 — 구성된 것만 세로로 꽉 차게. */
export function SocialButtons({ next, onError }: { next: string; onError: (m: string) => void }) {
  const list = useProviders()
  const [busy, setBusy] = useState<Provider | null>(null)
  if (!list?.length) return null
  return (
    <div className="space-y-2">
      {list.map((p) => (
        <SocialButton
          key={p}
          p={p}
          disabled={busy !== null}
          onClick={() => {
            setBusy(p)
            startOAuth(p, 'login', next).catch((e: AccountError) => {
              setBusy(null)
              onError(e.message)
            })
          }}
        />
      ))}
    </div>
  )
}
