import * as THREE from 'three'
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js'
import { DRACOLoader } from 'three/addons/loaders/DRACOLoader.js'
import { docFetch } from '../../../../api/client'
import type { Category } from '../hardware'
import type { Frame, Scene } from '../assembly'

// 구운 정밀 메시(3D.md L3) — 절차 모델(parts.ts)을 블렌더가 다시 깎은 것(모서리 깎기·부드러운 법선).
// 블렌더가 받는 입력은 이 뷰어의 절차 모델이라(export_glb.py) 제조사 사진·도면에서 온 형상이 아니다 — 공개해도 된다.
//
// 바꾸는 것은 형상(geometry)뿐이다. 위치·재질·팬 회전·이름표·누르기는 절차 모델 그대로다. 메시마다 'cat-번호' 이름이
// 같고 크기(경계 상자)가 맞을 때만 바꾼다 — 조합·치수가 달라 맞지 않는 메시는 절차 모델로 남는다(부분 대체).
//   public/hardware/meshes/index.json  { "<분류>|<부품 id>|<제품 id>": "<분류>/<부품 id>/<제품 id 또는 _>.glb" }

const bakedKey = (cat: Category, part: string, model: string | null | undefined) => `${cat}|${part}|${model ?? ''}`

export function bakedKeys(scene: Scene): Partial<Record<Category, string>> {
  return Object.fromEntries(
    (Object.entries(scene.slots) as [Category, Scene['slots'][Category]][]).flatMap(([c, v]) => (v ? [[c, bakedKey(c, v.part.id, v.model?.id)]] : [])),
  )
}

/** 경계 상자 허용 오차(mm) — 모서리 깎기는 크기를 바꾸지 않는다. 이보다 다르면 다른 형상이다 */
const TOL = 0.6

let index: Promise<Record<string, string>> | null = null
let loader: GLTFLoader | null = null

/** 구운 파일은 Draco 로 압축돼 있다(bake.py) — 해독기는 three 가 주는 파일을 public/hardware/draco/ 에 둔 것 */
function gltfLoader(): GLTFLoader {
  if (!loader) {
    const draco = new DRACOLoader().setDecoderPath('/hardware/draco/')
    loader = new GLTFLoader().setDRACOLoader(draco)
  }
  return loader
}
const files = new Map<string, Promise<Map<string, THREE.BufferGeometry> | null>>()

function loadIndex(): Promise<Record<string, string>> {
  index ??= docFetch('/hardware/meshes/index.json')
    .then((r) => (r.ok ? (r.json() as Promise<Record<string, string>>) : {}))
    .catch(() => ({}))
  return index
}

function loadFile(path: string): Promise<Map<string, THREE.BufferGeometry> | null> {
  let p = files.get(path)
  if (!p) {
    p = docFetch(`/hardware/meshes/${path}`)
      .then(async (r) => {
        if (!r.ok) return null
        const gltf = await gltfLoader().parseAsync(await r.arrayBuffer(), '')
        const out = new Map<string, THREE.BufferGeometry>()
        gltf.scene.traverse((o) => {
          const m = o as THREE.Mesh
          if (m.isMesh && m.name) out.set(m.name, m.geometry)
        })
        return out
      })
      .catch(() => null)
    files.set(path, p)
  }
  return p
}

const sizeOf = (g: THREE.BufferGeometry) => {
  g.computeBoundingBox()
  return g.boundingBox!.getSize(new THREE.Vector3())
}

/** 장면이 그새 다시 깎여 버려졌어도(빠른 클릭) 해가 없다 — 버려진 장면의 메시를 바꿀 뿐이다 */
export async function applyBaked(root: THREE.Object3D, keys: Partial<Record<Category, string>>): Promise<number> {
  const idx = await loadIndex()
  let swapped = 0
  for (const [cat, key] of Object.entries(keys) as [Category, string][]) {
    const path = idx[key]
    if (!path) continue
    const geos = await loadFile(path)
    if (!geos) continue
    root.traverse((o) => {
      const m = o as THREE.Mesh
      if (!m.isMesh || !m.name.startsWith(`${cat}-`)) return
      const g = geos.get(m.name)
      if (!g) return
      const a = sizeOf(m.geometry), b = sizeOf(g)
      if (Math.abs(a.x - b.x) > TOL || Math.abs(a.y - b.y) > TOL || Math.abs(a.z - b.z) > TOL) return
      m.geometry.dispose()
      m.geometry = g.clone()
      swapped++
    })
  }
  return swapped
}

// 직접 깎은 정밀 모델(hw-engine/blender/models) — 공식 사진을 보고 숫자로 옮겨 블렌더에서 제품 하나를 통째로 깎은 것.
// 사진을 입히지 않아 공개해도 된다(3D.md 4절). 있으면 그 분류의 절차 모델을 감추고 이 모델을 같은 그룹에 끼운다(누르기는 그룹 그대로).
//   public/hardware/meshes/handmade.json  { "<분류>|<제품 id>": "handmade/<분류>/<파일>.glb" }
// 파일의 원점·축은 분류마다 정한 규약(models/README.md 5절)이고, PLACE 가 그것을 장면 좌표(mm, P 와 같은 기준)로 옮긴다.

