// 근무지 주변 생활 정보(/api/living) — 받아 오기, 화면 설정(레이어·반경·주거 유형·거래 유형), 단지 좌표.
import { useEffect, useState } from 'react'
import { apiGet } from '../../api/client'
import { distance, geocodeMany } from './naverMaps'

export interface Stat { sgg: number | null; sgg_n: number; dong: number | null; dong_n: number }
export interface Complex {
  kind: 'apt' | 'offi' | 'villa'; name: string; dong: string; address: string; year: string
  area: number | null; trade: number | null; jeonse: number | null; deposit: number | null; rent: number | null; n: number
  deals?: Deal1[]
  sgg?: string; bjd?: string; jibun?: string
  /** 서버가 저장해 둔 [위도, 경도] — 없으면 화면이 address 를 Geocoding 한다 */
  at?: [number, number] | null
}
/** 실거래 한 건 — t: 매매·전세·월세, amount: 매매가 또는 보증금(만원), rent: 월세(만원) */
export interface Deal1 { t: 'trade' | 'jeonse' | 'monthly'; date: string; area: number | null; floor: string; amount: number | null; rent: number | null }
export interface Alley { name: string; n: number; center: [number, number]; hull: [number, number][]; kinds: { kind: string; n: number }[] }
export interface Living {
  radius: number
  place?: { sido: string; sgg: string; dong: string }
  stores: { total: number; by_kind: { kind: string; n: number }[]; kinds: string[]; labels?: string[]; points: [number, number, number, number?, string?][] }
  food?: [number, number, string, string, string][]
  alleys: Alley[]
  stations?: { name: string; lines: string; at: [number, number]; dist: number }[]
  parking?: Lot[]
  delivery: { radius: number; food: number }[]
  housing: null | {
    months: string[]
    apt_trade_84: Stat; apt_jeonse: Stat; apt_monthly_rent: Stat; apt_monthly_deposit: Stat
    offi_trade: Stat; offi_jeonse: Stat; offi_monthly_rent: Stat; offi_monthly_deposit: Stat
    complexes: Complex[]
  }
}

/** 주차장 한 곳(공공데이터포털 전국주차장정보표준데이터) — 요금은 원, 시간은 분. fee 는 '무료'·'유료'·'혼합' */
export interface Lot {
  name: string; kind: string; type: string; slots: number | null; fee: string
  base_min: number | null; base_won: number | null; add_min: number | null; add_won: number | null; day_won: number | null
  open: string; close: string; addr: string; at: [number, number]; dist: number
  /** 노상 주차장이 그어질 도로 구간 [위도, 경도][] — 서버가 도로명주소 도로선에서 잘라 준다(못 찾으면 없음) */
  line?: [number, number][]
}
/** 시간당 요금(원) — 기본 시간 요금으로 환산. 무료면 0, 모르면 null */
export const parkHour = (p: Lot) => p.fee === '무료' || p.base_won === 0 ? 0
  : p.base_min && p.base_won != null ? Math.round(p.base_won * 60 / p.base_min) : null
/** 요금 색 — 무료 초록 · 시간당 2,400원 이하 파랑 · 4,800원 이하 주황 · 그 이상 빨강 · 모름 회색. 지도 핀과 창 범례가 같이 쓴다 */
export const PARK_TIERS = [
  { color: '#03c75a', label: '무료', max: 0 },
  { color: '#2f6fd6', label: '시간당 2,400원 이하', max: 2400 },
  { color: '#f59f00', label: '4,800원 이하', max: 4800 },
  { color: '#e03131', label: '그 이상', max: Infinity },
] as const
export const parkColor = (p: Lot) => { const h = parkHour(p); return h == null ? '#8b909a' : PARK_TIERS.find(t => h <= t.max)!.color }
/** '5분 360원' · '무료' — 기본 시간 요금이 없으면 요금 구분만 */
export const parkFee = (p: Lot) => p.fee === '무료' || p.base_won === 0 ? '무료'
  : p.base_min && p.base_won != null ? `${p.base_min}분 ${p.base_won.toLocaleString()}원` : p.fee || '요금 미상'

