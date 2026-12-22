import * as THREE from 'three'
import { dimsOf, gpuSlotsOf, type Scene, type Tone } from '../assembly'
import type { Category } from '../hardware'
import type { CaseShape, CoolerShape, GpuShape, PsuShape, RamShape, BoardShape, ShapeSpec } from '../shapes'
import { makeMaterials, tint, worldUV } from './materials'
import { buildAio, buildAirCooler, buildBoard, buildCase, buildCpu, buildGpu, buildHdd, buildM2, buildNas, buildPsu, buildRack, buildRam, buildSata25, P, type CaseFanSpec } from './parts'
import { buildCables, trayStraps, type CableMode, type CablePorts } from './cables'
import { addMarks } from './marks'
import { nameMeshes } from './baked'

// 장면(sceneOf 의 배치·치수) + 제품 사양(models) + 모양 사양(shapes) → three 장면 하나.
// 부품마다 그룹을 하나씩 두고 userData.cat 을 달아 누르면 그 분류가 잡힌다.

export interface World {
  root: THREE.Group
  rotors: THREE.Object3D[]
  dispose: () => void
}

// 고른 부품은 칠하지 않는다 — 검은 부품은 옅은 칠도 붉게 보여 실제 색이 가려진다(2·3차 비교). 이름표와 카메라가 가리킨다.
// '보는 중'(초록)·'호환 불가'(빨강)는 뜻이 있는 색이라 남긴다.
const TONE_TINT: Partial<Record<Tone, [string, number]>> = {
  preview: ['#1e8a3c', 0.1],
  bad: ['#f45757', 0.4],
}

const num = (v: unknown) => {
  const n = Number(v)
  return Number.isFinite(n) && n > 0 ? n : null
}
/** '4 · DDR5 최대 256GB' · '4개' 처럼 숫자로 시작하는 글 → 4 */
const lead = (v: unknown) => {
  const m = String(v ?? '').match(/^\s*(\d+(?:\.\d+)?)/)
  return m ? Number(m[1]) : null
}

/** '16핀 x1' · '8핀 x2' · '12V-2x6' → 커넥터 종류·개수 */
function parsePower(s: unknown, tdp: number): NonNullable<GpuShape['power']> {
  const t = String(s ?? '')
  const n = Number(t.match(/x\s*(\d)/i)?.[1] ?? 1)
  if (/16|12v-2x6|12vhpwr/i.test(t)) return { type: '12v-2x6', n, at: 0.62 }
  if (/8/.test(t)) return { type: '8pin', n, at: 0.9 }
  if (/6/.test(t)) return { type: '6pin', n, at: 0.9 }
  return tdp >= 250 ? { type: '12v-2x6', n: 1, at: 0.62 } : { type: '8pin', n: tdp > 180 ? 2 : 1, at: 0.9 }
}

