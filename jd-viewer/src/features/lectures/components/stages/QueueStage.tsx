import type { QueueState } from '../../utils/gen/queue'

// 큐 그림 — 원형 배열 큐는 칸 n개를 고리로(head·tail 바늘), 당기기는 int[] q 한 줄, 모두 아래에 '줄(앞 → 뒤)'과 '나간 순서'.
// 색: 코랄 = 지금(방금 넣은 칸 · 나간 사람), 파랑 = 큐에서 기다림, 초록 = 나간 사람, 점선 = 빈 칸(흐린 수 = 빼고 남은 옛 값).
const CELL = 'grid h-9 min-w-0 place-items-center rounded-md border-2 font-mono text-[15px] font-semibold'
const NOW = 'border-(--color-accent) bg-(--color-accent) text-white'
const NOW_WEAK = 'border-(--color-accent) bg-(--color-accent-weak) text-[#272727]'
const WAIT = 'border-[#0a58a8] bg-white text-[#272727]'
const DONE = 'border-[#1b7a44] bg-[#e8f4ec] text-[#272727]'
const STALE = 'border-dashed border-[#d4d4d4] bg-[#f7f7f7] text-[#767676]'
const EMPTY = 'border-dashed border-[#e2e2e2] bg-white text-transparent'

/** int[] q 칸 j 의 색 — 원형 큐는 head 부터 size 칸이 살아 있고, 당기기는 0 … size−1 */
function slotTone(s: QueueState, j: number, v: number | null): string {
  if (j === s.at && s.hot) return NOW
  if (s.mode === 'circle') {
    if (s.hot === 'out' && j === (s.head - 1 + s.n) % s.n) return NOW_WEAK
    if ((j - s.head + s.n) % s.n < s.size) return WAIT
  } else if (j < s.size) return WAIT
  return v != null ? STALE : EMPTY
}

function Ring({ s }: { s: QueueState }) {
  const R = 64
  const C = 84
  return (
    <div className="hidden shrink-0 flex-col items-center gap-1 lg:flex">
      <div className="relative h-[168px] w-[168px]">
        <div className="absolute inset-[30px] grid place-items-center rounded-full border-2 border-dashed border-[#e2e2e2] text-center text-[13px] leading-5 text-[#666]">
          <span>head {s.head}<br />tail {s.tail}</span>
        </div>
        {s.slots.map((v, j) => {
          const ang = (-90 + (j * 360) / s.n) * (Math.PI / 180)
          const tone = slotTone(s, j, v)
          const tag = [j === s.head ? 'h' : '', j === s.tail ? 't' : ''].join('')
          return (
            <div key={j} className={'absolute flex h-[36px] w-[36px] flex-col items-center justify-center rounded-md border-2 leading-4 ' + tone}
              style={{ left: C + R * Math.cos(ang) - 18, top: C + R * Math.sin(ang) - 18 }}>
              <span className="font-mono text-[15px] font-semibold">{v ?? '·'}</span>
              <span className="font-mono text-[13px] leading-3"><span className="text-[#767676]">{j}</span>{tag && <span className="text-[#3c377a]">{tag}</span>}</span>
            </div>
          )
        })}
      </div>
      <p className="text-[13px] text-[#666]">int[] q 칸 {s.n}개 · h = head · t = tail</p>
    </div>
  )
}

export function QueueStage({ s }: { s: QueueState }) {
  const cols = { gridTemplateColumns: `40px repeat(${s.n}, minmax(0, 1fr))` }
  const lastIn = s.hot === 'offer' || s.hot === 'rotate' ? s.items.length - 1 : -1
  const linked = s.mode === 'linked'
  const note = s.mode === 'circle' ? `뒤로 보내기 ${s.rotate}번 · head 가 감긴 횟수 wrap = ${s.wrap}`
    : s.mode === 'shift' ? `당긴 칸 수 shift = ${s.shift} · 뒤로 보내기 ${s.rotate}번`
      : linked ? `만든 노드 ${s.node}개 · 뒤로 보내기 ${s.rotate}번` : `뒤로 보내기 ${s.rotate}번 · 속은 원형 배열`
  return (
    <div className="flex h-full min-w-0 flex-col items-center justify-center gap-2 lg:flex-row lg:gap-6">
      {s.mode === 'circle' && <Ring s={s} />}
      <div className="grid w-full min-w-0 flex-1 content-center gap-1.5">
        {(s.mode === 'shift' || s.mode === 'circle') && (
          // 당기기는 늘, 원형 큐는 작은 화면에서만(큰 화면은 고리) int[] q 를 한 줄로
          <div className={'grid gap-1' + (s.mode === 'circle' ? ' lg:hidden' : '')}>
            <div className="grid items-center gap-1" style={cols}>
              <span className="text-[13px] text-[#666]">q</span>
              {s.slots.map((v, j) => <span key={j} className={CELL + ' ' + slotTone(s, j, v)}>{v ?? '·'}</span>)}
            </div>
            <div className="mb-1 grid gap-1 font-mono text-[13px] text-[#767676]" style={cols}>
              <span>칸</span>
              {s.slots.map((_, j) => <span key={j} className="text-center">{j}{s.mode === 'circle' ? <span className="text-[#3c377a]">{(j === s.head ? 'h' : '') + (j === s.tail ? 't' : '')}</span> : j === 0 ? '앞' : ''}</span>)}
            </div>
          </div>
        )}
        <div className="grid items-center gap-1" style={cols}>
          <span className="text-[13px] text-[#666]">줄</span>
          {Array.from({ length: s.n }, (_, j) => {
            const v = s.items[j]
            const tone = v == null ? EMPTY : j === lastIn ? NOW : WAIT
            return <span key={j} className={CELL + ' ' + tone}>{v ?? '·'}</span>
          })}
        </div>
        <div className="grid gap-1 font-mono text-[13px] text-[#767676]" style={cols}>
          <span />
          {Array.from({ length: s.n }, (_, j) => (
            <span key={j} className="text-center text-[#3c377a]">{s.items.length > 0 && j === 0 ? '앞' : s.items.length > 0 && j === s.items.length - 1 ? '뒤' : ''}</span>
          ))}
        </div>
        <div className="grid items-center gap-1" style={cols}>
          <span className="text-[13px] text-[#666]">나감</span>
          {Array.from({ length: s.n }, (_, j) => {
            const v = s.out[j]
            const tone = v == null ? EMPTY : j === s.out.length - 1 && s.hot === 'out' ? NOW_WEAK : DONE
            return <span key={j} className={CELL + ' ' + tone}>{v ?? '·'}</span>
          })}
        </div>
        <p className="text-[13px] text-[#666] [word-break:keep-all] lg:mt-1">
          {s.r != null ? `${s.r} / ${s.k} 번째를 세는 중 · ` : ''}{note}
        </p>
      </div>
    </div>
  )
}