/** glTF(미터, y 위) → 장면(mm). 그래픽카드: glTF x = 길이(브래킷 0) · y = 높이(PCIe 쪽 0) · z = 팬 쪽(PCB 의 팬 쪽 면 0) */
const PLACE: Partial<Record<Category, (f: Frame) => THREE.Matrix4>> = {
  // prettier-ignore
  gpu: (f) => new THREE.Matrix4().set(
    0, -1000, 0, f.face - 6, // 높이는 보드 면에서 유리 쪽(-x)으로
    0, 0, -1000, -f.slotY, // 팬은 아래(-y) — P 는 y 를 뒤집는다
    1000, 0, 0, f.gpuRear, // 길이는 브래킷에서 앞쪽(+z)으로
    0, 0, 0, 1,
  ),
  // 공랭 쿨러: glTF x = 폭(CPU 가운데 0) · y = 높이(CPU 에 닿는 바닥 면 0) · z = 앞 팬 쪽. 바닥 면은 CPU 뚜껑 윗면(parts.ts buildAirCooler 의 base)
  // prettier-ignore
  cooler: (f) => new THREE.Matrix4().set(
    0, -1000, 0, f.face - 8.2, // 높이는 보드에서 유리 쪽(-x)으로
    1000, 0, 0, -f.cpuY,
    0, 0, 1000, f.cpuZ, // 앞 팬은 케이스 앞(+z)
    0, 0, 0, 1,
  ),
  // 메인보드: glTF x = 뒤(I/O) 끝에서 앞으로 · y = 아래 모서리에서 위로 · z = 부품 쪽(PCB 앞면 0)
  // prettier-ignore
  mainboard: (f) => new THREE.Matrix4().set(
    0, 0, -1000, f.face, // 부품은 유리 쪽(-x)
    0, 1000, 0, -(f.boardTop + f.boardH), // P 는 y 를 뒤집는다 — 아래 모서리가 boardTop + boardH
    1000, 0, 0, f.boardRear,
    0, 0, 0, 1,
  ),
  // 케이스: glTF x = 깊이(앞이 +) · y = 높이 · z = 유리 반대쪽 — 원점은 케이스 가운데(뷰어의 케이스도 가운데가 원점)
  // prettier-ignore
  case: () => new THREE.Matrix4().set(
    0, 0, -1000, 0, // 유리 옆판은 -x
    0, 1000, 0, 0,
    1000, 0, 0, 0, // 앞판은 +z
    0, 0, 0, 1,
  ),
}

let handmadeIndex: Promise<Record<string, string>> | null = null
const handmadeScenes = new Map<string, Promise<THREE.Object3D | null>>()

function loadHandmade(path: string): Promise<THREE.Object3D | null> {
  let p = handmadeScenes.get(path)
  if (!p) {
    p = docFetch(`/hardware/meshes/${path}`)
      .then(async (r) => (r.ok ? (await gltfLoader().parseAsync(await r.arrayBuffer(), '')).scene : null))
      .catch(() => null)
    handmadeScenes.set(path, p)
  }
  return p
}

/** 직접 깎은 모델이 있는 분류를 통째로 바꿔 끼운다 — 바꾼 분류를 돌려준다. 버려진 장면에 끼워도 해가 없다(applyBaked 와 같다) */
export async function applyHandmade(root: THREE.Object3D, scene: Scene): Promise<Category[]> {
  handmadeIndex ??= docFetch('/hardware/meshes/handmade.json')
    .then((r) => (r.ok ? (r.json() as Promise<Record<string, string>>) : {}))
    .catch(() => ({}))
  const idx = await handmadeIndex
  const done: Category[] = []
  for (const [cat, slot] of Object.entries(scene.slots) as [Category, Scene['slots'][Category]][]) {
    const path = slot?.model ? idx[`${cat}|${slot.model.id}`] : undefined
    const place = PLACE[cat]
    if (!path || !place) continue
    const src = await loadHandmade(path)
    // 분류 그룹은 조립 장면에서는 root 바로 아래, 부품 칸(buildPart)에서는 pivot → root 아래다 — 자손에서 찾는다.
    // 같은 부품이 여러 개(그래픽카드 여러 장)면 그룹마다 — 옮겨 깎은 만큼(userData.dy, 장면 y)을 정밀 모델에도 준다
    const groups: THREE.Object3D[] = []
    root.traverse((o) => {
      if (o.userData.cat === cat && !o.userData.cables && o.parent?.userData.cat !== cat) groups.push(o)
    })
    if (!src || !groups.length) continue
    for (const group of groups) {
      const model = src.clone(true)
      model.matrixAutoUpdate = false
      model.matrix.copy(new THREE.Matrix4().makeTranslation(0, -Number(group.userData.dy ?? 0), 0).multiply(place(scene.frame)))
      let i = 0
      model.traverse((o) => {
        const m = o as THREE.Mesh
        if (!m.isMesh) return
        m.name = `${cat}-hm-${i++}` // applyBaked 의 이름('<분류>-<번호>')과 겹치지 않게
        m.castShadow = m.receiveShadow = true
      })
      for (const c of group.children) c.visible = false
      group.add(model)
    }
    done.push(cat)
  }
  return done
}

/** 메시 이름 — 분류 + 깎은 순서. 절차 모델이 같으면 순서도 같아 구운 파일의 이름과 맞는다(GLTFLoader 는 '/'·'.'·':' 를 지우므로 '-') */
export function nameMeshes(group: THREE.Object3D, cat: Category) {
  let i = 0
  group.traverse((o) => {
    if ((o as THREE.Mesh).isMesh) o.name = `${cat}-${i++}`
  })
}
