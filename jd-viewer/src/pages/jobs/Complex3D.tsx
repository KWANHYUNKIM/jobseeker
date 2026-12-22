import { DEAL_NAME, won, type Deal1 } from './living'
// 단지 3D — 건축물대장(동별 층수·높이·건축면적, 호별 층·전용면적)만으로 쌓는다. 사진·건설사 평면도는 쓰지 않는다.
// 동의 실제 외곽선 자료(V-World)가 없으면 동 배치는 추정이라 화면에 그렇게 적는다.
import { useEffect, useMemo, useRef, useState } from 'react'
import * as THREE from 'three'
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js'
import { CSS2DObject, CSS2DRenderer } from 'three/examples/jsm/renderers/CSS2DRenderer.js'
import { apiGet } from '../../api/client'

interface Dong { name: string; floors: number; under: number; height: number; arch: number; households: number; use: string; approved: string; structure: string }
interface Footprint { dong: string; floors: number; ring: [number, number][] }
interface Buildings { dongs: Dong[]; units: [string, string, number, number][]; footprints?: Footprint[]; source: string }
const norm = (s: string) => s.replace(/\s|동$|\(.*\)/g, '').replace(/동$/, '')
export interface Complex3DTarget { name: string; sgg: string; bjd: string; jibun: string; floor?: number; area?: number; deals?: Deal1[] }

interface View { dong: string; floor: number; yaw: number; room?: string; area?: number; plan?: boolean; tour?: boolean }
type RoomKind = 'living' | 'room' | 'bath' | 'kitchen' | 'etc'
interface Room { id: string; name: string; kind: RoomKind; x0: number; z0: number; x1: number; z1: number }
/** 예시 평면 — 전용면적대마다 흔한 구조(원룸·투룸·59㎡ 3베이·84㎡ 4베이·대형). 앞줄이 창(바깥) 쪽, z 가 클수록 안쪽.
 *  실제 세대 평면은 공개 자료가 없어 표준 구조로 짓는다 — 화면에 '예시 평면'이라고 적는다 */
