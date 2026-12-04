import { useEffect, useRef, useState, type CSSProperties, type ReactNode } from 'react'
import type { Category } from '../utils/hardware'
import type { Box, Scene, Tone } from '../utils/assembly'

// 3D 미리보기 — CSS 3D(preserve-3d)로 상자를 세운다. 라이브러리 없이 면 6장씩, 부품 10여 개라 가볍다.
// 상자의 크기는 sceneOf 가 준 공식 치수(mm)를 화면 픽셀로 줄인 것이고, 이름표는 같은 회전식을 손으로
// 계산해 2D 위에 얹는다(CSS 의 rotateX·rotateY 와 같은 순서 — 바꾸면 이름표가 어긋난다).

const PERSPECTIVE = 1900
const VIEWS = {
  all: { label: '전체', yaw: 58, pitch: -14 },
  front: { label: '정면', yaw: 0, pitch: 0 },
  side: { label: '측면', yaw: 90, pitch: 0 },
  top: { label: '윗면', yaw: 90, pitch: -88 },
} as const
type ViewKey = keyof typeof VIEWS

const rad = (d: number) => (d * Math.PI) / 180

/** CSS `scale(z) rotateX(p) rotateY(y)` + perspective 를 점 하나에 그대로 적용한다 */
function project(x: number, y: number, z: number, yaw: number, pitch: number, zoom: number) {
  const cy = Math.cos(rad(yaw)), sy = Math.sin(rad(yaw))
  const x1 = x * cy + z * sy
  const z1 = -x * sy + z * cy
  const cp = Math.cos(rad(pitch)), sp = Math.sin(rad(pitch))
  const y2 = y * cp - z1 * sp
  const z2 = y * sp + z1 * cp
  const f = PERSPECTIVE / (PERSPECTIVE - z2 * zoom)
  return { x: x1 * zoom * f, y: y2 * zoom * f, depth: z2 }
}

const PART_COLOR: Record<Box['kind'], string> = {
  shell: '#2b2e33',
  board: '#2c3a33',
  chip: '#a7adb4',
  tower: '#c9ced4',
  fan: '#34383d',
  stick: '#1e2124',
  card: '#3a3e44',
  brick: '#222427',
  drive: '#4a5058',
  limit: 'rgba(244,87,87,0.22)',
  over: 'rgba(244,87,87,0.9)',
}

const TONE_EDGE: Record<Tone, string> = {
  case: 'rgba(255,255,255,0.18)',
  part: 'rgba(255,255,255,0.14)',
  focus: '#f45757',
  preview: '#22a06b',
  bad: '#f45757',
  ghost: '#f45757',
}

type Face = 'front' | 'back' | 'left' | 'right' | 'top' | 'bottom'
const SHADE: Record<Face, number> = { top: 0, front: 0.08, back: 0.2, left: 0.14, right: 0.24, bottom: 0.32 }

function faceFill(b: Box, face: Face): string {
  if (b.tone === 'ghost') return 'rgba(244,87,87,0.05)'
  if (b.kind === 'limit' || b.kind === 'over') return PART_COLOR[b.kind]
  if (b.tone === 'bad') return 'rgba(244,87,87,0.55)'
  if (b.kind === 'shell') {
    // 케이스: 왼쪽(-x) = 강화유리, 앞 = 메시, 위 = 반투명 — 안이 보여야 한다
    if (face === 'left') return 'rgba(150,160,172,0.10)'
    if (face === 'front') return 'rgba(28,30,33,0.28)'
    if (face === 'top') return 'rgba(48,51,56,0.55)'
    if (face === 'right') return '#2a2d31'
    if (face === 'back') return '#303338'
    return '#1f2124'
  }
  if (b.tone === 'preview') return b.kind === 'card' ? '#3d4a44' : PART_COLOR[b.kind]
  return PART_COLOR[b.kind]
}