export type Home = 'offi' | 'apt'
export type Deal = 'monthly' | 'jeonse' | 'trade'
export interface Settings {
  shops: boolean; alleys: boolean; delivery: boolean; homes: boolean; stations: boolean; parking: boolean
  hidden: string[]; radius: 300 | 500 | 1000; home: Home; mapKind: MapKind; deal: Deal; deliveryRadius: 1000 | 2000 | 3000; size: Size
}
export type Size = 'all' | 's' | 'm' | 'l'
/** 지도에 그릴 단지 종류 — 패널 시세 요약(home)과 따로, 기본은 전부 */
export type MapKind = 'all' | Complex['kind']
/** 전용면적 띠 — 같은 띠끼리만 놓아야 핀·행 값을 서로 비교할 수 있다 */
export const SIZE_BAND: Record<Size, [number, number, string]> = { all: [0, 1e9, '전체'], s: [0, 40, '~40㎡'], m: [40, 85, '40~85㎡'], l: [85, 1e9, '85㎡~'] }
export const inBand = (area: number | null, s: Size) => s === 'all' || (area != null && area >= SIZE_BAND[s][0] && area < SIZE_BAND[s][1])
const DEFAULTS: Settings = { stations: true, parking: true, shops: true, alleys: true, delivery: false, homes: true, hidden: [], radius: 500, home: 'offi', mapKind: 'all', deal: 'monthly', deliveryRadius: 2000, size: 'all' }
// v3 — 상권을 기본으로 켜고 단지를 종류 구분 없이 그리게 바꿔, 예전에 저장된 '상권 꺼짐'을 한 번 비운다
const SETTINGS_KEY = 'jobmap-settings-v3'

export function useSettings(): [Settings, (p: Partial<Settings>) => void] {
  const [s, set] = useState<Settings>(() => {
    try { return { ...DEFAULTS, ...JSON.parse(localStorage.getItem(SETTINGS_KEY) || '{}') } } catch { return DEFAULTS }
  })
  return [s, p => set(cur => {
    const next = { ...cur, ...p }
    try { localStorage.setItem(SETTINGS_KEY, JSON.stringify(next)) } catch { /* 저장 공간이 없으면 이번 방문만 */ }
    return next
  })]
}

/** 업종 대분류 색 — 지도 점과 패널 막대가 같은 색을 쓴다 */
export const KIND_COLOR: Record<string, string> = {
  음식: '#f0703a', 소매: '#3b82f6', '과학·기술': '#7c5cf5', 교육: '#16a34a', 보건의료: '#e11d48',
  '수리·개인': '#a16207', '시설관리·임대': '#64748b', '예술·스포츠': '#db2777', 부동산: '#0891b2', 숙박: '#ca8a04',
}
export const kindColor = (k: string) => KIND_COLOR[k] ?? '#94a3b8'
/** 생활 상권에서 뺀다 — 사무실·관리·중개업은 걸어서 쓸 가게가 아니다 */
export const OFFICE_KINDS = new Set(['과학·기술', '시설관리·임대', '부동산'])
/** 긴 이름은 가운데를 줄여 구분되는 뒷부분을 남긴다 — '더샵 송도트리플타워 East' → '더샵 송도…타워 East' */
export const shortName = (s: string, max = 12) => s.length <= max ? s : s.slice(0, max - 6) + '…' + s.slice(-5)
/** 걸어서 몇 분(분당 67 m) */
export const walk = (m: number) => Math.max(1, Math.round(m / 67))
/** '(주)에이블랩스(ABLE Labs Inc.)' → '에이블랩스' — 지도 이름표용 */
export const cleanCompany = (s: string) => s.replace(/\(주\)|㈜|㈱|주식회사|\([^)]*\)/g, '').trim() || s
/** 근무지에서 본 방향 — 같은 이름의 먹자골목을 가른다 */
export function bearing(from: [number, number], to: [number, number]) {
  const dy = to[0] - from[0], dx = (to[1] - from[1]) * Math.cos(from[0] * Math.PI / 180)
  return ['동', '북동', '북', '북서', '서', '남서', '남', '남동'][Math.round(Math.atan2(dy, dx) / (Math.PI / 4) + 8) % 8] + '쪽'
}
export const fmtDist = (m: number) => m < 1000 ? `${Math.round(m / 10) * 10}m` : `${(m / 1000).toFixed(1)}km`

