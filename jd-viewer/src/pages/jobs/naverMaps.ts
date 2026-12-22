// 네이버 지도 SDK 를 한 번만 불러오고, 주소 → 좌표(Geocoding)를 브라우저에 담아 두는 곳 — 채용 지도(JobsMap)와 주변 시세 목록이 같이 쓴다.

export type LatLng = { lat:()=>number; lng:()=>number }
export type Pt = { x:number; y:number }
export type MapObj = { setMap:(map:NMap|null)=>void }
export type NMap = {
  destroy:()=>void; setCenter:(p:LatLng)=>void; setZoom:(n:number,animate?:boolean)=>void; getZoom:()=>number
  fitBounds:(b:object,margin?:object)=>void; morph:(p:LatLng,zoom:number)=>void
  getBounds:()=>{getMin:()=>Pt;getMax:()=>Pt}; getSize:()=>{width:number;height:number}; setSize:(s:object)=>void
}
export type NMarker = MapObj & { setZIndex:(z:number)=>void }
export type Overlay = MapObj & {
  onAdd:()=>void; draw:()=>void; onRemove:()=>void
  getPanes:()=>{overlayLayer:HTMLElement}; getProjection:()=>{fromCoordToOffset:(p:LatLng)=>Pt}
}
export type Maps = {
  Map: new (element:HTMLElement,opts:object)=>NMap
  LatLng: new (lat:number,lng:number)=>LatLng
  LatLngBounds: new (sw:LatLng,ne:LatLng)=>object
  Marker: new (opts:{position:LatLng;map:NMap;title?:string;zIndex?:number;clickable?:boolean;icon?:{content:string;anchor?:object}})=>NMarker
  Circle: new (opts:object)=>MapObj
  Polygon: new (opts:object)=>MapObj
  Polyline: new (opts:object)=>MapObj
  OverlayView: new ()=>Overlay
  Point: new (x:number,y:number)=>object
  Size: new (w:number,h:number)=>object
  Event: {addListener:(target:object,name:string,fn:()=>void)=>object;removeListener:(l:object)=>void}
  Position: Record<string,number>
  Service?:{Status:{OK:string};geocode:(input:{query:string},cb:(status:string,res:{v2:{addresses:{x:string;y:string}[]}})=>void)=>void}
}
type MapWindow = Window & { naver?:{maps:Maps}; jobMapReady?:()=>void; navermap_authFailure?:()=>void }

export const clientId = import.meta.env.VITE_NAVER_MAP_CLIENT_ID
let sdk: Promise<Maps> | undefined
export function loadMaps() {
  return sdk ??= new Promise<Maps>((resolve, reject) => {
    const w = window as MapWindow
    const script = document.createElement('script')
    const fail = () => reject(new Error('네이버 지도에 연결하지 못했습니다. 네트워크와 브라우저 차단 설정을 확인하세요.'))
    w.jobMapReady = () => { const api = w.naver?.maps; if (api?.Map) resolve(api); else fail() }
    w.navermap_authFailure = () => { window.dispatchEvent(new Event('job-map-auth-error')); reject(new Error('네이버 지도 인증 실패')) }
    script.src = 'https://oapi.map.naver.com/openapi/v3/maps.js?ncpKeyId=' + encodeURIComponent(clientId) + '&submodules=geocoder&callback=jobMapReady'
    script.onerror = fail
    document.head.appendChild(script)
  })
}

/** 시·도 가운데(시청·도청 부근)와 지도 확대 수준 — 주소를 못 찾아도 지역 화면이 그 지역을 비추게 */
export const REGION_CENTER: Record<string,[number,number,number]> = {
  서울:[37.5665,126.978,11],인천:[37.4563,126.7052,11],경기:[37.4138,127.5183,9],강원:[37.8228,128.1555,9],
  충남:[36.5184,126.8,9],세종:[36.48,127.289,11],충북:[36.6357,127.4917,9],경북:[36.4919,128.8889,9],
  대전:[36.3504,127.3845,11],대구:[35.8714,128.6014,11],울산:[35.5384,129.3114,11],전북:[35.7175,127.153,9],
  경남:[35.4606,128.2132,9],부산:[35.1796,129.0756,11],광주:[35.1595,126.8526,11],전남:[34.8679,126.991,9],제주:[33.4996,126.5312,10],
}

const GEO_KEY = 'jobmap-geo-v1'
const geoCache: Record<string,[number,number]|null> = (() => { try { return JSON.parse(localStorage.getItem(GEO_KEY) || '{}') } catch { return {} } })()
let saveTimer: number | undefined
function save() {
  clearTimeout(saveTimer)
  saveTimer = window.setTimeout(() => { try { localStorage.setItem(GEO_KEY, JSON.stringify(geoCache)) } catch { /* 저장 공간이 없으면 다음에 다시 묻는다 */ } }, 300)
}

/** 주소 → [위도, 경도]. 없으면 null, 권한이 없으면(403) 'denied' */
export function geocode(m: Maps, address: string): Promise<[number,number]|null|'denied'> {
  if (address in geoCache) return Promise.resolve(geoCache[address])
  const service = m.Service
  if (!service) return Promise.resolve('denied')
  return new Promise(resolve => {
    const timer = window.setTimeout(() => resolve('denied'), 8000)
    service.geocode({ query: address }, (code, res) => {
      clearTimeout(timer)
      if (code !== service.Status.OK) { resolve('denied'); return }
      const hit = res?.v2?.addresses?.[0]
      const at: [number,number] | null = hit ? [Number(hit.y), Number(hit.x)] : null
      geoCache[address] = at && Number.isFinite(at[0]) && Number.isFinite(at[1]) ? at : null
      save()
      resolve(geoCache[address])
    })
  })
}

/** 여러 주소를 12개씩 나눠 묻는다(단지 120곳을 6개씩 묻면 8초에 가까웠다) */
export async function geocodeMany(addresses: string[]): Promise<Record<string,[number,number]|null>> {
  const m = await loadMaps()
  const out: Record<string,[number,number]|null> = {}
  const todo = [...new Set(addresses)]
  for (let i = 0; i < todo.length; i += 12) {
    const part = todo.slice(i, i + 12)
    const res = await Promise.all(part.map(a => geocode(m, a)))
    part.forEach((a, k) => { const r = res[k]; out[a] = r === 'denied' ? null : r })
  }
  return out
}

/** 두 좌표 사이 거리(m) */
export function distance(a: [number,number], b: [number,number]) {
  const R = 6371000, r = Math.PI / 180
  const dLat = (b[0] - a[0]) * r, dLng = (b[1] - a[1]) * r
  const h = Math.sin(dLat / 2) ** 2 + Math.cos(a[0] * r) * Math.cos(b[0] * r) * Math.sin(dLng / 2) ** 2
  return 2 * R * Math.asin(Math.sqrt(h))
}
