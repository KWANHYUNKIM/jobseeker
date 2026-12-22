import { useEffect, useRef, useState, type ReactNode } from 'react'
import * as THREE from 'three'
import { OrbitControls } from 'three/addons/controls/OrbitControls.js'
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js'
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js'
import { RenderPass } from 'three/addons/postprocessing/RenderPass.js'
import { GTAOPass } from 'three/addons/postprocessing/GTAOPass.js'
import { UnrealBloomPass } from 'three/addons/postprocessing/UnrealBloomPass.js'
import { OutputPass } from 'three/addons/postprocessing/OutputPass.js'
import type { Category } from '../utils/hardware'
import type { Scene, Tone } from '../utils/assembly'
import { loadShapes, shapeOf, type ShapeFile, type ShapeSpec } from '../utils/shapes'
import { buildPart, buildWorld, type World } from '../utils/three/world'
import type { CableMode } from '../utils/three/cables'
import { applyBaked, applyHandmade, bakedKeys } from '../utils/three/baked'
import { P } from '../utils/three/parts'
import { AssemblyStage } from './HardwareStage'

// 실물 3D — three.js(WebGL). 이 파일은 조립 화면에서만 늦게 불러온다(React.lazy) — three 는 다른 화면 묶음에 안 들어간다.
// WebGL 을 못 쓰면 CSS 상자 모형(HardwareStage)으로 물러선다.
//
// 조명 두 가지 — '밝게'(매장 사진처럼 부품 모양이 잘 보이게) / 'RGB'(실제로 켜 둔 조립PC 처럼: 방을 어둡게, RGB 팬마다 색 빛을
// 두어 케이스 안을 물들이고, 빛나는 것에 번짐(bloom)을 건다). 조립 영상에서 보이는 '켜 둔 PC' 의 느낌은 이 빛에서 나온다.
type Mood = 'studio' | 'rgb'

/** RGB 고리(정점 색을 쓰는 발광 재질)의 자리 — 팬 하나에 고리 둘이라 가까운 것은 하나로 묶는다 */
function glowSpots(root: THREE.Object3D): THREE.Vector3[] {
  const out: THREE.Vector3[] = []
  root.updateMatrixWorld(true)
  root.traverse((o) => {
    const m = o as THREE.Mesh
    const mat = m.material as THREE.MeshBasicMaterial | undefined
    if (!m.isMesh || !mat || !(mat as THREE.Material).isMaterial || !mat.vertexColors) return
    const p = m.getWorldPosition(new THREE.Vector3())
    if (!out.some((q) => q.distanceTo(p) < 40)) out.push(p)
  })
  return out
}

const VIEWS = {
  all: { label: '전체', yaw: 50, pitch: 16 },
  front: { label: '정면', yaw: 0, pitch: 0 },
  side: { label: '측면', yaw: 90, pitch: 0 },
  top: { label: '윗면', yaw: 90, pitch: 85 },
} as const
type ViewKey = keyof typeof VIEWS

const LABEL_TONE: Record<Tone, string> = {
  case: 'bg-white text-[#272727] border-[#e2e2e2]',
  part: 'bg-white text-[#272727] border-[#e2e2e2]',
  focus: 'bg-white text-(--color-accent) border-(--color-accent)',
  preview: 'bg-[#1e8a3c] text-white border-[#1e8a3c]',
  bad: 'bg-(--color-accent) text-white border-(--color-accent)',
  ghost: 'bg-white text-(--color-accent) border-(--color-accent) border-dashed',
}

function webglOk(): boolean {
  try {
    const c = document.createElement('canvas')
    return !!(c.getContext('webgl2') || c.getContext('webgl'))
  } catch {
    return false
  }
}

/** 유리·타공판처럼 뒤가 비치는 판 — 틈새 그늘(AO)을 잴 때는 없는 것으로 본다(가리면 케이스 안에 그늘이 안 생긴다) */
function seeThrough(o: THREE.Object3D): boolean {
  const m = (o as THREE.Mesh).material as THREE.Material | THREE.Material[] | undefined
  const mm = Array.isArray(m) ? m[0] : m
  return !!(o as THREE.Mesh).isMesh && !!mm && mm.transparent && !mm.depthWrite
}