function planFor(area: number) {
  type Cell = [string, RoomKind, number]
  const spec: { t: string; ar: number; fd: number; f: Cell[]; b: Cell[] } =
    area < 33 ? { t: '원룸', ar: 1.3, fd: .62, f: [['방', 'room', 1]], b: [['욕실', 'bath', .35], ['주방·현관', 'kitchen', .65]] }
    : area < 50 ? { t: '투룸', ar: 1.4, fd: .58, f: [['방', 'room', .45], ['거실', 'living', .55]], b: [['욕실', 'bath', .3], ['주방', 'kitchen', .35], ['작은방', 'room', .35]] }
    : area < 70 ? { t: '3베이(59㎡형)', ar: 1.6, fd: .56, f: [['작은방', 'room', .3], ['거실', 'living', .4], ['안방', 'room', .3]], b: [['방', 'room', .3], ['주방·식당', 'kitchen', .4], ['욕실', 'bath', .15], ['안방 욕실', 'bath', .15]] }
    : area < 100 ? { t: '4베이(84㎡형)', ar: 1.75, fd: .55, f: [['작은방', 'room', .22], ['방', 'room', .22], ['거실', 'living', .32], ['안방', 'room', .24]], b: [['현관', 'etc', .2], ['주방·식당', 'kitchen', .34], ['욕실', 'bath', .16], ['드레스룸', 'etc', .14], ['안방 욕실', 'bath', .16]] }
    : { t: '4베이(대형)', ar: 1.9, fd: .52, f: [['방', 'room', .18], ['작은방', 'room', .18], ['거실', 'living', .34], ['안방', 'room', .3]], b: [['방 3', 'room', .2], ['주방·식당', 'kitchen', .32], ['욕실', 'bath', .14], ['드레스룸', 'etc', .16], ['안방 욕실', 'bath', .18]] }
  const W = Math.sqrt(area * spec.ar), D = area / W, fz = D * spec.fd
  const rooms: Room[] = []
  const row = (cells: Cell[], z0: number, z1: number) => {
    let x = -W / 2
    for (const [name, kind, f] of cells) {
      rooms.push({ id: `${rooms.length}`, name, kind, x0: x, x1: x + W * f, z0, z1 })
      x += W * f
    }
  }
  row(spec.f, 0, fz)
  row(spec.b, fz, D)
  return { type: spec.t, W, D, rooms }
}
const FLOOR_COLOR: Record<RoomKind, number> = { living: 0xc9a27a, room: 0xd8bc97, kitchen: 0xe6e0d6, bath: 0xd9e2e8, etc: 0xe0d8cc }
/** 예시 평면을 three 묶음으로 — 바닥·벽(문 자리 비움)·앞 벽의 큰 창(유리)·방 이름표 */
function buildInterior(area: number) {
  const plan = planFor(area)
  const g = new THREE.Group()
  const wallMat = new THREE.MeshStandardMaterial({ color: 0xf6f5f2, roughness: .95 })
  const H = 2.4, T = .12
  const wall = (x0: number, z0: number, x1: number, z1: number, y0 = 0, y1 = H) => {
    const len = Math.hypot(x1 - x0, z1 - z0)
    if (len < .05) return
    const m = new THREE.Mesh(new THREE.BoxGeometry(len, y1 - y0, T), wallMat)
    m.position.set((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2)
    m.rotation.y = -Math.atan2(z1 - z0, x1 - x0)
    m.castShadow = true; m.receiveShadow = true
    g.add(m)
  }
  const withDoor = (x0: number, z0: number, x1: number, z1: number) => {
    const len = Math.hypot(x1 - x0, z1 - z0)
    if (len < 1.6) return wall(x0, z0, x1, z1)
    const a = (len / 2 - .45) / len, b = (len / 2 + .45) / len
    wall(x0, z0, x0 + (x1 - x0) * a, z0 + (z1 - z0) * a)
    wall(x0 + (x1 - x0) * b, z0 + (z1 - z0) * b, x1, z1)
    wall(x0 + (x1 - x0) * a, z0 + (z1 - z0) * a, x0 + (x1 - x0) * b, z0 + (z1 - z0) * b, 2.1, H)
  }
  const { W, D, rooms } = plan
  for (const r of rooms) {
    const fl = new THREE.Mesh(new THREE.PlaneGeometry(r.x1 - r.x0, r.z1 - r.z0), new THREE.MeshStandardMaterial({ color: FLOOR_COLOR[r.kind], roughness: .7 }))
    fl.rotation.x = -Math.PI / 2
    fl.position.set((r.x0 + r.x1) / 2, .02, (r.z0 + r.z1) / 2)
    fl.receiveShadow = true
    g.add(fl)
    if (r.x0 > -W / 2 + .01) withDoor(r.x0, r.z0, r.x0, r.z1)
    if (r.z0 > .01) withDoor(r.x0, r.z0, r.x1, r.z0)
    const tag = document.createElement('div')
    tag.className = 'c3d-room'
    tag.innerHTML = `<b>${r.name}</b><span>${((r.x1 - r.x0) * (r.z1 - r.z0)).toFixed(1)}㎡</span>`
    const l = new CSS2DObject(tag)
    l.position.set((r.x0 + r.x1) / 2, 1.1, (r.z0 + r.z1) / 2)
    g.add(l)
  }
  wall(-W / 2, 0, -W / 2, D); wall(W / 2, 0, W / 2, D); wall(-W / 2, D, W / 2, D)
  // 앞 벽 = 창 — 아래 난간·위 인방만 막고 가운데는 유리. 바깥 실제 조망이 보인다
  wall(-W / 2, 0, W / 2, 0, 0, .45); wall(-W / 2, 0, W / 2, 0, 2.15, H)
  const ceil = new THREE.Mesh(new THREE.PlaneGeometry(W, D), new THREE.MeshStandardMaterial({ color: 0xf2f1ee, roughness: 1 }))
  ceil.rotation.x = Math.PI / 2  // 아래를 본다 — 안에서는 천장, 위(평면도)에서는 보이지 않는다
  ceil.position.set(0, H, D / 2)
  g.add(ceil)
  const glass = new THREE.Mesh(new THREE.PlaneGeometry(W, 1.7), new THREE.MeshStandardMaterial({ color: 0xbfd9ec, transparent: true, opacity: .12, roughness: .05, side: THREE.DoubleSide }))
  glass.position.set(0, 1.3, -.02)
  g.add(glass)
  const mull = new THREE.MeshStandardMaterial({ color: 0x9aa3ae })
  for (const r of rooms.filter(q => q.z0 < .01)) for (const x of [r.x0, r.x1]) {
    const m = new THREE.Mesh(new THREE.BoxGeometry(.06, 1.7, .06), mull)
    m.position.set(x, 1.3, 0)
    g.add(m)
  }
  return { group: g, plan }
}
interface Around { name: string; floors: number; ring: [number, number][] }
const aroundSeen = new Map<string, Around[]>()
/** 조망용 주변 건물(반경 450 m) — 단지 외곽선의 가운데를 기준으로 받는다 */
function useAround(feet: Footprint[]) {
  const key = useMemo(() => {
    const all = feet.flatMap(f => f.ring)
    return all.length ? `${(all.reduce((n, p) => n + p[1], 0) / all.length).toFixed(4)},${(all.reduce((n, p) => n + p[0], 0) / all.length).toFixed(4)}` : ''
  }, [feet])
  const [state, setState] = useState<{ key: string; list: Around[] }>(() => ({ key, list: aroundSeen.get(key) ?? [] }))
  useEffect(() => {
    if (!key || aroundSeen.has(key)) return
    let alive = true
    const [lat, lng] = key.split(',')
    apiGet<{ buildings: Around[] }>(`/api/living/around?lat=${lat}&lng=${lng}`)
      .then(d => { aroundSeen.set(key, d.buildings); if (alive) setState({ key, list: d.buildings }) })
      .catch(() => { /* 주변 건물이 없어도 단지 3D 는 그린다 */ })
    return () => { alive = false }
  }, [key])
  return state.key === key ? state.list : (aroundSeen.get(key) ?? [])
}
/** 해 위치(방위각·고도, 라디안) — 위도 φ, 날짜, 시각(한국 표준시, 태양 남중 12:30 무렵) */
function sunAt(lat: number, hour: number, date = new Date()) {
  const n = Math.floor((date.getTime() - new Date(date.getFullYear(), 0, 0).getTime()) / 864e5)
  const d = 23.44 * Math.PI / 180 * Math.sin(2 * Math.PI * (284 + n) / 365)
  const H = 15 * (hour - 12.5) * Math.PI / 180, f = lat * Math.PI / 180
  const alt = Math.asin(Math.sin(f) * Math.sin(d) + Math.cos(f) * Math.cos(d) * Math.cos(H))
  let az = Math.acos(Math.min(1, Math.max(-1, (Math.sin(d) - Math.sin(alt) * Math.sin(f)) / (Math.cos(alt) * Math.cos(f)))))
  if (H > 0) az = 2 * Math.PI - az
  return { az, alt }
}
const inside = (x: number, y: number, pts: THREE.Vector2[]) => {
  let r = false
  for (let i = 0, j = pts.length - 1; i < pts.length; j = i++) {
    const a = pts[i], b = pts[j]
    if ((a.y > y) !== (b.y > y) && x < (b.x - a.x) * (y - a.y) / (b.y - a.y) + a.x) r = !r
  }
  return r
}
const seen = new Map<string, Buildings>()  // 한 번 받은 단지는 다시 열 때 바로(거래 줄을 눌러 다시 열 때 기다리지 않게)
function useBuildings(t: Complex3DTarget) {
  const qs = `sgg=${t.sgg}&bjd=${t.bjd}&jibun=${encodeURIComponent(t.jibun)}`
  const [state, setState] = useState<{ qs: string; data: Buildings | null; error?: boolean }>(() => ({ qs: seen.has(qs) ? qs : '', data: seen.get(qs) ?? null }))
  useEffect(() => {
    if (seen.has(qs)) return
    let alive = true
    apiGet<Buildings>(`/api/living/complex?${qs}`)
      .then(data => { seen.set(qs, data); if (alive) setState({ qs, data }) })
      .catch(() => { if (alive) setState({ qs, data: null, error: true }) })
    return () => { alive = false }
  }, [qs])
  return state.qs === qs ? { data: state.data, error: !!state.error, loading: false } : { data: null, error: false, loading: true }
}

const COLOR = { wall: 0xe8ecf1, unit: 0xdfe5ec, edge: 0x9aa3ae, hit: 0x03c75a, near: 0x9fe3bb, ground: 0xf3f5f7 }

export function Complex3D({ target, onClose }: { target: Complex3DTarget; onClose: () => void }) {
  const box = useRef<HTMLDivElement>(null)
  const { data, error, loading } = useBuildings(target)
  const [focus, setFocus] = useState<string | null>(null)
  const dongs = useMemo(() => (data?.dongs ?? []).filter(d => d.floors > 0).sort((a, b) => a.name.localeCompare(b.name, 'ko', { numeric: true })), [data])
  const feet = useMemo(() => data?.footprints ?? [], [data])
  const real = feet.length > 0
  const around = useAround(feet)
  const [view, setView] = useState<View | null>(null)
  const [hour, setHour] = useState(13)
  const viewRef = useRef<View | null>(null), hourRef = useRef(13)
  const coneRef = useRef<SVGPathElement>(null), dotRef = useRef<SVGCircleElement>(null)
  const pickRoom = useRef<((id: string) => void) | null>(null)
  useEffect(() => { pickRoom.current = id => setView(v => v ? { ...v, room: id, plan: false } : v) }, [])
  const camRef = useRef<{ focus: (name: string | null) => void; view: (v: View | null) => void; hour: (h: number) => void } | null>(null)
  useEffect(() => { viewRef.current = view; camRef.current?.view(view) }, [view])
  useEffect(() => { hourRef.current = hour; camRef.current?.hour(hour) }, [hour])

  useEffect(() => {
    const el = box.current
    if (!el || !data || !dongs.length) return
    const W = () => el.clientWidth, H = () => el.clientHeight
    const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true })
    renderer.setPixelRatio(Math.min(2, window.devicePixelRatio || 1))
    renderer.setSize(W(), H())
    renderer.shadowMap.enabled = true
    renderer.shadowMap.type = THREE.PCFSoftShadowMap
    el.appendChild(renderer.domElement)
    const labels = new CSS2DRenderer()
    labels.setSize(W(), H())
    labels.domElement.className = 'c3d-labels'
    el.appendChild(labels.domElement)

    const scene = new THREE.Scene()
    scene.add(new THREE.HemisphereLight(0xffffff, 0xc9d3de, 1.1))
    const sun = new THREE.DirectionalLight(0xffffff, 1.6)
    sun.castShadow = true
    sun.shadow.mapSize.set(2048, 2048)
    scene.add(sun)

    const unitsBy = new Map<string, [string, string, number, number][]>()
    for (const u of data.units) unitsBy.set(u[0], [...(unitsBy.get(u[0]) ?? []), u])
    const pickable: { name: string; center: THREE.Vector3; h: number }[] = []
    const heights: number[] = []
    const dongTags: CSS2DObject[] = []
    const addLabel = (name: string, floors: number, households: number, x: number, y: number, z: number) => {
      const tag = document.createElement('div')
      tag.className = 'c3d-tag'
      tag.innerHTML = `<b>${name.replace(/</g, '')}</b><span>${floors}층${households ? ` · ${households}세대` : ''}</span>`
      const label = new CSS2DObject(tag)
      label.position.set(x, y, z)
      scene.add(label)
      dongTags.push(label)
    }
    const floorColor = (dong: string, f: number) => {
      if (target.floor == null || f !== target.floor) return COLOR.unit
      if (target.area == null) return COLOR.hit
      return (unitsBy.get(dong) ?? []).some(u => u[2] === f && Math.abs(u[3] - target.area!) < 3) ? COLOR.hit : COLOR.near
    }
    let span: number
    let origin: { lng0: number; lat0: number; mx: number; my: number } | null = null
    const spots: { name: string; pts: THREE.Vector2[]; fh: number; floors: number; slabs: THREE.Object3D[]; shell?: THREE.Object3D }[] = []
    if (feet.length) {
      // 실제 배치 — 브이월드 동 외곽선(경도·위도)을 단지 가운데 기준 미터로 바꿔 층마다 쌓는다
      const all = feet.flatMap(f => f.ring)
      const lng0 = all.reduce((n, p) => n + p[0], 0) / all.length, lat0 = all.reduce((n, p) => n + p[1], 0) / all.length
      const mx = 111320 * Math.cos(lat0 * Math.PI / 180), my = 110540
      origin = { lng0, lat0, mx, my }
      const mats = new Map<number, THREE.MeshStandardMaterial>()
      const mat = (hex: number) => mats.get(hex) ?? mats.set(hex, new THREE.MeshStandardMaterial({ color: hex, roughness: .8 })).get(hex)!
      let reach = 0
      for (const f of feet) {
        const reg = dongs.find(d => norm(d.name) === norm(f.dong))
        const floors = reg?.floors || f.floors
        if (!floors) continue
        const h = reg && reg.height > 3 ? reg.height : floors * 2.9
        const fh = h / floors
        const pts = f.ring.map(([x, y]) => new THREE.Vector2((x - lng0) * mx, (y - lat0) * my))
        const shape = new THREE.Shape(pts)
        const slab = new THREE.ExtrudeGeometry(shape, { depth: fh * .84, bevelEnabled: false })
        slab.rotateX(-Math.PI / 2)
        const name = reg?.name ?? f.dong
        const spot = { name, pts, fh, floors, slabs: [] as THREE.Object3D[], shell: undefined as THREE.Object3D | undefined }
        if (floors >= 3) spots.push(spot)
        for (let k = 1; k <= floors; k++) {
          const m = new THREE.Mesh(slab, mat(floorColor(name, k)))
          m.position.y = (k - 1) * fh
          m.castShadow = true; m.receiveShadow = true
          scene.add(m)
          spot.slabs.push(m)
        }
        const shell = new THREE.ExtrudeGeometry(shape, { depth: h, bevelEnabled: false })
        shell.rotateX(-Math.PI / 2)
        spot.shell = new THREE.LineSegments(new THREE.EdgesGeometry(shell, 30), new THREE.LineBasicMaterial({ color: COLOR.edge }))
        scene.add(spot.shell)
        shell.dispose()
        const cx = pts.reduce((n, p) => n + p.x, 0) / pts.length, cz = -pts.reduce((n, p) => n + p.y, 0) / pts.length
        reach = Math.max(reach, ...pts.map(p => Math.hypot(p.x, p.y)))
        heights.push(h)
        if (floors >= 3) {
          addLabel(name, floors, reg?.households ?? 0, cx, h + 6, cz)
          if (!pickable.some(q => q.name === name)) pickable.push({ name, center: new THREE.Vector3(cx, h / 2, cz), h })
        }
      }
      span = reach * 2 + 80
    } else {
      // 외곽선 자료가 없으면 격자로 놓는다(추정). 크기는 건축면적, 높이는 대장의 높이(없으면 층수 × 2.9 m)
      const cols = Math.ceil(Math.sqrt(dongs.length))
      const sizes = dongs.map(d => {
        const side = Math.sqrt(Math.max(d.arch, 120))
        return { w: Math.min(72, Math.max(16, side * 1.35)), d: Math.min(40, Math.max(12, side * 0.62)), h: d.height > 3 ? d.height : d.floors * 2.9 }
      })
      const gap = Math.max(...sizes.map(q => q.w)) * 1.45
      const unitGeo = new THREE.BoxGeometry(1, 1, 1)
      dongs.forEach((d, i) => {
        const sz = sizes[i]
        const x = (i % cols - (cols - 1) / 2) * gap, z = (Math.floor(i / cols) - (Math.ceil(dongs.length / cols) - 1) / 2) * gap
        const fh = sz.h / d.floors
        const units = unitsBy.get(d.name) ?? []
        const perFloor = new Map<number, [string, string, number, number][]>()
        for (const u of units) perFloor.set(u[2], [...(perFloor.get(u[2]) ?? []), u])
        const typical = Math.max(1, Math.round((d.households || units.length || d.floors * 4) / Math.max(1, d.floors)))
        let n = 0
        for (let f = 1; f <= d.floors; f++) n += Math.max(1, (perFloor.get(f)?.length) || typical)
        const mesh = new THREE.InstancedMesh(unitGeo, new THREE.MeshStandardMaterial({ roughness: .85, metalness: 0 }), n)
        mesh.castShadow = true; mesh.receiveShadow = true
        const m = new THREE.Matrix4(), c = new THREE.Color()
        let k = 0
        for (let f = 1; f <= d.floors; f++) {
          const list = (perFloor.get(f) ?? []).slice().sort((p, q) => p[1].localeCompare(q[1], 'ko', { numeric: true }))
          const cnt = Math.max(1, list.length || typical)
          const uw = sz.w / cnt
          for (let j = 0; j < cnt; j++) {
            m.compose(new THREE.Vector3(x - sz.w / 2 + uw * (j + .5), (f - .5) * fh, z), new THREE.Quaternion(), new THREE.Vector3(uw * .94, fh * .86, sz.d))
            mesh.setMatrixAt(k, m)
            const area = list[j]?.[3]
            const hitFloor = target.floor != null && f === target.floor
            const hitArea = target.area != null && area != null && Math.abs(area - target.area) < 3
            mesh.setColorAt(k, c.setHex(hitFloor && (target.area == null || hitArea) ? COLOR.hit : hitFloor || hitArea ? COLOR.near : COLOR.unit))
            k++
          }
        }
        scene.add(mesh)
        const edges = new THREE.LineSegments(new THREE.EdgesGeometry(new THREE.BoxGeometry(sz.w + .6, sz.h, sz.d + .6)), new THREE.LineBasicMaterial({ color: COLOR.edge }))
        edges.position.set(x, sz.h / 2, z)
        scene.add(edges)
        addLabel(d.name, d.floors, d.households, x, sz.h + 6, z)
        pickable.push({ name: d.name, center: new THREE.Vector3(x, sz.h / 2, z), h: sz.h })
        heights.push(sz.h)
      })
      span = gap * Math.max(cols, Math.ceil(dongs.length / cols)) + 80
    }
    const ground = new THREE.Mesh(new THREE.PlaneGeometry(span * 1.6, span * 1.6), new THREE.MeshStandardMaterial({ color: COLOR.ground, roughness: 1 }))
    ground.rotation.x = -Math.PI / 2; ground.receiveShadow = true
    scene.add(ground)
    const tallest = Math.max(...heights, 10)
    if (origin && around.length) {
      const { lng0, lat0, mx, my } = origin
      const own = spots.map(q => new THREE.Vector2(q.pts.reduce((n, p) => n + p.x, 0) / q.pts.length, q.pts.reduce((n, p) => n + p.y, 0) / q.pts.length))
      const gray = new THREE.MeshStandardMaterial({ color: 0xd3d9e1, roughness: .9 })
      const line = new THREE.LineBasicMaterial({ color: 0xb4bcc7 })
      for (const b of around) {
        const pts = b.ring.map(([x, y]) => new THREE.Vector2((x - lng0) * mx, (y - lat0) * my))
        const cx = pts.reduce((n, p) => n + p.x, 0) / pts.length, cy = pts.reduce((n, p) => n + p.y, 0) / pts.length
        if (own.some(o => Math.hypot(o.x - cx, o.y - cy) < 15) || spots.some(q => inside(cx, cy, q.pts))) continue
        const g = new THREE.ExtrudeGeometry(new THREE.Shape(pts), { depth: Math.max(1, b.floors) * 3, bevelEnabled: false })
        g.rotateX(-Math.PI / 2)
        const m = new THREE.Mesh(g, gray)
        m.castShadow = true; m.receiveShadow = true
        scene.add(m)
        if (b.floors >= 8) scene.add(new THREE.LineSegments(new THREE.EdgesGeometry(g, 30), line))
      }
      ground.scale.setScalar(Math.max(1, 1100 / span))
    }
    const hemi = scene.children.find(o => o instanceof THREE.HemisphereLight) as THREE.HemisphereLight
    sun.position.set(span * .6, tallest * 2 + 120, span * .4)
    const sh = sun.shadow.camera as THREE.OrthographicCamera
    sh.left = sh.bottom = -span; sh.right = sh.top = span; sh.far = tallest * 6 + 600

    const camera = new THREE.PerspectiveCamera(35, W() / H(), 1, 8000)
    const dist = Math.max(span, tallest * 1.6) * 1.35
    camera.position.set(dist * .8, dist * .7, dist * .9)
    const controls = new OrbitControls(camera, renderer.domElement)
    controls.target.set(0, tallest * .35, 0)
    controls.enableDamping = true
    controls.maxPolarAngle = Math.PI * .48
    controls.autoRotate = true
    controls.autoRotateSpeed = .6
    controls.addEventListener('start', () => { controls.autoRotate = false })
    controls.update()
    const focusOn = (name: string | null) => {
        const p = pickable.find(q => q.name === name)
        controls.autoRotate = false
        if (!p) { controls.target.set(0, tallest * .35, 0); camera.position.set(dist * .8, dist * .7, dist * .9); return }
        controls.target.copy(p.center)
        const r = Math.max(p.h * 1.6, 120)
        camera.position.set(p.center.x + r * .7, p.center.y + r * .45, p.center.z + r * .8)
    }

    // 창밖 보기 — 고른 동·층의 창가(외곽선 바로 바깥)에 눈높이로 서서 방위(yaw, 북=0)를 바라본다. 끌면 둘러본다
    const look = { on: false, yaw: 0, pitch: -.05, pos: new THREE.Vector3(), goal: new THREE.Vector3(), baseYaw: 0 }
    const facade = new THREE.Vector3()
    let home: ReturnType<typeof buildInterior> | null = null
    const dropHome = () => {
      if (!home) return
      home.group.traverse(o => { if (o instanceof CSS2DObject) o.element.remove() })
      scene.remove(home.group); home = null
    }
    const dirOf = (yaw: number, pitch: number) => new THREE.Vector3(Math.sin(yaw) * Math.cos(pitch), Math.sin(pitch), -Math.cos(yaw) * Math.cos(pitch))
    const place = (v: View) => {
      const q = spots.find(x => x.name === v.dong) ?? spots[0]
      if (!q) return false
      const c = new THREE.Vector2(q.pts.reduce((n, p) => n + p.x, 0) / q.pts.length, q.pts.reduce((n, p) => n + p.y, 0) / q.pts.length)
      const d2 = new THREE.Vector2(Math.sin(v.yaw), Math.cos(v.yaw))
      let t = 0
      while (t < 200 && inside(c.x + d2.x * t, c.y + d2.y * t, q.pts)) t += .5
      const fl = Math.min(q.floors, Math.max(1, v.floor))
      facade.set(c.x + d2.x * t, (fl - 1) * q.fh, -(c.y + d2.y * t))
      look.pos.set(c.x + d2.x * (t + 1.2), (fl - 1) * q.fh + 1.5, -(c.y + d2.y * (t + 1.2)))
      look.yaw = v.yaw; look.pitch = -.05
      return true
    }
    let drag: { x: number; y: number } | null = null
    const dom = renderer.domElement
    const down = (e: PointerEvent) => { if (look.on) drag = { x: e.clientX, y: e.clientY } }
    const move = (e: PointerEvent) => {
      if (!look.on || !drag) return
      look.yaw -= (e.clientX - drag.x) * .005
      look.pitch = Math.max(-1.2, Math.min(1.2, look.pitch + (e.clientY - drag.y) * .004))
      drag = { x: e.clientX, y: e.clientY }
    }
    const up = () => { drag = null }
    dom.addEventListener('pointerdown', down); window.addEventListener('pointermove', move); window.addEventListener('pointerup', up)
    const setHour = (h: number) => {
      const lat = origin?.lat0 ?? 37.5
      const { az, alt } = sunAt(lat, h)
      const R = Math.max(span, 900)
      sun.position.set(Math.sin(az) * Math.cos(alt) * R, Math.max(.02, Math.sin(alt)) * R, -Math.cos(az) * Math.cos(alt) * R)
      sun.intensity = alt > 0 ? 0.5 + 1.4 * Math.min(1, Math.sin(alt) * 2) : 0.05
      hemi.intensity = alt > 0 ? 1.1 : 0.45
      const sky = new THREE.Color(alt > .25 ? 0xcfe3f7 : alt > 0 ? 0xf3d2b0 : 0x5a6680)
      scene.background = look.on ? sky : null
    }
    const sc = sun.shadow.camera as THREE.OrthographicCamera
    sc.left = sc.bottom = -Math.max(span, 900); sc.right = sc.top = Math.max(span, 900); sc.far = 4000; sc.updateProjectionMatrix()
    const lastHour = { h: 13 }
    let lastView: View | null = null
    const api = {
      focus: focusOn,
      hour: (h: number) => { lastHour.h = h; setHour(h) },
      view: (v: View | null) => {
        const sameHome = !!(v && lastView && v.dong === lastView.dong && v.floor === lastView.floor && v.yaw === lastView.yaw && v.area === lastView.area)
        const wasTour = !!lastView?.tour && !lastView.plan
        lastView = v
        dropHome()
        spots.forEach(q => { q.slabs.forEach(m => { m.visible = true }); if (q.shell) q.shell.visible = true })
        if (v && place(v)) {
          look.on = true; controls.enabled = false; controls.autoRotate = false
          camera.fov = 70; camera.near = .3; camera.updateProjectionMatrix()
          dongTags.forEach(l => { l.visible = false })
          labels.domElement.style.display = v.room != null ? '' : 'none'
          if (v.room != null && v.area) {
            // 집 안 — 예시 평면을 창가(외곽선 위 그 층)에 바깥을 보게 놓는다. 로컬 −z 가 창 = 바라보는 방위
            // 그 동의 이 층부터 위는 숨긴다 — 집 안·평면도를 가리지 않게(천장은 집이 따로 단다)
            const q = spots.find(x => x.name === v.dong) ?? spots[0]
            q.slabs.slice(Math.max(0, v.floor - 1)).forEach(m => { m.visible = false })
            if (q.shell) q.shell.visible = false
            home = buildInterior(v.area)
            home.group.position.copy(facade).add(new THREE.Vector3(0, .05, 0))
            home.group.rotation.y = -v.yaw
            scene.add(home.group)
            home.group.updateMatrixWorld(true)
            const r = home.plan.rooms.find(q => q.id === v.room) ?? home.plan.rooms.find(q => q.kind === 'living') ?? home.plan.rooms[0]
            if (v.plan) {
              look.on = false; controls.enabled = true
              camera.fov = 45; camera.near = .1; camera.updateProjectionMatrix()
              const c = home.group.localToWorld(new THREE.Vector3(0, 0, home.plan.D / 2))
              controls.target.copy(c)
              // 화면 비율까지 넣어 집 전체가 들어오는 높이 — 세로로 긴 모바일 화면에서도
              const fit = Math.max(home.plan.D, home.plan.W / camera.aspect) * 1.25 / (2 * Math.tan(THREE.MathUtils.degToRad(camera.fov / 2)))
              camera.position.copy(home.group.localToWorld(new THREE.Vector3(0, fit, home.plan.D / 2 + .01)))
            } else {
              const goal = home.group.localToWorld(new THREE.Vector3((r.x0 + r.x1) / 2, 1.5, Math.max(r.z0 + .6, (r.z0 + r.z1) / 2 + (r.z1 - r.z0) * .25)))
              // 같은 집 안에서 방만 바꾸면 미끄러지듯 걸어간다(네이버 투어의 이동 원처럼)
              if (!(v.tour && wasTour && sameHome)) { look.pos.copy(goal); look.yaw = v.yaw; look.pitch = -.08 }
              look.goal.copy(goal); look.baseYaw = v.yaw
            }
            // 바닥 이동 원 — 방마다 하나. 누르면 그 방으로
            if (v.tour && !v.plan) for (const rm of home.plan.rooms) {
              if (rm.id === r.id || (rm.x1 - rm.x0) * (rm.z1 - rm.z0) < 3) continue
              const el2 = document.createElement('button')
              el2.className = 'c3d-hot'; el2.type = 'button'; el2.title = rm.name + '(으)로 이동'
              el2.innerHTML = `<span>${rm.name}</span>`
              el2.style.pointerEvents = 'auto'
              el2.addEventListener('click', () => pickRoom.current?.(rm.id))
              const hot = new CSS2DObject(el2)
              hot.position.set((rm.x0 + rm.x1) / 2, .05, (rm.z0 + rm.z1) / 2)
              home.group.add(hot)
            }
          }
        } else {
          dongTags.forEach(l => { l.visible = true })
          look.on = false; controls.enabled = true
          camera.fov = 35; camera.near = 1; camera.updateProjectionMatrix()
          camera.position.set(dist * .8, dist * .7, dist * .9); controls.target.set(0, tallest * .35, 0)
          labels.domElement.style.display = ''
        }
        setHour(lastHour.h)
      },
    }
    camRef.current = api
    api.hour(hourRef.current)
    api.view(viewRef.current)

    let raf = 0
    const tick = () => {
      if (look.on) {
        if (home) look.pos.lerp(look.goal, .12)
        camera.position.copy(look.pos); camera.lookAt(look.pos.clone().add(dirOf(look.yaw, look.pitch)))
        const cone = coneRef.current, dot = dotRef.current
        if (home && cone && dot) {
          const p = home.group.worldToLocal(look.pos.clone())
          dot.setAttribute('cx', p.x.toFixed(2)); dot.setAttribute('cy', p.z.toFixed(2))
          cone.setAttribute('transform', `translate(${p.x.toFixed(2)} ${p.z.toFixed(2)}) rotate(${((look.yaw - look.baseYaw) * 180 / Math.PI).toFixed(1)})`)
        }
      } else controls.update()
      renderer.render(scene, camera); labels.render(scene, camera); raf = requestAnimationFrame(tick)
    }
    tick()
    const ro = new ResizeObserver(() => { renderer.setSize(W(), H()); labels.setSize(W(), H()); camera.aspect = W() / H(); camera.updateProjectionMatrix() })
    ro.observe(el)
    return () => {
      cancelAnimationFrame(raf); ro.disconnect(); controls.dispose()
      dropHome()
      dom.removeEventListener('pointerdown', down); window.removeEventListener('pointermove', move); window.removeEventListener('pointerup', up)
      scene.traverse(o => { const g = (o as THREE.Mesh).geometry; if (g) g.dispose(); const mt = (o as THREE.Mesh).material; if (mt) (Array.isArray(mt) ? mt : [mt]).forEach(x => x.dispose()) })
      renderer.dispose(); renderer.domElement.remove(); labels.domElement.remove(); camRef.current = null
    }
  }, [data, dongs, feet, around, target.floor, target.area])

  useEffect(() => { camRef.current?.focus(focus) }, [focus])
  useEffect(() => {
    const key = (e: KeyboardEvent) => { if (e.key === 'Escape') { if (viewRef.current?.tour) setView(v => v ? { ...v, tour: false, plan: false } : v); else onClose() } }
    window.addEventListener('keydown', key)
    return () => window.removeEventListener('keydown', key)
  }, [onClose])

  const total = dongs.reduce((n, d) => n + d.households, 0)
  const areas = view ? [...new Set((data?.units ?? []).filter(u => norm(u[0]) === norm(view.dong) && u[3] > 10).map(u => Math.round(u[3])))]
    .sort((a, b) => Math.abs(a - (target.area ?? a)) - Math.abs(b - (target.area ?? b)) || a - b).slice(0, 8) : []
  const viewDongs = feet.length ? dongs.filter(d => d.floors >= 3 && feet.some(f => norm(f.dong) === norm(d.name))) : []
  return <section className={'c3d' + (view?.tour ? ' is-tour' : '')} aria-label={`${target.name} 3D`}>
    <header className="c3d-head">
      <div><h2>{target.name}</h2>
        <p>{dongs.length ? `${dongs.filter(d => d.floors >= 3).length}개 동 · 최고 ${Math.max(...dongs.map(d => d.floors))}층${total ? ` · ${total.toLocaleString()}세대` : ''}${dongs[0]?.approved ? ` · ${dongs[0].approved.slice(0, 4)}년 사용승인` : ''}` : '건축물대장을 불러오는 중입니다.'}</p></div>
      <div className="c3d-actions">
        {real && viewDongs.length > 0 && <button className={'c3d-view' + (view ? ' is-on' : '')} onClick={() => setView(v => v ? null : { dong: focus && viewDongs.some(d => d.name === focus) ? focus : viewDongs[0].name, floor: target.floor ?? Math.ceil(viewDongs[0].floors / 2), yaw: Math.PI })}>{view ? '3D로 돌아가기' : '창밖 보기'}</button>}
        <a className="c3d-naver" href={`https://search.naver.com/search.naver?query=${encodeURIComponent(target.name + ' 네이버페이 부동산')}`} target="_blank" rel="noopener noreferrer" title="실제 내부 사진·VR투어는 네이버 부동산 매물에서">실제 내부(네이버)</a>
        <button className="c3d-close" onClick={onClose} aria-label="3D 닫기">닫기</button>
      </div>
    </header>
    {view && <div className="c3d-viewbar">
      <label>동<select value={view.dong} onChange={e => setView({ ...view, dong: e.target.value })}>{viewDongs.map(d => <option key={d.name} value={d.name}>{d.name}</option>)}</select></label>
      <label>층 <b>{view.floor}층</b><input type="range" min={1} max={viewDongs.find(d => d.name === view.dong)?.floors ?? 30} value={view.floor} onChange={e => setView({ ...view, floor: Number(e.target.value) })}/></label>
      {areas.length > 0 && <button className={'c3d-in' + (view.room != null ? ' is-on' : '')} onClick={() => setView(view.room != null ? { ...view, room: undefined, plan: false } : { ...view, area: view.area ?? areas[0], room: '' })}>{view.room != null ? '창밖으로' : '집 안 보기'}</button>}
      {view.room != null && <>
        <label>전용<select value={view.area} onChange={e => setView({ ...view, area: Number(e.target.value), room: '' })}>{areas.map(a => <option key={a} value={a}>{a}㎡</option>)}</select></label>
        <div className="nv-chips c3d-rooms">{planFor(view.area ?? areas[0]).rooms.filter(r => r.kind !== 'etc').map(r => <button key={r.id} aria-pressed={view.room === r.id && !view.plan} onClick={() => setView({ ...view, room: r.id, plan: false })}>{r.name}</button>)}
          <button aria-pressed={!!view.plan} onClick={() => setView({ ...view, plan: !view.plan })}>평면도</button>
          <button className="c3d-tour-btn" onClick={() => setView({ ...view, tour: true, plan: false, room: planFor(view.area ?? areas[0]).rooms.find(r => r.kind === 'living')?.id ?? '0' })}>VR 투어</button></div>
      </>}
      <div className="nv-seg" role="radiogroup" aria-label="바라보는 방향">{([['북', 0], ['동', Math.PI / 2], ['남', Math.PI], ['서', Math.PI * 1.5]] as const).map(([t, y]) =>
        <button key={t} role="radio" aria-checked={Math.abs(view.yaw - y) < .01} onClick={() => setView({ ...view, yaw: y })}>{t}향</button>)}</div>
    </div>}
    {!view && dongs.length > 1 && <div className="nv-chips c3d-dongs">
      <button aria-pressed={!focus} onClick={() => setFocus(null)}>단지 전체</button>
      {dongs.filter(d => d.floors >= 3).map(d => <button key={d.name} aria-pressed={focus === d.name} onClick={() => setFocus(d.name)}>{d.name} <b>{d.floors}층</b></button>)}
    </div>}
    {view?.tour && view.area && <Tour name={target.name} area={view.area} view={view} deals={target.deals ?? []} coneRef={coneRef} dotRef={dotRef}
      onMode={plan => setView({ ...view, plan })} onRoom={id => setView({ ...view, room: id, plan: false })} onClose={() => setView({ ...view, tour: false, plan: false })} />}
    <div className="c3d-stage" ref={box}>
      {loading && <p className="c3d-msg">건축물대장을 불러오는 중입니다.</p>}
      {error && <p className="c3d-msg">건축물대장을 불러오지 못했습니다.</p>}
      {data && !dongs.length && <p className="c3d-msg">이 지번의 건축물대장 동 정보가 없습니다.</p>}
    </div>
    <label className="c3d-sun">햇빛 <b>{hour < 12 ? `오전 ${hour}시` : hour === 12 ? '낮 12시' : `오후 ${hour - 12}시`}</b>
      <input type="range" min={6} max={20} value={hour} onChange={e => setHour(Number(e.target.value))}/><small>오늘 날짜 기준 해 위치</small></label>
    <footer className="c3d-foot">
      {target.floor != null && <span><i className="c3d-key is-hit" />선택한 거래 {target.floor}층{target.area ? ` · 전용 ${Math.round(target.area)}㎡` : ''}</span>}
      {target.area != null && <span><i className="c3d-key is-near" />같은 면적·같은 층</span>}
      <small>{view?.room != null && view.area ? `집 안: 전용 ${view.area}㎡ ${planFor(view.area).type} 예시 평면입니다 — 이 세대의 실제 구조가 아닙니다(공개 평면도가 없음). 창밖은 실제 주변 건물입니다. 끌어서 둘러봅니다.` : view ? '창밖 보기: 주변 건물은 브이월드 층수 × 3 m 로 세운 덩어리이고 나무·지형·간판은 없습니다. 끌어서 둘러봅니다.' : real ? '동 모양·배치는 브이월드 건물 도형, 층수·높이·세대는 건축물대장(국토교통부) 기준입니다.' : '층수·높이·세대 위치는 건축물대장(국토교통부) 기준, 동 배치는 추정입니다.'} 끌어서 돌리고 휠·두 손가락으로 확대합니다.</small>
    </footer>
  </section>
}