/** keep — 둘러보기처럼 자리가 계속 바뀌면, 새 값이 올 때까지 이전 동네 값을 그대로 둔다(좌표가 박힌 값이라 지도에는 맞다).
 *  그러지 않으면 지도를 끌 때마다 1~2초씩 집값·상권·주차가 통째로 사라졌다 나타나 끊겨 보인다 */
export function useLiving(at: [number, number] | null, radius: number, keep = false) {
  const key = at ? `${at[0].toFixed(4)},${at[1].toFixed(4)},${radius}` : ''
  const [state, setState] = useState<{ key: string; data: Living | null; error?: string }>({ key: '', data: null })
  const [tries, setTries] = useState(0)
  useEffect(() => {
    if (!key) return
    let alive = true
    const [lat, lng] = key.split(',')
    apiGet<Living>(`/api/living?lat=${lat}&lng=${lng}&radius=${radius}`)
      .then(data => { if (alive) setState({ key, data }) })
      .catch(() => { if (alive) setState({ key, data: null, error: '주변 정보를 불러오지 못했습니다.' }) })
    return () => { alive = false }
  }, [key, radius, tries])
  const retry = () => { setState({ key: '', data: null }); setTries(n => n + 1) }
  // at — 지금 들고 있는 값을 받아 온 자리(이전 값을 들고 있으면 이전 자리). 단지 거리는 이 자리로 잰다
  const atOf = (k: string): [number, number] | null => k ? [Number(k.split(',')[0]), Number(k.split(',')[1])] : null
  if (!key) return { data: null, at: null, loading: false, error: '', retry }
  if (state.key === key) return { data: state.data, at: atOf(state.key), loading: false, error: state.error ?? '', retry }
  // 같은 근무지에서 범위만 바꾼 거면 새 값이 올 때까지 이전 내용을 그대로 둔다(패널·지도 라벨·스크롤이 사라지지 않게)
  const same = state.data && state.key.split(',').slice(0, 2).join() === key.split(',').slice(0, 2).join()
  return { data: same || keep ? state.data : null, at: same || keep ? atOf(state.key) : null, loading: true, error: '', retry }
}

export interface Place extends Complex { at: [number, number]; dist: number }
/** 단지 주소를 좌표로 바꿔 근무지에서 가까운 순으로(2 km 안) */
export function usePlaces(complexes: Complex[] | undefined, at: [number, number] | null, keep = false): Place[] | null {
  const sig = at && complexes ? at.join(',') + '|' + complexes.map(c => c.address).join('|') : ''
  const [state, setState] = useState<{ sig: string; places: Place[] }>({ sig: '', places: [] })
  useEffect(() => {
    if (!sig || !complexes || !at) return
    let alive = true
    geocodeMany(complexes.filter(c => !c.at).map(c => c.address)).then(found => {
      if (!alive) return
      const places = complexes.flatMap(c => {
        const p = c.at ?? found[c.address]
        return p ? [{ ...c, at: p, dist: distance(at, p) }] : []
      }).filter(p => p.dist <= 2000).sort((a, b) => a.dist - b.dist)
      setState({ sig, places })
    })
    return () => { alive = false }
  // eslint-disable-next-line react-hooks/exhaustive-deps -- 근무지·단지 목록(sig)이 바뀔 때만
  }, [sig])
  return sig && state.sig === sig ? state.places : sig ? (keep && state.sig ? state.places : null) : []
}

/** 주거 구역 — 네이버 지도처럼 '어떤 집이 모인 곳'을 이름으로 부른다. 아파트는 단지 이름(여럿이면 'OO동 아파트 단지'),
 *  연립·다세대 셋 이상은 'OO동 빌라촌', 오피스텔 셋 이상은 'OO동 오피스텔촌'. 같은 종류끼리 220 m 안이면 한 구역이다 */
