import * as THREE from 'three'
import { hddSpot, type Frame } from '../assembly'
import type { CaseShape, CoolerShape, GpuShape, PsuShape, RamShape, BoardShape } from '../shapes'
import { meshPanel, type Materials } from './materials'

// 부품을 '실제 모양'으로 깎는다 — 크기는 공식 치수, 부착 자리는 규격(ATX·PCIe·DIMM·M.2·팬 나사 간격).
//
// 좌표: 함수는 장면 좌표(mm, y 가 아래로 +)를 받고 three 좌표(y 가 위로 +)로 바꿔 놓는다 — P(x, y, z).
// x -: 유리 옆판 / +: 보드 받침 · z -: 뒤 / +: 앞. 보드 면(face)에서 부품이 유리 쪽(-x)으로 튀어나온다.
//
// 규격 숫자(출처):
//   ATX 2.2  보드 305×244, 확장 슬롯 간격 20.32mm, I/O 판 158.75×44.45 — Intel ATX Specification 2.2
//   PCIe CEM x16 커넥터 길이 89mm, 브래킷 높이 120.02mm — PCI Express CEM 4.0
//   DDR5 DIMM 133.35×31.25mm — JEDEC MO-329
//   M.2 2280 = 22×80mm — PCI-SIG M.2 Specification
//   팬 나사 간격 120mm 팬 105mm · 140mm 팬 124.5mm — 팬 제조사 공통 도면(Noctua NF-A12x25·NF-A14 기술 도면)
//   ATX 파워 150×86mm(길이는 제품) — Intel ATX12V Power Supply Design Guide

export const P = (x: number, y: number, z: number) => new THREE.Vector3(x, -y, z)

export interface Built {
  group: THREE.Group
  /** 돌아가는 팬 날개 — 렌더 루프가 돌린다 */
  rotors: THREE.Object3D[]
}

/** 상자 하나 — 가운데(장면 좌표)와 크기(w=x, h=y, d=z) */
export function box(parent: THREE.Object3D, mat: THREE.Material, w: number, h: number, d: number, x: number, y: number, z: number): THREE.Mesh {
  const m = new THREE.Mesh(new THREE.BoxGeometry(Math.max(w, 0.1), Math.max(h, 0.1), Math.max(d, 0.1)), mat)
  m.position.copy(P(x, y, z))
  m.castShadow = true
  m.receiveShadow = true
  parent.add(m)
  return m
}

/** 원기둥 — 축(axis)을 따라 길이 len */
export function cyl(parent: THREE.Object3D, mat: THREE.Material, r: number, len: number, axis: 'x' | 'y' | 'z', x: number, y: number, z: number, seg = 32): THREE.Mesh {
  const m = new THREE.Mesh(new THREE.CylinderGeometry(r, r, len, seg), mat)
  if (axis === 'x') m.rotation.z = Math.PI / 2
  if (axis === 'z') m.rotation.x = Math.PI / 2
  m.position.copy(P(x, y, z))
  m.castShadow = true
  parent.add(m)
  return m
}

/** 같은 얇은 판을 여러 장 — 방열 핀. 한 번에 그린다(InstancedMesh) */
function fins(parent: THREE.Object3D, mat: THREE.Material, size: [number, number, number], positions: THREE.Vector3[]) {
  const im = new THREE.InstancedMesh(new THREE.BoxGeometry(...size), mat, positions.length)
  const m = new THREE.Matrix4()
  positions.forEach((p, i) => im.setMatrixAt(i, m.makeTranslation(p.x, p.y, p.z)))
  im.castShadow = true
  parent.add(im)
  return im
}

// ── 팬 ──────────────────────────────────────────────────────────────

export interface FanOpts {
  /** 날개 수 — 제품 사진에서 센다(케이스·쿨러 팬 보통 9, 그래픽카드 팬 11) */
  blades?: number
  /** 틀 안쪽 고리 불빛 — white 는 무지개가 아닌 흰 단색 */
  light?: 'none' | 'rgb' | 'argb' | 'white'
  /** 사각 틀 없이(그래픽카드 팬은 쉬라우드 구멍이 틀이다) */
  frameless?: boolean
  /** 틀 네 모서리의 방진 패드(틀보다 도드라진 네모) */
  pads?: boolean
}

/** 무지개 고리 — RGB 팬의 빛나는 테. mono 를 주면 그 한 색(흰 LED 팬). 정점 색으로 칠해 블렌더 렌더가 같은 길로 빛난다 */
function rgbRing(r: number, tube: number, mono?: string): THREE.Mesh {
  const geo = new THREE.TorusGeometry(r, tube, 8, 96)
  const col = new THREE.Color()
  const colors: number[] = []
  const pos = geo.attributes.position
  for (let i = 0; i < pos.count; i++) {
    const a = Math.atan2(pos.getY(i), pos.getX(i))
    if (mono) col.set(mono)
    else col.setHSL((a / (Math.PI * 2) + 1) % 1, 0.9, 0.62)
    colors.push(col.r, col.g, col.b)
  }
  geo.setAttribute('color', new THREE.Float32BufferAttribute(colors, 3))
  return new THREE.Mesh(geo, new THREE.MeshBasicMaterial({ vertexColors: true, toneMapped: false, name: 'rgb-ring' }))
}

/** 팬 하나 — 축이 +z(three)인 채로 만든다. 사각 틀(둥근 구멍·나사 구멍) + 허브(로고) + 날개 */
export function fan(mats: Materials, mm: number, depth = 25, opts: FanOpts = {}): Built {
  const g = new THREE.Group()
  const s = mm
  const shape = new THREE.Shape()
  const r = 6
  shape.moveTo(-s / 2 + r, -s / 2)
  shape.lineTo(s / 2 - r, -s / 2)
  shape.quadraticCurveTo(s / 2, -s / 2, s / 2, -s / 2 + r)
  shape.lineTo(s / 2, s / 2 - r)
  shape.quadraticCurveTo(s / 2, s / 2, s / 2 - r, s / 2)
  shape.lineTo(-s / 2 + r, s / 2)
  shape.quadraticCurveTo(-s / 2, s / 2, -s / 2, s / 2 - r)
  shape.lineTo(-s / 2, -s / 2 + r)
  shape.quadraticCurveTo(-s / 2, -s / 2, -s / 2 + r, -s / 2)
  const hole = new THREE.Path()
  hole.absarc(0, 0, s * 0.47, 0, Math.PI * 2, true)
  shape.holes.push(hole)
  const pitch = mm >= 140 ? 124.5 : mm >= 120 ? 105 : mm * 0.8 // 나사 간격(규격)
  for (const [sx, sy] of [
    [1, 1],
    [1, -1],
    [-1, 1],
    [-1, -1],
  ]) {
    const h = new THREE.Path()
    h.absarc((sx * pitch) / 2, (sy * pitch) / 2, 2.2, 0, Math.PI * 2, true)
    shape.holes.push(h)
  }
  if (!opts.frameless) {
    const frame = new THREE.Mesh(new THREE.ExtrudeGeometry(shape, { depth, bevelEnabled: false, curveSegments: 40 }), mats.fanFrame)
    frame.position.z = -depth / 2
    frame.castShadow = true
    g.add(frame)
    if (opts.pads) {
      // 나사 구멍을 둘러싼 모서리 패드 — 앞뒤로 1mm 도드라지고 틀보다 밝은 고무색
      const pad = s * 0.15
      for (const [sx, sy] of [
        [1, 1],
        [1, -1],
        [-1, 1],
        [-1, -1],
      ]) {
        const m = new THREE.Mesh(new THREE.BoxGeometry(pad, pad, depth + 2), mats.plasticHi)
        m.position.set((sx * (s - pad)) / 2, (sy * (s - pad)) / 2, 0)
        g.add(m)
      }
    }
  }
  const lit = !!opts.light && opts.light !== 'none'
  if (lit) {
    // 틀 앞뒤 면 위의 빛나는 테 — 틀에 가리지 않게 면 바로 위에 얹는다
    for (const z of [depth / 2 + 0.4, -depth / 2 - 0.4]) {
      const ring = rgbRing(s * 0.47, 2.2, opts.light === 'white' ? '#eef2ff' : undefined)
      ring.position.z = z
      g.add(ring)
    }
  }
  // 뒤쪽 지지대 3개 + 모터 받침
  for (let i = 0; i < 3; i++) {
    const strut = new THREE.Mesh(new THREE.BoxGeometry(s * 0.46, 3, 2.5), mats.fanFrame)
    const a = (i / 3) * Math.PI * 2 + 0.4
    strut.position.set(Math.cos(a) * s * 0.24, Math.sin(a) * s * 0.24, -depth / 2 + 1.5)
    strut.rotation.z = a
    g.add(strut)
  }
  const rotor = new THREE.Group()
  // 허브 지름은 팬의 약 30% — 34% 는 공식 사진보다 컸다(AG400 G2·XFX Swift 비교)
  const hub = new THREE.Mesh(new THREE.CylinderGeometry(s * 0.15, s * 0.15, depth * 0.82, 40), mats.fanFrame)
  hub.rotation.x = Math.PI / 2
  rotor.add(hub)
  const cap = new THREE.Mesh(new THREE.CylinderGeometry(s * 0.11, s * 0.11, 0.6, 32), mats.fanFrame)
  cap.rotation.x = Math.PI / 2
  cap.position.z = depth * 0.41 + 0.3
  rotor.add(cap)
  // 허브 로고 — 가운데 밝은 원판(제조사 로고 자리)
  // 사진: 허브 가운데는 흰 원판이 아니라 어두운 판에 작은 로고 — 흰색으로 칠하면 눈에 튄다(3차 비교)
  // 금속 재질로 두면 스튜디오 하늘빛을 비춰 밝은 하늘색 원판으로 보인다(실사 렌더 비교) — 무광 플라스틱
  const logo = new THREE.Mesh(new THREE.CircleGeometry(s * 0.05, 24), mats.plastic)
  logo.position.z = depth * 0.41 + 0.65
  rotor.add(logo)
  const n = opts.blades ?? 9
  // RGB 팬 날개는 반투명 — 안쪽 LED 빛이 날개를 지나 퍼진다
  const litBlade = new THREE.MeshStandardMaterial({ color: '#dfe3ee', emissive: '#a9b8ff', emissiveIntensity: 0.55, transparent: true, opacity: 0.7, side: THREE.DoubleSide, name: 'lit-blade' })
  const rIn = s * 0.14, rOut = s * 0.455
  const span = (Math.PI * 2) / n
  // 날개 — 실물 팬처럼 휘어 넘어가는(스윕) 얇은 날개. 뿌리는 좁고 끝은 넓으며, 앞·뒷전이 곡선이다
  // (예전엔 부채꼴 조각이라 사진과 견주면 '피자 조각'처럼 보였다 — 실사 렌더 비교)
  const at = (r: number, a: number): [number, number] => [Math.cos(a) * r, Math.sin(a) * r]
  const w0 = span * 0.5, w1 = span * 0.88, sw = 0.55, rm = (rIn + rOut) / 2
  for (let i = 0; i < n; i++) {
    const b = new THREE.Shape()
    b.moveTo(...at(rIn, 0))
    b.quadraticCurveTo(...at(rm, sw * 0.3), ...at(rOut, sw))
    b.absarc(0, 0, rOut, sw, sw + w1, false)
    b.quadraticCurveTo(...at(rm, w0 + sw * 0.6), ...at(rIn, w0))
    b.absarc(0, 0, rIn, w0, 0, true)
    const blade = new THREE.Mesh(new THREE.ExtrudeGeometry(b, { depth: 1.0, bevelEnabled: true, bevelThickness: 0.3, bevelSize: 0.3, bevelSegments: 1, curveSegments: 20 }), lit ? litBlade : mats.blade)
    const holder = new THREE.Group()
    holder.rotation.z = (i / n) * Math.PI * 2
    blade.rotation.x = 0.42 // 날개 받음각
    blade.position.z = -0.6
    holder.add(blade)
    rotor.add(holder)
  }
  g.add(rotor)
  return { group: g, rotors: [rotor] }
}

