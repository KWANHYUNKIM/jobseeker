import { useEffect, useState } from 'react'
import { accountApi, AccountError } from '../api'
import { isProviderUrl, type Provider } from '../utils/auth'

/** 켜진 간편로그인 제공자(서버 `/providers`) — 한 번만 묻고 같이 쓴다. 구성 안 된 제공자는 버튼을 숨긴다. */
let cached: Promise<Provider[]> | null = null
export function useProviders(): Provider[] | null {
  const [list, setList] = useState<Provider[] | null>(null)
  useEffect(() => {
    let live = true
    cached ??= accountApi.providers().then(
      (r) => r.providers,
      () => {
        cached = null
        return []
      },
    )
    void cached.then((p) => live && setList(p))
    return () => {
      live = false
    }
  }, [])
  return list
}

export async function startOAuth(p: Provider, intent: 'login' | 'link' | 'reauth', next?: string): Promise<void> {
  const { url } = await accountApi.oauthStart(p, intent, next)
  if (!isProviderUrl(url)) throw new AccountError(0, '간편로그인 주소가 이상해요')
  window.location.assign(url)
}