export interface Zone { kind: Complex['kind']; name: string; note: string; at: [number, number]; members: Place[]; n: number }
export function zonesOf(places: Place[]): Zone[] {
  const groups: Place[][] = []
  for (const p of places) {
    const g = groups.find(q => q[0].kind === p.kind && q.some(o => distance(o.at, p.at) < 220))
    if (g) g.push(p); else groups.push([p])
  }
  return groups.flatMap(g => {
    const n = g.reduce((s, p) => s + p.n, 0)
    const at: [number, number] = [g.reduce((s, p) => s + p.at[0], 0) / g.length, g.reduce((s, p) => s + p.at[1], 0) / g.length]
    const dongs = g.reduce((m, p) => m.set(p.dong, (m.get(p.dong) ?? 0) + 1), new Map<string, number>())
    const dong = [...dongs].sort((a, b) => b[1] - a[1])[0][0]
    const top = [...g].sort((a, b) => b.n - a.n)[0]
    const base = { kind: g[0].kind, at, members: g, n }
    // 단지 하나뿐인 곳은 지도 핀이 이미 단지 이름을 쓴다 — 구역은 여럿이 모인 곳만
    if (g[0].kind === 'apt') return g.length < 2 ? [] : [{ ...base, name: `${dong} 아파트 단지`, note: `${shortName(top.name, 9)} 외 ${g.length - 1}곳 · 거래 ${n}건` }]
    if (g.length < 3) return []
    return [g[0].kind === 'villa'
      ? { ...base, name: `${dong} 빌라촌`, note: `연립·다세대 ${g.length}곳 · 거래 ${n}건` }
      : { ...base, name: `${dong} 오피스텔촌`, note: `오피스텔 ${g.length}곳 · 거래 ${n}건` }]
  }).sort((a, b) => b.n - a.n)
}

/** 점들을 cell m 칸에 넣고, 칸에 cellMin 개 이상 든 촘촘한 칸끼리(대각선 포함) 맞닿으면 한 묶음 — 상권 구역·테마 거리가 같이 쓴다 */
function gridGroups<T>(items: T[], at: (x: T) => [number, number], cell: number, cellMin: number) {
  if (!items.length) return []
  const ky = 111320, kx = 111320 * Math.cos(at(items[0])[0] * Math.PI / 180)
  type Cell = { x: number; y: number; items: T[] }
  const cells = new Map<string, Cell>()
  for (const it of items) {
    const [lat, lng] = at(it)
    const x = Math.floor(lng * kx / cell), y = Math.floor(lat * ky / cell), key = x + ':' + y
    const c = cells.get(key) ?? { x, y, items: [] }
    c.items.push(it)
    cells.set(key, c)
  }
  const dense = (x: number, y: number) => { const c = cells.get(x + ':' + y); return c && c.items.length >= cellMin ? c : undefined }
  const seen = new Set<Cell>()
  const groups: { items: T[]; cells: [number, number][]; at: [number, number] }[] = []
  for (const start of cells.values()) {
    if (start.items.length < cellMin || seen.has(start)) continue
    const group = [start]; seen.add(start)
    for (let i = 0; i < group.length; i++) for (let dx = -1; dx <= 1; dx++) for (let dy = -1; dy <= 1; dy++) {
      const c = dense(group[i].x + dx, group[i].y + dy)
      if (c && !seen.has(c)) { seen.add(c); group.push(c) }
    }
    const its = group.flatMap(c => c.items)
    groups.push({ items: its, cells: group.map(c => [(c.y + .5) * cell / ky, (c.x + .5) * cell / kx] as [number, number]),
      at: [its.reduce((t, x) => t + at(x)[0], 0) / its.length, its.reduce((t, x) => t + at(x)[1], 0) / its.length] })
  }
  return groups
}

