import * as THREE from 'three'

// 재질 — PBR(금속도·거칠기). 환경광(RoomEnvironment)을 받아 금속은 반사하고 플라스틱은 흐리게 빛난다.
// 색은 '보통의 검은 조립 PC' — 제품 모양 사양(shapes)에 색이 있으면 그것을 쓴다.

export type Mat = THREE.MeshStandardMaterial | THREE.MeshPhysicalMaterial

const std = (color: string, metalness: number, roughness: number, extra: THREE.MeshStandardMaterialParameters = {}) =>
  new THREE.MeshStandardMaterial({ color, metalness, roughness, ...extra })

// ── 표면 결 — 절차형(코드로 그린) 텍스처. 사진을 입히지 않는다(3D.md 4절) ──
// 한 장을 요철(bump)과 거칠기(roughness) 지도로 같이 쓴다. 거칠기 지도는 재질의 roughness 에 곱해지므로 밝은 회색(0.75~1)만 쓴다.
// UV 는 worldUV() 가 mm 기준으로 다시 매기니 부품 크기와 무관하게 결의 크기가 같다(TILE_MM 한 장 = 한 반복).

type Grain = 'powder' | 'brushed' | 'pcb' | 'plastic'
const TILE_MM: Record<Grain, number> = { powder: 40, brushed: 60, pcb: 50, plastic: 30 }
const grainTex = new Map<Grain, THREE.Texture>()

function seeded(seed: number) {
  let s = seed >>> 0
  return () => {
    s = (s * 1664525 + 1013904223) >>> 0
    return s / 4294967296
  }
}

function drawGrain(kind: Grain, g: CanvasRenderingContext2D, n: number) {
  const r = seeded(kind.length * 7919)
  const img = g.createImageData(n, n)
  const set = (i: number, v: number) => {
    const c = Math.max(0, Math.min(255, v))
    img.data[i * 4] = img.data[i * 4 + 1] = img.data[i * 4 + 2] = c
    img.data[i * 4 + 3] = 255
  }
  if (kind === 'brushed') {
    // 헤어라인 — 가로로 긴 긁힘. 줄마다 밝기가 다르고 줄 안에서는 천천히 변한다
    for (let y = 0; y < n; y++) {
      let v = 215 + r() * 40
      for (let x = 0; x < n; x++) {
        v += (r() - 0.5) * 6
        v = Math.max(195, Math.min(255, v))
        set(y * n + x, v)
      }
    }
  } else {
    // 알갱이 무늬 — 분체 도장은 굵고 무른 오렌지 껍질, 플라스틱은 가는 모래결
    const cell = kind === 'powder' ? 8 : kind === 'pcb' ? 4 : 2
    const m = Math.ceil(n / cell) + 1
    const lat = Array.from({ length: m * m }, () => r())
    const at = (x: number, y: number) => lat[(y % m) * m + (x % m)]
    for (let y = 0; y < n; y++)
      for (let x = 0; x < n; x++) {
        const gx = x / cell, gy = y / cell, ix = Math.floor(gx), iy = Math.floor(gy), fx = gx - ix, fy = gy - iy
        const sx = fx * fx * (3 - 2 * fx), sy = fy * fy * (3 - 2 * fy)
        const v = (at(ix, iy) * (1 - sx) + at(ix + 1, iy) * sx) * (1 - sy) + (at(ix, iy + 1) * (1 - sx) + at(ix + 1, iy + 1) * sx) * sy
        set(y * n + x, 205 + v * 40 + (r() - 0.5) * 10)
      }
  }
  g.putImageData(img, 0, 0)
  if (kind === 'pcb') {
    // 배선 — 45°로 꺾이는 가는 선과 비아(구멍). 배선은 도료 밑에서 살짝 도드라지고 더 매끄럽다(어둡게 = 낮은 거칠기)
    g.strokeStyle = 'rgb(255,255,255)'
    g.lineCap = 'round'
    for (let k = 0; k < 46; k++) {
      g.lineWidth = r() < 0.2 ? 3 : 1.4
      let x = r() * n, y = r() * n
      g.beginPath()
      g.moveTo(x, y)
      for (let s = 0; s < 3; s++) {
        const len = 20 + r() * 70, dir = Math.floor(r() * 8) * (Math.PI / 4)
        x += Math.cos(dir) * len
        y += Math.sin(dir) * len
        g.lineTo(x, y)
      }
      g.stroke()
    }
    g.fillStyle = 'rgb(225,225,225)'
    for (let k = 0; k < 24; k++) {
      g.beginPath()
      g.arc(r() * n, r() * n, 1.1, 0, Math.PI * 2)
      g.fill()
    }
  }
}