/** 팬을 장면 좌표에 축 방향을 맞춰 놓는다 */
function placeFan(parent: THREE.Object3D, mats: Materials, mm: number, axis: 'x' | 'y' | 'z', x: number, y: number, z: number, rotors: THREE.Object3D[], depth = 25, opts: FanOpts = {}) {
  const f = fan(mats, mm, depth, opts)
  if (axis === 'x') f.group.rotation.y = Math.PI / 2
  if (axis === 'y') f.group.rotation.x = Math.PI / 2
  f.group.position.copy(P(x, y, z))
  parent.add(f.group)
  rotors.push(...f.rotors)
}

// ── 케이스 ──────────────────────────────────────────────────────────

export interface CaseFanSpec {
  pos: 'front' | 'side' | 'bottom' | 'top' | 'rear'
  mm: number
  n: number
}

export interface CaseInput {
  fans: CaseFanSpec[]
  intake: string | null
  shape: CaseShape | null
  hdd: boolean
}

export function buildCase(f: Frame, mats: Materials, inp: CaseInput): Built {
  const g = new THREE.Group()
  const rotors: THREE.Object3D[] = []
  const { W, H, D } = f
  const t = 1.2
  const front = inp.shape?.front ?? (inp.intake === '메시' ? 'mesh' : inp.intake === '막힘' ? 'solid' : inp.intake === '틈새' ? 'glass' : 'mesh')

  // 틀(모서리 12개) — 각관 6mm
  const e = 6
  for (const sx of [-1, 1]) for (const sz of [-1, 1]) box(g, mats.steel, e, H, e, (sx * (W - e)) / 2, 0, (sz * (D - e)) / 2)
  for (const sy of [-1, 1]) {
    for (const sx of [-1, 1]) box(g, mats.steel, e, e, D, (sx * (W - e)) / 2, (sy * (H - e)) / 2, 0)
    for (const sz of [-1, 1]) box(g, mats.steel, W, e, e, 0, (sy * (H - e)) / 2, (sz * (D - e)) / 2)
  }

  // 보드 받침 쪽 옆판(+x) — 막힌 철판
  box(g, mats.steel, t, H - 2, D - 2, W / 2 - t / 2, 0, 0)
  // 보드 받침(트레이) — 보드 뒤 철판, 선 구멍(그로밋) 포함
  const trayZ0 = -D / 2 + 6, trayZ1 = D / 2 - (front === 'mesh' || inp.fans.some((x) => x.pos === 'front') ? 40 : 20)
  box(g, mats.steelIn, 1.5, f.shroudTop - (-H / 2 + 6), trayZ1 - trayZ0, f.trayX + 0.75, (-H / 2 + 6 + f.shroudTop) / 2, (trayZ0 + trayZ1) / 2)
  const grommets = inp.shape?.grommets ?? 3
  const open = inp.shape?.grommet_style === 'open'
  const hole = new THREE.MeshBasicMaterial({ color: '#050506' })
  const gz = f.boardRear + f.boardD + 22
  for (let i = 0; i < grommets; i++) {
    const gy = f.boardTop + 30 + (i * (f.boardH - 60)) / Math.max(1, grommets - 1)
    if (open) box(g, hole, 0.6, 58, 20, f.trayX - 0.2, gy, gz) // 뚫린 구멍 — 안쪽이 어둡다
    else {
      box(g, mats.rubber, 2.5, 52, 22, f.trayX - 0.6, gy, gz)
      box(g, mats.steelIn, 0.4, 44, 3, f.trayX - 2, gy, gz) // 고무 사이 틈
    }
  }
  // 위 구멍(CPU 보조전원 선이 나온다)
  if (open) box(g, hole, 0.6, 14, 44, f.trayX - 0.2, f.boardTop - 13, f.boardRear + 46)
  else box(g, mats.rubber, 2.5, 16, 40, f.trayX - 0.6, f.boardTop - 13, f.boardRear + 46)
  // CPU 뒷면 구멍 — 보드에 가려 테두리만 보인다
  if (inp.shape?.cpu_cutout) box(g, hole, 0.6, Math.min(f.boardH * 0.55, 150), 120, f.trayX + 0.2, f.cpuY + 10, f.cpuZ)

  // 뒤판 — I/O 구멍 · 뒤 팬 구멍 · 확장 슬롯 덮개 · 파워 구멍
  {
    const sh = new THREE.Shape()
    sh.moveTo(-W / 2, -H / 2)
    sh.lineTo(W / 2, -H / 2)
    sh.lineTo(W / 2, H / 2)
    sh.lineTo(-W / 2, H / 2)
    sh.lineTo(-W / 2, -H / 2)
    // Shape 좌표: (x, 위로 +y) — 장면 y 를 뒤집어 쓴다
    const rect = (x0: number, y0: number, x1: number, y1: number) => {
      const h = new THREE.Path()
      h.moveTo(x0, -y0)
      h.lineTo(x0, -y1)
      h.lineTo(x1, -y1)
      h.lineTo(x1, -y0)
      h.lineTo(x0, -y0)
      sh.holes.push(h)
    }
    rect(f.face - 46, f.boardTop + 4, f.face - 1, f.boardTop + 162) // I/O 판 158.75×44.45
    const rf = new THREE.Path()
    rf.absarc((f.face - 46 - W / 2) / 2 + 4, -f.cpuY, 58, 0, Math.PI * 2, true)
    if ((f.face - 46 - (-W / 2)) > 100) sh.holes.push(rf)
    rect(W / 2 - 22 - 150, H / 2 - 14 - 86, W / 2 - 22, H / 2 - 14) // 파워
    const rear = new THREE.Mesh(new THREE.ExtrudeGeometry(sh, { depth: t, bevelEnabled: false }), mats.steel)
    rear.position.set(0, 0, -D / 2)
    rear.receiveShadow = true
    g.add(rear)
    // 뒤 팬 자리 격자
    if (!inp.fans.some((x) => x.pos === 'rear')) {
      const grill = new THREE.Mesh(new THREE.PlaneGeometry(116, 116), meshPanel('#1b1d20', 116, 116))
      grill.position.copy(P((f.face - 46 - W / 2) / 2 + 4, f.cpuY, -D / 2 + 0.6))
      g.add(grill)
    }
    // I/O 판 — 단자 구멍 몇 줄
    box(g, mats.steelIn, 44, 158, 0.8, f.face - 23.5, f.boardTop + 83, -D / 2 + 1.5)
    for (let i = 0; i < 6; i++) box(g, mats.chip, 14, 7, 1.5, f.face - 14, f.boardTop + 20 + i * 18, -D / 2 + 1)
    for (let i = 0; i < 4; i++) box(g, mats.chip, 14, 13, 1.5, f.face - 32, f.boardTop + 26 + i * 26, -D / 2 + 1)
    // 확장 슬롯 덮개(그래픽카드가 차지한 칸은 그래픽카드 브래킷이 대신한다)
    const n = inp.shape?.expansion_slots ?? (f.form === 'ATX' ? 7 : f.form === 'M-ATX' ? 4 : 2)
    for (let i = 0; i < n; i++) {
      const y = f.slotY + i * 20.32
      const cover = box(g, mats.steelIn, 116, 18.4, 0.8, f.face - 6 - 58, y + 9.2, -D / 2 - 0.4)
      cover.userData.slot = i
    }
  }

  // 윗판 — 팬 자리는 메시
  box(g, mats.steel, W - 2, t, 40, 0, -H / 2 + t / 2, D / 2 - 21)
  {
    const m = new THREE.Mesh(new THREE.PlaneGeometry(W - 30, D - 70), meshPanel('#1b1d20', W - 30, D - 70))
    m.rotation.x = -Math.PI / 2
    m.position.copy(P(-6, -H / 2 + 0.4, -10))
    g.add(m)
  }
  // 바닥 + 발 — 둥근 발 4개 또는 앞뒤 가로 막대
  box(g, mats.steel, W - 2, t, D - 2, 0, H / 2 - t / 2, 0)
  if (inp.shape?.feet === 'bar') for (const sz of [-1, 1]) box(g, mats.rubber, W - 6, 12, 28, 0, H / 2 + 6, sz * (D / 2 - 24))
  else for (const sx of [-1, 1]) for (const sz of [-1, 1]) cyl(g, mats.rubber, 13, 12, 'y', sx * (W / 2 - 25), H / 2 + 6, sz * (D / 2 - 40))
  // 뒤 확장 슬롯 옆 세로 타공 띠
  {
    const sh = new THREE.Mesh(new THREE.PlaneGeometry(10, 150), meshPanel('#1b1d20', 10, 150))
    sh.rotation.y = Math.PI
    sh.position.copy(P(f.face - 6 - 126, f.slotY + 75, -D / 2 - 0.2))
    g.add(sh)
  }

  // 앞판
  if (front === 'mesh') {
    // 메시를 감싼 앞판 테(front_frame mm) — 몸통보다 4mm 앞으로 나온다. 테가 없으면 납작한 판처럼 보인다(DAVEN D7 공식 사진 비교)
    const fr = inp.shape?.front_frame ?? 0
    const m = new THREE.Mesh(new THREE.PlaneGeometry(W - 6 - fr * 2, H - 6 - fr * 2), meshPanel('#202226', W, H))
    m.position.copy(P(0, 0, D / 2 + (fr ? 2 : -0.5)))
    // 반투명 RGB 팬 날개보다 나중에 그린다 — 망은 깊이를 쓰지 않아 먼저 그려지면 날개가 망 위에 덧그려져 앞판이 없는 것처럼 보인다
    m.renderOrder = 9
    g.add(m)
    if (fr) {
      const zf = D / 2 + 2
      for (const s of [-1, 1]) {
        box(g, mats.steel, fr, H, 6, s * (W / 2 - fr / 2), 0, zf)
        box(g, mats.steel, W - fr * 2, fr, 6, 0, s * (H / 2 - fr / 2), zf)
      }
    }
  } else if (front === 'glass') {
    const m = new THREE.Mesh(new THREE.BoxGeometry(W - 6, H - 6, 4), mats.glass)
    m.position.copy(P(0, 0, D / 2 - 2))
    g.add(m)
    // 틈새 흡기 — 양옆 세로 틈
    for (const sx of [-1, 1]) box(g, mats.frit, 10, H - 30, 2, sx * (W / 2 - 9), 0, D / 2 - 5)
  } else {
    box(g, mats.steel, W - 6, H - 6, 3, 0, 0, D / 2 - 1.5)
  }

  // 유리 옆판(-x) — 테두리는 검은 인쇄(프릿). 덮개 옆면이 타공이면 유리는 윗칸만 덮는다
  if (inp.shape?.glass_side !== false) {
    const meshSide = inp.shape?.shroud_side === 'mesh'
    const gTop = -H / 2 + 4, gBot = meshSide ? f.shroudTop : H / 2 - 4
    const gh = gBot - gTop, gy = (gTop + gBot) / 2
    const gl = new THREE.Mesh(new THREE.BoxGeometry(4, gh, D - 8), mats.glass)
    gl.position.copy(P(-W / 2 + 2, gy, 0))
    gl.renderOrder = 10
    g.add(gl)
    box(g, mats.frit, 1, 12, D - 8, -W / 2 + 0.2, gTop + 6, 0)
    box(g, mats.frit, 1, 12, D - 8, -W / 2 + 0.2, gBot - 6, 0)
    box(g, mats.frit, 1, gh, 14, -W / 2 + 0.2, gy, -D / 2 + 11)
    box(g, mats.frit, 1, gh, 14, -W / 2 + 0.2, gy, D / 2 - 11)
    if (meshSide) {
      // 덮개 옆면 — 바깥 판 전체가 타공
      const m = new THREE.Mesh(new THREE.PlaneGeometry(D - 8, H / 2 - f.shroudTop - 4), meshPanel('#17181a', D, 60))
      m.rotation.y = -Math.PI / 2
      m.position.copy(P(-W / 2 + 0.6, (f.shroudTop + H / 2) / 2, 0))
      g.add(m)
    }
  } else {
    box(g, mats.steel, t, H - 2, D - 2, -W / 2 + t / 2, 0, 0)
  }

  // 파워 덮개(슈라우드) — 위판(앞쪽은 통풍 구멍, 그로밋 2개) + 유리 쪽 옆판
  if (inp.shape?.shroud !== false) {
    const top = f.shroudTop
    const zFront = D / 2 - (inp.fans.some((x) => x.pos === 'front') ? 38 : 8)
    const len = zFront - (-D / 2 + 1)
    box(g, mats.steelIn, f.trayX - (-W / 2 + 4), 1.5, len, (f.trayX + -W / 2 + 4) / 2, top, (zFront + -D / 2 + 1) / 2)
    box(g, mats.steelIn, 1.5, H / 2 - top, len, -W / 2 + 12, (top + H / 2) / 2, (zFront + -D / 2 + 1) / 2)
    const v = new THREE.Mesh(new THREE.PlaneGeometry(len * 0.5, (H / 2 - top) * 0.6), meshPanel('#141518', len * 0.5, 30))
    v.rotation.y = -Math.PI / 2
    v.position.copy(P(-W / 2 + 11.1, (top + H / 2) / 2, zFront - len * 0.3))
    g.add(v)
    // 슈라우드 그로밋 — 그래픽카드 전원선이 올라온다
    box(g, mats.rubber, 60, 2, 16, f.face - 70, top - 0.8, -D / 2 + 150)
    box(g, mats.rubber, 40, 2, 16, f.face - 30, top - 0.8, f.boardRear + f.boardD - 20)
  }
  // 하드 칸
  if (inp.hdd || inp.shape?.drive_cage) {
    const cz = D / 2 - 45 - 74
    box(g, mats.steelIn, 110, 1.2, 150, W / 2 - 22 - 75, H / 2 - 14 - 40, cz)
    box(g, mats.steelIn, 1.2, 50, 150, W / 2 - 22 - 130, H / 2 - 14 - 25, cz)
  }

  // 기본 팬(공식 사양의 fans_included) — 날개 수·불빛은 모양 사양(사진)
  const fo: FanOpts = { blades: inp.shape?.fan_blades, light: inp.shape?.fan_light }
  for (const fs of inp.fans) {
    const mm = Number(fs.mm) || 120
    for (let i = 0; i < fs.n; i++) {
      if (fs.pos === 'front') placeFan(g, mats, mm, 'z', (f.trayX - W / 2) / 2, -H / 2 + 16 + mm / 2 + i * (mm + 6), D / 2 - 20, rotors, 25, fo)
      if (fs.pos === 'rear') placeFan(g, mats, mm, 'z', (f.face - 46 - W / 2) / 2 + 4, f.cpuY, -D / 2 + 14, rotors, 25, fo)
      if (fs.pos === 'top') placeFan(g, mats, mm, 'y', (f.face - W / 2) / 2, -H / 2 + 14, D / 2 - 50 - mm / 2 - i * (mm + 6), rotors, 25, fo)
      if (fs.pos === 'bottom') placeFan(g, mats, mm, 'y', (f.trayX - W / 2) / 2, H / 2 - 14, D / 2 - 50 - mm / 2 - i * (mm + 6), rotors, 25, fo)
      if (fs.pos === 'side') placeFan(g, mats, mm, 'x', f.trayX - 14, -H / 2 + 20 + mm / 2 + i * (mm + 6), Math.min(D / 2 - 20 - mm / 2, f.boardRear + f.boardD + 20 + mm / 2), rotors, 25, fo)
    }
  }
  return { group: g, rotors }
}

