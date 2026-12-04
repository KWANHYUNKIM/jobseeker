import type { TreeState } from '../../utils/gen/tree'

// 트리 순회 그림 — 위: 나무(이진 나무는 가로 순서 = 중위 순서), 아래: 나무를 적은 자료구조(L·R 배열 · left·right 참조 · parent 배열과 간선)와
// 호출 스택(또는 직접 만든 스택·큐), 그리고 지금까지 적은 순서 줄(전위·중위·후위 또는 레벨).
// 색: 코랄 = 지금 보는 노드·방금 적은 칸, 연한 코랄 = 함께 보는 이웃·막 넣은 자식, 파랑 = 스택·큐에서 기다림, 초록 = 끝, 회색 = 아직.
const CELL = 'grid h-7 min-w-0 place-items-center rounded-md border-2 font-mono text-[15px] font-semibold leading-tight lg:h-8'
const NOW = 'border-(--color-accent) bg-(--color-accent) text-white'
const NOW_WEAK = 'border-(--color-accent) bg-(--color-accent-weak) text-[#272727]'
const WAIT = 'border-[#0a58a8] bg-white text-[#272727]'
const DONE = 'border-[#1b7a44] bg-[#e8f4ec] text-[#272727]'
const EMPTY = 'border-dashed border-[#e2e2e2] bg-white text-[#b5b5b5]'
const IDLE = 'border-[#e2e2e2] bg-white text-[#767676]'

function tone(s: TreeState, v: number): string {
  if (s.cur === v) return NOW
  if (s.from === v) return NOW_WEAK
  if (s.mode === 'level') {
    if (s.queue.includes(v)) return WAIT
    if (s.level.includes(v)) return DONE
    return IDLE
  }
  if (s.path.includes(v)) return WAIT
  if (s.post.includes(v)) return DONE
  return IDLE
}

/** 그림에 그을 간선 [부모, 자식, 알아냈나] */
function lines(s: TreeState): [number, number, boolean][] {
  if (s.mode !== 'level') {
    const out: [number, number, boolean][] = []
    for (let v = 1; v <= s.n; v++) for (const c of [s.L[v], s.R[v]]) if (c) out.push([v, c, true])
    return out
  }
  return s.edges.map(([a, b]) => {
    const [p, c] = s.pos[a].d < s.pos[b].d ? [a, b] : [b, a]
    return [p, c, s.parent[c] === p]
  })
}

function Tree({ s }: { s: TreeState }) {
  const levels = Math.max(...s.pos.slice(1).map((p) => p.d)) + 1
  const cy = (d: number) => (d + 0.42) * 10
  const hot = (a: number, b: number) => (s.cur === a && s.from === b) || (s.cur === b && s.from === a)
  return (
    <div className="relative mx-auto w-full max-w-[460px] [--row:30px] lg:[--row:52px]" style={{ height: `calc(var(--row) * ${levels})` }}>
      <svg className="absolute inset-0 h-full w-full" viewBox={`0 0 100 ${levels * 10}`} preserveAspectRatio="none" aria-hidden>
        {lines(s).map(([p, c, known]) => (
          <line key={`${p}-${c}`} x1={s.pos[p].x * 100} y1={cy(s.pos[p].d)} x2={s.pos[c].x * 100} y2={cy(s.pos[c].d)}
            stroke={hot(p, c) ? 'var(--color-accent)' : known ? '#9a9a9a' : '#d6d6d6'} strokeWidth={hot(p, c) ? 3 : 2}
            strokeDasharray={known ? undefined : '4 4'} vectorEffect="non-scaling-stroke" />
        ))}
      </svg>
      {s.pos.slice(1).map((p, i) => (
        <span key={i + 1} className={'absolute grid h-7 w-7 -translate-x-1/2 place-items-center rounded-full border-2 font-mono text-[13px] font-semibold lg:h-10 lg:w-10 lg:text-[15px] ' + tone(s, i + 1)}
          style={{ left: `${p.x * 100}%`, top: `calc(var(--row) * ${p.d})` }}>{i + 1}</span>
      ))}
    </div>
  )
}

/** wide = 큰 화면에서만 보이는 줄(작은 화면은 칸이 좁아 나무 + 순서 줄만) */
function Row({ label, cols, cells, wide }: { label: string; cols: React.CSSProperties; cells: { v: string | number; c: string }[]; wide?: boolean }) {
  return (
    <div className={(wide ? 'hidden lg:grid' : 'grid') + ' items-center gap-1'} style={cols}>
      <span className="truncate text-[13px] text-[#666]">{label}</span>
      {cells.map((x, k) => <span key={k} className={CELL + ' ' + x.c}>{x.v}</span>)}
    </div>
  )
}

