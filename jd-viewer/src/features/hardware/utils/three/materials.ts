import * as THREE from 'three'

// 재질 — PBR(금속도·거칠기). 환경광(RoomEnvironment)을 받아 금속은 반사하고 플라스틱은 흐리게 빛난다.
// 색은 '보통의 검은 조립 PC' — 제품 모양 사양(shapes)에 색이 있으면 그것을 쓴다.

export type Mat = THREE.MeshStandardMaterial | THREE.MeshPhysicalMaterial

const std = (color: string, metalness: number, roughness: number, extra: THREE.MeshStandardMaterialParameters = {}) =>
  new THREE.MeshStandardMaterial({ color, metalness, roughness, ...extra })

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
  g.fillStyle = '#000'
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
  return {
    // 케이스 철판은 분체 도장 — 금속 반사가 거의 없는 무광
    steel: std(color, 0.08, 0.62),
    steelIn: std('#121315', 0.05, 0.7),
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
    rubber: std('#0c0c0d', 0, 0.9),
    pcb: std('#15181a', 0.15, 0.62),
    pcbGreen: std('#1c3326', 0.15, 0.6),
    alu: std('#bfc4ca', 0.9, 0.32),
    aluDark: std('#4b5057', 0.85, 0.38),
    nickel: std('#dadcdf', 1, 0.18),
    copper: std('#b87333', 1, 0.3),
    gold: std('#d4af37', 1, 0.25),
    plastic: std('#18191b', 0, 0.55),
    plasticHi: std('#2a2c30', 0, 0.5),
    slot: std('#202124', 0, 0.45),
    slotMetal: std('#9aa0a6', 0.95, 0.3),
    fanFrame: std('#131416', 0, 0.62),
    blade: std('#1a1b1e', 0, 0.45, { side: THREE.DoubleSide }),
    shroud: std('#26292d', 0.12, 0.55),
    accent: std(accent, 0.2, 0.45),
    backplate: std('#2b2e33', 0.5, 0.45),
    chip: std('#0f1011', 0.1, 0.35),
    ihs: std('#c9ccd0', 0.95, 0.25),
    label: std('#e9ebee', 0, 0.7),
    sleeve: std('#121314', 0, 0.85),
    wire: std('#0a0a0b', 0.05, 0.42),
    wireYellow: std('#c9a21d', 0.05, 0.45),
    connector: std('#1e1f21', 0, 0.5),
    comb: std('#2b2d31', 0, 0.5),
    tube: std('#0f1012', 0, 0.75),
    pump: std('#1d1f22', 0.6, 0.35),
    hdd: std('#9ea3a9', 0.85, 0.35),
  }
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