/** 이름표 앞에 붙일 곳 이름 — 300 m 안 지하철역, 없으면 가장 가까운 실거래 단지(600 m 안)의 동, 그것도 없으면 조회 지점의 동 */
function placeName(living: Living, at: [number, number]) {
  const nearest = <T,>(list: T[], where: (x: T) => [number, number] | null | undefined, max: number) =>
    list.map(x => { const p = where(x); return { x, d: p ? distance(at, p) : Infinity } }).filter(o => o.d < max).sort((a, b) => a.d - b.d)[0]?.x
  return nearest(living.stations ?? [], s => s.at, 300)?.name
    ?? (nearest(living.housing?.complexes ?? [], c => c.at, 600)?.dong ?? living.place?.dong ?? '').replace(/\d+가$/, '')  // '광희동1가' → '광희동'
}

/** 지도 위 이모지 핀 — 인스타 지도처럼 '어디에 뭐가 있는지' 한눈에. 랜드마크(백화점·아울렛·시장)와 테마 거리(패션·카페·술집·곱창…) */
export interface Spot { emoji: string; name: string; note: string; at: [number, number]; n: number; layer: 'shops' | 'alleys'; landmark: boolean }

const MALL = /(현대|롯데|신세계|갤러리아|AK|NC|뉴코아)\s?(백화점|아울렛|프리미엄아울렛)|스타필드|타임스퀘어|코엑스몰|IFC몰|두타몰|밀리오레/
/** 랜드마크 — 가게 이름에 든 백화점·아울렛·몰·시장 이름. 매장이 5곳 이상 모여 있어야 실제로 그 자리에 있는 것으로 본다.
 *  시장 이름은 '생활의달인광장시장…' 처럼 앞에 다른 말이 붙으므로, '시장' 앞 2~4글자 후보 중 여러 가게가 같이 쓰는 것을 고른다 */
const landmarkCache = new WeakMap<Living, Spot[]>()
function landmarksOf(living: Living): Spot[] {
  const hit = landmarkCache.get(living)
  if (hit) return hit
  const out = landmarksRaw(living)
  landmarkCache.set(living, out)
  return out
}
function landmarksRaw(living: Living): Spot[] {
  const named = living.stores.points.filter(p => p[4]).map(p => ({ at: [p[0], p[1]] as [number, number], name: p[4]! }))
  const cand = (name: string) => { const i = name.indexOf('시장'); return i < 2 ? [] : [2, 3, 4].filter(k => i - k >= 0).map(k => name.slice(i - k, i) + '시장') }
  const count = new Map<string, number>()
  for (const x of named) for (const c of cand(x.name)) count.set(c, (count.get(c) ?? 0) + 1)
  const by = new Map<string, [number, number][]>()
  for (const x of named) {
    const mall = x.name.match(MALL)?.[0].replace(/\s/g, '')
    const market = cand(x.name).sort((a, b) => (count.get(b)! - count.get(a)!) || b.length - a.length)[0]
    const key = mall ?? market
    if (key) by.set(key, [...(by.get(key) ?? []), x.at])
  }
  return [...by].filter(([, ps]) => ps.length >= 5).map(([key, ps]) => ({
    emoji: key.endsWith('시장') ? '🏮' : '🛍️', name: key, note: `매장 ${ps.length}곳`, n: ps.length, layer: 'shops' as const, landmark: true,
    at: [ps.reduce((t, p) => t + p[0], 0) / ps.length, ps.reduce((t, p) => t + p[1], 0) / ps.length] as [number, number],
  })).sort((a, b) => b.n - a.n).slice(0, 4)
}

