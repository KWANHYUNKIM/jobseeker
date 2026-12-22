import { useEffect, useRef, useState } from 'react'
import * as THREE from 'three'
import { OrbitControls } from 'three/addons/controls/OrbitControls.js'
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js'
import type { Category } from '../utils/hardware'
import type { Scene } from '../utils/assembly'
import { loadShapes, shapeOf, type ShapeSpec } from '../utils/shapes'
import { buildPart, type World } from '../utils/three/world'
import { applyBaked, applyHandmade, bakedKeys } from '../utils/three/baked'

// 부품 하나의 3D — 부품 칸에서 공식 사진과 나란히 본다. 조립 장면과 같은 모델을 떼어 온 것이라 크기·모양이 같다.
// 처음 보는 방향은 제조사 대표 사진이 흔히 찍는 방향(그래픽카드는 팬 쪽, 쿨러는 앞 팬, 보드는 정면)이라 사진과 바로 견줄 수 있다.
// 이 파일도 three 를 쓰므로 늦게 불러온다(React.lazy).

// 카메라를 부품 밑으로 돌리면 OrbitControls 가 극점 근처에서 보는 방향을 바꿔 버린다(2차 비교 — 팬 면이 나왔다 백플레이트가
// 나왔다 했다). 그래서 카메라는 늘 앞(+z)에서 살짝 위로 두고, 부품을 돌려 '사진에 찍히는 면'이 앞을 보게 한다.
const POSE: Partial<Record<Category, [number, number, number]>> = {
  gpu: [-Math.PI / 2, 0, 0], // 팬 면(아래 -y)을 앞으로
  mainboard: [0, Math.PI / 2, 0], // 부품 면(-x)을 앞으로
  ram: [0, Math.PI / 2, 0],
  cpu: [0, Math.PI / 2, 0],
  ssd: [0, Math.PI / 2, 0],
  case: [0, Math.PI / 4, 0], // 유리 옆판(-x)이 왼쪽, 앞판(+z)이 오른쪽 — 케이스 대표 사진의 3/4 방향(-45° 는 막힌 판이 보였다)
  cooler: [0, 0, -Math.PI / 2], // 보드에서 유리 쪽(-x)으로 누운 타워를 세운다 — 베이스가 아래, 앞 팬이 앞(사진과 같은 방향)
}

export default function PartView3D({ scene, cat, height = 240 }: { scene: Scene; cat: Category; height?: number }) {
  const host = useRef<HTMLDivElement>(null)
  const [shape, setShape] = useState<{ key: string; spec: ShapeSpec | null } | null>(null)
  const slot = scene.slots[cat]
  const key = `${slot?.part.id}:${slot?.model?.id ?? ''}`

  useEffect(() => {
    if (!slot) return
    let alive = true
    loadShapes(slot.part.id).then((f) => alive && setShape({ key, spec: shapeOf(f, slot.model?.id) }))
    return () => {
      alive = false
    }
  }, [key, slot])

  const ready = shape?.key === key
  useEffect(() => {
    const el = host.current
    if (!el || !slot || !ready) return
    const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true })
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2))
    renderer.setSize(el.clientWidth, el.clientHeight)
    renderer.toneMapping = THREE.ACESFilmicToneMapping
    el.appendChild(renderer.domElement)
    const sc = new THREE.Scene()
    const pmrem = new THREE.PMREMGenerator(renderer)
    sc.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture
    sc.environmentIntensity = 0.9
    const sun = new THREE.DirectionalLight('#ffffff', 1.4)
    sun.position.set(-300, 500, 400)
    sc.add(sun, new THREE.HemisphereLight('#ffffff', '#c9ced4', 0.4))
    const world: World | null = buildPart(scene, { [cat]: shape?.spec ?? null }, cat)
    if (world) {
      void applyBaked(world.root, bakedKeys(scene))
      void applyHandmade(world.root, scene)
      const r = POSE[cat]
      if (r) world.root.rotation.set(...r)
      sc.add(world.root)
    }
    // 부품 크기에 맞춰 카메라 거리
    const size = world ? new THREE.Box3().setFromObject(world.root).getSize(new THREE.Vector3()).length() : 300
    const camera = new THREE.PerspectiveCamera(30, el.clientWidth / el.clientHeight, 1, 10000)
    const dir = new THREE.Vector3(0.12, 0.22, 1).normalize()
    camera.position.copy(dir.multiplyScalar(size * 1.75))
    const controls = new OrbitControls(camera, renderer.domElement)
    controls.enableDamping = true
    controls.enablePan = false
    controls.enableZoom = false
    let raf = 0
    let last = performance.now()
    const tick = (now: number) => {
      raf = requestAnimationFrame(tick)
      const dt = Math.min(0.05, (now - last) / 1000)
      last = now
      for (const r of world?.rotors ?? []) r.rotation.z += dt * 9
      controls.update()
      renderer.render(sc, camera)
    }
    raf = requestAnimationFrame(tick)
    const ro = new ResizeObserver(() => {
      renderer.setSize(el.clientWidth, el.clientHeight)
      camera.aspect = el.clientWidth / el.clientHeight
      camera.updateProjectionMatrix()
    })
    ro.observe(el)
    return () => {
      cancelAnimationFrame(raf)
      ro.disconnect()
      world?.dispose()
      controls.dispose()
      pmrem.dispose()
      renderer.dispose()
      el.removeChild(renderer.domElement)
    }
    // 장면 안의 이 부품(key)과 모양이 바뀔 때만 다시 깎는다
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, ready, cat])

  return (
    <div className="relative rounded-[14px] bg-[radial-gradient(ellipse_at_50%_40%,#ffffff_0%,#eef0f2_70%,#e3e6e9_100%)]" style={{ height }}>
      <div ref={host} className="absolute inset-0 cursor-grab active:cursor-grabbing touch-none" />
      {!slot && <div className="absolute inset-0 grid place-items-center text-[12px] text-[#999]">부품을 고르면 3D 가 나와요</div>}
      <span className="pointer-events-none absolute left-2 bottom-2 rounded-full bg-white/90 px-2 h-6 inline-flex items-center text-[11px] text-[#666] shadow-sm">⟷ 끌어서 돌려 보기</span>
    </div>
  )
}
