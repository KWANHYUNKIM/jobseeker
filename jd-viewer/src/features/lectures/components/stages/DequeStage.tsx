import type { DequeState } from '../../utils/gen/deque'

// 덱 그림 — 위: 수 배열 a(창 안 칸 번호는 파란 윗줄, 지금 칸 코랄), 가운데: 덱(앞 ← → 뒤, 칸 번호와 값),
// 배열 덱은 int[] dq 칸 그대로(head·tail), 아래: 창마다 확정된 최솟값.
// 색: 코랄 = 지금, 파랑 = 덱에서 기다림, 초록 = 확정된 최솟값, 점선 = 빈 칸·창 밖(흐린 수 = 빼고 남은 옛 값).
const CELL = 'grid h-9 min-w-0 place-items-center rounded-md border-2 font-mono text-[15px] font-semibold'
const NOW = 'border-(--color-accent) bg-(--color-accent) text-white'
const NOW_WEAK = 'border-(--color-accent) bg-(--color-accent-weak) text-[#272727]'
const WAIT = 'border-[#0a58a8] bg-white text-[#272727]'
const DONE = 'border-[#1b7a44] bg-[#e8f4ec] text-[#272727]'
const STALE = 'border-dashed border-[#d4d4d4] bg-[#f7f7f7] text-[#767676]'
const EMPTY = 'border-dashed border-[#e2e2e2] bg-white text-transparent'
const OUT = 'border-[#e2e2e2] bg-white text-[#767676]'

function aTone(s: DequeState, j: number): string {
  if (s.mode === 'naive') {
    if (s.hot === 'scan' && j === s.j) return NOW
    if (s.hot === 'min' && s.win && s.a[j] === s.m && j >= s.win[0] && j <= s.win[1]) return NOW_WEAK
  } else {
    if (j === s.i && (s.hot === 'push' || s.hot === 'back')) return NOW
    if (s.hot === 'min' && j === s.dq[0]) return NOW_WEAK
    if (s.gone && j === s.gone.idx) return STALE
    if (s.dq.includes(j)) return WAIT
  }
  if (s.win && j >= s.win[0] && j <= s.win[1]) return WAIT
  return OUT
}

export function DequeStage({ s }: { s: DequeState }) {
  const n = s.a.length
  const cols = { gridTemplateColumns: `52px repeat(${n}, minmax(0, 1fr))` }
  const inWin = (j: number) => !!s.win && j >= s.win[0] && j <= s.win[1]
  // 덱 줄: 앞에서 뺀 것은 맨 앞에, 뒤에서 뺀 것은 맨 뒤에 흐리게 남긴다
  const row: { idx: number; ghost: boolean }[] = s.dq.map((idx) => ({ idx, ghost: false }))
  if (s.gone?.side === 'front') row.unshift({ idx: s.gone.idx, ghost: true })
  if (s.gone?.side === 'back') row.push({ idx: s.gone.idx, ghost: true })
  const lastIdx = s.dq.length - 1
  const note = s.mode === 'naive' ? `비교 compare = ${s.compare}${s.m != null ? ` · 지금 최솟값 m = ${s.m}` : ''}`
    : `앞 빼기 ${s.popFront} · 뒤 빼기 ${s.popBack}${s.mode === 'linked' ? ` · 만든 노드 ${s.node}개` : ''}${s.mode === 'array' ? ` · head ${s.head} · tail ${s.tail}` : ''}`
  return (
    <div className="grid h-full w-full min-w-0 content-center gap-1.5">
      <div className="grid items-center gap-1" style={cols}>
        <span className="text-[13px] text-[#666]">a</span>
        {s.a.map((v, j) => <span key={j} className={CELL + ' ' + aTone(s, j)}>{v}</span>)}
      </div>
      <div className="mb-1 grid gap-1 font-mono text-[13px] text-[#767676]" style={cols}>
        <span>칸</span>
        {s.a.map((_, j) => (
          <span key={j} className={'text-center' + (inWin(j) ? ' border-t-2 border-[#0a58a8] font-semibold text-[#0a58a8]' : ' border-t-2 border-transparent')}>{j}</span>
        ))}
      </div>
      {s.mode === 'array' && (
        <>
          <div className="grid items-center gap-1" style={cols}>
            <span className="text-[13px] text-[#666]">int[] dq</span>
            {s.slots.map((v, j) => {
              const live = j >= s.head && j < s.tail
              const tone = live ? (s.hot === 'push' && j === s.tail - 1 ? NOW : WAIT) : v != null ? STALE : EMPTY
              return <span key={j} className={CELL + ' ' + tone}>{v ?? '·'}</span>
            })}
          </div>
          <div className="mb-1 grid gap-1 font-mono text-[13px] text-[#767676]" style={cols}>
            <span>dq 칸</span>
            {s.slots.map((_, j) => <span key={j} className="text-center">{j}<span className="text-[#3c377a]">{(j === s.head ? 'h' : '') + (j === s.tail ? 't' : '')}</span></span>)}
          </div>
        </>
      )}
      {s.mode !== 'naive' && (
        <>
          <div className="grid items-center gap-1" style={cols}>
            <span className="text-[13px] text-[#666]">덱 값</span>
            {Array.from({ length: n }, (_, j) => {
              const c = row[j]
              if (!c) return <span key={j} className={CELL + ' ' + EMPTY}>·</span>
              const tone = c.ghost ? STALE + ' line-through' : s.hot === 'push' && c.idx === s.i ? NOW : s.hot === 'min' && c.idx === s.dq[0] ? NOW_WEAK : WAIT
              return <span key={j} className={CELL + ' ' + tone}>{s.a[c.idx]}</span>
            })}
          </div>
          <div className="grid gap-1 font-mono text-[13px] text-[#767676]" style={cols}>
            <span>칸 번호</span>
            {Array.from({ length: n }, (_, j) => {
              const c = row[j]
              const tag = c && !c.ghost ? (s.dq[0] === c.idx ? '앞' : s.dq[lastIdx] === c.idx ? '뒤' : '') : ''
              return <span key={j} className="text-center">{c ? c.idx : ''}<span className="text-[#3c377a]">{tag}</span></span>
            })}
          </div>
        </>
      )}
      <div className="grid items-center gap-1" style={cols}>
        <span className="text-[13px] text-[#666]">최솟값</span>
        {Array.from({ length: n }, (_, j) => {
          const v = s.mins[j]
          const tone = v == null ? EMPTY : j === s.mins.length - 1 && s.hot === 'min' ? NOW_WEAK : DONE
          return <span key={j} className={CELL + ' ' + tone}>{v ?? '·'}</span>
        })}
      </div>
      <p className="text-[13px] text-[#666] [word-break:keep-all] lg:mt-1">
        {s.win ? `창 [${s.win[0]}…${s.win[1]}] · ` : ''}{note}
      </p>
    </div>
  )
}
