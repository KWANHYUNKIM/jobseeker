import * as THREE from 'three'
import type { Frame } from '../assembly'
import type { Materials } from './materials'
import { P, box } from './parts'

// 전원선 — 선 정리를 '했을 때'와 '안 했을 때'.
//
//   정리함   파워(덮개 안) → 보드 받침 뒤 공간(트레이와 오른쪽 판 사이 ~20mm)을 타고 올라가 → 고무 구멍(그로밋)으로
//            나와 → 단자에 꽂힌다. 선은 다발마다 빗(콤)으로 가지런히 묶는다. 앞 팬 → 뒤 팬 바람길에 선이 없다.
//   안 함    파워에서 나온 선이 덮개 앞 틈으로 나와 본체 칸을 가로질러 늘어진다(처짐). 안 쓰는 선(논모듈러) 다발이
//            덮개 위에 뭉쳐 있고, CPU 보조전원 선이 쿨러 앞을 지나간다.
//
// 선 한 가닥 = 튜브 하나(18AWG 피복 지름 ~3.2mm). 다발은 단자의 핀 배열(24핀 2×12, CPU 2×4, 12V-2x6 2×6)대로 늘어놓는다.
// 온도·소음 차이는 우리가 잰 값이 없다 — 화면은 모양만 보여 준다.

export type CableMode = 'tidy' | 'messy'

export interface CablePorts {
  board24?: THREE.Vector3
  eps?: THREE.Vector3
  eps2?: THREE.Vector3
  gpu: THREE.Vector3[]
  sata?: THREE.Vector3
  front?: THREE.Vector3
  psu?: { atx24: THREE.Vector3; eps: THREE.Vector3; pcie: THREE.Vector3[]; sata: THREE.Vector3; modular: boolean }
}

/** 결정적 난수 — 같은 조합이면 늘 같은 모양으로 늘어진다 */
function rng(seed: number) {
  let s = seed >>> 0
  return () => {
    s = (s * 1664525 + 1013904223) >>> 0
    return s / 4294967296
  }
}

interface Bundle {
  /** 장면 좌표(mm, y 아래 +) 경유점 — 단자 쪽에서 시작 */
  path: THREE.Vector3[]
  cols: number
  rows: number
  pitch: number
  /** 다발이 얼마나 풀리나(0 = 꽉 묶음, 1 = 제멋대로) */
  loose: number
  color?: 'yellow'
  /** 처진 선이 얹히는 바닥(파워 덮개 윗면, 장면 y) — 이 z 보다 뒤(덮개 앞 틈 전)에서만 막는다 */
  floor?: { y: number; zMax: number }
}

/**
 * 처짐 — 다발 가운데선을 줄 하나로 보고 Verlet 적분으로 푼다(중력 + 마디 길이 고정 + 바닥).
 * 양 끝(단자에 꽂힌 자리)은 못 박고, 만든 사람이 정한 경유점은 약한 용수철로만 당긴다 — 대략의 길은 지키고 그 사이가 제 무게로 처진다.
 * 결정적이다(난수 없음) — 같은 조합이면 늘 같은 모양.
 */
export function drape(curve: THREE.Curve<THREE.Vector3>, anchors: THREE.Vector3[], loose: number, floor?: { y: number; zMax: number }, radius = 0): THREE.Vector3[] {
  const len = curve.getLength()
  const n = Math.max(8, Math.min(90, Math.round(len / 8)))
  const p = curve.getSpacedPoints(n)
  const prev = p.map((v) => v.clone())
  // 길이 — 풀린 다발일수록 여유가 있다(당기지 않은 선)
  const rest = (len / n) * (1 + 0.04 * loose)
  // 경유점마다 가장 가까운 마디
  const pull = anchors.map((a) => ({ a, i: p.reduce((best, v, i) => (v.distanceToSquared(a) < p[best].distanceToSquared(a) ? i : best), 0) }))
  const pin = (i: number) => i <= 1 || i >= n - 1
  const g = 0.35 // mm/단계² — 장면이 mm 라 값은 모양을 보고 맞춘 것
  const k = 0.06 * (1 - loose * 0.6)
  const fy = floor ? -floor.y + radius : null // three 좌표(y 위로 +)
  for (let step = 0; step < 160; step++) {
    for (let i = 0; i < p.length; i++) {
      if (pin(i)) continue
      const v = p[i]
      const vel = v.clone().sub(prev[i]).multiplyScalar(0.92) // 공기 저항
      prev[i].copy(v)
      v.add(vel)
      v.y -= g
    }
    for (let it = 0; it < 14; it++) {
      for (let i = 0; i < p.length - 1; i++) {
        const d = p[i + 1].clone().sub(p[i])
        const l = d.length() || 1e-6
        if (l <= rest) continue // 줄은 늘어나지 않고 줌어들기만 한다
        const c = d.multiplyScalar((l - rest) / l / 2)
        if (!pin(i)) p[i].add(c)
        if (!pin(i + 1)) p[i + 1].sub(c)
      }
      for (const { a, i } of pull) if (!pin(i)) p[i].lerp(a, k)
      if (fy !== null)
        for (let i = 0; i < p.length; i++) if (!pin(i) && p[i].z < floor!.zMax && p[i].y < fy) p[i].y = fy
    }
  }
  return p
}

