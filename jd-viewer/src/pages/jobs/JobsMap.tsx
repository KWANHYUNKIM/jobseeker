import { useEffect, useRef, useState } from 'react'
import { clientId, geocode, loadMaps, REGION_CENTER, type Maps, type MapObj, type NMap, type NMarker } from './naverMaps'
import { payShort, type MapCompany } from './mapData'
import { cleanCompany, inBand, parkColor, parkFee, parkHour, priceOf, shopZones, shortName, spotsOf, won, zonesOf, type Complex, type Living, type Place, type Settings } from './living'

const esc = (s: string) => s.replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]!))
const mobile = () => window.matchMedia('(max-width: 850px)').matches
const DEAL_MARK = { monthly: '월', jeonse: '전', trade: '매' } as const

export interface MapFocus { key:string; company:string; address:string; exact:boolean }
export interface FlyTo { at:[number,number]; zoom:number; n:number }

/** 주거 구역 색 — 네이버 지도의 아파트 단지(갈색)·빌라(보라)·오피스텔(파랑) */
const ZONE_COLOR: Record<Complex['kind'], string> = { apt: '#a0703c', villa: '#8e5bb5', offi: '#2f6fd6' }

/** POI 아이콘(24 단위 흰 선) — 회사·음식·아파트·오피스텔·빌라 */
const POI_ICON = {
  co: 'M4 8h16v11H4zM9 8V6h6v2M4 13h16',
  food: 'M7 3v8M5 3v5a2 2 0 0 0 4 0V3M7 11v10M16 3c-2 1-3 4-3 7h3v11',
  apt: 'M6 20V5h8v15M14 10h4v10M9 8h2M9 12h2M9 16h2',
  offi: 'M6 20V4h12v16M9 8h2M13 8h2M9 12h2M13 12h2M10 20v-3h4v3',
  villa: 'M4 11l8-6 8 6M6 10v10h12V10M10 20v-5h4v5',
  park: 'M9 19V5h4.5a4 4 0 0 1 0 8H9',
}
/** 네이버 지도 안의 장소처럼 — 상자·말풍선 없이 동그란 POI 아이콘 + 흰 테두리 글자. n 이 있으면 아이콘 안에 개수 */
function poi(o: { prio: number; color: string; icon: keyof typeof POI_ICON; main: string; sub?: string; n?: number; on?: boolean; cls?: string; title?: string }) {
  const ic = o.n != null ? `<em>${o.n.toLocaleString()}</em>` : `<svg viewBox="0 0 24 24"><path d="${POI_ICON[o.icon]}"/></svg>`
  const text = o.main ? `<span class="nm-t"><b>${esc(o.main)}</b>${o.sub ? `<small>${esc(o.sub)}</small>` : ''}</span>` : ''
  return `<button type="button" class="nm ${o.cls ?? ''}${o.main ? '' : ' is-solo'} jm-lbl${o.on ? ' is-on' : ''}" data-prio="${o.prio}" style="--c:${o.color}"${o.title ? ` aria-label="${esc(o.title)}"` : ''}><i class="nm-ic" aria-hidden="true">${ic}</i>${text}</button>`
}

/** 회사 규모 — [이름, 색, 핀 모양 클래스, 짧은 표시]. 대기업 남색 각진 배지, 중견 하늘색 각진 배지, 중소 초록 원. 규모를 모르면 중소 */
const SIZE = [['대기업','#4338ca','is-big','대'],['중견기업','#0ea5e9','is-mid','견'],['중소기업','#03c75a','is-small','소']] as const
const sizeOf = (x: MapCompany) => SIZE.find(s => s[0] === x.size) ?? SIZE[2]
/** 묶음 안 규모별 공고 수 — [대기업, 중견, 중소] */
function mixOf(list: MapCompany[]) { const n = [0, 0, 0]; for (const x of list) n[SIZE.indexOf(sizeOf(x))] += x.n; return n }
/** 1,234 → '1.2천', 15,000 → '1.5만' */
const short = (n: number) => n >= 10000 ? `${(n / 10000).toFixed(1).replace(/\.0$/, '')}만` : n >= 1000 ? `${(n / 1000).toFixed(1).replace(/\.0$/, '')}천` : String(n)
/** 규모 비율 도넛 — 바깥 링 색이 대기업·중견·중소 비율, 가운데 글자 */
function donut(mix: number[], inner: string) {
  const t = mix.reduce((a, b) => a + b, 0) || 1, a = mix[0] / t * 360, b = a + mix[1] / t * 360
  return `<span class="nv-donut${inner.length > 3 ? ' is-long' : ''}" style="--a:${a}deg;--b:${b}deg"><em>${inner}</em></span>`
}

