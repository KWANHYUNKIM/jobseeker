import * as THREE from 'three'
import { dimsOf, type Frame, type Scene } from '../assembly'
import type { Category } from '../hardware'
import type { BoardShape, MarkWhere, ShapeSpec } from '../shapes'
import { P } from './parts'

// 제품에 찍힌 글자(상표·제품명) — 'XFX'·'RADEON'·'TUF GAMING'·'DEEPCOOL' 처럼 그 제품이 무엇인지 알아보게 하는 표시.
//
// 로고 그림은 옮기지 않는다(상표 도안·저작물). 글자만 우리 글꼴(굵은 산세리프)로 캔버스에 써서 판에 붙인다 — 어떤 제품인지
// 가리키는 표시이고, 진짜 로고는 옆의 공식 사진(원본 주소에서 불러온다)에서 본다.
//
// 자리와 글자는 모양 사양 marks(공식 사진에서 읽은 것)가 원본이다. 없으면 그 분류에서 흔한 자리에 브랜드 이름만 둔다
// (그래픽카드 바깥 모서리·쿨러 윗덮개·보드 I/O 덮개·파워 옆면·케이스 앞판 아래) — hw-3d 레인이 사진을 보고 바꿔 간다.

type Face = '-x' | '+x' | 'up' | 'down' | '+z' | '-z'

/** 글자 판 하나 — 가로 w(mm) 세로 h(mm) 안에 글자를 꽉 차게. vertical 이면 판 안에서 90° 돌려 세로로 읽는다 */
function textPlane(text: string, w: number, h: number, color: string, vertical = false): THREE.Mesh {
  const W = vertical ? h : w, H = vertical ? w : h // 글자 줄 방향의 길이·두께
  const c = document.createElement('canvas')
  const px = 8 // mm 당 픽셀
  c.width = Math.max(64, Math.round(W * px))
  c.height = Math.max(16, Math.round(H * px))
  const g = c.getContext('2d')!
  let size = c.height * 0.8
  g.font = `800 ${size}px "Pretendard", "Noto Sans KR", Arial, sans-serif`
  const tw = g.measureText(text).width
  if (tw > c.width * 0.94) {
    size *= (c.width * 0.94) / tw
    g.font = `800 ${size}px "Pretendard", "Noto Sans KR", Arial, sans-serif`
  }
  g.fillStyle = color
  g.textAlign = 'center'
  g.textBaseline = 'middle'
  g.fillText(text, c.width / 2, c.height / 2)
  const tex = new THREE.CanvasTexture(c)
  tex.colorSpace = THREE.SRGBColorSpace
  tex.anisotropy = 4
  const geo = new THREE.PlaneGeometry(W, H)
  if (vertical) geo.rotateZ(Math.PI / 2)
  const m = new THREE.Mesh(
    geo,
    new THREE.MeshStandardMaterial({ map: tex, transparent: true, depthWrite: false, roughness: 0.5, metalness: 0.1, polygonOffset: true, polygonOffsetFactor: -2, name: 'mark-text' }),
  )
  m.renderOrder = 5
  return m
}

/**
 * 빛나는 글자(로고 불빛, marks glow) — 스스로 빛나고 톤매핑을 더하지 않아 RGB 모드의 번짐(bloom)을 받는다.
 * 재질 이름은 'mark-text' 그대로 — 'light' 로 바꾸면 블렌더 렌더가 글자 모양이 아닌 판 전체를 빛나게 한다
 */
function glowify(m: THREE.Mesh) {
  const old = m.material as THREE.MeshStandardMaterial
  m.material = new THREE.MeshBasicMaterial({ map: old.map, transparent: true, depthWrite: false, toneMapped: false, polygonOffset: true, polygonOffsetFactor: -2, name: 'mark-text' })
  old.dispose()
}

/** 판을 장면 좌표(mm)의 한 점에, 그 면이 바라보는 쪽으로 */
function put(parent: THREE.Object3D, m: THREE.Mesh, x: number, y: number, z: number, face: Face) {
  if (face === '-x') m.rotation.y = -Math.PI / 2 // 유리 쪽에서 읽으면 뒤→앞으로 읽힌다
  if (face === '+x') m.rotation.y = Math.PI / 2
  if (face === 'up') m.rotation.x = -Math.PI / 2
  if (face === 'down') m.rotation.x = Math.PI / 2
  if (face === '-z') m.rotation.y = Math.PI
  m.position.copy(P(x, y, z))
  parent.add(m)
}

const DEFAULT_WHERE: Partial<Record<Category, MarkWhere>> = { gpu: 'edge', cooler: 'cover', mainboard: 'io', psu: 'side', case: 'front' }

