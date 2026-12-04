import { createContext, useCallback, useContext, useEffect, useState } from 'react'
import { accountApi, type Me, type User } from '../api'

/**
 * 지금 로그인한 사람 — 앱 전체가 같이 쓴다(머리의 '로그인/내 정보', 공고의 '내 지원에 담기').
 * `ready` 전에는 로그인 여부를 모른다 — 그 사이에 '로그인' 을 띄웠다 바꾸면 깜박인다.
 * 로그인 여부는 늘 `/me` 로 판단한다(토큰은 HttpOnly 쿠키에만 있고 JS 에 두지 않는다).
 */
export type AccountState = {
  ready: boolean
  user: User | null
  /** `/me` 전체(로그인 방법·세션 정보). 계정 화면이 쓴다. */
  me: Me | null
  setUser: (u: User | null) => void
  refresh: () => Promise<void>
  logout: () => Promise<void>
}

export const AccountContext = createContext<AccountState>({
  ready: false,
  user: null,
  me: null,
  setUser: () => {},
  refresh: async () => {},
  logout: async () => {},
})

export function useAccountState(): AccountState {
  const [ready, setReady] = useState(false)
  const [user, setUserState] = useState<User | null>(null)
  const [me, setMe] = useState<Me | null>(null)

  const refresh = useCallback(async () => {
    try {
      const r = await accountApi.me()
      setMe(r)
      setUserState(r.user)
    } catch {
      setMe(null)
      setUserState(null)
    }
  }, [])

  useEffect(() => {
    let live = true
    accountApi
      .me()
      .then((r) => {
        if (!live) return
        setMe(r)
        setUserState(r.user)
      })
      .catch(() => live && setUserState(null))
      .finally(() => live && setReady(true))
    return () => {
      live = false
    }
  }, [])

  // 로그인·가입 직후엔 user 만 먼저 넣고 me(로그인 방법·세션)는 뒤에서 다시 읽는다.
  const setUser = useCallback(
    (u: User | null) => {
      setUserState(u)
      if (u) void refresh()
      else setMe(null)
    },
    [refresh],
  )

  const logout = useCallback(async () => {
    try {
      await accountApi.logout()
    } finally {
      setUserState(null)
      setMe(null)
    }
  }, [])
  return { ready, user, me, setUser, refresh, logout }
}

export function useAccount(): AccountState {
  return useContext(AccountContext)
}
