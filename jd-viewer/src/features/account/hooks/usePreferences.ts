import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import { accountApi, type Fit, type Preferences } from '../api'
import { hasPrefs } from '../utils/preferences'
import { useAccount } from './useAccount'

/**
 * 로그인한 사람의 관심 분야와 '나에게 맞는 순서'(관심 분야 + 내가 쓴 이력서, 임베딩 기준) — 앱 전체가 같이 읽는다.
 *
 * - `active`: 채용공고 화면을 맞춤순으로 보여 줄지. 기준(관심 분야나 이력서)이 있고 apply_default 면 켜진다.
 *   화면의 '기본 순서로'는 이번 방문에만 끈다.
 * - 순서는 숨기지 않고 바꾸기만 한다. 서버가 프로필 문장으로 캐시하므로, 이력서를 새로 쓰면 다음에 받을 때 알아서 바뀐다
 *   — 저장할 때와 창으로 돌아올 때(포커스) 다시 받는다.
 */
export interface PreferencesState {
  prefs: Preferences | null
  loaded: boolean
  active: boolean
  setActive: (on: boolean) => void
  save: (p: Omit<Preferences, 'updated_at'>) => Promise<Preferences>
  /** 'resume+prefs' · 'prefs' · 'resume' · 'none' */
  basis: Fit['basis']
  /** 공고 키(사이트-번호) → 순위(0부터) */
  rankOfKey: (key: string) => number | undefined
  rankOfUrl: (url: string) => number | undefined
  /** 회사 slug → 그 회사 공고 중 가장 높은 순위 */
  rankOfCompany: (slug: string) => number | undefined
  whyOfKey: (key: string) => string[] | undefined
}

const NONE = () => undefined
const FIT_REFRESH_GAP_MS = 30_000
export const PreferencesContext = createContext<PreferencesState>({
  prefs: null,
  loaded: false,
  active: false,
  setActive: () => {},
  save: async () => {
    throw new Error('no provider')
  },
  basis: 'none',
  rankOfKey: NONE,
  rankOfUrl: NONE,
  rankOfCompany: NONE,
  whyOfKey: NONE,
})

export function usePreferencesState(): PreferencesState {
  const { ready, user } = useAccount()
  // 받은 값은 누구 것인지(uid)와 함께 둔다 — 로그아웃·다른 계정으로 바뀌면 렌더에서 바로 비어 보인다.
  const [got, setGot] = useState<{ uid: number; prefs: Preferences | null } | null>(null)
  const [fit, setFit] = useState<{ uid: number; fit: Fit } | null>(null)
  const [off, setOff] = useState(false)
  const [tick, setTick] = useState(0)
  const uid = user?.id ?? null
  const mineNow = uid != null && got?.uid === uid
  const prefs = mineNow ? got.prefs : null
  const myFit = uid != null && fit?.uid === uid ? fit.fit : null
  const loaded = ready && (uid == null || mineNow)

  useEffect(() => {
    if (!ready || uid == null) return
    let live = true
    accountApi
      .preferences()
      .then((p) => live && setGot({ uid, prefs: p }))
      .catch(() => live && setGot({ uid, prefs: null }))       // 마이그레이션 전·API 꺼짐 — 관심 분야 없이 평소대로
    return () => {
      live = false
    }
  }, [ready, uid])

  // 맞춤순 — 로그인했을 때, 저장했을 때(tick), 창으로 돌아왔을 때(이력서를 고치고 왔을 수 있다)
  useEffect(() => {
    if (!ready || uid == null) return
    let live = true
    accountApi
      .fit()
      .then((f) => live && setFit({ uid, fit: f }))
      .catch(() => {})                                          // Ollama·API 꺼짐 — 평소 순서
    return () => {
      live = false
    }
  }, [ready, uid, tick])
  useEffect(() => {
    let at = Date.now()
    const onFocus = () => {
      if (Date.now() - at < FIT_REFRESH_GAP_MS) return                // 창을 오갈 때마다 3,000건을 다시 받지 않게
      at = Date.now()
      setTick((t) => t + 1)
    }
    window.addEventListener('focus', onFocus)
    return () => window.removeEventListener('focus', onFocus)
  }, [])

  const save = useCallback(
    async (p: Omit<Preferences, 'updated_at'>) => {
      const saved = await accountApi.savePreferences(p)
      if (uid != null) setGot({ uid, prefs: saved })
      setOff(false)
      setTick((t) => t + 1)
      return saved
    },
    [uid],
  )

  const maps = useMemo(() => {
    const byKey = new Map<string, number>()
    const byUrl = new Map<string, number>()
    const byCo = new Map<string, number>()
    const why = new Map<string, string[]>()
    myFit?.items.forEach(([key, url, slug, , w], i) => {
      byKey.set(key, i)
      byUrl.set(url, i)
      if (!byCo.has(slug)) byCo.set(slug, i)
      why.set(key, w)
    })
    return { byKey, byUrl, byCo, why }
  }, [myFit])

  const basis = myFit?.basis ?? (hasPrefs(prefs) ? 'prefs' : 'none')
  const wanted = prefs ? prefs.apply_default : true
  const rankOfKey = useCallback((k: string) => maps.byKey.get(k), [maps])
  const rankOfUrl = useCallback((u: string) => maps.byUrl.get(u), [maps])
  const rankOfCompany = useCallback((s: string) => maps.byCo.get(s), [maps])
  const whyOfKey = useCallback((k: string) => maps.why.get(k), [maps])
  return {
    prefs,
    loaded,
    active: basis !== 'none' && wanted && !off,
    setActive: (on: boolean) => setOff(!on),
    save,
    basis,
    rankOfKey,
    rankOfUrl,
    rankOfCompany,
    whyOfKey,
  }
}

export function usePreferences(): PreferencesState {
  return useContext(PreferencesContext)
}

/** 목록을 맞춤순으로 — 순위가 없는 것은 원래 순서대로 뒤에(숨기지 않는다). */
export function byFit<T>(list: T[], rank: (x: T) => number | undefined): T[] {
  return list
    .map((x, i) => ({ x, i, r: rank(x) }))
    .sort((a, b) => (a.r ?? Number.MAX_SAFE_INTEGER) - (b.r ?? Number.MAX_SAFE_INTEGER) || a.i - b.i)
    .map((o) => o.x)
}