/** 테마 거리 — 세부 업종(상가정보 소분류)이 몰린 곳. cellMin 은 100 m 칸 하나에 있어야 할 수, min 은 거리 전체에 있어야 할 수 */
const THEMES: { emoji: string; label: string; unit: string; layer: Spot['layer']; labels: string[]; cellMin: number; min: number }[] = [
  { emoji: '👗', label: '패션거리', unit: '옷·잡화', layer: 'shops', labels: ['여성 의류', '남성 의류', '기타 의류', '패션', '신발', '가방', '액세서리', '유아용 의류'], cellMin: 6, min: 40 },
  { emoji: '☕', label: '카페거리', unit: '카페', layer: 'shops', labels: ['카페', '베이커리'], cellMin: 4, min: 20 },
  { emoji: '📸', label: '전시·사진 거리', unit: '전시·스튜디오', layer: 'shops', labels: ['전시', '사진촬영업'], cellMin: 3, min: 12 },
  { emoji: '🍻', label: '술집거리', unit: '술집', layer: 'alleys', labels: ['술집', '호프', '주점'], cellMin: 4, min: 15 },
  { emoji: '🥘', label: '곱창골목', unit: '곱창집', layer: 'alleys', labels: ['곱창'], cellMin: 3, min: 6 },
  { emoji: '🍗', label: '닭요리 골목', unit: '닭요리집', layer: 'alleys', labels: ['닭요리'], cellMin: 3, min: 5 },
  { emoji: '🐷', label: '족발골목', unit: '족발집', layer: 'alleys', labels: ['족발'], cellMin: 3, min: 5 },
  { emoji: '🐟', label: '횟집거리', unit: '횟집', layer: 'alleys', labels: ['횟집', '해산물 구이'], cellMin: 3, min: 8 },
  { emoji: '🥩', label: '고깃집 골목', unit: '고깃집', layer: 'alleys', labels: ['고기'], cellMin: 4, min: 12 },
]

/** 랜드마크 넷 + 테마 거리(테마마다 큰 것 둘, 문턱을 많이 넘은 순으로 모두 여덟) */
/** 같은 주변 정보에는 한 번만 센다 — 지도와 창이 렌더마다 부른다(가게 8천 곳을 칸에 넣는 일이라 무겁다) */
const spotCache = new WeakMap<Living, Spot[]>()
export function spotsOf(living: Living): Spot[] {
  const hit = spotCache.get(living)
  if (hit) return hit
  const out = spotsRaw(living)
  spotCache.set(living, out)
  return out
}
function spotsRaw(living: Living): Spot[] {
  const labels = living.stores.labels ?? []
  const themed = THEMES.flatMap(t => {
    const want = new Set(t.labels)
    const pts = living.stores.points.filter(p => p[3] != null && want.has(labels[p[3]]))
    return gridGroups(pts, p => [p[0], p[1]], 100, t.cellMin).filter(g => g.items.length >= t.min)
      .sort((a, b) => b.items.length - a.items.length).slice(0, 2)
      .map(g => ({ score: g.items.length / t.min, spot: { emoji: t.emoji, name: `${placeName(living, g.at)} ${t.label}`.trim(), note: `${t.unit} ${g.items.length}곳`,
        at: g.at, n: g.items.length, layer: t.layer, landmark: false } }))
  }).sort((a, b) => b.score - a.score).slice(0, 8).map(x => x.spot)
  // 같은 이름(예: '서면역 패션거리' 둘)은 둘째부터 첫 핀에서 본 방향을 넣는다 — '서면역 북쪽 패션거리'
  const first = new Map<string, [number, number]>()
  for (const s of themed) {
    const seenAt = first.get(s.name)
    if (!seenAt) { first.set(s.name, s.at); continue }
    const [where, ...rest] = s.name.split(' ')
    s.name = `${where} ${bearing(seenAt, s.at)} ${rest.join(' ')}`
  }
  return [...landmarksOf(living), ...themed]
}

/** 상권 구역 — 가게(음식점·사무실 제외)가 몰린 곳을 묶어 가장 많은 업종으로 부른다 — 'OO역 학원가' · 'OO동 병원가' · 'OO동 쇼핑거리'.
 *  80 m 칸에 가게가 12곳 이상이면 촘촘한 칸이고, 맞닿은 촘촘한 칸끼리 한 구역이다(40곳 미만은 버린다).
 *  한 업종이 35% 이상이면 그 업종 이름, 아니면 '상권'. 구역 안(150 m)에 백화점·아울렛·시장이 있으면 'OO백화점 상권'.
 *  같은 이름이 또 나오면(큰 구역부터 이름을 가져간다) 그 이름의 첫 구역에서 본 방향을 넣는다 — 'OO역 남쪽 쇼핑거리'.
 *  음식점이 몰린 곳은 서버의 먹자골목이 맡는다 */