/** VR 투어 화면 틀 — 네이버 부동산 VR투어와 같은 자리에 같은 것(위 제목줄 · 파노라마/평면도 · 왼쪽 위 미니맵 · 오른쪽 아래 이 면적 정보) */
function Tour({ name, area, view, deals, coneRef, dotRef, onMode, onRoom, onClose }: {
  name: string; area: number; view: View; deals: Deal1[]
  coneRef: React.RefObject<SVGPathElement | null>; dotRef: React.RefObject<SVGCircleElement | null>
  onMode: (plan: boolean) => void; onRoom: (id: string) => void; onClose: () => void
}) {
  const plan = planFor(area)
  const pad = .6, vw = plan.W + pad * 2, vh = plan.D + pad * 2
  const same = deals.filter(d => d.area != null && Math.abs(d.area - area) < 3)
  const range = (t: Deal1['t']) => {
    const v = same.filter(d => d.t === t).map(d => d.amount).filter((x): x is number => x != null).sort((a, b) => a - b)
    return v.length ? (v[0] === v[v.length - 1] ? won(v[0]) : `${won(v[0])} ~ ${won(v[v.length - 1])}`) : null
  }
  const rents = same.filter(d => d.t === 'monthly' && d.rent != null).map(d => d.rent!).sort((a, b) => a - b)
  const count = (t: Deal1['t']) => same.filter(d => d.t === t).length
  return <div className="vt">
    <header className="vt-top">
      <span className="vt-brand">VR 투어</span>
      <h2>{name} <b>{area}㎡</b></h2>
      <button className="vt-x" onClick={onClose} aria-label="VR 투어 닫기">✕</button>
    </header>
    <div className="vt-toggle" role="tablist">
      <button role="tab" aria-selected={!view.plan} onClick={() => onMode(false)}>파노라마</button>
      <button role="tab" aria-selected={!!view.plan} onClick={() => onMode(true)}>평면도</button>
    </div>
    {!view.plan && <svg className="vt-mini" viewBox={`${-plan.W / 2 - pad} ${-pad} ${vw} ${vh}`} style={{ width: 200, height: Math.round(200 * vh / vw) }} aria-label="미니맵">
      {plan.rooms.map(r => <rect key={r.id} x={r.x0} y={r.z0} width={r.x1 - r.x0} height={r.z1 - r.z0}
        className={'vt-mini-room' + (r.id === view.room ? ' is-on' : '')} onClick={() => onRoom(r.id)}><title>{r.name}</title></rect>)}
      <line x1={-plan.W / 2} y1={0} x2={plan.W / 2} y2={0} className="vt-mini-win" />
      <path ref={coneRef} d="M0 0 L-1.1 -1.9 A2.2 2.2 0 0 1 1.1 -1.9 Z" className="vt-mini-cone" style={{ fill: '#03c75a', fillOpacity: .45 }} />
      <circle ref={dotRef} r={.45} className="vt-mini-dot" />
    </svg>}
    <p className="vt-note">본 VR은 전용 {area}㎡ {plan.type} 예시 평면으로 실제 세대와 다릅니다. 창밖은 실제 주변 건물(브이월드)입니다.</p>
    <section className="vt-card">
      <h3>이 면적 정보</h3>
      <dl>
        <div><dt>가격 분포</dt><dd>{[range('trade') && `매매 ${range('trade')}`, range('jeonse') && `전세 ${range('jeonse')}`,
          rents.length ? `월세 ${rents[0]}~${rents[rents.length - 1]}만` : null].filter(Boolean).map(t => <span key={t!}>{t}</span>)}
          {!same.length && <span className="vt-none">최근 3개월 거래 없음</span>}</dd></div>
        <div><dt>거래 수</dt><dd className="vt-counts">{(['trade', 'jeonse', 'monthly'] as const).map(t => <span key={t}>{DEAL_NAME[t]} <b>{count(t)}</b></span>)}</dd></div>
      </dl>
      <small>국토교통부 실거래가 · 최근 3개월 · 전용 {area}㎡ ±3㎡</small>
    </section>
  </div>
}
