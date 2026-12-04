/**
 * 로그인 화면의 순수 규칙 — 돌아갈 곳(next) 검사, 콜백 오류 문구, 비밀번호 안내.
 * next 규칙은 backend `features/account/guard.py` 의 safe_next 와 같다(AppSec spec_v1 §5.4).
 */

const NEXT_RE = /^\/[A-Za-z0-9\-._~/%?=&]*$/

/** 우리 사이트 안의 경로만 — `?next=https://남의사이트`, `//evil`, `/\evil` 로 내보내지 않는다. */
export function safeNext(v: string | null | undefined, fallback = '/me'): string {
  if (!v || v.length > 300 || !NEXT_RE.test(v)) return fallback
  if (v.startsWith('//') || v.startsWith('/\\') || v.includes('\\')) return fallback
  if (v.startsWith('/login') || v.startsWith('/signup') || v.startsWith('/api/') || v === '/api') return fallback
  return v
}

/** 콜백이 붙여 보내는 정해진 사유 코드 → 화면 문구. 모르는 값은 일반 문구(원문을 그대로 보이지 않는다). */
export const OAUTH_ERRORS: Record<string, string> = {
  cancelled: '로그인을 취소했어요',
  expired: '시간이 지났어요. 다시 해 주세요',
  failed: '간편로그인에 실패했어요. 다시 해 주세요',
  already_linked: '이미 다른 계정에 연결된 간편로그인이에요',
  not_linked: '이 계정에 연결된 간편로그인이 아니에요',
  throttled: '시도가 많아요. 잠시 뒤에 다시 해 주세요',
}

export function oauthErrorText(code: string | null): string {
  if (!code) return ''
  return OAUTH_ERRORS[code] ?? OAUTH_ERRORS.failed
}

export const PW_MIN = 8
export const PW_MAX = 128

/** 비밀번호 길이(코드포인트, NFKC 뒤 — 서버와 같은 셈). */
export function pwLength(pw: string): number {
  return [...pw.normalize('NFKC')].length
}

export type Provider = 'kakao' | 'naver' | 'google'
export const PROVIDER_LABEL: Record<Provider, string> = { kakao: '카카오', naver: '네이버', google: 'Google' }

/** 제공자 인가 주소만 따라간다 — 서버가 준 url 이라도 https 가 아니면 이동하지 않는다. */
const PROVIDER_HOSTS = ['kauth.kakao.com', 'nid.naver.com', 'accounts.google.com']
export function isProviderUrl(url: string): boolean {
  try {
    const u = new URL(url)
    return u.protocol === 'https:' && PROVIDER_HOSTS.includes(u.hostname)
  } catch {
    return false
  }
}
