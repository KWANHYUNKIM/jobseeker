import { useEffect, useState } from 'react'
import { accountApi, AccountError } from '../../account/api'
import { useAccount } from '../../account/hooks/useAccount'

const GUEST = 'jd-stars'
const CHANGED = 'jd-stars:changed'
const OFFLINE = '계정 동기화를 사용할 수 없어 이 브라우저에만 저장합니다.'
export const validKey = (key: unknown): key is string =>
  typeof key === 'string' && key.length <= 256 && /^[a-z]+-[A-Za-z0-9:_-]+$/.test(key)

export function parseStars(raw: string | null): string[] {
  try {
    const data: unknown = JSON.parse(raw || '[]')
    return Array.isArray(data) ? [...new Set(data.filter(validKey))] : []
  } catch { return [] }
}

function local(key: string) {
  try { return parseStars(localStorage.getItem(key)) } catch { return [] }
}

type State = { owner: string; keys: string[]; synced: boolean; imports: string[] }
export function useStars() {
  const { user, ready } = useAccount()
  const owner = user ? GUEST + ':' + user.id : GUEST
  const [state, set] = useState<State | null>(null)
  const [problem, warn] = useState('')
  const [busy, lock] = useState(false)
  const [revision, refresh] = useState(0)
  const current = ready && state?.owner === owner ? state : null
  useEffect(() => {
    if (!ready) return
    let live = true
    function update() { refresh(n => n + 1) }
    function storage(e: StorageEvent) { if (e.key === owner || e.key === GUEST) update() }
    async function read() {
      const guest = owner === GUEST
      let keys = local(owner)
      let synced = false
      if (!guest) {
        try {
          const data = await accountApi.stars()
          keys = data.keys.filter(validKey)
          synced = true
        } catch { /* keep account-local fallback separate from guest stars */ }
      }
      if (!live) return
      const imports = synced ? [...new Set([...local(GUEST), ...local(owner)])].filter(k => !keys.includes(k)) : []
      set({ owner, keys, synced, imports })
    }
    void read()
    window.addEventListener(CHANGED, update)
    window.addEventListener('storage', storage)
    window.addEventListener('focus', update)
    return () => {
      live = false
      window.removeEventListener(CHANGED, update)
      window.removeEventListener('storage', storage)
      window.removeEventListener('focus', update)
    }
  }, [ready, owner, revision])

  async function edit(keys: string[], saved: boolean, importing = false) {
    if (!current || busy || !keys.length || !keys.every(validKey)) return false
    const next = saved ? [...new Set([...keys,...current.keys])] : current.keys.filter(k => !keys.includes(k))
    lock(true)
    warn('')
    try {
      if (current.synced) {
        await accountApi.editStars(keys, saved)
        if (importing) {
          for (const source of [owner, GUEST]) {
            const remaining = local(source).filter(k => !keys.includes(k))
            try { localStorage.setItem(source, JSON.stringify(remaining)) } catch { /* server save succeeded */ }
          }
        }
      } else localStorage.setItem(owner, JSON.stringify(next))
      set({ ...current, keys: next, imports: importing ? [] : current.imports })
      window.dispatchEvent(new Event(CHANGED))
      return true
    } catch (err) {
      warn(err instanceof AccountError && err.status === 409 ? '관심 공고는 500건까지 저장할 수 있어요.' : '관심 공고를 저장하지 못했어요. 다시 시도해 주세요.')
      return false
    } finally { lock(false) }
  }
  return {
    keys: current?.keys ?? [], busy: busy || !current, imports: current?.imports ?? [],
    error: problem || (user && current && !current.synced ? OFFLINE : ''),
    has: (k: string) => !!current?.keys.includes(k),
    toggle: (k: string) => edit([k], !current?.keys.includes(k)),
    importLocal: () => edit(current?.imports ?? [], true, true),
  }
}