export interface ShopZone { name: string; note: string; color: string; at: [number, number]; cells: [number, number][]; n: number }
const SHOP_ZONE_NAME: Record<string, string> = { 교육: '학원가', 보건의료: '병원가', 소매: '쇼핑거리', '예술·스포츠': '운동·여가 거리', '수리·개인': '생활서비스 거리', 숙박: '숙박촌' }
const zoneCache = new WeakMap<Living, Map<string, ShopZone[]>>()
export function shopZones(living: Living, hidden: Set<string>): ShopZone[] {
  const key = [...hidden].sort().join('|')
  const byHidden = zoneCache.get(living) ?? new Map<string, ShopZone[]>()
  zoneCache.set(living, byHidden)
  const hit = byHidden.get(key)
  if (hit) return hit
  const out = shopZonesRaw(living, hidden)
  byHidden.set(key, out)
  return out
}
function shopZonesRaw(living: Living, hidden: Set<string>): ShopZone[] {
  const { kinds, points } = living.stores
  const pts = points.filter(p => { const k = kinds[p[2]]; return k !== '음식' && !OFFICE_KINDS.has(k) && !hidden.has(k) })
  const marks = landmarksOf(living)
  const first = new Map<string, [number, number]>()
  return gridGroups(pts, p => [p[0], p[1]], 80, 12).filter(g => g.items.length >= 40)
    .sort((a, b) => b.items.length - a.items.length).map(g => {
      const n = g.items.length
      const byKind = new Map<string, number>()
      for (const p of g.items) byKind.set(kinds[p[2]], (byKind.get(kinds[p[2]]) ?? 0) + 1)
      const top = [...byKind].sort((a, b) => b[1] - a[1])
      const named = top[0][1] / n >= .35 && SHOP_ZONE_NAME[top[0][0]]
      const mark = marks.find(l => g.cells.some(c => distance(c, l.at) < 150))
      const where = placeName(living, g.at), label = named || '상권'
      const base = mark ? `${mark.name} 상권` : `${where} ${label}`.trim()
      const seenAt = first.get(base)
      if (!seenAt) first.set(base, g.at)
      return { name: seenAt ? `${where} ${bearing(seenAt, g.at)} ${label}`.trim() : base,
        note: `가게 ${n.toLocaleString()} · ${top.slice(0, 2).map(([k, v]) => `${k} ${v}`).join(' · ')}`,
        color: named ? kindColor(top[0][0]) : '#5f6270', at: g.at, cells: g.cells, n }
    })
}

/** 만원 → '4.4억' · '2,000만' */
export const won = (man: number | null | undefined) =>
  man == null ? '—' : man >= 10000 ? `${(man / 10000).toFixed(man >= 100000 ? 0 : 1).replace(/\.0$/, '')}억` : `${man.toLocaleString()}만`

/** 단지 한 곳의 고른 거래 값(지도 핀 글자) */
export function priceOf(c: Complex, deal: Deal): string | null {
  if (deal === 'monthly') return c.rent ? `보증금 ${won(c.deposit)} · 월 ${c.rent}만` : null
  if (deal === 'jeonse') return c.jeonse ? won(c.jeonse) : null
  return c.trade ? won(c.trade) : null
}
export const pick = (s: Stat) => s.dong ?? s.sgg

/** 실거래 한 줄 가격 — '매매 3.6억' · '전세 2.7억' · '보증금 3,000만 · 월 140만' */
export function dealPrice(d: Deal1): string {
  if (d.t === 'monthly') return `보증금 ${won(d.amount)} · 월 ${d.rent ?? '—'}만`
  return won(d.amount)
}
export const DEAL_NAME: Record<Deal1['t'], string> = { trade: '매매', jeonse: '전세', monthly: '월세' }