// ── 메인보드 ────────────────────────────────────────────────────────

export interface BoardPorts {
  /** 단자(꽂는 곳)의 바깥 끝 — 선이 여기서 -x 로 나온다 */
  atx24: THREE.Vector3
  eps: THREE.Vector3
  /** 둘째 CPU 보조전원(8+8 · 8+4 보드) */
  eps2?: THREE.Vector3
  sata: THREE.Vector3
  front: THREE.Vector3
}

export function buildBoard(f: Frame, mats: Materials, inp: { dimms: number; socket: string; shape: BoardShape | null }): Built & { ports: BoardPorts } {
  const g = new THREE.Group()
  const fx = f.face // 부품이 붙는 면
  const top = f.boardTop, rear = f.boardRear, H = f.boardH, Dd = f.boardD
  const front = rear + Dd
  const sh = inp.shape
  const pcbMat = sh?.pcb ? new THREE.MeshStandardMaterial({ color: sh.pcb, metalness: 0.15, roughness: 0.62 }) : mats.pcb
  const sinkMat = sh?.color ? new THREE.MeshStandardMaterial({ color: sh.color, metalness: 0.8, roughness: 0.38 }) : mats.aluDark
  const accent = sh?.accent ? new THREE.MeshStandardMaterial({ color: sh.accent, metalness: 0.3, roughness: 0.45 }) : mats.accent
  // PCB 1.6mm + 스탠드오프(규격 나사 자리 근사)
  box(g, pcbMat, 1.6, H, Dd, fx + 0.8, top + H / 2, rear + Dd / 2)
  for (const [yy, zz] of [
    [10, 10],
    [10, Dd * 0.55],
    [10, Dd - 10],
    [H * 0.5, 10],
    [H * 0.5, Dd * 0.55],
    [H * 0.5, Dd - 10],
    [H - 10, 10],
    [H - 10, Dd * 0.55],
    [H - 10, Dd - 10],
  ])
    cyl(g, mats.nickel, 3, f.trayX - fx - 1.6, 'x', (fx + 1.6 + f.trayX) / 2, top + yy, rear + zz, 12)

  // 소켓 + 고정틀
  const lga = !inp.socket.startsWith('AM')
  box(g, mats.slotMetal, 3, lga ? 70 : 62, lga ? 58 : 62, fx - 1.5, f.cpuY, f.cpuZ)
  box(g, mats.plastic, 2, lga ? 46 : 44, lga ? 40 : 44, fx - 3.5, f.cpuY, f.cpuZ)
  cyl(g, mats.slotMetal, 1, 60, 'y', fx - 3, f.cpuY, f.cpuZ + (lga ? 33 : 35), 8) // 레버

  // VRM 방열판 — 소켓 위·뒤로 'ㄱ'자. 핀 홈은 판을 여러 장으로
  const vh = inp.shape?.vrm_mm ?? 28
  const vrmTop = new THREE.Group()
  const finsTop: THREE.Vector3[] = []
  for (let z = f.cpuZ - 42; z <= f.cpuZ + 42; z += 4.2) finsTop.push(P(fx - vh / 2 - 1, top + 22, z))
  fins(vrmTop, sinkMat, [vh, 26, 2.6], finsTop)
  box(vrmTop, sinkMat, 6, 28, 88, fx - 4, top + 22, f.cpuZ)
  g.add(vrmTop)
  const finsRear: THREE.Vector3[] = []
  for (let y = top + 40; y <= f.cpuY + 40; y += 4.2) finsRear.push(P(fx - vh / 2 - 1, y, rear + 30))
  fins(g, sinkMat, [vh, 2.6, 26], finsRear)
  // 뒤 I/O 덮개 — 큰 덮개(tall)는 보드 뒤쪽 위를 x16 슬롯 바로 위까지 덮는다
  if (sh?.io_cover === 'tall') {
    const h = f.slotY - 10 - top
    box(g, sinkMat, 38, h, 34, fx - 19, top + h / 2, rear + 17) // 헤어라인 금속 덮개(공식 사진 — 검은 플라스틱 덩어리가 아니다)
    for (let i = 0; i < 5; i++) box(g, sinkMat, 2, h - 20, 2.2, fx - 38.5, top + h / 2, rear + 6 + i * 5.5) // 세로 홈
    box(g, accent, 0.6, h * 0.55, 8, fx - 38.4, top + h * 0.55, rear + 26) // 로고 띠
  } else {
    box(g, mats.plasticHi, 34, 150, 24, fx - 17, top + 80, rear + 12)
    box(g, accent, 0.6, 120, 2, fx - 34.2, top + 80, rear + 18)
  }

  // DIMM 슬롯 — CPU 앞쪽, 9.5mm 간격
  const n = inp.dimms
  for (let i = 0; i < n; i++) {
    const z = f.cpuZ + 52 + i * 9.5
    box(g, mats.slot, 8, 142, 6.4, fx - 4, f.cpuY + 4, z)
    box(g, mats.plasticHi, 9, 7, 6.6, fx - 4.5, f.cpuY + 4 - 74, z) // 걸쇠
    box(g, mats.plasticHi, 9, 7, 6.6, fx - 4.5, f.cpuY + 4 + 74, z)
  }

  // PCIe x16 — 금속 보강, 뒤 끝이 브래킷에서 ~44mm
  const pcieZ0 = rear + 44
  box(g, mats.slotMetal, 11, 7.6, 89, fx - 5.5, f.slotY, pcieZ0 + 44.5)
  box(g, mats.plasticHi, 12, 9, 10, fx - 6, f.slotY, pcieZ0 + 94)
  // 아래 슬롯들(x16 플라스틱·x1)
  const slots = f.form === 'ATX' ? 7 : f.form === 'M-ATX' ? 4 : 1
  for (let i = 2; i < slots; i += 2) box(g, mats.slot, 10, 7, i === slots - 1 ? 25 : 89, fx - 5, f.slotY + i * 20.32, pcieZ0 + (i === slots - 1 ? 12.5 : 44.5))
  // M.2 방열판 — 제품마다 x16 위 또는 아래(넓은 판)
  if (sh?.m2_position === 'below') {
    box(g, sinkMat, 8, 30, 150, fx - 4, f.slotY + 24, pcieZ0 + 70)
    box(g, accent, 0.5, 2, 110, fx - 8.3, f.slotY + 14, pcieZ0 + 70)
    if ((sh.m2_heatsinks ?? 1) >= 2) box(g, sinkMat, 7, 24, 90, fx - 3.5, f.slotY + 60, pcieZ0 + 50)
  } else {
    box(g, sinkMat, 9, 26, 84, fx - 4.5, f.slotY - 24, pcieZ0 + 50)
    box(g, accent, 0.5, 2, 70, fx - 9.1, f.slotY - 24, pcieZ0 + 50)
    if (f.form !== 'Mini-ITX') box(g, sinkMat, 9, 26, 84, fx - 4.5, f.slotY + 30, pcieZ0 + 50)
  }
  // 칩셋 방열판 — 아래 앞, 로고 판
  if (f.form !== 'Mini-ITX') {
    box(g, sinkMat, 10, 50, 62, fx - 5, f.slotY + 46, front - 46)
    // 로고 판 테두리 — 꽉 찬 색 사각형이 아니라 가는 테(공식 사진). 가운데는 글자(marks chipset)가 놓인다
    for (const s of [-1, 1]) {
      box(g, accent, 0.5, 1.2, 50, fx - 10.3, f.slotY + 46 + s * 20, front - 46)
      box(g, accent, 0.5, 40, 1.2, fx - 10.3, f.slotY + 46, front - 46 + s * 25)
    }
  }

  // 24핀 — 앞 가장자리, 위에서 ~38%. 세로형(-x 로 꽂는다)
  const y24 = top + Math.min(H * 0.38, 116)
  const z24 = front - 9
  box(g, mats.slot, 13, 53, 10, fx - 6.5, y24, z24)
  // CPU 보조전원 — 위 가장자리 뒤쪽. 8+8 이면 나란히 둘(8핀 19mm, 4핀 10mm)
  const yE = top + 9, zE = rear + 48
  const epsList = sh?.eps?.length ? sh.eps : [8]
  const epsZ: number[] = []
  let ez = zE - 9.5
  for (const pins of epsList) {
    const w = pins >= 8 ? 19 : 10
    box(g, mats.slot, 12, 9.5, w, fx - 6, yE, ez + w / 2)
    epsZ.push(ez + w / 2)
    ez += w + 3
  }
  // SATA 4개 — 앞 아래
  const yS = f.form === 'Mini-ITX' ? top + H - 25 : f.slotY + 40
  for (let i = 0; i < 4; i++) box(g, mats.slot, 6, 6, 9, fx - 3, yS + i * 8, front - 5)
  // 앞판 단자(전원 버튼·USB) — 아래 가장자리
  box(g, mats.slot, 7, 6, 14, fx - 3.5, top + H - 6, front - 40)
  box(g, mats.slot, 7, 6, 20, fx - 3.5, top + H - 6, front - 80)
  // 작은 부품 — 실물 보드는 빈 곳이 거의 없다(공식 사진 비교에서 우리 보드가 '텅 빈 판'으로 보였다)
  // 전원부 초크(회색 사각) — 위·뒤 VRM 방열판 바로 옆에 줄지어
  for (let z = f.cpuZ - 36; z <= f.cpuZ + 36; z += 9) box(g, mats.aluDark, 6, 7, 7, fx - 3, top + 42, z)
  for (let y = top + 50; y <= f.cpuY + 30; y += 9) box(g, mats.aluDark, 6, 7, 7, fx - 3, y, rear + 47)
  // 고체 콘덴서(검은 원통) — 초크 안쪽
  for (let z = f.cpuZ - 32; z <= f.cpuZ + 32; z += 8) cyl(g, mats.chip, 2.5, 6, 'x', fx - 3, top + 51, z, 12)
  for (let y = top + 54; y <= f.cpuY + 26; y += 8) cyl(g, mats.chip, 2.5, 6, 'x', fx - 3, y, rear + 56, 12)
  // 소켓 둘레 칩·저항(작은 검은 사각)
  const dots: [number, number, number][] = [
    [f.cpuY + 46, f.cpuZ - 28, 6], [f.cpuY + 46, f.cpuZ - 14, 4], [f.cpuY + 46, f.cpuZ + 6, 5], [f.cpuY + 52, f.cpuZ + 26, 8],
    [f.cpuY - 46, f.cpuZ + 38, 5], [f.slotY - 40, rear + 150, 12], [f.slotY - 40, rear + 128, 6], [f.slotY + 64, rear + 20, 10],
    [f.slotY + 80, rear + 60, 7], [f.slotY + 64, front - 20, 9], [f.slotY + 40, front - 12, 5], [top + 140, front - 22, 7],
  ]
  for (const [y, z, w] of dots) if (y < top + H - 4 && z < front - 3) box(g, mats.chip, 1.2, w, w, fx - 0.6, y, z)
  // 오디오부(왼쪽 아래 — 금색 콘덴서 몇 개와 덮개)
  if (f.form !== 'Mini-ITX') {
    box(g, mats.plasticHi, 3, 34, 24, fx - 1.5, f.slotY + 72, rear + 14)
    for (let i = 0; i < 4; i++) cyl(g, mats.gold, 2.4, 7, 'x', fx - 3.5, f.slotY + 52 + i * 7, rear + 34, 12)
  }
  // CMOS 배터리(은색 동전)
  cyl(g, mats.nickel, 10, 3, 'x', fx - 1.5, f.slotY + 66, rear + 118, 32)
  // 팬 단자(위 가장자리·오른쪽 가장자리)
  for (const [y, z] of [[top + 5, f.cpuZ + 40], [top + 5, f.cpuZ + 58], [top + 60, front - 4], [f.cpuY + 70, front - 4]] as [number, number][])
    box(g, mats.slot, 5, 5, 10, fx - 2.5, y, z)
  // M.2 고정 나사
  cyl(g, mats.nickel, 2, 3, 'x', fx - 1.5, f.slotY - 24, pcieZ0 + 92, 12)

  return {
    group: g,
    rotors: [],
    ports: {
      atx24: P(fx - 13, y24, z24),
      eps: P(fx - 12, yE, epsZ[0]),
      eps2: epsZ[1] != null ? P(fx - 12, yE, epsZ[1]) : undefined,
      sata: P(fx - 6, yS, front - 5),
      front: P(fx - 7, top + H - 6, front - 60),
    },
  }
}