function BoxFaces({ b, k, onPick }: { b: Box; k: number; onPick: (c: Category) => void }) {
  const W = b.w * k, H = b.h * k, D = b.d * k
  const X = b.x * k, Y = b.y * k, Z = b.z * k
  const at = `translate3d(${X}px, ${Y}px, ${Z}px)`
  const faces: { f: Face; w: number; h: number; t: string }[] = [
    { f: 'front', w: W, h: H, t: `${at} translateZ(${D / 2}px)` },
    { f: 'back', w: W, h: H, t: `${at} rotateY(180deg) translateZ(${D / 2}px)` },
    { f: 'right', w: D, h: H, t: `${at} rotateY(90deg) translateZ(${W / 2}px)` },
    { f: 'left', w: D, h: H, t: `${at} rotateY(-90deg) translateZ(${W / 2}px)` },
    { f: 'top', w: W, h: D, t: `${at} rotateX(90deg) translateZ(${H / 2}px)` },
    { f: 'bottom', w: W, h: D, t: `${at} rotateX(-90deg) translateZ(${H / 2}px)` },
  ]
  const edge = TONE_EDGE[b.tone]
  const dashed = b.tone === 'ghost' || b.kind === 'limit'
  const strong = b.tone === 'focus' || b.tone === 'preview' || b.tone === 'bad'
  return (
    <>
      {faces.map(({ f, w, h, t }) => {
        // 케이스 안쪽 면에 부품이 가리지 않게 — 유리·메시 면은 테두리만 또렷하게
        const style: CSSProperties = {
          position: 'absolute',
          left: 0,
          top: 0,
          width: w,
          height: h,
          marginLeft: -w / 2,
          marginTop: -h / 2,
          transform: t,
          background: faceFill(b, f),
          boxShadow: b.kind === 'shell' || b.tone === 'ghost' || b.kind === 'limit' || b.kind === 'over' ? undefined : `inset 0 0 0 9999px rgba(0,0,0,${SHADE[f]})`,
          outline: `${strong ? 2 : 1}px ${dashed ? 'dashed' : 'solid'} ${edge}`,
          outlineOffset: -1,
          backgroundImage:
            b.kind === 'shell' && f === 'front'
              ? 'radial-gradient(rgba(255,255,255,0.16) 1px, transparent 1.4px)'
              : b.kind === 'tower' && (f === 'front' || f === 'back' || f === 'left')
                ? 'repeating-linear-gradient(0deg, rgba(0,0,0,0.18) 0 1px, transparent 1px 4px)'
                : b.kind === 'card' && f === 'bottom' && b.tone !== 'ghost' && b.tone !== 'bad'
                  ? 'radial-gradient(circle at 50% 50%, #50555c 0 30%, transparent 31%)'
                  : undefined,
          backgroundSize: b.kind === 'shell' && f === 'front' ? '6px 6px' : b.kind === 'card' && f === 'bottom' ? `${Math.max(20, w / 3)}px 100%` : undefined,
          backgroundRepeat: b.kind === 'card' && f === 'bottom' ? 'repeat-x' : undefined,
          cursor: b.kind === 'limit' ? undefined : 'pointer',
        }
        return <div key={f} style={style} data-cat={b.kind === 'limit' ? undefined : b.cat} onClick={() => b.kind !== 'limit' && onPick(b.cat)} />
      })}
    </>
  )
}

const LABEL_TONE: Record<Tone, string> = {
  case: 'bg-white text-[#272727] border-[#e2e2e2]',
  part: 'bg-white text-[#272727] border-[#e2e2e2]',
  focus: 'bg-white text-(--color-accent) border-(--color-accent)',
  preview: 'bg-[#1e8a3c] text-white border-[#1e8a3c]',
  bad: 'bg-(--color-accent) text-white border-(--color-accent)',
  ghost: 'bg-white text-(--color-accent) border-(--color-accent) border-dashed',
}