/**
 * 분류 하나의 글자들을 그 부품 그룹에 붙인다. 위치는 parts.ts 의 깎는 식과 같은 기준선(Frame)·치수에서 다시 잰다.
 * 모양 사양에 marks 가 없으면 대표 제품의 브랜드 이름 하나를 흔한 자리에.
 */
export function addMarks(group: THREE.Object3D, cat: Category, scene: Scene, shape: ShapeSpec | null) {
  if (typeof document === 'undefined') return
  const slot = scene.slots[cat]
  if (!slot) return
  const f: Frame = scene.frame
  const brand = slot.model?.brand
  const marks = shape?.marks?.length ? shape.marks : brand && DEFAULT_WHERE[cat] ? [{ text: brand.toUpperCase(), where: DEFAULT_WHERE[cat]! }] : []
  const byWhere = new Map<MarkWhere, { text: string; color?: string; glow?: boolean }[]>()
  for (const mk of marks) byWhere.set(mk.where, [...(byWhere.get(mk.where) ?? []), mk])
  const ink = (c?: string) => c ?? '#e9eaec'

  for (const [where, list] of byWhere) {
    list.forEach((mk, i) => {
      const n = list.length
      const before = group.children.length
      if (cat === 'gpu') {
        const d = dimsOf('gpu', slot.part, slot.model)!
        const L = d.a, Hc = d.b, T = d.c!
        const xOut = f.face - 6 - Hc
        if (where === 'edge') {
          // 바깥 모서리 — 여럿이면 길이를 나눠 늘어놓는다
          const w = Math.min(L * 0.32, 95), z = f.gpuRear + L * ((i + 1) / (n + 1))
          put(group, textPlane(mk.text, w, Math.min(T * 0.2, 12), ink(mk.color)), xOut - 0.5, f.slotY + T * 0.32, z, '-x')
        } else if (where === 'backplate') {
          const z = f.gpuRear + L * ((i + 1) / (n + 1))
          put(group, textPlane(mk.text, Math.min(L * 0.3, 90), 12, ink(mk.color)), f.face - 6 - Hc / 2, f.slotY - 4.3, z, 'up')
        }
      } else if (cat === 'cooler') {
        if (slot.part.specs.radiator_mm) {
          // 수랭 — 펌프 머리 뚜껑
          put(group, textPlane(mk.text, 40, 9, ink(mk.color)), f.face - 8.2 - 44.8, f.cpuY + i * 11, f.cpuZ, '-x')
        } else {
          const d = dimsOf('cooler', slot.part, slot.model)!
          const top = f.face - 8.2 - d.b + 4 - 3.3
          const depth = d.c ?? 75
          put(group, textPlane(mk.text, Math.min(depth * 0.85, 70), 9, ink(mk.color)), top, f.cpuY + (i - (n - 1) / 2) * 14, f.cpuZ - 12.5, '-x')
        }
      } else if (cat === 'mainboard') {
        const tall = (shape as BoardShape | null)?.io_cover === 'tall'
        if (where === 'io') {
          const h = tall ? f.slotY - 10 - f.boardTop : 150
          put(group, textPlane(mk.text, h * 0.62, 11, ink(mk.color), true), f.face - (tall ? 38.7 : 34.6), f.boardTop + h * 0.5, f.boardRear + 12 + i * 13, '-x')
        } else if (where === 'chipset') {
          put(group, textPlane(mk.text, 42, 8, ink(mk.color)), f.face - 10.6, f.slotY + 60 + i * 10, f.boardRear + f.boardD - 46, '-x')
        }
      } else if (cat === 'psu') {
        const L = dimsOf('psu', slot.part, slot.model)!.b
        put(group, textPlane(mk.text, Math.min(L * 0.5, 80), 12, ink(mk.color)), f.W / 2 - 22 - 150 - 0.7, f.H / 2 - 14 - 43 + i * 14, -f.D / 2 + 12 + L / 2, '-x')
      } else if (cat === 'ram') {
        put(group, textPlane(mk.text, 90, 7, ink(mk.color), true), f.face - 30, f.cpuY + 4, f.cpuZ + 52 + 3 * 9.5 + 2.4, '+z')
      } else if (cat === 'case') {
        if (where === 'front') put(group, textPlane(mk.text, f.W * 0.45, 9, ink(mk.color)), 0, f.H / 2 - 22 - i * 12, f.D / 2 + 0.8, '+z')
        else if (where === 'shroud') put(group, textPlane(mk.text, 90, 12, ink(mk.color)), -f.W / 2 - 0.2, (f.shroudTop + f.H / 2) / 2, f.D * 0.15 + i * 100, '-x')
      }
      if (mk.glow) for (const o of group.children.slice(before)) glowify(o as THREE.Mesh)
    })
  }
}