// ── CPU ─────────────────────────────────────────────────────────────

export function buildCpu(f: Frame, mats: Materials, socket: string): Built {
  const g = new THREE.Group()
  const lga = !socket.startsWith('AM')
  const [a, b] = lga ? [37.5, 45] : [40, 40]
  box(g, mats.pcbGreen, 1.2, b, a, f.face - 4.6, f.cpuY, f.cpuZ)
  // AM5 뚜껑은 가장자리가 파인 '문어' 모양 — 가운데 판 + 다리 4개
  box(g, mats.ihs, 3, b - 8, a - 14, f.face - 6.7, f.cpuY, f.cpuZ)
  if (!lga) for (const s of [-1, 1]) box(g, mats.ihs, 3, 8, a - 2, f.face - 6.7, f.cpuY + s * 14, f.cpuZ)
  else box(g, mats.ihs, 3, b - 6, a - 6, f.face - 6.7, f.cpuY, f.cpuZ)
  return { group: g, rotors: [] }
}

// ── CPU 쿨러 ────────────────────────────────────────────────────────

/** 공랭 타워 — 베이스 → 히트파이프(U자) → 핀 묶음(보드와 나란한 얇은 판) → 앞 팬. 바람은 앞→뒤 */
export function buildAirCooler(f: Frame, mats: Materials, inp: { height: number; depth?: number; heatpipes?: number; dual: boolean; shape: CoolerShape | null; fanMm?: number }): Built {
  const g = new THREE.Group()
  const rotors: THREE.Object3D[] = []
  const base = f.face - 8.2 // CPU 뚜껑 윗면
  const h = inp.height
  const fanMm = inp.shape?.fan_mm ?? inp.fanMm ?? 120
  const stacks = inp.shape?.stacks ?? (inp.dual ? 2 : 1)
  const pipes = inp.shape?.heatpipes ?? inp.heatpipes ?? (inp.dual ? 6 : 4)
  const fanCount = inp.shape?.fans ?? stacks
  // 핀 묶음 깊이 — 공식 깊이에서 팬 두께(25mm)를 뺀다
  const stackD = inp.depth ? Math.max(30, (inp.depth - 25 * fanCount) / stacks) : inp.dual ? 48 : 52
  const topMat = inp.shape?.color ? new THREE.MeshStandardMaterial({ color: inp.shape.color, metalness: 0.4, roughness: 0.45 }) : mats.plasticHi
  const fo: FanOpts = { blades: inp.shape?.fan_blades, light: inp.shape?.fan_light, pads: inp.shape?.fan_pads }
  const width = Math.max(fanMm, 120)
  // 베이스 + 고정 막대(나사 2개). 직접 접촉형은 히트파이프 구리가 CPU 에 그대로 닿는다
  if (inp.shape?.base === 'direct') {
    box(g, mats.aluDark, 8, 40, 42, base - 6, f.cpuY, f.cpuZ)
    for (let i = 0; i < pipes; i++) box(g, mats.copper, 2.2, 40, 6.4, base - 1.1, f.cpuY, f.cpuZ - ((pipes - 1) * 8) / 2 + i * 8)
  } else box(g, mats.nickel, 10, 40, 40, base - 5, f.cpuY, f.cpuZ)
  box(g, mats.slotMetal, 3, 12, 96, base - 11, f.cpuY, f.cpuZ)
  for (const s of [-1, 1]) cyl(g, mats.nickel, 2.6, 6, 'x', base - 13, f.cpuY, f.cpuZ + s * 42, 12)
  // 핀 묶음 위치(z) — 듀얼은 둘 사이에 팬
  const centers = stacks === 2 ? [f.cpuZ - (stackD / 2 + 13), f.cpuZ + (stackD / 2 + 13)] : [f.cpuZ - 12.5]
  const x0 = base - 34, x1 = base - h + 4
  const stepped = inp.shape?.fin_edge === 'stepped'
  for (const cz of centers) {
    // 핀 — 계단 모양이면 한 장 걸러 폭이 좁다(옆에서 보면 톱니)
    const a: THREE.Vector3[] = [], b: THREE.Vector3[] = []
    let k = 0
    for (let x = x0; x >= x1; x -= 2.1) (stepped && Math.floor(k++ / 3) % 2 ? b : a).push(P(x, f.cpuY, cz))
    fins(g, mats.alu, [0.45, width, stackD], a)
    if (b.length) fins(g, mats.alu, [0.45, width - 8, stackD - 4], b)
    // 윗 덮개
    box(g, topMat, 3, width + 2, stackD + 2, x1 - 1.5, f.cpuY, cz)
    box(g, mats.aluDark, 0.4, 12, 22, x1 - 3.1, f.cpuY, cz) // 로고 판
  }
  // 히트파이프 — U자. 다리 둘이 핀 묶음을 지나 덮개 위로 살짝 나온다
  for (let i = 0; i < pipes; i++) {
    const yy = f.cpuY + (i - (pipes - 1) / 2) * (30 / Math.max(1, pipes - 1)) * 1.6
    const legs = centers.length === 2 ? [centers[0] - 8, centers[1] + 8] : [centers[0] - 14, centers[0] + 14]
    const off = (i % 2 ? 6 : -6) * (centers.length === 2 ? 0 : 1)
    const pts = [
      P(x1 - 2, yy, legs[0] + off),
      P(base - 30, yy, legs[0] + off),
      P(base - 9, yy, f.cpuZ - 10 + off * 0.3),
      P(base - 9, yy, f.cpuZ + 10 + off * 0.3),
      P(base - 30, yy, legs[1] + off),
      P(x1 - 2, yy, legs[1] + off),
    ]
    const curve = new THREE.CatmullRomCurve3(pts, false, 'centripetal')
    const m = new THREE.Mesh(new THREE.TubeGeometry(curve, 80, 3, 10, false), mats.nickel)
    m.castShadow = true
    g.add(m)
  }
  // 팬 — 앞(+z) 면, 듀얼은 가운데에도
  const fanX = (x0 + x1) / 2
  const front = centers[centers.length - 1] + stackD / 2 + 13
  placeFan(g, mats, fanMm, 'z', fanX, f.cpuY, front, rotors, 25, fo)
  if (fanCount >= 2 && stacks === 2) placeFan(g, mats, fanMm, 'z', fanX, f.cpuY, f.cpuZ, rotors, 25, fo)
  return { group: g, rotors }
}