export function buildWorld(scene: Scene, shapes: Partial<Record<Category, ShapeSpec | null>>, cables: CableMode): World {
  const f = scene.frame
  const s = scene.slots
  const caseShape = (shapes.case as CaseShape | null) ?? null
  const mats = makeMaterials(caseShape?.color ?? '#1b1d20', caseShape?.accent ?? '#3b3e44')
  const root = new THREE.Group()
  const rotors: THREE.Object3D[] = []
  const toneOf = (c: Category): Tone | undefined => scene.boxes.find((b) => b.cat === c && b.kind !== 'limit' && b.kind !== 'over')?.tone
  /** marks — 제품 글자는 frame 기준 자리에 찍힌다. 같은 부품의 둘째부터(옮겨 깎은 것)는 찍지 않는다 */
  const add = (cat: Category, built: { group: THREE.Group; rotors: THREE.Object3D[] }, marks = true) => {
    built.group.userData.cat = cat
    if (marks) addMarks(built.group, cat, scene, shapes[cat] ?? null) // 제품에 찍힌 글자(상표·제품명)
    nameMeshes(built.group, cat)
    const t = TONE_TINT[toneOf(cat) ?? 'part']
    if (t) tint(built.group, t[0], t[1])
    root.add(built.group)
    rotors.push(...built.rotors)
  }

  // 케이스
  const csModel = s.case?.model ?? null
  const fans = (Array.isArray(csModel?.specs.fans_included) ? (csModel!.specs.fans_included as unknown as CaseFanSpec[]) : []).map((x) => ({ ...x, mm: Number(x.mm) || 120 }))
  if (f.layout === 'rack') add('case', buildRack(f, mats), false)
  else if (f.layout === 'nas') add('case', buildNas(f, mats, { bays: Number(s.case?.part.specs.drive_bays_35 ?? 0), filled: s.hdd ? scene.qty.hdd : 0 }), false)
  else add('case', buildCase(f, mats, { fans, intake: (csModel?.specs.intake_panel as string | null) ?? null, shape: caseShape, hdd: !!s.hdd }))

  const ports: CablePorts = { gpu: [] }
  const socket = String(s.cpu?.part.specs.socket ?? s.mainboard?.part.specs.socket ?? 'AM5')
  const dimms = lead(s.mainboard?.model?.specs.dimm_slots) ?? lead(s.mainboard?.part.specs.dimm_slots) ?? (f.form === 'Mini-ITX' ? 2 : 4)

  if (s.mainboard) {
    const b = buildBoard(f, mats, { dimms, socket, shape: (shapes.mainboard as BoardShape | null) ?? null })
    add('mainboard', b)
    ports.board24 = b.ports.atx24
    ports.eps = b.ports.eps
    ports.eps2 = b.ports.eps2
    ports.front = b.ports.front
  }
  if (s.cpu) add('cpu', buildCpu(f, mats, socket))
  if (s.cooler) {
    const cp = s.cooler.part
    const sh = (shapes.cooler as CoolerShape | null) ?? null
    if (cp.specs.radiator_mm) add('cooler', buildAio(f, mats, { radiator: Number(cp.specs.radiator_mm), shape: sh }))
    else {
      const d = dimsOf('cooler', cp, s.cooler.model)!
      add(
        'cooler',
        buildAirCooler(f, mats, {
          height: d.b,
          depth: num(s.cooler.model?.specs.depth_mm) ?? undefined,
          heatpipes: lead(s.cooler.model?.specs.heatpipes) ?? undefined,
          dual: /dual|듀얼/i.test(cp.id + cp.name),
          shape: sh,
          fanMm: num(s.cooler.model?.specs.fan_mm) ?? undefined,
        }),
      )
    }
  }
  if (s.ram) add('ram', buildRam(f, mats, { dimms, shape: (shapes.ram as RamShape | null) ?? null }))

  if (s.gpu) {
    const gp = s.gpu.part
    const gm = s.gpu.model
    const sh = (shapes.gpu as GpuShape | null) ?? null
    const d = dimsOf('gpu', gp, gm)!
    const L = d.a, Hc = d.b, T = d.c!
    const n = sh?.fans?.length ?? sh?.fan_count ?? num(gm?.specs.fans) ?? (L >= 285 ? 3 : L >= 200 ? 2 : 1)
    const each = Math.min(Hc - 14, (L * 0.86 - (n - 1) * 4) / n)
    const over = scene.boxes.find((b) => b.kind === 'over')
    const limit = over ? over.z - over.d / 2 - f.gpuRear : null
    const slots = gpuSlotsOf(T, sh?.slots ?? num(gm?.specs.slots))
    // 여러 장(AI PC) — 같은 카드를 한 장이 차지하는 슬롯 칸만큼 아래로 옮겨 깎는다(sceneOf 의 상자와 같은 간격)
    for (let i = 0; i < scene.qty.gpu; i++) {
      const dy = i * slots * 20.32
      const g = buildGpu(
        { ...f, slotY: f.slotY + dy },
        mats,
        {
          length: L,
          height: Hc,
          thickness: T,
          fans: sh?.fans ?? Array.from({ length: n }, () => Math.round(each)),
          slots,
          backplate: sh?.backplate ?? (gm?.specs.backplate !== false),
          power: sh?.power ?? parsePower(gm?.specs.power_connector, Number(gp.specs.tdp_w) || 200),
          flowThrough: sh?.flow_through ?? false,
          shape: sh,
        },
        limit,
      )
      g.group.userData.dy = dy // 정밀 모델(applyHandmade)이 같은 만큼 옮겨 끼운다
      add('gpu', g, i === 0)
      ports.gpu.push(...g.power)
    }
  }
  if (s.ssd) {
    const d = dimsOf('ssd', s.ssd.part, null)!
    if (d.c) {
      const b = buildSata25(f, mats)
      add('ssd', b)
      ports.sata = b.port
    } else add('ssd', buildM2(f, mats, (shapes.mainboard as BoardShape | null)?.m2_position === 'below'))
  }
  if (s.hdd) {
    for (let i = 0; i < scene.qty.hdd; i++) {
      const b = buildHdd(f, mats, i)
      add('hdd', b, i === 0 && f.layout === 'tower')
      ports.sata = ports.sata ?? b.port
    }
  }
  if (s.psu) {
    const d = dimsOf('psu', s.psu.part, s.psu.model)!
    const b = buildPsu(f, mats, {
      length: d.b,
      fanMm: num(s.psu.model?.specs.fan_mm) ?? 120,
      shape: (shapes.psu as PsuShape | null) ?? null,
      modular: (s.psu.model?.specs.modular as string | null) ?? null,
    })
    add('psu', b)
    ports.psu = b.ports
  }

  // 선
  const seed = [...Object.values(s).map((x) => x?.part.id ?? '')].join('|').split('').reduce((a, ch) => (a * 31 + ch.charCodeAt(0)) >>> 0, 7)
  const cab = buildCables(f, mats, ports, cables, seed)
  cab.userData.cat = 'psu'
  cab.userData.cables = true
  root.add(cab)
  if (cables === 'tidy') root.add(trayStraps(f, mats))

  // 빈 칸 — 빨간 점선 상자 / 한도 면
  for (const b of scene.boxes) {
    if (b.tone !== 'ghost' && b.kind !== 'limit') continue
    if (b.kind === 'limit') {
      const plane = new THREE.Mesh(
        new THREE.PlaneGeometry(b.w, b.h),
        new THREE.MeshBasicMaterial({ color: '#f45757', transparent: true, opacity: 0.25, side: THREE.DoubleSide, depthWrite: false }),
      )
      plane.position.copy(P(b.x, b.y, b.z))
      root.add(plane)
      continue
    }
    const geo = new THREE.BoxGeometry(b.w, b.h, b.d)
    const grp = new THREE.Group()
    const fill = new THREE.Mesh(geo, new THREE.MeshBasicMaterial({ color: '#f45757', transparent: true, opacity: 0.07, depthWrite: false }))
    const line = new THREE.LineSegments(new THREE.EdgesGeometry(geo), new THREE.LineDashedMaterial({ color: '#f45757', dashSize: 6, gapSize: 4 }))
    line.computeLineDistances()
    grp.add(fill, line)
    grp.position.copy(P(b.x, b.y, b.z))
    grp.userData.cat = b.cat
    root.add(grp)
  }
  worldUV(root)
  // 랙 — 세운 타워 좌표로 깎은 것을 눕힌다: 보드 받침(+x)이 바닥, 유리 쪽(-x)이 위가 된다
  if (f.layout === 'rack') root.rotation.z = -Math.PI / 2

  return {
    root,
    rotors,
    dispose: () => {
      root.traverse((o) => {
        const m = o as THREE.Mesh
        if (m.geometry) m.geometry.dispose()
        const mm = m.material as THREE.Material | THREE.Material[] | undefined
        if (Array.isArray(mm)) mm.forEach((x) => x.dispose())
        else mm?.dispose()
      })
    },
  }
}