function grain(kind: Grain): THREE.Texture | null {
  const hit = grainTex.get(kind)
  if (hit) return hit
  if (typeof document === 'undefined') return null
  const n = 256
  const c = document.createElement('canvas')
  c.width = c.height = n
  drawGrain(kind, c.getContext('2d')!, n)
  const t = new THREE.CanvasTexture(c)
  t.wrapS = t.wrapT = THREE.RepeatWrapping
  t.anisotropy = 8
  grainTex.set(kind, t)
  return t
}

/** 결을 입힌 재질 — bump 세기는 결마다 다르다(분체 도장은 줄어든 물결, 헤어라인은 아주 얕게) */
const grained = (kind: Grain, color: string, metalness: number, roughness: number, bump: number, extra: THREE.MeshStandardMaterialParameters = {}) => {
  const t = grain(kind)
  const m = std(color, metalness, roughness, t ? { bumpMap: t, bumpScale: bump, roughnessMap: t, ...extra } : extra)
  m.userData.tileMm = TILE_MM[kind]
  return m
}

/**
 * 결을 입힌 재질을 쓰는 메시만 UV 를 mm 기준 상자 투영으로 다시 매긴다 — 기본 UV(면마다 0~1)는 큰 판에서 결이 늘어나고
 * 가는 모서리에서 뭉친다. 헤어라인은 면의 긴 쪽을 따라 나간다. 타공판·글자처럼 UV 에 기대는 재질은 건드리지 않는다.
 */
export function worldUV(root: THREE.Object3D) {
  const done = new Set<THREE.BufferGeometry>()
  root.traverse((o) => {
    const m = o as THREE.Mesh
    if (!m.isMesh || done.has(m.geometry)) return
    const mat = (Array.isArray(m.material) ? m.material[0] : m.material) as THREE.Material
    const tile = mat?.userData?.tileMm as number | undefined
    const pos = m.geometry.attributes.position as THREE.BufferAttribute | undefined
    const nor = m.geometry.attributes.normal as THREE.BufferAttribute | undefined
    if (!tile || !pos || !nor) return
    m.geometry.computeBoundingBox()
    const size = m.geometry.boundingBox!.getSize(new THREE.Vector3())
    const uv = new Float32Array(pos.count * 2)
    for (let i = 0; i < pos.count; i++) {
      const ax = Math.abs(nor.getX(i)), ay = Math.abs(nor.getY(i)), az = Math.abs(nor.getZ(i))
      const x = pos.getX(i), y = pos.getY(i), z = pos.getZ(i)
      // 면에 놓인 두 축 — 긴 축을 u 로(헤어라인이 길게 나간다)
      let a: [number, number, number, number]
      if (ax >= ay && ax >= az) a = [z, y, size.z, size.y]
      else if (ay >= az) a = [x, z, size.x, size.z]
      else a = [x, y, size.x, size.y]
      const [p, q, sp, sq] = a
      const [u, v] = sp >= sq ? [p, q] : [q, p]
      uv[i * 2] = u / tile
      uv[i * 2 + 1] = v / tile
    }
    m.geometry.setAttribute('uv', new THREE.BufferAttribute(uv, 2))
    done.add(m.geometry)
  })
}

/** 타공(펀칭) 무늬 — 메시 앞판·윗판. 구멍은 alphaMap 으로 뚫는다 */
let perfTex: THREE.Texture | null = null
function perforated(): THREE.Texture | null {
  if (perfTex) return perfTex
  if (typeof document === 'undefined') return null
  const c = document.createElement('canvas')
  c.width = c.height = 64
  const g = c.getContext('2d')!
  g.fillStyle = '#fff'
  g.fillRect(0, 0, 64, 64)
  // 구멍은 완전히 비우지 않는다(알파 0.35) — 실제 앞판은 가는 망이라 멀리서 보면 어두운 망 뒤로 팬 빛이 번져 보인다.
  // 0 이면 앞판이 없는 것처럼 팬이 또렷이 보였다(DAVEN D7 공식 사진 비교)
  g.fillStyle = '#595959'
  // 엇갈린 육각 배열
  for (const [x, y] of [
    [16, 16],
    [48, 16],
    [0, 48],
    [32, 48],
    [64, 48],
  ]) {
    g.beginPath()
    g.arc(x, y, 13, 0, Math.PI * 2)
    g.fill()
  }
  perfTex = new THREE.CanvasTexture(c)
  perfTex.wrapS = perfTex.wrapT = THREE.RepeatWrapping
  return perfTex
}

/**
 * 넓이(mm)에 맞춰 구멍 크기가 일정하게 — 4mm 구멍.
 * 알파 '시험'(alphaTest)으로 뚫으면 멀리서 볼 때 밉맵이 구멍을 평균 내 판이 꽉 막혀 보인다 — 실제 메시는 뒤가
 * 비쳐 보이므로 알파 '섞기'(반투명)로 그린다. 가까이서는 구멍이, 멀리서는 비침이 보인다.
 */