/** 일체형 수랭 — CPU 위 펌프 머리, 호스 두 줄, 위 라디에이터(+팬은 아래에서 밀어 올린다) */
export function buildAio(f: Frame, mats: Materials, inp: { radiator: number; shape: CoolerShape | null }): Built {
  const g = new THREE.Group()
  const rotors: THREE.Object3D[] = []
  const pr = (inp.shape?.pump_mm ?? 62) / 2
  const px = f.face - 8.2 - 22
  cyl(g, mats.pump, pr, 44, 'x', px, f.cpuY, f.cpuZ, 48)
  cyl(g, mats.accent, pr * 0.72, 1, 'x', px - 22.4, f.cpuY, f.cpuZ, 48)
  // 라디에이터 — 윗판 밑, 앞쪽으로
  const L = inp.radiator + 36
  const rx = (f.face - f.W / 2) / 2 + 6
  const ry = -f.H / 2 + 8 + 14
  const rz = Math.min(f.D / 2 - 36 - L / 2, f.D / 2 - L / 2 - 10)
  box(g, mats.steelIn, 120, 27, inp.radiator, rx, ry, rz)
  const pos: THREE.Vector3[] = []
  for (let z = rz - inp.radiator / 2 + 2; z < rz + inp.radiator / 2; z += 1.6) pos.push(P(rx, ry, z))
  fins(g, mats.aluDark, [116, 25, 0.3], pos)
  box(g, mats.plasticHi, 124, 30, 18, rx, ry, rz - inp.radiator / 2 - 9)
  box(g, mats.plasticHi, 124, 30, 18, rx, ry, rz + inp.radiator / 2 + 9)
  const n = Math.round(inp.radiator / 120)
  for (let i = 0; i < n; i++) placeFan(g, mats, 120, 'y', rx, ry + 13.5 + 12.5, rz - inp.radiator / 2 + 60 + i * 120, rotors)
  // 호스 — 펌프 옆 → 라디에이터 뒤 끝 탱크
  for (const s of [-1, 1]) {
    const a = P(px - 10, f.cpuY + s * 12, f.cpuZ + pr + 2)
    const b = P(px - 30, f.cpuY - 40 + s * 8, f.cpuZ + pr + 30)
    const c = P(rx - 30 + s * 14, ry + 30, rz - inp.radiator / 2 - 40)
    const d = P(rx + s * 20, ry + 8, rz - inp.radiator / 2 - 14)
    const curve = new THREE.CatmullRomCurve3([a, b, c, d], false, 'centripetal')
    const m = new THREE.Mesh(new THREE.TubeGeometry(curve, 60, (inp.shape?.tube_mm ?? 12) / 2, 12, false), mats.tube)
    m.castShadow = true
    g.add(m)
  }
  return { group: g, rotors }
}