/** 카메라 방향 — yaw 0 = 앞(+z), 90 = 유리 옆판(-x). pitch + = 위에서 */
function dirOf(yaw: number, pitch: number) {
  const y = (yaw * Math.PI) / 180, p = (pitch * Math.PI) / 180
  return new THREE.Vector3(-Math.sin(y) * Math.cos(p), Math.sin(p), Math.cos(y) * Math.cos(p))
}

export default function AssemblyStage3D(props: { scene: Scene; onPick: (c: Category) => void; topLeft?: ReactNode; banner?: ReactNode; height?: number }) {
  const [ok] = useState(webglOk)
  if (!ok) return <AssemblyStage {...props} />
  return <Stage3D {...props} />
}

function Stage3D({ scene, onPick, topLeft, banner, height = 560 }: { scene: Scene; onPick: (c: Category) => void; topLeft?: ReactNode; banner?: ReactNode; height?: number }) {
  const host = useRef<HTMLDivElement>(null)
  const labelsRef = useRef<HTMLDivElement>(null)
  const three = useRef<{
    renderer: THREE.WebGLRenderer
    camera: THREE.PerspectiveCamera
    scene: THREE.Scene
    controls: OrbitControls
    world: World | null
    dist: number
    spin: number
    tween: { from: THREE.Vector3; to: THREE.Vector3; t: number } | null
    /** 카메라가 바라볼 곳 — 고른 부품이 있으면 그 부품, 없으면 케이스 가운데 */
    aim: THREE.Vector3
    /** 고른 부품이 있으면 그만큼 다가간다 */
    focusMul: number
    composer: EffectComposer
    bloom: UnrealBloomPass
    lights: { hemi: THREE.HemisphereLight; sun: THREE.DirectionalLight; fill: THREE.PointLight }
    /** RGB 모드에서 팬마다 두는 색 빛 */
    moodLights: THREE.Group
    mood: Mood
  } | null>(null)
  const pickRef = useRef(onPick)
  useEffect(() => {
    pickRef.current = onPick
  }, [onPick])
  const [cables, setCables] = useState<CableMode>('tidy')
  const [shapes, setShapes] = useState<Partial<Record<Category, ShapeSpec | null>>>({})
  const [zoom, setZoom] = useState(1)
  const [view, setView] = useState<ViewKey | null>('all')
  const [mood, setMood] = useState<Mood>('studio')
  const zoomRef = useRef(1)
  useEffect(() => {
    zoomRef.current = zoom
  }, [zoom])

  // 모양 사양 — 부품마다 파일 하나(없으면 급의 보통 모양)
  const slotKey = Object.entries(scene.slots)
    .map(([c, v]) => `${c}:${v?.part.id}:${v?.model?.id ?? ''}`)
    .join('|')
  useEffect(() => {
    let alive = true
    const entries = Object.entries(scene.slots) as [Category, NonNullable<Scene['slots'][Category]>][]
    Promise.all(entries.map(([c, v]) => loadShapes(v.part.id).then((file: ShapeFile | null) => [c, shapeOf(file, v.model?.id)] as const))).then((xs) => {
      if (alive) setShapes(Object.fromEntries(xs))
    })
    return () => {
      alive = false
    }
    // slotKey 가 slots 의 내용을 대표한다
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [slotKey])

  // 한 번만 — 렌더러·카메라·빛·바닥
  useEffect(() => {
    const el = host.current!
    const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true })
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2))
    renderer.setSize(el.clientWidth, el.clientHeight)
    renderer.toneMapping = THREE.ACESFilmicToneMapping
    renderer.toneMappingExposure = 1.0
    renderer.shadowMap.enabled = true
    renderer.shadowMap.type = THREE.PCFSoftShadowMap
    // 터치 기기(휴대폰·태블릿)는 틈새 그늘을 끄고 그림자 지도도 작게 — 발열·배터리
    const light = window.matchMedia?.('(pointer: coarse)').matches ?? false
    el.appendChild(renderer.domElement)
    const sc = new THREE.Scene()
    const pmrem = new THREE.PMREMGenerator(renderer)
    sc.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture
    sc.environmentIntensity = 0.8
    const camera = new THREE.PerspectiveCamera(28, el.clientWidth / el.clientHeight, 5, 20000)
    const hemi = new THREE.HemisphereLight('#ffffff', '#c9ced4', 0.35)
    sc.add(hemi)
    const sun = new THREE.DirectionalLight('#ffffff', 1.6)
    sun.position.set(-500, 900, 600)
    sun.castShadow = true
    sun.shadow.mapSize.set(light ? 2048 : 4096, light ? 2048 : 4096)
    sun.shadow.camera.left = sun.shadow.camera.bottom = -500
    sun.shadow.camera.right = sun.shadow.camera.top = 500
    sun.shadow.bias = -0.0004
    sun.shadow.normalBias = 0.6
    sun.shadow.radius = 3
    sc.add(sun)
    // 안쪽을 밝히는 빛 — 케이스 안(팬 LED 가 비추는 자리). 바깥에 두면 유리에 흰 점으로 비친다
    const fill = new THREE.PointLight('#e8ecff', 0.7, 0, 0)
    fill.position.set(-30, 120, 60)
    sc.add(fill)
    const ground = new THREE.Mesh(new THREE.PlaneGeometry(4000, 4000), new THREE.ShadowMaterial({ opacity: 0.18 }))
    ground.rotation.x = -Math.PI / 2
    ground.receiveShadow = true
    ground.name = 'ground'
    sc.add(ground)
    const controls = new OrbitControls(camera, renderer.domElement)
    controls.enableDamping = true
    controls.enablePan = false
    controls.enableZoom = false // 휠은 아래에서 직접 — 페이지 스크롤을 뺏지 않게
    controls.minPolarAngle = 0.05
    controls.maxPolarAngle = Math.PI / 2 + 0.25
    controls.addEventListener('start', () => setView(null))
    // 후처리 — 장면 → 틈새 그늘(GTAO) → 번짐(RGB 때만) → 톤매핑·색공간. 후처리 대상은 계단이 생기므로 MSAA 4배로 그린다
    const target = new THREE.WebGLRenderTarget(el.clientWidth, el.clientHeight, { type: THREE.HalfFloatType, samples: 4 })
    const composer = new EffectComposer(renderer, target)
    composer.addPass(new RenderPass(sc, camera))
    const gtao = new GTAOPass(sc, camera, el.clientWidth, el.clientHeight)
    // 장면은 mm 단위 — 부품 사이 틈(수 mm~수 cm)에 그늘이 지도록
    gtao.updateGtaoMaterial({ radius: 38, distanceExponent: 1.6, thickness: 18, scale: 1, samples: 16 })
    gtao.updatePdMaterial({ lumaPhi: 10, depthPhi: 2, normalPhi: 3, radius: 6, radiusExponent: 1, rings: 2, samples: 16 })
    gtao.blendIntensity = 0.9
    gtao.enabled = !light
    // 비치는 판은 그늘 계산(깊이·법선)에서만 됌다 — 색 그림에는 그대로 남는다
    const aoRender = gtao.render.bind(gtao)
    gtao.render = (...args: Parameters<GTAOPass['render']>) => {
      const hidden: THREE.Object3D[] = []
      sc.traverse((o) => {
        if (o.visible && seeThrough(o)) {
          o.visible = false
          hidden.push(o)
        }
      })
      aoRender(...args)
      for (const o of hidden) o.visible = true
    }
    composer.addPass(gtao)
    const bloom = new UnrealBloomPass(new THREE.Vector2(el.clientWidth, el.clientHeight), 0.7, 0.5, 0.78)
    composer.addPass(bloom)
    composer.addPass(new OutputPass())
    const moodLights = new THREE.Group()
    sc.add(moodLights)
    three.current = {
      renderer,
      camera,
      scene: sc,
      controls,
      world: null,
      dist: 1400,
      spin: 0,
      tween: null,
      aim: new THREE.Vector3(),
      focusMul: 1,
      composer,
      bloom,
      lights: { hemi, sun, fill },
      moodLights,
      mood: 'studio',
    }

    let raf = 0
    let visible = true
    let last = performance.now()
    const tick = (now: number) => {
      raf = requestAnimationFrame(tick)
      const T = three.current
      if (!T || !visible) return
      const dt = Math.min(0.05, (now - last) / 1000)
      last = now
      if (T.tween) {
        T.tween.t = Math.min(1, T.tween.t + dt * 2.2)
        const e = 1 - Math.pow(1 - T.tween.t, 3)
        const d = T.tween.from.clone().lerp(T.tween.to, e).normalize()
        camera.position.copy(controls.target).addScaledVector(d, T.dist / (zoomRef.current * T.focusMul))
        if (T.tween.t >= 1) T.tween = null
      } else if (T.spin > 0) {
        const step = Math.min(T.spin, dt * 90)
        T.spin -= step
        const off = camera.position.clone().sub(controls.target).applyAxisAngle(new THREE.Vector3(0, 1, 0), (step * Math.PI) / 180)
        camera.position.copy(controls.target).add(off)
      } else {
        // 확대 — 거리만 바꾼다
        const off = camera.position.clone().sub(controls.target)
        const want = T.dist / (zoomRef.current * T.focusMul)
        const len = off.length()
        if (len < 1) camera.position.copy(controls.target).addScaledVector(dirOf(VIEWS.all.yaw, VIEWS.all.pitch), want)
        else if (Math.abs(len - want) > 0.5) camera.position.copy(controls.target).addScaledVector(off.divideScalar(len), len + (want - len) * 0.2)
      }
      // 고른 부품 쪽으로 미끄러진다 — 카메라도 같이 옮겨 보는 각도는 그대로
      const step = T.aim.clone().sub(controls.target).multiplyScalar(Math.min(1, dt * 6))
      if (step.lengthSq() > 0.01) {
        controls.target.add(step)
        camera.position.add(step)
      }
      controls.update()
      for (const r of T.world?.rotors ?? []) r.rotation.z += dt * 9
      if (T.mood === 'rgb') {
        // 팬 빛 색이 천천히 돈다(무지개 팬의 흐르는 효과)
        T.moodLights.children.forEach((l, i) => (l as THREE.PointLight).color.setHSL((now / 9000 + i / 5) % 1, 0.9, 0.6))
      }
      composer.render()
      // 이름표 — 같은 카메라로 투영해 DOM 을 옮긴다(React 를 다시 그리지 않는다)
      const box = labelsRef.current
      if (box) {
        const w = el.clientWidth, h = el.clientHeight
        for (const node of Array.from(box.children) as HTMLElement[]) {
          const v = new THREE.Vector3(Number(node.dataset.x), Number(node.dataset.y), Number(node.dataset.z)).project(camera)
          node.style.transform = `translate(${((v.x + 1) / 2) * w}px, ${((1 - v.y) / 2) * h}px) translateY(-50%)`
          node.style.visibility = v.z < 1 ? 'visible' : 'hidden'
        }
      }
    }
    raf = requestAnimationFrame(tick)
    // 화면 밖이면 그리지 않는다
    const io = new IntersectionObserver(([en]) => (visible = en.isIntersecting))
    io.observe(el)
    const ro = new ResizeObserver(() => {
      renderer.setSize(el.clientWidth, el.clientHeight)
      composer.setSize(el.clientWidth, el.clientHeight)
      camera.aspect = el.clientWidth / el.clientHeight
      camera.updateProjectionMatrix()
    })
    ro.observe(el)

    // 누르기 — 끌어서 돌린 것은 누름이 아니다
    let down: { x: number; y: number } | null = null
    let active = false
    const onDown = (e: PointerEvent) => {
      down = { x: e.clientX, y: e.clientY }
      active = true
      if (three.current) three.current.spin = 0
    }
    const onUp = (e: PointerEvent) => {
      if (!down || Math.abs(e.clientX - down.x) + Math.abs(e.clientY - down.y) > 5) return
      const rect = renderer.domElement.getBoundingClientRect()
      const ndc = new THREE.Vector2(((e.clientX - rect.left) / rect.width) * 2 - 1, -((e.clientY - rect.top) / rect.height) * 2 + 1)
      const ray = new THREE.Raycaster()
      ray.setFromCamera(ndc, camera)
      const T = three.current
      if (!T?.world) return
      for (const hit of ray.intersectObject(T.world.root, true)) {
        const mat = (hit.object as THREE.Mesh).material as THREE.Material & { opacity?: number }
        if (mat && 'transparent' in mat && mat.transparent && (mat.opacity ?? 1) < 0.3) continue // 유리는 지나간다
        let o: THREE.Object3D | null = hit.object
        while (o && !o.userData.cat) o = o.parent
        if (o?.userData.cat) {
          pickRef.current(o.userData.cat as Category)
          return
        }
      }
    }
    const onWheel = (e: WheelEvent) => {
      if (!active && !e.ctrlKey) return
      e.preventDefault()
      setZoom((z) => Math.min(2.6, Math.max(0.55, z * (e.deltaY > 0 ? 0.92 : 1.08))))
    }
    const onLeave = () => (active = false)
    renderer.domElement.addEventListener('pointerdown', onDown)
    renderer.domElement.addEventListener('pointerup', onUp)
    renderer.domElement.addEventListener('pointerleave', onLeave)
    el.addEventListener('wheel', onWheel, { passive: false })
    return () => {
      cancelAnimationFrame(raf)
      io.disconnect()
      ro.disconnect()
      el.removeEventListener('wheel', onWheel)
      three.current?.world?.dispose()
      controls.dispose()
      pmrem.dispose()
      gtao.dispose()
      composer.dispose()
      renderer.dispose()
      el.removeChild(renderer.domElement)
      three.current = null
    }
  }, [])

  // 조합·모양·선 정리가 바뀌면 다시 깎는다
  useEffect(() => {
    const T = three.current
    if (!T) return
    if (T.world) {
      T.scene.remove(T.world.root)
      T.world.dispose()
    }
    const world = buildWorld(scene, shapes, cables)
    T.scene.add(world.root)
    T.world = world
    // 구운 정밀 메시가 있으면 형상만 바꿔 낀다(없으면 절차 모델 그대로). 개발 서버에서는 몇 개를 바꿨는지 남긴다(굽기 검수용)
    void applyBaked(world.root, bakedKeys(scene)).then((n) => {
      if (import.meta.env.DEV) console.debug(`[3d] baked meshes ${n}`)
    })
    // 직접 깎은 정밀 모델이 있는 제품은 통째로 바꿔 끼운다
    void applyHandmade(world.root, scene).then((cats) => {
      if (import.meta.env.DEV && cats.length) console.debug(`[3d] handmade ${cats.join(',')}`)
    })
    // 보이는 크기 — 랙은 눕혀 그리므로 frame(세운 좌표)이 아니라 size 로 바닥·거리를 잡는다
    const { w: W, h: H, d: D } = scene.size
    const ground = T.scene.getObjectByName('ground')
    if (ground) ground.position.y = -H / 2 - 12
    // 고른 부품(눌러 봄·보는 중·호환 불가)이 있으면 그 부품을 가운데로
    const pick = scene.anchors.find((a) => (a.tone === 'focus' || a.tone === 'preview' || a.tone === 'bad') && a.cat !== 'case')
    T.aim = pick ? P(pick.x, pick.y, pick.z) : new THREE.Vector3(0, -H * 0.02, 0)
    T.focusMul = pick ? 1.9 : 1
    const first = T.dist === 1400 && !T.camera.position.lengthSq()
    if (first) T.controls.target.copy(T.aim)
    T.dist = Math.max(W, H, D) * 3.1
    if (first) T.camera.position.copy(T.controls.target).addScaledVector(dirOf(VIEWS.all.yaw, VIEWS.all.pitch), T.dist)
  }, [scene, shapes, cables])

  // 조명 — 바뀔 때마다, 그리고 부품이 바뀌어 팬 자리가 달라질 때마다 RGB 빛을 다시 단다
  useEffect(() => {
    const T = three.current
    if (!T) return
    T.mood = mood
    const rgb = mood === 'rgb'
    T.scene.environmentIntensity = rgb ? 0.18 : 0.8
    T.lights.hemi.intensity = rgb ? 0.06 : 0.35
    T.lights.sun.intensity = rgb ? 0.25 : 1.6
    T.lights.fill.intensity = rgb ? 0.15 : 0.7
    T.renderer.toneMappingExposure = rgb ? 1.15 : 1.0
    // 번짐(bloom)을 거치면 바탕이 투명하지 않다 — RGB 에서는 방 색(짙은 보라)을 직접 칠한다.
    // 밝게는 바탕을 비워 둔다(투명) — 장면 바탕을 칠하면 톤매핑을 거쳐 탁한 회색이 된다. 바깥 CSS 그라데이션이 비친다
    T.scene.background = rgb ? new THREE.Color('#150f22') : null
    T.bloom.enabled = rgb
    T.moodLights.clear()
    if (rgb && T.world) {
      const spots = glowSpots(T.world.root).slice(0, 10)
      spots.forEach((p, i) => {
        // 팬 앞 안쪽으로 조금 — 케이스 안을 비추게. 거리 감쇠는 1(mm 단위 장면이라 2 면 너무 빨리 어두워진다)
        const l = new THREE.PointLight(new THREE.Color().setHSL(i / spots.length, 0.9, 0.6), 280, 560, 1)
        l.position.copy(p).multiplyScalar(0.85)
        T.moodLights.add(l)
      })
      // 팬이 RGB 가 아닌 조합도 '켜 둔' 느낌이 나게 — 케이스 안 위쪽에 보라·분홍 띠 빛 하나
      if (!spots.length) {
        const l = new THREE.PointLight('#b06cff', 500, 700, 1)
        l.position.set(-40, scene.frame.H * 0.3, 0)
        T.moodLights.add(l)
      }
    }
  }, [mood, scene, shapes, cables])

  // 개발 서버에서만 — 지금 조합을 3D 파일(GLB, base64)로. 블렌더 실사 렌더(hw-engine/blender/)가 이걸 받아 그린다.
  // 고른 부품 칠·넘침 조각이 없는 '제 모습' 그대로 내보낸다. 배포 빌드에는 들어가지 않는다.
  useEffect(() => {
    if (!import.meta.env.DEV) return
    const w = window as unknown as Record<string, unknown>
    w.__hwExport = async (target: 'build' | Category, cableMode: CableMode = 'tidy') => {
      const { GLTFExporter } = await import('three/addons/exporters/GLTFExporter.js')
      const plain: Scene = { ...scene, boxes: scene.boxes.filter((b) => b.kind !== 'over' && b.kind !== 'limit').map((b) => ({ ...b, tone: b.tone === 'ghost' ? b.tone : 'part' })) }
      const world = target === 'build' ? buildWorld(plain, shapes, cableMode) : buildPart(plain, shapes, target)
      if (!world) return null
      // 빈 칸 점선 상자는 내보내지 않는다
      world.root.traverse((o) => {
        const m = o as THREE.Mesh
        if ((o as THREE.LineSegments).isLineSegments) o.visible = false
        if (m.isMesh && (m.material as THREE.Material).opacity === 0.07) o.visible = false
      })
      const buf = (await new GLTFExporter().parseAsync(world.root, { binary: true, onlyVisible: true })) as ArrayBuffer
      world.dispose()
      let bin = ''
      const u8 = new Uint8Array(buf)
      for (let i = 0; i < u8.length; i += 0x8000) bin += String.fromCharCode(...u8.subarray(i, i + 0x8000))
      const parts = Object.fromEntries(Object.entries(scene.slots).map(([c, v]) => [c, { part: v?.part.id, name: v?.part.name, model: v?.model?.id ?? null, modelName: v?.model?.name ?? null }]))
      return { glb: btoa(bin), parts, frame: scene.frame }
    }
    return () => {
      delete w.__hwExport
    }
  }, [scene, shapes])

  const go = (k: ViewKey) => {
    const T = three.current
    if (!T) return
    setView(k)
    T.tween = { from: T.camera.position.clone().sub(T.controls.target).normalize(), to: dirOf(VIEWS[k].yaw, VIEWS[k].pitch), t: 0 }
  }

  const chip = 'inline-flex items-center h-7 rounded-full bg-white/90 px-3 shadow-sm'
  return (
    <div
      className={
        'relative overflow-hidden rounded-[22px] transition-[background] duration-500 ' +
        (mood === 'rgb' ? 'bg-[radial-gradient(ellipse_at_50%_40%,#2a1d3d_0%,#120d1c_55%,#07060b_100%)]' : 'bg-[radial-gradient(ellipse_at_50%_35%,#ffffff_0%,#eef0f2_60%,#e1e4e8_100%)]')
      }
      style={{ height }}
    >
      <div ref={host} className="absolute inset-0 cursor-grab active:cursor-grabbing touch-none" />
      <div ref={labelsRef} className="pointer-events-none absolute inset-0">
        {scene.anchors.map((a, i) => {
          const p = P(a.x, a.y, a.z)
          return (
            <button
              key={a.cat + i}
              type="button"
              data-x={p.x}
              data-y={p.y}
              data-z={p.z}
              onClick={() => onPick(a.cat)}
              className={'ix-btn pointer-events-auto absolute left-0 top-0 z-10 inline-flex items-center gap-1.5 whitespace-nowrap rounded-full border px-2.5 h-7 text-[12px] font-bold shadow-sm hover:shadow-md hover:border-hover-line ' + LABEL_TONE[a.tone]}
            >
              <span className={'inline-block w-2 h-2 rounded-full ' + (a.tone === 'preview' || a.tone === 'bad' ? 'bg-white' : 'bg-(--color-accent)')} aria-hidden />
              {a.label}
            </button>
          )
        })}
      </div>

      <div className="pointer-events-none absolute inset-x-4 top-4 flex flex-wrap items-start gap-2">
        <div className="pointer-events-auto flex items-center gap-2">{topLeft}</div>
        <div className="pointer-events-auto ml-auto flex flex-wrap items-center gap-2">
          <div className="inline-flex items-center gap-0.5 rounded-xl bg-white/90 p-1 shadow-sm" role="group" aria-label="선 정리">
            {(
              [
                ['messy', '선 정리 안 함'],
                ['tidy', '선 정리 함'],
              ] as const
            ).map(([k, label]) => (
              <button
                key={k}
                type="button"
                aria-pressed={cables === k}
                onClick={() => setCables(k)}
                className={'h-7 px-3 rounded-lg text-[12px] font-bold ' + (cables === k ? (k === 'tidy' ? 'bg-[#1e8a3c] text-white' : 'bg-(--color-accent) text-white') : 'text-[#555] hover:text-text')}
              >
                {label}
              </button>
            ))}
          </div>
          <div className="inline-flex items-center gap-0.5 rounded-xl bg-white/90 p-1 shadow-sm" role="group" aria-label="조명">
            {(
              [
                ['studio', '밝게'],
                ['rgb', 'RGB 켜기'],
              ] as const
            ).map(([k, label]) => (
              <button
                key={k}
                type="button"
                aria-pressed={mood === k}
                onClick={() => setMood(k)}
                className={'h-7 px-3 rounded-lg text-[12px] font-bold ' + (mood === k ? (k === 'rgb' ? 'bg-[linear-gradient(90deg,#ff5fa2,#a25bff,#4fc3ff)] text-white' : 'bg-[#272727] text-white') : 'text-[#555] hover:text-text')}
              >
                {label}
              </button>
            ))}
          </div>
          <div className="inline-flex items-center gap-0.5 rounded-xl bg-white/90 p-1 shadow-sm">
            {(Object.keys(VIEWS) as ViewKey[]).map((k) => (
              <button
                key={k}
                type="button"
                aria-pressed={view === k}
                onClick={() => go(k)}
                className={'h-7 px-3 rounded-lg text-[12px] font-bold ' + (view === k ? 'bg-[#272727] text-white' : 'text-[#555] hover:text-text')}
              >
                {VIEWS[k].label}
              </button>
            ))}
          </div>
        </div>
      </div>
      {banner && <div className="pointer-events-none absolute inset-x-0 top-16 flex justify-center">{banner}</div>}
      <div className="pointer-events-none absolute left-4 top-[60px] max-w-[300px] rounded-xl bg-white/85 px-3 py-2 text-[11px] leading-4 text-[#555] shadow-sm">
        {cables === 'tidy'
          ? '선 정리 함 — 선을 보드 받침 뒤로 넘겨 고무 구멍(그로밋)으로 꺼내고, 다발마다 빗으로 묶었어요. 앞→뒤 바람길에 선이 없어요.'
          : '선 정리 안 함 — 선이 덮개 앞 틈으로 나와 본체 칸을 가로지르고, 안 쓰는 선 다발이 덮개 위에 뭉쳐 있어요. 바람길과 유리 쪽 시야를 가려요.'}
      </div>

      <div className="pointer-events-none absolute inset-x-4 bottom-4 flex flex-wrap items-center gap-2 text-[12px] text-[#474747]">
        <span className={chip}>⟷ 드래그해서 돌려보기</span>
        <span className={chip}>＋− 누른 뒤 스크롤로 확대·축소</span>
        <button
          type="button"
          onClick={() => {
            if (three.current) three.current.spin = 360
            setView(null)
          }}
          className={'pointer-events-auto font-bold hover:text-(--color-accent) ' + chip}
        >
          360° 한 바퀴 보기
        </button>
        <div className={'pointer-events-auto ml-auto gap-2 tabular-nums ' + chip}>
          <button type="button" aria-label="축소" onClick={() => setZoom((z) => Math.max(0.55, z / 1.15))} className="ix-icon w-5 h-5 rounded-full font-bold">
            −
          </button>
          <span className="w-10 text-center font-bold">{Math.round(zoom * 100)}%</span>
          <button type="button" aria-label="확대" onClick={() => setZoom((z) => Math.min(2.6, z * 1.15))} className="ix-icon w-5 h-5 rounded-full font-bold">
            +
          </button>
        </div>
      </div>
    </div>
  )
}