const toThree = (v: THREE.Vector3) => P(v.x, v.y, v.z)
/** three 좌표 → 장면 좌표 */
const S = (v: THREE.Vector3) => new THREE.Vector3(v.x, -v.y, v.z)

function wires(group: THREE.Group, mats: Materials, b: Bundle, seed: number, tidy: boolean) {
  const guide = new THREE.CatmullRomCurve3(b.path.map(toThree), false, 'centripetal', 0.5)
  // 정리한 다발은 끈으로 묶여 팽팽하다 — 길 그대로. 풀린 다발만 제 무게로 처진다
  const thick = (Math.max(b.cols, b.rows) * b.pitch) / 2
  const center = b.loose > 0 ? new THREE.CatmullRomCurve3(drape(guide, b.path.slice(1, -1).map(toThree), b.loose, b.floor, thick), false, 'centripetal', 0.5) : guide
  const len = center.getLength()
  const segs = Math.min(260, Math.max(24, Math.round(len / 5)))
  const frames = center.computeFrenetFrames(segs, false)
  const r = rng(seed)
  const n = b.cols * b.rows
  for (let i = 0; i < n; i++) {
    const cx = (i % b.cols) - (b.cols - 1) / 2
    const cy = Math.floor(i / b.cols) - (b.rows - 1) / 2
    const ph = r() * Math.PI * 2
    const amp = b.loose * (2 + r() * 6)
    const pts: THREE.Vector3[] = []
    for (let k = 0; k <= segs; k++) {
      const t = k / segs
      const p = center.getPointAt(t)
      // 단자 근처(양 끝)는 핀 배열 그대로, 가운데로 갈수록 풀린다
      const spread = 1 + b.loose * 1.8 * Math.sin(Math.PI * t)
      const wob = amp * Math.sin(Math.PI * t) * Math.sin(t * 9 + ph)
      const nrm = frames.normals[k], bin = frames.binormals[k]
      p.addScaledVector(nrm, cx * b.pitch * spread + wob * 0.6)
      p.addScaledVector(bin, cy * b.pitch * spread + wob * 0.4)
      pts.push(p)
    }
    const curve = new THREE.CatmullRomCurve3(pts)
    const mat = b.color === 'yellow' && i % 3 === 0 ? mats.wireYellow : tidy ? mats.sleeve : mats.wire
    const m = new THREE.Mesh(new THREE.TubeGeometry(curve, segs, tidy ? 1.7 : 1.55, 6, false), mat)
    m.castShadow = true
    group.add(m)
  }
  // 플러그 몸통(양 끝)
  for (const t of [0, 1]) {
    const p = center.getPointAt(t)
    const tan = center.getTangentAt(t)
    const plug = new THREE.Mesh(new THREE.BoxGeometry(b.cols * b.pitch + 3, b.rows * b.pitch + 3, 18), mats.connector)
    plug.position.copy(p).addScaledVector(tan, t === 0 ? -9 : 9)
    plug.lookAt(plug.position.clone().add(tan))
    plug.castShadow = true
    group.add(plug)
  }
  // 빗(콤) — 정리한 다발만, 40% · 70% 자리
  if (tidy && n >= 8)
    for (const t of [0.4, 0.7]) {
      const p = center.getPointAt(t)
      const tan = center.getTangentAt(t)
      const comb = new THREE.Mesh(new THREE.BoxGeometry(b.cols * b.pitch + 4, b.rows * b.pitch + 4, 6), mats.comb)
      comb.position.copy(p)
      comb.lookAt(p.clone().add(tan))
      group.add(comb)
    }
}