// ── 메모리 ──────────────────────────────────────────────────────────

export function buildRam(f: Frame, mats: Materials, inp: { dimms: number; shape: RamShape | null }): Built {
  const g = new THREE.Group()
  // 2장이면 A2·B2(둘째·넷째 슬롯) — 제조사 설명서가 권하는 자리
  const idx = inp.dimms >= 4 ? [1, 3] : [0, 1]
  const hgt = inp.shape?.height_mm ?? 42
  for (const i of idx) {
    const z = f.cpuZ + 52 + i * 9.5
    const x0 = f.face - 8
    box(g, mats.pcb, hgt - 8, 133, 1, x0 - (hgt - 8) / 2, f.cpuY + 4, z)
    for (const s of [-1, 1]) box(g, mats.plasticHi, hgt - 4, 133, 1.6, x0 - (hgt - 4) / 2 - 2, f.cpuY + 4, z + s * 1.4)
    box(g, inp.shape?.rgb ? mats.label : mats.plastic, 3, 128, 5.2, x0 - hgt + 1.5, f.cpuY + 4, z)
  }
  return { group: g, rotors: [] }
}

// ── 그래픽카드 ──────────────────────────────────────────────────────

export interface GpuInput {
  length: number
  height: number
  thickness: number
  fans: number[]
  slots: number
  backplate: boolean
  power: { type: '12v-2x6' | '8pin' | '6pin'; n: number; at: number }
  flowThrough: boolean
  shape: GpuShape | null
}