/**
 * 부품 하나만 — 부품 칸의 '3D' 보기(공식 사진과 나란히). 같은 조립 장면을 깎은 뒤 그 분류의 그룹만 떼어 가운데로 옮긴다.
 * 그래서 크기·모양·부착 자리가 조립 화면의 것과 똑같다(따로 깎으면 둘이 어긋날 수 있다).
 */
export function buildPart(scene: Scene, shapes: Partial<Record<Category, ShapeSpec | null>>, cat: Category): World | null {
  // 사진과 견주는 보기 — 고른 부품 칠·넘침 조각 없이 제 색 그대로
  const plain: Scene = { ...scene, boxes: scene.boxes.filter((b) => b.kind !== 'over' && b.kind !== 'limit').map((b) => ({ ...b, tone: b.tone === 'ghost' ? b.tone : 'part' })) }
  const whole = buildWorld(plain, shapes, 'tidy')
  const keep = whole.root.children.filter((o) => o.userData.cat === cat && !o.userData.cables)
  if (!keep.length) {
    whole.dispose()
    return null
  }
  const root = new THREE.Group()
  for (const o of keep) root.add(o) // add 가 원래 부모에서 떼어 온다
  const inside = (o: THREE.Object3D) => {
    for (let p: THREE.Object3D | null = o; p; p = p.parent) if (p === root) return true
    return false
  }
  const rotors = whole.rotors.filter(inside)
  whole.dispose() // 남은 부품(케이스·선 등)만 정리된다 — 떼어 온 것은 root 아래에 있다
  const box = new THREE.Box3().setFromObject(root)
  const c = box.getCenter(new THREE.Vector3())
  const pivot = new THREE.Group()
  root.position.sub(c)
  pivot.add(root)
  return {
    root: pivot,
    rotors,
    dispose: () =>
      pivot.traverse((o) => {
        const m = o as THREE.Mesh
        if (m.geometry) m.geometry.dispose()
      }),
  }
}
