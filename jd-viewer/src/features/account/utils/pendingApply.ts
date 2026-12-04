import type { Kind } from '../api'

/**
 * '지원하러 나갔다 돌아오면 묻기' — 우리 화면에서 원문(당근·알바천국…) 지원 화면으로 나간 공고를 기억했다가,
 * 돌아오면 "지원하셨나요? 지원 기록에 담을까요?" 를 묻는다.
 * 다른 사이트의 로그인·지원 여부는 브라우저가 보여 주지 않는다(교차 출처 보안) — 그래서 '나간 사실'만 기억하고 사람이 답한다.
 * 이 브라우저에만 둔다(localStorage, 7일). 읽기·쓰기 실패(사생활 보호 창 등)는 조용히 넘어간다.
 */
export type Pending = {
  kind: Kind
  refId: string
  title: string
  company?: string | null
  url: string
  site: string
  at: number
  /** 돌아왔을 때 팝업으로 이미 물었다(다시 띄우지 않고 /me 목록에만 둔다). */
  asked?: boolean
}

const KEY = 'jd.pendingApply'
export const PENDING_EVENT = 'pending-apply:change'
const KEEP_MS = 7 * 86400_000
const MAX = 10
/** 이보다 빨리 돌아오면(잘못 누름·바로 닫음) 묻지 않는다. */
export const MIN_AWAY_MS = 5_000

const SITE_BY_HOST: [string, string][] = [
  ['daangn.com', '당근'], ['alba.co.kr', '알바천국'], ['albamon.com', '알바몬'], ['saramin.co.kr', '사람인'],
  ['jobkorea.co.kr', '잡코리아'], ['wanted.co.kr', '원티드'], ['jumpit', '점핏'],
]

export function siteOf(url: string): string {
  try {
    const host = new URL(url).host.toLowerCase()
    return SITE_BY_HOST.find(([k]) => host.includes(k))?.[1] ?? host.replace(/^www\./, '')
  } catch {
    return '원문'
  }
}

export function readPending(now = Date.now()): Pending[] {
  try {
    const raw = JSON.parse(localStorage.getItem(KEY) ?? '[]') as Pending[]
    return Array.isArray(raw) ? raw.filter((p) => p && p.refId && now - p.at < KEEP_MS) : []
  } catch {
    return []
  }
}

function write(list: Pending[]) {
  try {
    localStorage.setItem(KEY, JSON.stringify(list.slice(0, MAX)))
  } catch {
    /* 저장 못 하면 묻지 않을 뿐 */
  }
  window.dispatchEvent(new Event(PENDING_EVENT))
}

/** 원문 지원 화면으로 나갈 때 부른다. 같은 공고는 맨 앞으로 올리고 다시 묻는다. */
export function rememberLeave(p: Omit<Pending, 'at' | 'site' | 'asked'>, now = Date.now()) {
  if (promptOff()) return
  const rest = readPending(now).filter((x) => x.refId !== p.refId)
  write([{ ...p, site: siteOf(p.url), at: now }, ...rest])
}

export function forget(refId: string) {
  write(readPending().filter((x) => x.refId !== refId))
}

export function markAsked(refIds: string[]) {
  write(readPending().map((x) => (refIds.includes(x.refId) ? { ...x, asked: true } : x)))
}

/** 돌아왔을 때 팝업으로 물을 것 — 아직 안 물었고, 충분히 오래 나가 있었던 것. */
export function dueOnReturn(now = Date.now()): Pending[] {
  return readPending(now).filter((p) => !p.asked && now - p.at >= MIN_AWAY_MS)
}

const OFF_KEY = 'jd.pendingApply.off'
/** '원문 지원 후 돌아오면 묻기' 끄기 — 연동 관리의 스위치(이 브라우저만). */
export function promptOff(): boolean {
  try {
    return localStorage.getItem(OFF_KEY) === '1'
  } catch {
    return false
  }
}
export function setPromptOff(off: boolean) {
  try {
    if (off) localStorage.setItem(OFF_KEY, '1')
    else localStorage.removeItem(OFF_KEY)
  } catch {
    /* 저장 못 하면 켜진 채로 */
  }
  window.dispatchEvent(new Event(PENDING_EVENT))
}