/** 그래픽카드 — 위부터 백플레이트·PCB(슬롯 줄)·방열판 핀·팬 판(아래를 본다). 뒤 끝은 브래킷, 바깥 모서리에 보조전원 */
export function buildGpu(f: Frame, mats: Materials, inp: GpuInput, limit: number | null): Built & { power: THREE.Vector3[] } {
  const g = new THREE.Group()
  const rotors: THREE.Object3D[] = []
  const L = inp.length, Hc = inp.height, T = inp.thickness
  const xIn = f.face - 6, xOut = xIn - Hc
  const shroudMat = inp.shape?.color ? new THREE.MeshStandardMaterial({ color: inp.shape.color, metalness: 0.12, roughness: 0.55 }) : mats.shroud
  const accentMat = inp.shape?.accent ? new THREE.MeshStandardMaterial({ color: inp.shape.accent, metalness: 0.3, roughness: 0.45 }) : mats.accent
  const xc = (xIn + xOut) / 2
  const y0 = f.slotY // PCB 윗면
  const z0 = f.gpuRear, z1 = z0 + L
  const zc = (z0 + z1) / 2
  // 백플레이트 + PCB
  if (inp.backplate) box(g, mats.backplate, Hc - 2, 2, inp.flowThrough ? L * 0.72 : L - 6, xc, y0 - 3, inp.flowThrough ? z0 + (L * 0.72) / 2 + 3 : zc)
  box(g, mats.pcb, Hc - 10, 1.6, Math.min(L - 10, L * (inp.flowThrough ? 0.7 : 0.92)), xc + 3, y0 - 0.8, z0 + (L * (inp.flowThrough ? 0.7 : 0.92)) / 2 + 2)
  // PCIe 단자(금도금) — 보드 슬롯 안
  box(g, mats.gold, 8, 1.2, 89, xIn + 4, y0 - 0.8, f.boardRear + 44 + 44.5)
  // 방열판 핀 — 카드 길이를 따라 얇은 판(바람은 아래에서 위·옆으로 빠진다)
  const finY = y0 + 2 + (T - 14) / 2
  const pos: THREE.Vector3[] = []
  for (let z = z0 + 8; z < z1 - 6; z += 2.2) pos.push(P(xc, finY, z))
  fins(g, mats.finDark, [Hc - 6, T - 14, 0.35], pos)
  // 히트파이프 — 핀 묶음 안을 지나 쉬라우드 끝에서 U 자로 살짝 나온다(옆 모서리에는 핀만 보인다)
  for (let i = 0; i < 4; i++) {
    const yy = y0 + 6 + i * ((T - 18) / 4)
    const xx = xc + (i - 1.5) * (Hc / 6)
    const curve = new THREE.CatmullRomCurve3([P(xx, yy, z0 + 40), P(xx, yy, z1 - 4), P(xx - 8, yy, z1 + 3), P(xx - 16, yy, z1 - 4)], false, 'centripetal')
    g.add(new THREE.Mesh(new THREE.TubeGeometry(curve, 40, 3, 8, false), mats.nickel))
  }
  // 팬 판(쉬라우드 아랫면) — 팬 구멍을 뚫은 판
  const fansMm = inp.fans
  const total = fansMm.reduce((a, b) => a + b, 0) + (fansMm.length - 1) * 4
  const zStart = zc - total / 2 + (inp.flowThrough ? -L * 0.04 : 0)
  const shape = new THREE.Shape()
  const r = 10
  shape.moveTo(z0 + r, xOut)
  shape.lineTo(z1 - r, xOut)
  shape.quadraticCurveTo(z1, xOut, z1, xOut + r)
  shape.lineTo(z1, xIn - r)
  shape.quadraticCurveTo(z1, xIn, z1 - r, xIn)
  shape.lineTo(z0 + 4, xIn)
  shape.lineTo(z0 + 4, xOut + r)
  shape.quadraticCurveTo(z0, xOut, z0 + r, xOut)
  let zz = zStart
  const fanCenters: number[] = []
  for (const mm of fansMm) {
    fanCenters.push(zz + mm / 2)
    zz += mm + 4
  }
  // 판 좌표 (u=z, v=x, 두께) → 장면 (z, x, 위) — 오른손 좌표계 그대로인 기저. 판은 y 를 향한다
  const toPlate = new THREE.Matrix4().makeBasis(new THREE.Vector3(0, 0, 1), new THREE.Vector3(1, 0, 0), new THREE.Vector3(0, 1, 0))
  const addPlate = (sh: THREE.Shape) => {
    const m = new THREE.Mesh(new THREE.ExtrudeGeometry(sh, { depth: 3, bevelEnabled: true, bevelThickness: 1.2, bevelSize: 1.2, bevelSegments: 2, curveSegments: 48 }), shroudMat)
    m.geometry.applyMatrix4(toPlate)
    m.position.set(0, -(y0 + T - 0.5), 0)
    m.castShadow = true
    g.add(m)
  }
  const circle = (c: number, rr: number) => {
    const h = new THREE.Path()
    h.absarc(c, xc, rr, 0, Math.PI * 2, true)
    return h
  }
  if (inp.shape?.shroud === 'open') {
    // 테만 남은 쉬라우드 — 팬마다 둥근 구멍 테(팬보다 6mm 크다) + 카드 바깥 테. 테 사이 틈으로 방열 핀이 보인다(XFX Swift 같은 설계)
    const rim = 5
    const inner = new THREE.Path()
    inner.moveTo(z0 + rim + r, xOut + rim)
    inner.lineTo(z1 - rim - r, xOut + rim)
    inner.quadraticCurveTo(z1 - rim, xOut + rim, z1 - rim, xOut + rim + r)
    inner.lineTo(z1 - rim, xIn - rim - r)
    inner.quadraticCurveTo(z1 - rim, xIn - rim, z1 - rim - r, xIn - rim)
    inner.lineTo(z0 + rim + r, xIn - rim)
    inner.quadraticCurveTo(z0 + rim, xIn - rim, z0 + rim, xIn - rim - r)
    inner.lineTo(z0 + rim, xOut + rim + r)
    inner.quadraticCurveTo(z0 + rim, xOut + rim, z0 + rim + r, xOut + rim)
    shape.holes.push(inner)
    addPlate(shape)
    fansMm.forEach((mm, i) => {
      const ring = new THREE.Shape()
      ring.absarc(fanCenters[i], xc, Math.min(mm / 2 + 6, Hc / 2 - 1), 0, Math.PI * 2, false)
      ring.holes.push(circle(fanCenters[i], mm / 2 - 1))
      addPlate(ring)
    })
  } else {
    fansMm.forEach((mm, i) => shape.holes.push(circle(fanCenters[i], mm / 2 - 1)))
    addPlate(shape)
  }
  fansMm.forEach((mm, i) => {
    const fnn = fan(mats, mm - 4, 13, { blades: inp.shape?.fan_blades ?? 11, light: inp.shape?.fan_light, frameless: true })
    fnn.group.rotation.x = Math.PI / 2
    fnn.group.position.copy(P(xc, y0 + T - 10, fanCenters[i]))
    g.add(fnn.group)
    rotors.push(...fnn.rotors)
  })
  // 쉬라우드 옆 테(바깥·안) + 끝 마개
  // 바깥 테는 아래쪽 절반만 — 위쪽으로 방열 핀이 드러난다(사진)
  box(g, shroudMat, 3, (T - 6) * 0.45, L - 6, xOut + 1.5, y0 + T - 3 - ((T - 6) * 0.45) / 2, zc)
  box(g, accentMat, 0.6, 3, L * 0.3, xOut - 0.2, y0 + T - 12, zc + L * 0.25)
  box(g, shroudMat, Hc - 4, T - 4, 3, xc, y0 + 2 + (T - 4) / 2, z1 - 1.5)
  // 발광 판(모양 사양 light) — 옆 모서리 띠 / 팬을 감싼 앞면 고리. 색은 accent, 스스로 빛난다
  const glow = inp.shape?.light
  if (glow) {
    const lightMat = new THREE.MeshBasicMaterial({ color: inp.shape?.accent ?? '#9fd0ff', toneMapped: false, name: 'light' })
    if (glow === 'side' || glow === 'both') box(g, lightMat, 1.2, 4, L * 0.8, xOut - 0.6, y0 + T * 0.55, zc)
    if (glow === 'front' || glow === 'both')
      fansMm.forEach((mm, i) => {
        const ring = new THREE.Mesh(new THREE.TorusGeometry(mm / 2 + 2, 1.6, 8, 64), lightMat)
        ring.rotation.x = Math.PI / 2
        ring.position.copy(P(xc, y0 + T + 0.5, fanCenters[i]))
        g.add(ring)
      })
  }
  // 브래킷 — 뒤판 슬롯 자리(슬롯 수만큼 아래로), 영상 단자 구멍
  const slotsH = Math.ceil(inp.slots) * 20.32
  box(g, mats.slotMetal, 120, slotsH - 2, 1, xIn - 60, y0 - 2 + slotsH / 2, z0 - 1)
  for (let i = 0; i < 4; i++) box(g, mats.chip, 14, 7, 1.6, xIn - 18 - i * 22, y0 + 8, z0 - 1.4)
  // 보조 전원 — 바깥 모서리(유리 쪽)를 본다
  const power: THREE.Vector3[] = []
  const pw = inp.power.type === '12v-2x6' ? 19 : 21
  for (let i = 0; i < inp.power.n; i++) {
    const z = z0 + L * inp.power.at + i * (pw + 3) - ((inp.power.n - 1) * (pw + 3)) / 2
    box(g, mats.slot, 9, 8, pw, xOut + 3, y0 + 5, Math.min(z, z1 - pw))
    power.push(P(xOut - 1.5, y0 + 5, Math.min(z, z1 - pw)))
  }
  // 넘침 — 케이스 한도를 넘은 길이를 빨간 반투명 조각으로 덮는다
  if (limit != null && L > limit) {
    const over = new THREE.Mesh(
      new THREE.BoxGeometry(Hc + 6, T + 6, L - limit),
      new THREE.MeshStandardMaterial({ color: '#f45757', transparent: true, opacity: 0.55, depthWrite: false }),
    )
    over.position.copy(P(xc, y0 + T / 2, z0 + limit + (L - limit) / 2))
    over.userData.overlay = true
    g.add(over)
  }
  return { group: g, rotors, power }
}

// ── 저장장치 ────────────────────────────────────────────────────────

export function buildM2(f: Frame, mats: Materials, below = false): Built {
  const g = new THREE.Group()
  // 보드의 첫 M.2 방열판 밑 — 방열판이 x16 아래면 SSD 도 아래다(보드 모양 사양 m2_position)
  const y = below ? f.slotY + 24 : f.slotY - 24
  box(g, mats.pcb, 0.8, 22, 80, f.face - 1.3, y, f.boardRear + 44 + 50)
  box(g, mats.chip, 1.2, 14, 20, f.face - 2.2, y, f.boardRear + 44 + 30)
  return { group: g, rotors: [] }
}