export function AssemblyStage({
  scene,
  onPick,
  topLeft,
  banner,
  height = 520,
}: {
  scene: Scene
  onPick: (c: Category) => void
  /** 왼쪽 위 딱지(조립 상태 · 선택한 부품) */
  topLeft?: ReactNode
  /** 가운데 위 띠 — '그래픽카드를 담았어요 · 성능 +44' 같은 결과 */
  banner?: ReactNode
  height?: number
}) {
  const [view, setView] = useState<{ yaw: number; pitch: number }>({ yaw: VIEWS.all.yaw, pitch: VIEWS.all.pitch })
  const [zoom, setZoom] = useState(1)
  const [spin, setSpin] = useState(false)
  const box = useRef<HTMLDivElement>(null)
  const drag = useRef<{ x: number; y: number; moved: boolean } | null>(null)

  // 한 바퀴 — 360° 돌고 멈춘다
  useEffect(() => {
    if (!spin) return
    let left = 360
    let raf = 0
    let last = performance.now()
    const step = (now: number) => {
      const d = Math.min(left, ((now - last) / 1000) * 90)
      last = now
      left -= d
      setView((v) => ({ ...v, yaw: v.yaw + d }))
      if (left > 0) raf = requestAnimationFrame(step)
      else setSpin(false)
    }
    raf = requestAnimationFrame(step)
    return () => cancelAnimationFrame(raf)
  }, [spin])

  // 스크롤로 확대·축소 — 무대를 한 번 누른 뒤(또는 Ctrl+스크롤)에만. 그냥 지나가며 굴린 스크롤은 페이지를 내린다.
  // 페이지가 같이 내려가지 않게 passive 가 아닌 리스너로 막는다
  const active = useRef(false)
  useEffect(() => {
    const el = box.current
    if (!el) return
    const onWheel = (e: WheelEvent) => {
      if (!active.current && !e.ctrlKey) return
      e.preventDefault()
      setZoom((z) => Math.min(2.2, Math.max(0.5, z * (e.deltaY > 0 ? 0.92 : 1.08))))
    }
    el.addEventListener('wheel', onWheel, { passive: false })
    return () => el.removeEventListener('wheel', onWheel)
  }, [])

  const { w, h, d } = scene.size
  const k = (height * 0.72) / Math.max(h, d * 0.95, w)
  const viewKey = (Object.keys(VIEWS) as ViewKey[]).find((key) => {
    const v = VIEWS[key]
    return Math.abs((((view.yaw - v.yaw) % 360) + 360) % 360) < 0.5 && Math.abs(view.pitch - v.pitch) < 0.5
  })

  const anchors = scene.anchors
    .map((a) => ({ a, p: project(a.x * k, a.y * k, a.z * k, view.yaw, view.pitch, zoom) }))
    .sort((p, q) => p.p.depth - q.p.depth)

  return (
    <div className="relative overflow-hidden rounded-[22px] bg-[radial-gradient(ellipse_at_50%_35%,#ffffff_0%,#eef0f2_60%,#e3e6e9_100%)]" style={{ height }}>
      <div
        ref={box}
        className="absolute inset-0 touch-none select-none cursor-grab active:cursor-grabbing"
        style={{ perspective: PERSPECTIVE }}
        onPointerDown={(e) => {
          drag.current = { x: e.clientX, y: e.clientY, moved: false }
          active.current = true
          setSpin(false)
        }}
        onPointerMove={(e) => {
          const g = drag.current
          if (!g || !(e.buttons & 1)) return
          const dx = e.clientX - g.x, dy = e.clientY - g.y
          if (!g.moved && Math.abs(dx) + Math.abs(dy) < 4) return
          if (!g.moved) (e.currentTarget as HTMLElement).setPointerCapture(e.pointerId)
          g.moved = true
          g.x = e.clientX
          g.y = e.clientY
          setView((v) => ({ yaw: v.yaw + dx * 0.4, pitch: Math.max(-89, Math.min(25, v.pitch - dy * 0.3)) }))
        }}
        onPointerLeave={() => (active.current = false)}
        onPointerUp={() => {
          // click 은 pointerup 다음에 온다 — 그때까지 '끌었다'를 남겨 둔다
          setTimeout(() => (drag.current = null))
        }}
        onClickCapture={(e) => {
          // 끌어서 돌린 뒤 손을 뗀 것은 '누름'이 아니다
          if (drag.current?.moved) e.stopPropagation()
        }}
      >
        {/* 바닥 그림자 */}
        <div
          aria-hidden
          className="absolute left-1/2 rounded-[50%] bg-black/10 blur-xl"
          style={{ width: d * k * 1.1 * zoom, height: 46 * zoom, top: `calc(50% + ${(h * k * zoom) / 2 - 6}px)`, transform: 'translateX(-50%)' }}
        />
        <div
          className="absolute left-1/2 top-1/2"
          style={{ transformStyle: 'preserve-3d', transform: `scale(${zoom}) rotateX(${view.pitch}deg) rotateY(${view.yaw}deg)`, width: 0, height: 0 }}
        >
          {scene.boxes.map((b) => (
            <BoxFaces key={b.key} b={b} k={k} onPick={onPick} />
          ))}
        </div>
        {/* 이름표 — 뒤에 있는 것부터 그려 앞의 것이 위에 온다 */}
        {anchors.map(({ a, p }, i) => (
          <button
            key={a.cat + i}
            type="button"
            onClick={() => onPick(a.cat)}
            className={'absolute z-10 -translate-y-1/2 inline-flex items-center gap-1.5 whitespace-nowrap rounded-full border px-2.5 h-7 text-[12px] font-bold shadow-sm ' + LABEL_TONE[a.tone]}
            style={{ left: `calc(50% + ${p.x}px)`, top: `calc(50% + ${p.y}px)` }}
          >
            <span className={'inline-block w-2 h-2 rounded-full ' + (a.tone === 'preview' || a.tone === 'bad' ? 'bg-white' : 'bg-(--color-accent)')} aria-hidden />
            {a.label}
          </button>
        ))}
      </div>

      <div className="pointer-events-none absolute inset-x-4 top-4 flex items-start gap-2">
        <div className="pointer-events-auto flex items-center gap-2">{topLeft}</div>
        <div className="pointer-events-auto ml-auto inline-flex items-center gap-0.5 rounded-xl bg-white/90 p-1 shadow-sm">
          {(Object.keys(VIEWS) as ViewKey[]).map((key) => (
            <button
              key={key}
              type="button"
              aria-pressed={viewKey === key}
              onClick={() => setView({ yaw: VIEWS[key].yaw, pitch: VIEWS[key].pitch })}
              className={'h-7 px-3 rounded-lg text-[12px] font-bold ' + (viewKey === key ? 'bg-[#272727] text-white' : 'text-[#555] hover:text-text')}
            >
              {VIEWS[key].label}
            </button>
          ))}
        </div>
      </div>
      {banner && <div className="pointer-events-none absolute inset-x-0 top-16 flex justify-center">{banner}</div>}

      <div className="pointer-events-none absolute inset-x-4 bottom-4 flex flex-wrap items-center gap-2 text-[12px] text-[#474747]">
        <span className="rounded-full bg-white/90 px-3 h-7 inline-flex items-center shadow-sm">⟷ 드래그해서 돌려보기</span>
        <span className="rounded-full bg-white/90 px-3 h-7 inline-flex items-center shadow-sm">＋− 누른 뒤 스크롤로 확대·축소</span>
        <button
          type="button"
          onClick={() => setSpin(true)}
          className="pointer-events-auto rounded-full bg-white/90 px-3 h-7 inline-flex items-center shadow-sm font-bold hover:text-(--color-accent)"
        >
          360° 한 바퀴 보기
        </button>
        <div className="pointer-events-auto ml-auto inline-flex items-center gap-2 rounded-full bg-white/90 px-2 h-7 shadow-sm tabular-nums">
          <button type="button" aria-label="축소" onClick={() => setZoom((z) => Math.max(0.5, z / 1.15))} className="ix-icon w-5 h-5 rounded-full font-bold">
            −
          </button>
          <span className="w-10 text-center font-bold">{Math.round(zoom * 100)}%</span>
          <button type="button" aria-label="확대" onClick={() => setZoom((z) => Math.min(2.2, z * 1.15))} className="ix-icon w-5 h-5 rounded-full font-bold">
            +
          </button>
        </div>
      </div>
    </div>
  )
}
