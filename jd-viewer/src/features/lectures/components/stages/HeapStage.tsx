import type { HeapState } from '../../utils/gen/heap'

// 힙 그림 — 위: 넣을 수 a(지금 넣는 수 코랄), 가운데: 같은 배열 h 를 나무로 읽은 그림(k번 칸의 자식 = 2k+1 · 2k+2),
// 아래: 힙 배열 h 그대로(칸 번호), 꺼낸 값. ArrayList 훑기는 나무 없이 줄 하나.
// 색: 코랄 = 지금 움직이는 값, 연한 코랄 = 함께 비교한 칸, 파랑 = 힙에 든 값, 초록 = 꺼낸 값, 점선 = 빈 칸.
const CELL = 'grid min-w-0 place-items-center rounded-md border-2 font-mono font-semibold leading-tight'
const NOW = 'border-(--color-accent) bg-(--color-accent) text-white'
const NOW_WEAK = 'border-(--color-accent) bg-(--color-accent-weak) text-[#272727]'
const WAIT = 'border-[#0a58a8] bg-white text-[#272727]'
const DONE = 'border-[#1b7a44] bg-[#e8f4ec] text-[#272727]'
const EMPTY = 'border-dashed border-[#e2e2e2] bg-white text-[#b5b5b5]'
const OUT = 'border-[#e2e2e2] bg-white text-[#767676]'

function tone(s: HeapState, k: number): string {
  if (k >= s.h.length) return EMPTY
  if (s.mode === 'list') {
    if (s.j === k) return NOW
    if (s.best === k) return NOW_WEAK
    if (s.cur === k) return NOW
    return WAIT
  }
  if (s.cur === k) return NOW
  if (s.pair.includes(k)) return NOW_WEAK
  return WAIT
}

function Tree({ s }: { s: HeapState }) {
  const n = s.h.length
  const cap = s.a.length
  const levels = Math.max(1, Math.floor(Math.log2(Math.max(1, cap))) + 1)
  const depthOf = (k: number) => Math.floor(Math.log2(k + 1))
  const xOf = (k: number) => {
    const d = depthOf(k)
    const pos = k - (2 ** d - 1)
    return ((pos + 0.5) / 2 ** d) * 100
  }
  const cy = (d: number) => (d + 0.42) * 10
  return (
    <div className="relative mx-auto w-full max-w-[460px] [--row:36px] lg:[--row:58px]" style={{ height: `calc(var(--row) * ${levels})` }}>
      <svg className="absolute inset-0 h-full w-full" viewBox={`0 0 100 ${levels * 10}`} preserveAspectRatio="none" aria-hidden>
        {Array.from({ length: n }, (_, k) => {
          if (k === 0) return null
          const p = Math.floor((k - 1) / 2)
          const hot = s.sw.includes(k) && s.sw.includes(p)
          return <line key={k} x1={xOf(p)} y1={cy(depthOf(p))} x2={xOf(k)} y2={cy(depthOf(k))} stroke={hot ? 'var(--color-accent)' : '#b5b5b5'} strokeWidth={hot ? 3 : 2} vectorEffect="non-scaling-stroke" />
        })}
      </svg>
      {n === 0 && <p className="absolute inset-x-0 top-2 text-center text-[15px] text-[#767676]">빈 힙(size = 0)</p>}
      {s.h.map((v, k) => (
        <span key={k} className="absolute grid -translate-x-1/2 justify-items-center" style={{ left: `${xOf(k)}%`, top: `calc(var(--row) * ${depthOf(k)})` }}>
          <span className={'grid h-7 w-7 place-items-center rounded-full border-2 font-mono text-[13px] font-semibold lg:h-10 lg:w-10 lg:text-[15px] ' + tone(s, k)}>{v}</span>
          <span className="hidden font-mono text-[13px] leading-none text-[#767676] lg:block">{k}</span>
        </span>
      ))}
    </div>
  )
}

export function HeapStage({ s }: { s: HeapState }) {
  const n = s.a.length
  const cols = { gridTemplateColumns: `44px repeat(${n}, minmax(0, 1fr))` }
  const list = s.mode === 'list'
  const word = s.mode === 'max' ? '큰' : '작은'
  const note = list
    ? `비교 compare = ${s.compare} · 당겨진 칸 shift = ${s.shift} · 나무 없이 줄 하나`
    : s.mode === 'array'
      ? `비교 cmp = ${s.cmp} · 자리 바꿈 swap = ${s.swap} · 뿌리(0번) = 가장 ${word} 값`
      : `비교 compare = ${s.compare} · 뿌리(0번) = 가장 ${word} 값${s.mode === 'max' ? ' (최대 힙)' : ''}`
  return (
    <div className="grid h-full w-full min-w-0 content-center gap-1.5 lg:gap-2">
      <div className="grid items-center gap-1" style={cols}>
        <span className="text-[13px] text-[#666]">a</span>
        {s.a.map((v, j) => {
          const now = s.at === j
          // 꺼내기가 시작됐으면 모두 넣은 것, 넣는 중이면 지금보다 앞의 수만
          const pushed = s.phase === 'pop' || s.out.length > 0 || (s.at != null && j < s.at)
          return <span key={j} className={CELL + ' h-8 text-[15px] ' + (now ? NOW : pushed ? WAIT : OUT)}>{v}</span>
        })}
      </div>
      {!list && <div className="min-w-0 lg:py-1"><Tree s={s} /></div>}
      <div className="grid items-center gap-1" style={cols}>
        <span className="text-[13px] text-[#666]">{list ? 'list' : 'h'}</span>
        {Array.from({ length: n }, (_, k) => (
          <span key={k} className={CELL + ' h-8 text-[15px] ' + tone(s, k)}>{k < s.h.length ? s.h[k] : '·'}</span>
        ))}
      </div>
      <div className="grid gap-1 font-mono text-[13px] text-[#767676]" style={cols}>
        <span>칸</span>
        {Array.from({ length: n }, (_, k) => (
          <span key={k} className={'text-center ' + (list && (s.best === k || s.j === k) ? 'font-semibold text-[#3c377a]' : '')}>
            {list && s.j === k ? 'j' : list && s.best === k ? 'best' : k}
          </span>
        ))}
      </div>
      <div className="grid items-center gap-1" style={cols}>
        <span className="text-[13px] text-[#666]">꺼냄</span>
        {Array.from({ length: n }, (_, k) => {
          const v = s.out[k]
          const fresh = v != null && k === s.out.length - 1 && s.gone === v
          return <span key={k} className={CELL + ' h-8 text-[15px] ' + (v == null ? EMPTY : fresh ? NOW : DONE)}>{v ?? '·'}</span>
        })}
      </div>
      <p className="hidden text-[13px] text-[#666] [word-break:keep-all] lg:block">{note}</p>
    </div>
  )
}