export function buildSata25(f: Frame, mats: Materials): Built & { port: THREE.Vector3 } {
  const g = new THREE.Group()
  const x = f.face - 70, y = f.shroudTop - 4, z = f.D / 2 - 90
  box(g, mats.aluDark, 70, 7, 100, x, y, z)
  box(g, mats.label, 40, 0.3, 50, x, y - 3.6, z)
  return { group: g, rotors: [], port: P(x + 30, y, z - 50) }
}

/** i 번째 3.5인치 디스크 — 자리·눕힘은 hddSpot(타워·NAS 는 쌓기, 랙은 앞판을 따라 한 줄). 상표 면은 얇은 축의 바깥(유리·뚜껑 쪽) */
export function buildHdd(f: Frame, mats: Materials, i = 0): Built & { port: THREE.Vector3 } {
  const g = new THREE.Group()
  const { x, y, z, w, h, d } = hddSpot(f, i)
  box(g, mats.hdd, w, h, d, x, y, z)
  if (h <= w) {
    box(g, mats.label, 70, 0.3, 90, x, y - h / 2 - 0.2, z + 10)
    box(g, mats.pcbGreen, 90, 1, 100, x, y + h / 2 + 0.5, z)
  } else {
    box(g, mats.label, 0.3, 70, 90, x - w / 2 - 0.2, y, z + 10)
    box(g, mats.pcbGreen, 1, 90, 100, x + w / 2 + 0.5, y, z)
  }
  return { group: g, rotors: [], port: P(x, y, z - d / 2) }
}

/**
 * NAS 함 — 앞에서 꽂는 디스크 트레이가 베이 수만큼 보이는 작은 상자(Jonsbo N2·Fractal Node 804 같은 꼴).
 * 트레이 자리는 디스크와 같은 hddSpot 이라 꽂힌 디스크 바로 앞에 트레이 얼굴이 온다. 꽂힌 칸은 초록 LED, 빈 칸은 꺼진 LED.
 * 유리 쪽(-x)은 안이 보이게 유리로, 나머지 면은 철판.
 */
export function buildNas(f: Frame, mats: Materials, inp: { bays: number; filled: number }): Built {
  const g = new THREE.Group()
  const { W, H, D } = f
  const t = 1.5
  box(g, mats.steel, t, H, D, W / 2 - t / 2, 0, 0)
  for (const sy of [-1, 1]) box(g, mats.steel, W, t, D, 0, (sy * (H - t)) / 2, 0)
  box(g, mats.steelIn, W, H, t, 0, 0, -D / 2 + t / 2)
  box(g, mats.glass, 4, H - 4, D - 4, -W / 2 + 2, 0, 0)
  box(g, mats.steel, W, H, 2, 0, 0, D / 2 - 1)
  const ledOn = new THREE.MeshStandardMaterial({ color: '#36d27a', emissive: '#36d27a', emissiveIntensity: 1.2, name: 'ledOn' })
  for (let i = 0; i < inp.bays; i++) {
    const s = hddSpot(f, i)
    const z = D / 2 + 1.5
    box(g, mats.plasticHi, s.w + 6, s.h + 2, 3, s.x, s.y, z)
    box(g, mats.aluDark, s.w * 0.55, 4, 4, s.x - 6, s.y, z + 3)
    box(g, i < inp.filled ? ledOn : mats.plastic, 4, 3, 1.5, s.x + s.w / 2 - 6, s.y, z + 2)
  }
  for (const sx of [-1, 1]) for (const sz of [-1, 1]) box(g, mats.rubber, 22, 8, 22, (sx * (W - 40)) / 2, H / 2 + 4, (sz * (D - 50)) / 2)
  return { group: g, rotors: [] }
}

/**
 * 랙 섀시 — 세운 타워 좌표로 깎고 world 가 통째로 -90° 돌려 눕힌다. +x = 바닥판(보드가 앉는다), -x = 위(뚜껑을 연 채로
 * 안을 보여 준다), ±y = 옆판, -z = 뒤판, +z = 앞(위아래 테두리 + 19인치 랙 귀·손잡이). 귀 폭은 EIA-310 의 482.6mm 에 맞춘다.
 */
export function buildRack(f: Frame, mats: Materials): Built {
  const g = new THREE.Group()
  const { W, H, D } = f
  const t = 1.5
  box(g, mats.steel, t, H, D, W / 2 - t / 2, 0, 0)
  for (const sy of [-1, 1]) box(g, mats.steel, W, t, D, 0, (sy * (H - t)) / 2, 0)
  box(g, mats.steelIn, W, H, t, 0, 0, -D / 2 + t / 2)
  // 앞 — 디스크 베이가 보이게 위·아래 테두리만, 귀는 몸통 밖으로 (482.6 - 430) / 2 ≈ 26mm
  const ear = (482.6 - H) / 2
  for (const sx of [-1, 1]) box(g, mats.steel, 6, H, 3, (sx * (W - 6)) / 2, 0, D / 2 - 1.5)
  for (const sy of [-1, 1]) {
    box(g, mats.steel, W, ear, 3, 0, sy * (H / 2 + ear / 2), D / 2 - 1.5)
    box(g, mats.accent, Math.min(W * 0.6, 70), 8, 22, 0, sy * (H / 2 + ear / 2), D / 2 + 11)
  }
  return { group: g, rotors: [] }
}

// ── 파워 ────────────────────────────────────────────────────────────

export interface PsuPorts {
  /** 파워 앞면(안쪽) 단자 — 24핀·CPU·PCIe·SATA 차례 */
  atx24: THREE.Vector3
  eps: THREE.Vector3
  pcie: THREE.Vector3[]
  sata: THREE.Vector3
  modular: boolean
}

export function buildPsu(f: Frame, mats: Materials, inp: { length: number; fanMm: number; shape: PsuShape | null; modular: string | null }): Built & { ports: PsuPorts } {
  const g = new THREE.Group()
  const W = 150, H = 86, L = inp.length
  const x = f.W / 2 - 22 - W / 2, y = f.H / 2 - 14 - H / 2, z0 = -f.D / 2 + 12, z = z0 + L / 2
  box(g, mats.steel, W, H, L, x, y, z)
  // 팬 — 아래(바닥 흡기)를 본다. 격자만 보이게
  const grill = new THREE.Mesh(new THREE.CircleGeometry(inp.fanMm / 2 - 2, 48), meshPanel('#0d0e10', inp.fanMm, inp.fanMm))
  grill.rotation.x = Math.PI / 2
  grill.position.copy(P(x, y + H / 2 + 0.6, z))
  g.add(grill)
  // 뒤(케이스 뒤판 구멍): 벌집 + 전원 단자 + 스위치
  const hc = new THREE.Mesh(new THREE.PlaneGeometry(W - 60, H - 16), meshPanel('#0d0e10', W - 60, H - 16))
  hc.rotation.y = Math.PI
  hc.position.copy(P(x - 25, y, z0 - 0.6))
  g.add(hc)
  box(g, mats.plastic, 30, 24, 3, x + 48, y - 10, z0 - 1)
  box(g, mats.plasticHi, 12, 14, 3, x + 48, y + 18, z0 - 1)
  // 옆 이름판(유리 쪽에서 보인다 — 덮개가 없을 때)
  box(g, mats.plasticHi, 0.6, 50, L * 0.6, x - W / 2 - 0.3, y, z)
  // 앞면 단자
  const mod = inp.shape?.modular ?? (inp.modular?.includes('풀') ? 'full' : inp.modular?.includes('세미') ? 'semi' : inp.modular?.includes('논') ? 'none' : 'full')
  const zf = z0 + L
  const ports: PsuPorts = {
    atx24: P(x + 40, y - 10, zf),
    eps: P(x + 5, y - 22, zf),
    pcie: [P(x - 25, y - 22, zf), P(x - 25, y - 6, zf), P(x - 50, y - 22, zf)],
    sata: P(x - 50, y + 12, zf),
    modular: mod !== 'none',
  }
  if (mod === 'none') {
    cyl(g, mats.rubber, 14, 3, 'z', x, y - 10, zf + 1.5, 24)
    for (const k of ['atx24', 'eps', 'sata'] as const) ports[k] = P(x, y - 10, zf)
    ports.pcie = ports.pcie.map(() => P(x, y - 10, zf))
  } else {
    box(g, mats.plastic, W - 20, H - 20, 1.5, x, y, zf + 0.8)
    for (let i = 0; i < 8; i++) box(g, mats.connector, 18, 9, 3, x - 55 + (i % 4) * 30, y - 22 + Math.floor(i / 4) * 16, zf + 2)
  }
  return { group: g, rotors: [], ports }
}