export function meshPanel(color: string, wMm: number, hMm: number): THREE.MeshStandardMaterial {
  const t = perforated()?.clone()
  if (t) {
    t.repeat.set(wMm / 7, hMm / 7)
    t.needsUpdate = true
  }
  const m = std(color, 0.08, 0.6, { alphaMap: t ?? undefined, transparent: true, depthWrite: false, side: THREE.DoubleSide })
  m.name = 'perforated' // 블렌더 렌더가 이 이름을 보고 진짜 구멍 뚫린 판으로 바꾼다
  return m
}

export function makeMaterials(color = '#1b1d20', accent = '#f45757') {
  const mats = {
    // 케이스 철판은 분체 도장 — 금속 반사가 거의 없는 무광
    steel: grained('powder', color, 0.08, 0.62, 0.12),
    steelIn: grained('powder', '#121315', 0.05, 0.7, 0.12),
    glass: new THREE.MeshPhysicalMaterial({
      // 강화유리 — 밝은 회색으로 칠하면 안이 뿌옇게 보인다(1차 비교). 어두운 유리 + 약한 반사
      color: '#0d1013',
      metalness: 0,
      roughness: 0.03,
      transparent: true,
      opacity: 0.2,
      envMapIntensity: 0.35,
      name: 'glass',
      depthWrite: false,
      side: THREE.DoubleSide,
      clearcoat: 1,
    }),
    frit: std('#0b0b0c', 0.1, 0.4),
    rubber: grained('plastic', '#0c0c0d', 0, 0.9, 0.2),
    pcb: grained('pcb', '#15181a', 0.15, 0.62, 0.25),
    pcbGreen: grained('pcb', '#1c3326', 0.15, 0.6, 0.25),
    alu: grained('brushed', '#bfc4ca', 0.9, 0.32, 0.08),
    aluDark: grained('brushed', '#4b5057', 0.85, 0.38, 0.08),
    // 그래픽카드 방열핀 — 검게 아노다이징한 알루미늄(열린 쉬라우드 사이로 보이는 핀이 공식 사진에서 어둡다)
    finDark: grained('brushed', '#26282c', 0.7, 0.5, 0.06),
    nickel: std('#dadcdf', 1, 0.18),
    copper: std('#b87333', 1, 0.3),
    gold: std('#d4af37', 1, 0.25),
    plastic: grained('plastic', '#18191b', 0, 0.55, 0.15),
    plasticHi: grained('plastic', '#2a2c30', 0, 0.5, 0.15),
    slot: std('#202124', 0, 0.45),
    slotMetal: std('#9aa0a6', 0.95, 0.3),
    fanFrame: grained('plastic', '#131416', 0, 0.62, 0.15),
    // 팬 날개는 무광 사출 — 0.45 는 하늘빛을 반사해 밝은 회색으로 보였다(XFX Swift 공식 사진 비교)
    blade: std('#141517', 0, 0.72, { side: THREE.DoubleSide }),
    shroud: grained('brushed', '#26292d', 0.35, 0.48, 0.06),
    accent: std(accent, 0.2, 0.45),
    backplate: grained('brushed', '#2b2e33', 0.6, 0.42, 0.06),
    chip: std('#0f1011', 0.1, 0.35),
    ihs: std('#c9ccd0', 0.95, 0.25),
    label: std('#e9ebee', 0, 0.7),
    sleeve: std('#121314', 0, 0.85),
    wire: std('#0a0a0b', 0.05, 0.42),
    wireYellow: std('#c9a21d', 0.05, 0.45),
    connector: grained('plastic', '#1e1f21', 0, 0.5, 0.15),
    comb: std('#2b2d31', 0, 0.5),
    tube: std('#0f1012', 0, 0.75),
    pump: grained('brushed', '#1d1f22', 0.6, 0.35, 0.06),
    hdd: grained('brushed', '#9ea3a9', 0.85, 0.35, 0.08),
  }
  // 재질 이름 = 키 — 구운 메시(GLB)·블렌더 렌더가 이름으로 재질을 찾는다. 이미 이름이 있는 것(glass)은 둔다
  for (const [k, m] of Object.entries(mats)) if (!m.name) m.name = k
  return mats
}

export type Materials = ReturnType<typeof makeMaterials>

/** 강조 — 눌러 본 부품(코랄)·보는 중(초록)·호환 불가(빨강). 원본 재질을 바꾸지 않고 복제해 칠한다 */
export function tint(root: THREE.Object3D, color: string, strength: number) {
  const c = new THREE.Color(color)
  root.traverse((o) => {
    const m = o as THREE.Mesh
    if (!m.isMesh) return
    const mats = Array.isArray(m.material) ? m.material : [m.material]
    const next = mats.map((mm) => {
      const x = (mm as Mat).clone()
      if ('emissive' in x) {
        x.emissive = c.clone()
        x.emissiveIntensity = strength
      }
      return x
    })
    m.material = Array.isArray(m.material) ? next : next[0]
  })
}