export function TreeStage({ s }: { s: TreeState }) {
  const n = s.n
  const cols = { gridTemplateColumns: `52px repeat(${n}, minmax(0, 1fr))` }
  const ids = Array.from({ length: n }, (_, k) => k + 1)
  const colTone = (v: number) => (s.cur === v ? NOW_WEAK : s.from === v ? NOW_WEAK : IDLE)
  /** 적은 순서 줄: 방금 적은 칸은 코랄 */
  const seq = (xs: number[], key: TreeState['write']) => ids.map((_, k) => ({
    v: xs[k] ?? '·', c: xs[k] == null ? EMPTY : s.write === key && k === xs.length - 1 ? NOW : DONE,
  }))
  const head = (wide: boolean) => (
    <div className={(wide ? 'hidden lg:grid' : 'grid') + ' gap-1 font-mono text-[13px] text-[#767676]'} style={cols}>
      <span>노드</span>
      {ids.map((v) => <span key={v} className={'text-center ' + (s.cur === v ? 'font-semibold text-[#3c377a]' : '')}>{v}</span>)}
    </div>
  )

  if (s.mode === 'level') {
    const note = `이웃 확인 check = ${s.check} · 점선 = 아직 부모를 모르는 간선 · 큐는 왼쪽이 맨 앞`
    return (
      <div className="grid h-full w-full min-w-0 content-center gap-1 lg:gap-1.5">
        <Row wide label="간선" cols={cols} cells={ids.map((_, k) => {
          const e = s.edges[k]
          const on = e && ((e[0] === s.cur && e[1] === s.from) || (e[1] === s.cur && e[0] === s.from))
          return { v: e ? `${e[0]}-${e[1]}` : '', c: e ? (on ? NOW_WEAK : IDLE) + ' text-[13px]' : 'border-transparent' }
        })} />
        <div className="min-w-0 lg:py-1"><Tree s={s} /></div>
        {head(false)}
        <Row label="parent" cols={cols} cells={ids.map((v) => ({ v: s.parent[v] === 0 ? '·' : s.parent[v], c: s.parent[v] === 0 ? EMPTY : s.write === 'parent' && s.cur === v ? NOW : DONE }))} />
        <Row label="큐" cols={cols} cells={ids.map((_, k) => ({ v: s.queue[k] ?? '·', c: s.queue[k] == null ? EMPTY : WAIT }))} />
        <Row label="레벨" cols={cols} cells={seq(s.level, 'level')} />
        <p className="hidden text-[13px] text-[#666] [word-break:keep-all] lg:block">{note}</p>
      </div>
    )
  }

  const isNode = s.mode === 'node'
  const stackCells = ids.map((_, k) => {
    const v = s.path[k]
    if (v == null) return { v: '·', c: EMPTY }
    const top = k === s.path.length - 1
    const label = v === 0 ? (isNode ? '∅' : '0') : s.mode === 'stack' ? `${v}:${s.steps[k]}` : v
    return { v: label, c: top ? (v === 0 ? NOW_WEAK : NOW) : WAIT }
  })
  const note = s.mode === 'stack'
    ? `push = ${s.push} · 스택 최대 ${s.max}칸 · 스택 칸 = 노드:단계(0 처음 · 1 왼쪽 끝 · 2 오른쪽 끝)`
    : `함수 호출 call = ${s.call} · 가로 순서가 곧 중위 순서 · 스택은 왼쪽이 맨 아래`
  return (
    <div className="grid h-full w-full min-w-0 content-center gap-1 lg:gap-1.5">
      <div className="min-w-0 lg:py-1"><Tree s={s} /></div>
      {head(true)}
      <Row wide label={isNode ? 'left' : 'L'} cols={cols} cells={ids.map((v) => ({ v: s.L[v] || (isNode ? '∅' : 0), c: colTone(v) }))} />
      <Row wide label={isNode ? 'right' : 'R'} cols={cols} cells={ids.map((v) => ({ v: s.R[v] || (isNode ? '∅' : 0), c: colTone(v) }))} />
      <Row label={s.mode === 'stack' ? 'st' : '호출'} cols={cols} cells={stackCells} />
      <Row label="전위" cols={cols} cells={seq(s.pre, 'pre')} />
      <Row label="중위" cols={cols} cells={seq(s.ino, 'in')} />
      <Row label="후위" cols={cols} cells={seq(s.post, 'post')} />
      <p className="hidden text-[13px] text-[#666] [word-break:keep-all] lg:block">{note}</p>
    </div>
  )
}