/** 점들을 감싼 영역 — 볼록 껍질을 pad m 만큼 둥글게 부풀린다(점이 하나면 원). 네이버 지도의 단지·상권 구역처럼 연하게 칠한다 */
function areaRing(pts: [number, number][], pad: number): [number, number][] {
  const ky = 111320, kx = 111320 * Math.cos(pts[0][0] * Math.PI / 180)
  const ring: [number, number][] = []
  for (const [lat, lng] of pts) for (let i = 0; i < 16; i++) {
    const t = i * Math.PI / 8
    ring.push([lng * kx + pad * Math.cos(t), lat * ky + pad * Math.sin(t)])
  }
  ring.sort((a, b) => a[0] - b[0] || a[1] - b[1])
  const cross = (o: [number, number], a: [number, number], b: [number, number]) => (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
  const half = (list: [number, number][]) => {
    const h: [number, number][] = []
    for (const p of list) { while (h.length >= 2 && cross(h[h.length - 2], h[h.length - 1], p) <= 0) h.pop(); h.push(p) }
    h.pop(); return h
  }
  return [...half(ring), ...half([...ring].reverse())].map(([x, y]) => [y / ky, x / kx])
}
/** 왼쪽 패널(데스크톱)이 지도를 가리는 너비 — 접혀 있으면 없다 */
function sideInset() {
  if (mobile()) return 16
  const s = document.querySelector<HTMLElement>('.jm-side')
  const r = s?.getBoundingClientRect()
  return r && r.width > 0 && getComputedStyle(s!).display !== 'none' ? Math.round(r.right) + 24 : 40
}

/** 지도 위 이름표가 겹치면 — 우선순위가 높은 것부터 자리를 잡고, 낮은 것은 차례로 빈 자리를 찾아본다(패널·도구 막대·범례 밑도 피한다).
 *  시·도 카드: 오른쪽 → 왼쪽으로 뒤집기 → 도넛만 → 도넛을 위·아래·옆으로 조금 비킨 자리. 시·도는 끝내 겹쳐도 지우지 않는다.
 *  구·회사 묶음 도넛과 주차장: 제자리 → 비킨 자리 → 글자를 접고 비킨 자리 → 그래도 없으면 뺀다(주차장은 접혀도 '3면 · 무료' 가 남는다).
 *  그 밖의 이름표: 간단한 모양(가격만·개수만·이름만)으로 접기 → 그래도 겹치면 뺀다.
 *  빠르게 — 보통 크기를 한 번에 재고, 접힌·왼쪽으로 뒤집힌 크기는 이름표마다 처음 한 번만 재서 기억한다(핀은 다시 쓰이므로 대개 다시 재지 않는다).
 *  비킨 자리는 그 크기를 옮겨 계산하고 마지막에 한 번에 적는다 — 정리 한 번에 브라우저 배치 계산이 한 번뿐이다.
 *  (예전처럼 후보마다 클래스를 바꾸고 다시 재면 이름표 90개 × 후보 20개만큼 브라우저가 배치를 다시 계산해 지도가 끊겼다) */
const NUDGE: [number, number][] = [[0, 0], [0, 26], [0, -26], [28, 0], [-28, 0], [24, 24], [-24, 24], [24, -24], [-24, -24],
  [0, 46], [0, -46], [48, 0], [-48, 0], [40, 40], [-40, 40], [40, -40], [-40, -40], [0, 64], [0, -64]]
type Box = { l: number; t: number; r: number; b: number }
const toBox = (r: DOMRect): Box => ({ l: r.left, t: r.top, r: r.right, b: r.bottom })
const shift = (b: Box, x: number, y: number): Box => ({ l: b.l + x, t: b.t + y, r: b.r + x, b: b.b + y })
/** 이름표 모양별 크기 — 보통 크기(w·h)와, 보통 크기의 왼쪽 위를 0 으로 둔 접힌·뒤집힌 상자. 보통 크기가 바뀌면(글꼴 로딩 등) 다시 잰다 */
type Geo = { w: number; h: number; fold: Box; left?: Box }
const geoCache = new WeakMap<HTMLElement, Geo>()
function declutter(root: HTMLElement) {
  const labels = [...root.querySelectorAll<HTMLElement>('.jm-lbl')]
  for (const l of labels) { l.classList.remove('is-folded', 'is-gone', 'is-left'); l.style.removeProperty('--nx'); l.style.removeProperty('--ny') }
  const isRegion = (l: HTMLElement) => l.classList.contains('nv-region') || l.classList.contains('is-region')
  // 재기 — 보통 크기, 전부 접은 크기, 시·도 카드를 왼쪽으로 뒤집은 크기
  const area = toBox(root.getBoundingClientRect())
  const kept: Box[] = [...document.querySelectorAll<HTMLElement>('.jm-side,.nv-search,.nv-filters,.nv-rail,.nv-count,.nv-legend')].map(e => toBox(e.getBoundingClientRect()))
  const full = labels.map(l => toBox(l.getBoundingClientRect()))
  const rel = (b: Box, o: Box): Box => ({ l: b.l - o.l, t: b.t - o.t, r: b.r - o.l, b: b.b - o.t })
  const fresh = labels.map((l, i) => { const g = geoCache.get(l); return !g || Math.abs(g.w - (full[i].r - full[i].l)) > .5 || Math.abs(g.h - (full[i].b - full[i].t)) > .5 })
  const need = labels.filter((_, i) => fresh[i])
  if (need.length) {
    need.forEach(l => l.classList.add('is-folded'))
    const fr = need.map(l => toBox(l.getBoundingClientRect()))
    need.forEach(l => l.classList.remove('is-folded'))
    const regs = need.filter(isRegion)
    regs.forEach(l => l.classList.add('is-left'))
    const lr = new Map(regs.map(l => [l, toBox(l.getBoundingClientRect())]))
    regs.forEach(l => l.classList.remove('is-left'))
    let k = 0
    labels.forEach((l, i) => {
      if (!fresh[i]) return
      const f = full[i], lb = lr.get(l)
      geoCache.set(l, { w: f.r - f.l, h: f.b - f.t, fold: rel(fr[k++], f), left: lb && rel(lb, f) })
    })
  }
  const geo = labels.map(l => geoCache.get(l)!)
  const folded = labels.map((_, i) => shift(geo[i].fold, full[i].l, full[i].t))
  const left = new Map(labels.filter(isRegion).map(l => { const i = labels.indexOf(l); return [l, shift(geo[i].left ?? geo[i].fold, full[i].l, full[i].t)] }))
  // 자리 정하기 — 우선순위 높은 것부터
  const hit = (a: Box, k: Box) => a.l < k.r + 3 && a.r > k.l - 3 && a.t < k.b + 3 && a.b > k.t - 3
  const free = (b: Box) => !kept.some(k => hit(b, k))
  const nudge = (b: Box) => { for (const [x, y] of NUDGE) { const s = shift(b, x, y); if (free(s)) return { box: s, x, y } } return null }
  const plan: { l: HTMLElement; cls: string[]; x?: number; y?: number }[] = []
  const order = labels.map((_, i) => i).sort((a, b) => Number(labels[b].dataset.prio) - Number(labels[a].dataset.prio))
  for (const i of order) {
    const l = labels[i], f = full[i]
    if (f.b < area.t || f.t > area.b || f.r < area.l || f.l > area.r) continue
    if (free(f) || Number(l.dataset.prio) >= 1000) { kept.push(f); continue }
    if (isRegion(l)) {
      const lb = left.get(l)!
      if (free(lb)) { plan.push({ l, cls: ['is-left'] }); kept.push(lb); continue }
      const n = nudge(folded[i])
      plan.push({ l, cls: ['is-folded'], x: n?.x, y: n?.y }); kept.push(n?.box ?? folded[i])  // 시·도는 겹쳐도 남긴다
    } else if (l.classList.contains('nv-gu') || l.classList.contains('is-park')) {
      const n = nudge(f) ?? null
      if (n) { plan.push({ l, cls: [], x: n.x, y: n.y }); kept.push(n.box); continue }
      const nf = nudge(folded[i])
      if (nf) { plan.push({ l, cls: ['is-folded'], x: nf.x, y: nf.y }); kept.push(nf.box) } else plan.push({ l, cls: ['is-gone'] })
    } else if (free(folded[i])) { plan.push({ l, cls: ['is-folded'] }); kept.push(folded[i]) }
    else plan.push({ l, cls: ['is-gone'] })
  }
  // 적기 — 한 번에
  for (const p of plan) {
    p.l.classList.add(...p.cls)
    if (p.x || p.y) { p.l.style.setProperty('--nx', (p.x ?? 0) + 'px'); p.l.style.setProperty('--ny', (p.y ?? 0) + 'px') }
  }
}
/** 겹침 정리는 한 프레임에 한 번만 — 지도 멈춤·회사 다시 그리기·동네 다시 그리기가 같은 프레임에 겹쳐도 한 번 돈다.
 *  두 프레임 뒤에 도는 것은 네이버 마커가 내용을 붙이는 데 한 프레임이 걸리기 때문이다 */
let declutterFrame = 0
function scheduleDeclutter(root: HTMLElement) {
  if (declutterFrame) return
  declutterFrame = requestAnimationFrame(() => requestAnimationFrame(() => { declutterFrame = 0; declutter(root) }))
}

const RAIL_ICON = {
  home: <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 11l9-7 9 7M5 10v10h14V10"/></svg>,
  food: <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M7 3v8M5 3v5a2 2 0 0 0 4 0V3M7 11v10M16 3c-2 1-3 4-3 7h3v11"/></svg>,
  shop: <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 9l1.5-5h13L20 9M4 9h16v11H4zM9 20v-6h6v6"/></svg>,
  ride: <svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="6" cy="17" r="3"/><circle cx="18" cy="17" r="3"/><path d="M6 17h6l3-7h3M9 7h4"/></svg>,
  train: <svg viewBox="0 0 24 24" aria-hidden="true"><rect x="6" y="3" width="12" height="13" rx="3"/><path d="M6 11h12M9 20l-2 2M15 20l2 2M9 16v.01M15 16v.01"/></svg>,
  target: <svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="7"/><circle cx="12" cy="12" r="2"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3"/></svg>,
  plus: <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 5v14M5 12h14"/></svg>,
  minus: <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12h14"/></svg>,
  park: <svg viewBox="0 0 24 24" aria-hidden="true"><rect x="4" y="4" width="16" height="16" rx="4"/><path d="M10 17V8h3a2.5 2.5 0 0 1 0 5h-3"/></svg>,
}
const RAIL: [keyof Pick<Settings,'homes'|'alleys'|'stations'|'parking'|'shops'|'delivery'>, string, React.ReactNode][] = [
  ['homes','집값',RAIL_ICON.home],['alleys','먹자골목',RAIL_ICON.food],['stations','지하철',RAIL_ICON.train],['parking','주차',RAIL_ICON.park],['shops','상권',RAIL_ICON.shop],['delivery','배달',RAIL_ICON.ride],
]

/** 둘러보기에서 동네 레이어를 여는 확대 수준 — 이보다 멀면 단지·상권이 너무 많아 읽을 수 없다 */
export const HOOD_ZOOM=15
/** 느린 기기(코어 4개 이하 또는 메모리 4GB 이하)는 동네 레이어를 덜 그린다 — 마커 하나하나가 지도를 끌 때마다 SDK 가 옮기는 DOM 이라 수가 곧 무게다 */
const LITE = (navigator.hardwareConcurrency || 8) <= 4 || ((navigator as Navigator & { deviceMemory?: number }).deviceMemory ?? 8) <= 4
const BUDGET = LITE ? { zones: 5, shopZones: 4, homes: 15, parking: 30, themes: 4 } : { zones: 10, shopZones: 8, homes: 30, parking: 80, themes: 8 }

/** 채용 지도 — 화면을 채우는 지도 한 장. 목록의 회사들을 핀으로, 고른 회사는 그 자리로 옮겨 주변 상권·먹자골목·배달 범위·시세를 겹친다.
 *  공고를 고르지 않아도 HOOD_ZOOM 이상 확대하면 화면 가운데(around) 주변 단지·상권·먹자골목·역을 바로 그린다 */
export function JobsMap({region,district,companies,regionCounts,focus,living,places,around,settings,set,flyTo,selected,onPick,onCompanies,onView,onLocate,onSelect}:{
  region:string;district:string;companies:MapCompany[]|null;regionCounts:{name:string;count:number}[];focus:MapFocus|null
  living:Living|null;places:Place[]|null;around:[number,number]|null;settings:Settings;set:(p:Partial<Settings>)=>void;flyTo:FlyTo|null;selected:string|null
  onPick:(key:string)=>void;onCompanies:(list:MapCompany[])=>void;onView:(center:[number,number]|null)=>void;onLocate:(at:[number,number]|null)=>void;onSelect:(id:string)=>void
}){
  const node=useRef<HTMLDivElement>(null)
  const ctx=useRef<{m:Maps;map:NMap}|null>(null)
  const [here,setHere]=useState<{key:string;at:[number,number]}|null>(null)
  const [ready,setReady]=useState(0)
  const [hiddenSizes,setHiddenSizes]=useState<string[]>([])
  const [error,setError]=useState('')
  const cb=useRef({onPick,onCompanies,onView,onLocate,onSelect})
  useEffect(()=>{cb.current={onPick,onCompanies,onView,onLocate,onSelect}},[onPick,onCompanies,onView,onLocate,onSelect])
  const radiusRef=useRef(settings.radius)
  useEffect(()=>{radiusRef.current=settings.radius},[settings.radius])

  /** 근무지 둘레 meters 가 보이게 — 데스크톱은 왼쪽 패널, 모바일은 아래 시트(지도가 시트 위까지만 깔린다)를 빼고 맞춘다 */
  const lastFit=useRef<{at:[number,number];meters:number}|null>(null)
  const fitAround=(at:[number,number],meters:number)=>{
    const c=ctx.current
    if(!c)return
    lastFit.current={at,meters}
    const {m,map}=c
    const dLat=meters/111320,dLng=meters/(111320*Math.cos(at[0]*Math.PI/180))
    map.fitBounds(new m.LatLngBounds(new m.LatLng(at[0]-dLat,at[1]-dLng),new m.LatLng(at[0]+dLat,at[1]+dLng)),
      mobile()?{top:64,right:56,bottom:56,left:16}:{top:76,right:72,bottom:64,left:sideInset()})
  }

  const fitRef=useRef(fitAround)
  useEffect(()=>{fitRef.current=fitAround})
  useEffect(()=>{
    if(!clientId)return
    let alive=true
    let ro:ResizeObserver|undefined
    const auth=()=>{if(alive)setError('네이버 지도 인증에 실패했습니다.')}
    window.addEventListener('job-map-auth-error',auth)
    loadMaps().then(m=>{
      if(!alive||!node.current)return
      // 확대·축소는 오른쪽 도구 막대(네이버 부동산 지도처럼)에서 — SDK 기본 슬라이더는 끈다
      const map=new m.Map(node.current,{center:new m.LatLng(36.3,127.8),zoom:7,zoomControl:false,
        scaleControl:!mobile(),mapDataControl:false,logoControlOptions:{position:m.Position.BOTTOM_LEFT},scaleControlOptions:{position:m.Position.BOTTOM_RIGHT}})
      ctx.current={m,map}
      const el=node.current
      // 지도 루트는 setSize 가 px 크기를 박아 더는 변하지 않는다 — 바깥 칸(.jm-canvas, 모바일 시트 높이에 따라 바뀐다)을 본다
      const box=el.parentElement!
      let lastH=box.clientHeight
      ro=new ResizeObserver(()=>{
        map.setSize(new m.Size(box.clientWidth,box.clientHeight))
        // 모바일 시트가 오르내려 지도 높이가 크게 바뀌면, 마지막으로 맞춘 범위를 새 크기로 다시 맞추고 이름표 겹침을 다시 본다
        if(Math.abs(box.clientHeight-lastH)>40&&lastFit.current)fitRef.current(lastFit.current.at,lastFit.current.meters)
        lastH=box.clientHeight
        scheduleDeclutter(el)
      })
      ro.observe(box)
      m.Event.addListener(map,'idle',()=>{
        scheduleDeclutter(el)
        const b=map.getBounds()
        cb.current.onView(map.getZoom()>=HOOD_ZOOM?[(b.getMin().y+b.getMax().y)/2,(b.getMin().x+b.getMax().x)/2]:null)
      })
      setReady(n=>n+1)
    }).catch(e=>{if(alive)setError(e instanceof Error?e.message:'네이버 지도를 불러오지 못했습니다.')})
    return ()=>{alive=false;ro?.disconnect();window.removeEventListener('job-map-auth-error',auth);ctx.current?.map.destroy();ctx.current=null}
  },[])

  // 고른 회사로 이동 — 근무지 점 + 이름
  const focusKey=focus?focus.key+'|'+focus.address:''
  useEffect(()=>{
    const c=ctx.current
    if(!c||!focus)return
    const {m,map}=c
    let alive=true
    const markers:NMarker[]=[]
    ;(async()=>{
      const at=await geocode(m,focus.address)
      if(!alive)return
      if(!at||at==='denied'){cb.current.onLocate(null);return}
      markers.push(new m.Marker({position:new m.LatLng(at[0],at[1]),map,title:focus.company,zIndex:300,
        icon:{content:`<span class="jm-work${focus.exact?'':' is-rough'}"><i></i><b class="jm-lbl" data-prio="1000">${esc(shortName(cleanCompany(focus.company),10))}${focus.exact?'':' · 구 중심'}</b></span>`,anchor:new m.Point(9,9)}}))
      setHere({key:focusKey,at})
      fitAround(at,focus.exact?radiusRef.current:1500)
      cb.current.onLocate(at)
    })()
    return ()=>{alive=false;markers.forEach(x=>x.setMap(null))}
  // eslint-disable-next-line react-hooks/exhaustive-deps -- 고른 회사(focusKey)·지도 준비(ready)가 바뀔 때만
  },[ready,focusKey])

  // 목록 화면 — 조건에 맞는 공고 전부. 네이버 부동산 지도처럼 확대 단계마다 묶음을 바꾸고, 화면 안에 든 것만 그린다
  //   시·도 원(전국, 확대 10 미만) → 구 원(확대 13 미만) → 회사 핀(가까운 것은 개수 원으로 묶는다)
  const lastArea=useRef<string|null>(null)
  const listSig=(companies?.length??-1)+'|'+(companies?.slice(0,30).map(c=>c.company+c.n).join(',')??'')+'|'+regionCounts.map(r=>r.name+r.count).join(',')
  useEffect(()=>{
    const c=ctx.current
    if(!c||focus)return
    const {m,map}=c
    let alive=true, drawing=0
    // 그린 핀 — 열쇠(확대 단계·설명·자리)가 같으면 다음에도 그대로 쓴다
    let markers=new Map<string,NMarker>()
    const ll=(p:[number,number])=>new m.LatLng(p[0],p[1])
    const clear=()=>{markers.forEach(x=>x.setMap(null));markers=new Map()}
    const keyOf=(at:[number,number],title:string)=>`${map.getZoom()}|${title}|${at[0]},${at[1]}`
    const shownCos=companies?.filter(x=>!hiddenSizes.includes(sizeOf(x)[0]))??null
    // 지역 거르기가 실제로 바뀔 때만 그곳으로 옮긴다 — 공고를 열고 닫거나 목록이 바뀌어도 보던 자리를 지킨다(전국으로 튕기지 않게)
    const area=region+'|'+district
    if(lastArea.current!==area){
      lastArea.current=area
      const center=REGION_CENTER[region]
      if(center){map.setCenter(ll([center[0],center[1]]));map.setZoom(center[2])}
      else{map.setCenter(ll([36.3,127.8]));map.setZoom(7)}
      // 시·군·구를 골랐으면 그곳으로 더 들어간다 — 회사 핀이 보이는 13
      if(center&&district)void geocode(m,`${region} ${district}`).then(g=>{if(alive&&g&&g!=='denied'){map.setCenter(ll(g));map.setZoom(13)}})
    }
    // 시·도·구는 지도가 이미 지명을 쓰므로 개수 아이콘만(이름을 거듭 쓰면 '서울서울' 처럼 겹친다), 주소 없음·회사 묶음은 개수 아이콘 + 설명
    const cluster=(at:[number,number],n:number,label:string,title:string,cls:string,click:()=>void,prio=60):[string,()=>NMarker]=>[keyOf(at,title),()=>{
      const mk=new m.Marker({position:ll(at),map,zIndex:20+Math.min(n,200),title,
        icon:{content:poi({prio,cls,title,n,icon:'co',color:cls==='is-muted'?'#8b909a':'#03c75a',
          main:cls==='is-region'||!cls?'':label}),anchor:new m.Point(0,0)}})
      m.Event.addListener(mk,'click',click)
      return mk
    }]
    // 규모 도넛 묶음 — 시·도는 카드(도넛 + 지역 이름 + '대·견·소' 구성), 구·회사 묶음은 도넛만(가운데 공고 수·회사 수)
    const ring=(at:[number,number],html:string,title:string,click:()=>void,prio:number,z:number):[string,()=>NMarker]=>[keyOf(at,title),()=>{
      const mk=new m.Marker({position:ll(at),map,zIndex:z,title,icon:{content:html.replace('data-prio', `data-prio="${prio}" aria-label="${esc(title)}"`),anchor:new m.Point(0,0)}})
      m.Event.addListener(mk,'click',click)
      return mk
    }]
    const parts=(mix:number[])=>SIZE.map((s,i)=>mix[i]?`<span><i class="${s[2]}" style="--c:${s[1]}"></i>${s[3]} ${short(mix[i])}</span>`:'').join('')
    const draw=async()=>{
      const my=++drawing
      const zoom=map.getZoom(), b=map.getBounds()
      const inView=(p:[number,number],pad=0.02)=>p[0]>=b.getMin().y-pad&&p[0]<=b.getMax().y+pad&&p[1]>=b.getMin().x-pad&&p[1]<=b.getMax().x+pad
      const next:[string,()=>NMarker][]=[]
      if(!region&&zoom<10&&shownCos){
        const byRegion=new Map<string,MapCompany[]>()
        for(const x of shownCos)if(x.region&&REGION_CENTER[x.region])byRegion.set(x.region,[...(byRegion.get(x.region)??[]),x])
        for(const [name,group] of byRegion){
          const rc=REGION_CENTER[name], mix=mixOf(group), total=mix[0]+mix[1]+mix[2]
          next.push(ring([rc[0],rc[1]],`<button type="button" class="nv-region jm-lbl" data-prio>${donut(mix,short(total))}<span class="nv-region-t"><b>${esc(name)}</b><small>${parts(mix)}</small></span></button>`,
            `${name} 채용 ${total.toLocaleString()}건 · 대기업 ${mix[0]} · 중견 ${mix[1]} · 중소 ${mix[2]}`,()=>map.morph(ll([rc[0],rc[1]]),Math.max(rc[2],10)),70+Math.min(total,900)/10,20+Math.round(Math.min(total,9000)/30)))  // 공고가 많은 지역 카드가 위로
        }
      }else if(!region&&zoom<10){
        for(const r of regionCounts){
          const rc=REGION_CENTER[r.name]
          if(!rc||!r.count)continue
          next.push(cluster([rc[0],rc[1]],r.count,r.name,`${r.name} 채용 ${r.count}건`,'is-region',()=>map.morph(ll([rc[0],rc[1]]),Math.max(rc[2],10)),70+Math.min(r.count,900)/10))
        }
      }else if(shownCos){
        const list=shownCos.filter(x=>x.region&&REGION_CENTER[x.region])
        // 구 가운데 — '인천 연수구' 를 좌표로(브라우저에 담아 둔다). 구를 모르는 회사는 시·도 가운데
        const byGu=new Map<string,MapCompany[]>()
        for(const x of list){const k=x.district?`${x.region} ${x.district}`:x.region!;byGu.set(k,[...(byGu.get(k)??[]),x])}
        const guAt=new Map<string,[number,number]>()
        for(const k of byGu.keys()){
          const g=k.includes(' ')?await geocode(m,k):null
          const rc=REGION_CENTER[k.split(' ')[0]]
          guAt.set(k,g&&g!=='denied'?g:[rc[0],rc[1]])
        }
        if(!alive||my!==drawing)return
        if(zoom<13){
          for(const [k,group] of byGu){
            const at=guAt.get(k)!
            if(!inView(at,0.1))continue
            const jobs=group.reduce((n,x)=>n+x.n,0)
            const gu=k.split(' ')[1]??`${k} (구 미상)`
            const mix=mixOf(group)
            next.push(ring(at,`<button type="button" class="nv-gu jm-lbl" data-prio>${donut(mix,short(jobs))}</button>`,
              `${gu} 채용 ${jobs}건 · 회사 ${group.length}곳 · 대기업 ${mix[0]} · 중견 ${mix[1]} · 중소 ${mix[2]}`,()=>map.morph(ll(at),14),60,20+Math.min(jobs,200)))
          }
        }else{
          // 화면 근처 구의 회사 주소만 좌표로 바꾼다(한 번에 최대 40곳, 브라우저에 담아 다음부터는 바로)
          const near=[...byGu].filter(([k])=>inView(guAt.get(k)!,0.05)).flatMap(([,g])=>g)
          const want=near.filter(x=>x.addr)
          const placed:[MapCompany,[number,number]][]=[]
          let asked=0
          for(const x of want){
            if(x.at){placed.push([x,x.at]);continue}  // 서버가 저장해 둔 좌표 — 묻지 않는다
            if(asked>=40)continue
            const g=await geocode(m,x.addr)
            asked++
            if(!alive||my!==drawing)return
            if(g&&g!=='denied')placed.push([x,g])
          }
          // 화면에서 64px 안에 몰린 회사는 개수 원 하나로(누르면 두 단계 확대)
          const proj=(p:[number,number])=>{const s=map.getSize(),bb=map.getBounds();return [(p[1]-bb.getMin().x)/(bb.getMax().x-bb.getMin().x)*s.width,(bb.getMax().y-p[0])/(bb.getMax().y-bb.getMin().y)*s.height]}
          const cells=new Map<string,[MapCompany,[number,number]][]>()
          for(const pc of placed){
            if(!inView(pc[1],0))continue
            const [x,y]=proj(pc[1]);const key=Math.floor(x/64)+':'+Math.floor(y/64)
            cells.set(key,[...(cells.get(key)??[]),pc])
          }
          for(const group of cells.values()){
            if(group.length>1){
              const at:[number,number]=[group.reduce((s,[,p])=>s+p[0],0)/group.length,group.reduce((s,[,p])=>s+p[1],0)/group.length]
              const jobs=group.reduce((n,[x])=>n+x.n,0)
              // 더 확대할 수 없거나(같은 건물) 충분히 확대했으면 묶인 회사들을 패널에 펼친다 — 네이버 부동산에서 단지를 누를 때처럼
              const spread=Math.max(...group.map(([,p])=>Math.abs(p[0]-at[0])+Math.abs(p[1]-at[1])))
              const cos=group.map(([x])=>x), mix=mixOf(cos)
              next.push(ring(at,`<button type="button" class="nv-gu is-co jm-lbl" data-prio>${donut(mix,String(group.length))}<span class="nv-gu-t">공고 ${jobs}</span></button>`,`회사 ${group.length}곳 · 공고 ${jobs}건`,
                ()=>zoom>=17||spread<0.0004?cb.current.onCompanies(cos):map.morph(ll(at),Math.min(19,zoom+2)),80+(mix[0]?20:0),40+group.length))
            }else{
              const [x,at]=group[0]
              next.push([keyOf(at,x.company+x.n),()=>{
                const [sz,color,cls]=sizeOf(x), rank=cls==='is-big'?40:cls==='is-mid'?20:0
                const mk=new m.Marker({position:ll(at),map,zIndex:60+rank,title:`${x.company} · ${sz} · 공고 ${x.n}건`,
                  icon:{content:poi({prio:50+Math.min(x.n,40)+rank,color,cls,icon:'co',main:shortName(cleanCompany(x.company),11)+(x.n>1?` 공고 ${x.n}`:''),
                    sub:[cls==='is-small'?'':sz,x.pay?payShort(x.pay):''].filter(Boolean).join(' · ')||undefined}),anchor:new m.Point(0,0)}})
                m.Event.addListener(mk,'click',()=>x.n>1?cb.current.onCompanies([x]):cb.current.onPick(x.jobs[0][0]))
                return mk
              }])
            }
          }
          // 주소를 모르는 회사는 구 가운데에 흐린 원으로(누르면 그 구 목록)
          for(const [k,group] of byGu){
            const no=group.filter(x=>!x.addr)
            const at=guAt.get(k)!
            if(!no.length||!inView(at,0))continue
            const gu=k.split(' ')[1]??k
            next.push(cluster(at,no.reduce((n,x)=>n+x.n,0),`${gu} · 주소 없음`,`${k} 상세 주소 없는 회사 ${no.length}곳`,'is-muted',()=>cb.current.onCompanies(no),30))
          }
        }
      }
      if(!alive||my!==drawing)return
      // 같은 핀·묶음은 그대로 두고 바뀐 것만 새로 만든다 — 지도를 끌 때마다 수백 개를 지웠다 다시 그리지 않게
      const keep=new Map<string,NMarker>()
      for(const [k,make] of next){
        if(keep.has(k))continue
        const old=markers.get(k)
        if(old){keep.set(k,old);markers.delete(k)}else keep.set(k,make())
      }
      markers.forEach(x=>x.setMap(null))
      markers=keep
      if(node.current)scheduleDeclutter(node.current)
    }
    const l=m.Event.addListener(map,'idle',()=>{void draw()})
    void draw()
    return ()=>{alive=false;m.Event.removeListener(l);clear()}
  // eslint-disable-next-line react-hooks/exhaustive-deps -- 회사 목록(listSig)·지역·고른 회사가 바뀔 때만 다시 건다
  },[ready,listSig,region,district,focusKey,hiddenSizes.join()])

  // 동네 레이어 — 상권 범위 · 업소 POI · 먹자골목 구역 · 주거 구역(아파트 단지·빌라촌·오피스텔촌) · 배달 범위 · 단지 시세
  const at=here&&here.key===focusKey?here.at:null
  // 근무지가 없으면 화면 가운데를 기준으로 — 그때는 단지·먹자골목·역이 회사 핀보다 뒤에 서고(low), 반경·배달 원은 그리지 않는다
  const hub=at??around
  const low=at?0:-650
  // 둘러볼 때 화면 가운데(around)는 지도를 끌 때마다 바뀐다 — 레이어는 새 동네 값(living)이 올 때만 다시 그리고, 가운데는 ref 로 읽는다
  const hubRef=useRef(hub)
  useEffect(()=>{hubRef.current=hub})
  const hasHub=!!hub
  const hiddenSig=settings.hidden.join('|')
  useEffect(()=>{
    const c=ctx.current
    const h=hubRef.current
    if(!c||!living||!h)return
    const {m,map}=c
    const objs:MapObj[]=[]
    const ll=(p:[number,number])=>new m.LatLng(p[0],p[1])
    if(settings.shops){
      if(at)objs.push(new m.Circle({map,center:ll(at),radius:living.radius,strokeColor:'#3c377a',strokeOpacity:.5,strokeWeight:1.5,fillOpacity:0,clickable:false}))
      // 가게마다 찍지 않고 몰린 곳을 구역으로 — 오피스텔촌처럼 연한 영역 + 'OO역 학원가' 이름표(큰 구역 8곳)
      shopZones(living,new Set(settings.hidden)).slice(0,BUDGET.shopZones).forEach((z,i)=>{
        objs.push(new m.Polygon({map,paths:[areaRing(z.cells,55).map(ll)],clickable:false,
          fillColor:z.color,fillOpacity:.14,strokeColor:z.color,strokeOpacity:.7,strokeWeight:1.5,strokeStyle:'shortdash'}))
        objs.push(new m.Marker({position:ll(z.at),map,zIndex:45,clickable:false,title:`${z.name} · ${z.note}`,
          icon:{content:`<span class="nv-zone jm-lbl" style="--z:${z.color}" data-prio="${720-i+low}"><b>${esc(z.name)}</b><small>${esc(z.note)}</small></span>`,anchor:new m.Point(0,0)}}))
      })
    }
    // 주차장 — 받은 곳 전부(1 km 안). 색은 요금(무료 초록 → 비쌀수록 빨강), 글자는 '3면 · 무료' 가 먼저, 이름은 작게. 무료가 겹칠 때 앞에 선다
    if(settings.parking)(living.parking??[]).slice(0,BUDGET.parking).forEach((p,i)=>{
      const free=parkHour(p)===0, h=parkHour(p)
      // 노상 주차장은 도로 위에 요금 색 선으로 긋고, 이름표는 그 선 가운데에 단다 — 점 하나로는 어느 길 어느 쪽인지 모른다
      if(p.line&&p.line.length>1)objs.push(new m.Polyline({map,path:p.line.map(ll),clickable:false,strokeColor:parkColor(p),strokeWeight:6,strokeOpacity:.85,strokeLineCap:'round',strokeLineJoin:'round',zIndex:5}))
      const pin=p.line&&p.line.length>1?p.line[Math.floor(p.line.length/2)]:p.at
      objs.push(new m.Marker({position:ll(pin),map,zIndex:(free?130:110)-Math.min(i,60),clickable:false,
        title:`${p.name} · ${p.kind} ${p.type} · ${p.slots??'—'}면 · ${parkFee(p)}${h?` (시간당 약 ${h.toLocaleString()}원)`:''}`,
        icon:{content:poi({prio:(free?780:620)-Math.min(i,60)+low,color:parkColor(p),icon:'park',cls:'is-park',main:`${p.slots??'—'}면 · ${parkFee(p)}`,sub:shortName(p.name,10)}),anchor:new m.Point(0,0)}}))
    })
    // 인스타 지도처럼 이모지 핀 — 랜드마크(백화점·아울렛·시장)가 가장 앞, 테마 거리(패션·카페·술집·곱창…)는 상권·먹자골목 켜기를 따른다
    const spots=spotsOf(living).filter(s=>settings[s.layer])
    ;[...spots.filter(s=>s.landmark),...spots.filter(s=>!s.landmark).slice(0,BUDGET.themes)].forEach((s,i)=>{
      objs.push(new m.Marker({position:ll(s.at),map,zIndex:(s.landmark?190:170)-i,clickable:false,title:`${s.name} · ${s.note}`,
        icon:{content:`<span class="nv-spot${s.landmark?' is-landmark':''} jm-lbl" data-prio="${(s.landmark?880:760)-i+low}"><i>${s.emoji}</i><span><b>${esc(s.name)}</b><small>${esc(s.note)}</small></span></span>`,anchor:new m.Point(0,0)}}))
    })
    // 배달 — 1·2·3 km 동심원을 다 그리고 원마다 '🛵 1km 안 2,395곳' 칩. 고른 반경만 진하게, 칩을 누르면 그 반경을 고른다
    if(settings.delivery&&at){
      for(const d of living.delivery){
        const on=d.radius===settings.deliveryRadius
        objs.push(new m.Circle({map,center:ll(at),radius:d.radius,strokeColor:'#ff6b2c',strokeOpacity:on?.9:.35,strokeWeight:on?2.5:1.5,
          strokeStyle:on?'solid':'shortdash',fillColor:'#ff6b2c',fillOpacity:on?.06:0,clickable:false}))
        const mk=new m.Marker({position:ll([at[0]+d.radius/111320,at[1]]),map,zIndex:on?95:90,title:`배달 ${d.radius/1000}km 안 음식점 ${d.food.toLocaleString()}곳 (추정)`,
          icon:{content:`<button type="button" class="nv-ring jm-lbl${on?' is-on':''}" data-prio="${on?420:380}"><i>🛵</i>${d.radius/1000}km 안 <b>${d.food.toLocaleString()}</b>곳</button>`,anchor:new m.Point(0,0)}})
        m.Event.addListener(mk,'click',()=>set({deliveryRadius:d.radius as Settings['deliveryRadius']}))
        objs.push(mk)
      }
    }
    if(settings.stations)for(const [si,st] of (living.stations??[]).entries())
      objs.push(new m.Marker({position:ll(st.at),map,zIndex:150,title:`${st.name} · ${st.lines}`,clickable:false,
        icon:{content:`<span class="jm-station jm-lbl" data-prio="${(si?330:600)+low}"><i aria-hidden="true">M</i><span>${esc(st.name)}</span></span>`,anchor:new m.Point(0,0)}}))
    const dists=living.alleys.map(a=>(a.center[0]-h[0])**2+(a.center[1]-h[1])**2)
    const nearA=dists.indexOf(Math.min(...dists))
    const area=(pts:[number,number][],pad:number,color:string,soft=false,on=false)=>new m.Polygon({map,paths:[areaRing(pts,pad).map(ll)],clickable:false,
      fillColor:color,fillOpacity:on?.18:soft?.05:.16,strokeColor:color,strokeOpacity:on?.9:soft?.5:.3,strokeWeight:on?2:1,strokeStyle:soft&&!on?'shortdash':'solid'})
    // 주거 구역 — 실거래 단지가 모인 곳을 종류별 영역으로 칠하고 가운데에 이름(아파트 단지명·'OO동 빌라촌'·'OO동 오피스텔촌')
    if(settings.homes&&places?.length)zonesOf(places).slice(0,BUDGET.zones).forEach((z,i)=>{
      objs.push(area(z.members.map(p=>p.at),z.members.length===1?40:55,ZONE_COLOR[z.kind]))
      objs.push(new m.Marker({position:ll(z.at),map,zIndex:40,clickable:false,title:`${z.name} · ${z.note}`,
        icon:{content:`<span class="nv-zone is-${z.kind} jm-lbl" data-prio="${700-i+low}"><b>${esc(shortName(z.name,14))}</b><small>${esc(z.note)}</small></span>`,anchor:new m.Point(0,0)}}))
    })
    // 먹자골목 — 음식점이 몰린 구역을 연한 주황 영역으로, 가운데에 '언주로85길 먹자골목' 이름표
    if(settings.alleys)living.alleys.forEach((a,i)=>{
      const id=`a:${i}:${a.name}`, on=selected===id
      const place=a.name.split(' ').slice(1).join(' ')||a.name
      objs.push(area(a.hull.length?a.hull:[a.center],15,'#ff7a2e',true,on))
      const mk=new m.Marker({position:ll(a.center),map,zIndex:on?250:120-i,title:`${a.name} 먹자골목 · 음식점 ${a.n}곳`,
        icon:{content:poi({prio:on?900:(i===nearA?450:300-i)+low,color:'#ff7a2e',icon:'food',on,main:`${shortName(place,10)} 먹자골목`,sub:`음식점 ${a.n}`}),anchor:new m.Point(0,0)}})
      m.Event.addListener(mk,'click',()=>cb.current.onSelect(id))
      objs.push(mk)
    })
    if(settings.homes&&places){
      // 네이버 지도처럼 단지마다 '이름 + 가격' — 아파트·오피스텔·빌라를 한꺼번에(상단 유형 필터로 좁힌다), 거래 많은 단지부터
      const shown=places.filter(p=>(settings.mapKind==='all'||p.kind===settings.mapKind)&&inBand(p.area,settings.size)).map(p=>[p,priceOf(p,settings.deal)] as const).filter(([,v])=>v)
        .sort((a,b)=>b[0].n-a[0].n).slice(0,BUDGET.homes)
      shown.forEach(([p,v],i)=>{
        const id='h:'+p.address, on=selected===id
        const mk=new m.Marker({position:ll(p.at),map,zIndex:on?260:80-i,title:`${p.name} · 전용 ${p.area ?? '—'}㎡ · ${p.n}건`,
          icon:{content:poi({prio:on?900:600-i+low,color:ZONE_COLOR[p.kind],icon:p.kind,on,main:shortName(p.name,9),
            sub:settings.deal==='monthly'?`월 ${p.rent}만/${won(p.deposit)}`:`${DEAL_MARK[settings.deal]} ${v}`}),anchor:new m.Point(0,0)}})
        m.Event.addListener(mk,'click',()=>cb.current.onSelect(id))
        objs.push(mk)
      })
    }
    if(node.current)scheduleDeclutter(node.current)
    return ()=>{objs.forEach(o=>o.setMap(null))}
  // eslint-disable-next-line react-hooks/exhaustive-deps -- 설정은 값들(hiddenSig 등)로 비교한다
  },[ready,living,places,at,hasHub,low,selected,settings.shops,settings.alleys,settings.delivery,settings.homes,settings.mapKind,settings.deal,settings.deliveryRadius,settings.size,settings.stations,settings.parking,hiddenSig])

  // 설정을 바꾸면 그 범위가 화면에 들어오게
  const prev=useRef({delivery:settings.delivery,deliveryRadius:settings.deliveryRadius,radius:settings.radius,shops:settings.shops})
  useEffect(()=>{
    const p=prev.current
    prev.current={delivery:settings.delivery,deliveryRadius:settings.deliveryRadius,radius:settings.radius,shops:settings.shops}
    if(!at)return
    if(settings.delivery&&(!p.delivery||p.deliveryRadius!==settings.deliveryRadius))fitAround(at,settings.deliveryRadius)
    else if(!settings.delivery&&p.delivery)fitAround(at,focus?.exact?settings.radius:1500)
    else if(settings.shops&&(!p.shops||p.radius!==settings.radius))fitAround(at,settings.radius)
  // eslint-disable-next-line react-hooks/exhaustive-deps -- 바뀐 설정에만 반응한다
  },[settings.delivery,settings.deliveryRadius,settings.radius,settings.shops])

  // 패널에서 고른 곳(먹자골목·단지)이나 검색에서 고른 회사로 이동 — 회사 주소를 모르면 더 넓게(구 13 · 시·도 9~11)
  useEffect(()=>{
    const c=ctx.current
    if(!c||!flyTo)return
    fitAround(flyTo.at,flyTo.zoom>=17?140:flyTo.zoom>=15?400:400*2**(15-flyTo.zoom))
  },[flyTo])

  if(!clientId)return <div className="jm-map-empty">지도 키(VITE_NAVER_MAP_CLIENT_ID)가 설정되지 않았습니다.</div>
  return <>
    <div className="jm-canvas"><div aria-label="채용 중인 회사 지도" ref={node}/></div>
    <nav className="nv-rail" aria-label="지도 도구">
      {hub&&living&&<div className="nv-rail-group">
        {RAIL.filter(([k])=>at||k!=='delivery').map(([k,t,icon])=><button key={k} aria-pressed={settings[k]} onClick={()=>set({[k]:!settings[k]})} title={t}>{icon}<span>{t}</span></button>)}
      </div>}
      <div className="nv-rail-group">
        {at&&<button onClick={()=>fitAround(at,focus?.exact?settings.radius:1500)} title="근무지로">{RAIL_ICON.target}<span>근무지</span></button>}
        <button onClick={()=>{const c=ctx.current;if(c)c.map.setZoom(c.map.getZoom()+1,true)}} aria-label="확대">{RAIL_ICON.plus}</button>
        <button onClick={()=>{const c=ctx.current;if(c)c.map.setZoom(c.map.getZoom()-1,true)}} aria-label="축소">{RAIL_ICON.minus}</button>
      </div>
    </nav>
    {!focus&&companies&&<div className="nv-legend" role="group" aria-label="회사 규모 — 눌러서 지도에서 숨기기·보이기">
      {SIZE.map(([name,color,cls])=>{
        const on=!hiddenSizes.includes(name), n=companies.filter(x=>sizeOf(x)[0]===name).length
        return <button key={name} aria-pressed={on} style={{'--c':color} as React.CSSProperties} onClick={()=>setHiddenSizes(h=>on?[...h,name]:h.filter(x=>x!==name))}>
          <i className={cls} aria-hidden="true"/>{name}<b>{n.toLocaleString()}</b></button>
      })}
    </div>}
    {error&&<div className="jm-map-empty" role="alert">{error} <button onClick={()=>window.location.reload()}>다시 시도</button></div>}
  </>
}