export function buildCables(f: Frame, mats: Materials, ports: CablePorts, mode: CableMode, seed: number): THREE.Group {
  const g = new THREE.Group()
  const tidy = mode === 'tidy'
  const behind = f.trayX + 10 // 트레이 뒤 공간
  const glass = -f.W / 2 + 34
  const gapZ = f.D / 2 - 55 // 덮개 앞 틈
  const r = rng(seed)
  const psu = ports.psu
  if (!psu) return g
  // 처진 선은 파워 덮개 윗면에 얹힌다 — 덮개 앞 틈(gapZ)으로는 내려간다
  const floor = tidy ? undefined : { y: f.shroudTop, zMax: gapZ - 12 }

  // 24핀
  if (ports.board24) {
    const c = S(ports.board24) // 단자 바깥 끝(장면)
    const zG = f.boardRear + f.boardD + 22
    const from = S(psu.atx24)
    const path = tidy
      ? [
          c,
          new THREE.Vector3(c.x - 22, c.y, c.z + 2),
          new THREE.Vector3(c.x - 26, c.y, (c.z + zG) / 2 + 6),
          new THREE.Vector3(f.trayX - 14, c.y, zG),
          new THREE.Vector3(behind, c.y + 6, zG + 4),
          new THREE.Vector3(behind, f.shroudTop + 10, zG + 8),
          new THREE.Vector3(Math.min(behind, from.x + 20), from.y, from.z + 30),
          new THREE.Vector3(from.x, from.y, from.z + 12),
          from,
        ]
      : [
          c,
          new THREE.Vector3(c.x - 40, c.y + 10, c.z + 10),
          new THREE.Vector3(glass + 20 + r() * 20, f.slotY + 90 + r() * 30, f.D / 2 - 70),
          new THREE.Vector3(glass + r() * 20, f.shroudTop - 30, gapZ + 10),
          new THREE.Vector3(glass + 40, f.shroudTop + 20, gapZ + 20),
          new THREE.Vector3(from.x, from.y, from.z + 40),
          from,
        ]
    wires(g, mats, { path, cols: 12, rows: 2, pitch: 3.6, loose: tidy ? 0 : 0.55, floor }, seed + 1, tidy)
  }

  // CPU 보조전원(8핀) — 위 그로밋. 8+8 보드는 두 줄
  for (const [k, ep] of [ports.eps, ports.eps2].entries()) {
    if (!ep) continue
    const c = S(ep)
    const yG = f.boardTop - 13
    const from = S(psu.eps)
    const path = tidy
      ? [
          c,
          new THREE.Vector3(c.x - 16, c.y - 4, c.z),
          new THREE.Vector3(c.x - 10, yG - 4, c.z - 2),
          new THREE.Vector3(f.trayX - 6, yG, c.z - 2),
          new THREE.Vector3(behind, yG + 6, c.z),
          new THREE.Vector3(behind, f.cpuY, c.z + 30),
          new THREE.Vector3(behind, f.shroudTop + 12, c.z + 60),
          new THREE.Vector3(from.x, from.y, from.z + 14),
          from,
        ]
      : [
          c,
          new THREE.Vector3(c.x - 30, c.y - 4, c.z + 6),
          new THREE.Vector3(f.face - 90 - r() * 30, f.cpuY - 20, f.cpuZ + 90),
          new THREE.Vector3(glass + r() * 15, f.slotY - 10, f.D / 2 - 80),
          new THREE.Vector3(glass + 25, f.shroudTop + 15, gapZ + 25),
          new THREE.Vector3(from.x, from.y, from.z + 40),
          from,
        ]
    wires(g, mats, { path, cols: 4, rows: 2, pitch: 3.6, loose: tidy ? 0 : 0.7, floor }, seed + 2 + k * 50, tidy)
  }

  // 그래픽카드 보조전원 — 정리하면 카드 바깥 모서리에서 곧장 내려가 덮개 그로밋으로
  ports.gpu.forEach((p, i) => {
    const c = S(p)
    const from = S(psu.pcie[i % psu.pcie.length])
    const path = tidy
      ? [
          c,
          new THREE.Vector3(c.x - 18, c.y, c.z),
          new THREE.Vector3(c.x - 22, c.y + 20, c.z),
          new THREE.Vector3(c.x - 22, f.shroudTop - 6, c.z),
          new THREE.Vector3(c.x - 10, f.shroudTop + 12, c.z - 10),
          new THREE.Vector3(from.x - 10, from.y - 10, from.z + 30),
          new THREE.Vector3(from.x, from.y, from.z + 12),
          from,
        ]
      : [
          c,
          new THREE.Vector3(c.x - 35, c.y - 15, c.z + 15),
          new THREE.Vector3(glass + r() * 10, c.y - 30, f.D / 2 - 60),
          new THREE.Vector3(glass + 10, f.shroudTop - 20, gapZ),
          new THREE.Vector3(glass + 50, f.shroudTop + 20, gapZ + 20),
          new THREE.Vector3(from.x, from.y, from.z + 40),
          from,
        ]
    wires(g, mats, { path, cols: 6, rows: 2, pitch: 3.2, loose: tidy ? 0 : 0.6, floor }, seed + 10 + i, tidy)
  })

  // SATA(2.5인치·하드) — 정리하면 덮개 안에서 끝난다
  if (ports.sata) {
    const c = S(ports.sata)
    const from = S(psu.sata)
    const path = tidy
      ? [c, new THREE.Vector3(c.x, c.y + 10, c.z - 10), new THREE.Vector3(from.x, from.y - 10, from.z + 30), from]
      : [c, new THREE.Vector3(c.x - 30, c.y - 30, c.z - 10), new THREE.Vector3(glass + 30, f.shroudTop - 15, gapZ), new THREE.Vector3(from.x, from.y, from.z + 40), from]
    wires(g, mats, { path, cols: 5, rows: 1, pitch: 3.2, loose: tidy ? 0 : 0.5, color: 'yellow', floor }, seed + 20, tidy)
  }

  // 앞판 단자(전원 버튼·USB) — 보드 아래 가장자리 → 덮개
  if (ports.front) {
    const c = S(ports.front)
    const path = tidy
      ? [c, new THREE.Vector3(c.x - 4, f.shroudTop - 2, c.z), new THREE.Vector3(c.x, f.shroudTop + 20, c.z + 10)]
      : [c, new THREE.Vector3(c.x - 30, c.y + 20, c.z + 30), new THREE.Vector3(glass + 20, f.shroudTop - 8, gapZ + 5), new THREE.Vector3(glass + 40, f.shroudTop + 20, gapZ + 20)]
    wires(g, mats, { path, cols: 5, rows: 2, pitch: 2.6, loose: tidy ? 0 : 0.9, floor }, seed + 30, tidy)
  }

  // 안 쓰는 선 다발 — 논모듈러이거나 정리를 안 했을 때 덮개 위에 뭉친다
  if (!tidy) {
    for (let k = 0; k < 2; k++) {
      const z0 = gapZ - 40 - k * 50
      const pts: THREE.Vector3[] = []
      for (let i = 0; i <= 10; i++) {
        const a = (i / 10) * Math.PI * 2.2 + k
        pts.push(new THREE.Vector3(glass + 40 + Math.cos(a) * (30 + r() * 10), f.shroudTop - 6 - Math.abs(Math.sin(a)) * 6, z0 + Math.sin(a) * (24 + r() * 8)))
      }
      pts.push(new THREE.Vector3(glass + 60, f.shroudTop + 20, gapZ + 20))
      wires(g, mats, { path: pts, cols: k ? 4 : 6, rows: 2, pitch: 3.4, loose: 0.5, color: k ? 'yellow' : undefined, floor }, seed + 40 + k, false)
    }
  }
  return g
}

/** 정리했을 때 트레이 뒤 선 묶음끈(벨크로) — 몇 개만 */
export function trayStraps(f: Frame, mats: Materials): THREE.Group {
  const g = new THREE.Group()
  for (const y of [f.boardTop + 40, f.cpuY + 60, f.slotY + 30]) box(g, mats.comb, 4, 6, 30, f.trayX + 10, y, f.boardRear + f.boardD + 26)
  return g
}
