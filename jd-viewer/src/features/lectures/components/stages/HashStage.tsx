import type { HashNode, HashState, TreeDot } from '../../utils/gen/hashmap'

// 해시맵 그림 — 위: 수 배열 a(지금 보는 수 코랄), q(물어본 수 : 답), 가운데: 저장 방식마다 다른 속,
// 체이닝·HashMap = 버킷(서랍)마다 사슬(위 → 아래), TreeMap = 레드-블랙 나무(검은 칸 = 검정 노드, 흰 칸 = 빨강 노드),
// 배열 카운팅 = cnt[0…max] 칸. 아래: 비교·호출 횟수.
// 색: 코랄 = 지금, 연한 코랄 = 이번에 앞서 비교한 것, 파랑 = 들어 있는 키, 초록 = 찾은 답, 점선 = 빈 칸.
const CELL = 'grid min-w-0 place-items-center rounded-md border-2 font-mono font-semibold leading-tight'
const NOW = 'border-(--color-accent) bg-(--color-accent) text-white'
const NOW_WEAK = 'border-(--color-accent) bg-(--color-accent-weak) text-[#272727]'
const WAIT = 'border-[#0a58a8] bg-white text-[#272727]'
const DONE = 'border-[#1b7a44] bg-[#e8f4ec] text-[#272727]'
const EMPTY = 'border-dashed border-[#e2e2e2] bg-white text-[#b5b5b5]'
const OUT = 'border-[#e2e2e2] bg-white text-[#767676]'

function keyTone(s: HashState, key: number): string {
  if (s.fresh === key) return NOW
  if (s.hit === key) return DONE
  const k = s.path.indexOf(key)
  // 새 키를 단 장면이면 그 새 키만 '지금', 내려온 길은 연하게
  if (k >= 0) return k === s.path.length - 1 && s.fresh == null ? NOW : NOW_WEAK
  return WAIT
}

function Node({ s, n }: { s: HashState; n: HashNode }) {
  return (
    // 작은 화면은 '10×1' 한 줄, 큰 화면은 키 위·개수 아래 두 줄
    <span className={'flex min-w-0 items-center justify-center rounded-md border-2 font-mono font-semibold leading-tight h-8 text-[13px] lg:h-11 lg:flex-col lg:text-[15px] ' + keyTone(s, n.key)}>
      <span>{n.key}</span>
      <span className="text-[13px] font-normal">×{n.cnt}</span>
    </span>
  )
}

function Buckets({ s }: { s: HashState }) {
  const nb = s.buckets.length
  const deep = Math.max(1, ...s.buckets.map((c) => c.length))
  // 16칸은 작은 화면에서 8칸씩 두 줄
  const cls = nb > 8 ? 'grid grid-cols-8 gap-x-1 gap-y-2 lg:grid-cols-16' : 'grid grid-cols-8 gap-1'
  return (
    <div className={cls}>
      {s.buckets.map((chain, b) => {
        const open = s.bucket === b
        return (
          <div key={b} className="grid min-w-0 content-start gap-1">
            <span className={'text-center font-mono text-[13px] ' + (open ? 'rounded-sm bg-(--color-accent) font-semibold text-white' : 'text-[#767676]')}>{b}</span>
            {chain.map((n) => <Node key={n.key} s={s} n={n} />)}
            {Array.from({ length: Math.max(0, (nb > 8 ? 1 : deep) - chain.length) }, (_, j) => (
              <span key={'e' + j} className={CELL + ' h-8 text-[13px] lg:h-11 ' + (open && j === 0 && chain.length === 0 ? NOW_WEAK : EMPTY)}>·</span>
            ))}
          </div>
        )
      })}
    </div>
  )
}

function Tree({ s }: { s: HashState }) {
  const dots: TreeDot[] = s.tree
  if (!dots.length) return <p className="py-6 text-center text-[15px] text-[#767676]">빈 나무(root = null)</p>
  const n = dots.length
  const depth = Math.max(...dots.map((d) => d.depth))
  const xOf = (d: TreeDot) => ((d.rank + 0.5) / n) * 100
  // 층 높이는 CSS 변수(--row): 작은 화면 42px, 큰 화면 52px. 선은 층 단위 좌표(한 층 = 10)로 늘려 그린다
  const byKey = new Map(dots.map((d) => [d.key, d]))
  const cy = (dp: number) => (dp + 0.42) * 10
  return (
    <div className="relative mx-auto w-full max-w-[520px] [--row:42px] lg:[--row:52px]" style={{ height: `calc(var(--row) * ${depth + 1})` }}>
      <svg className="absolute inset-0 h-full w-full" viewBox={`0 0 100 ${(depth + 1) * 10}`} preserveAspectRatio="none" aria-hidden>
        {dots.map((d) => {
          const p = d.parent == null ? null : byKey.get(d.parent)
          if (!p) return null
          return <line key={d.key} x1={xOf(p)} y1={cy(p.depth)} x2={xOf(d)} y2={cy(d.depth)} stroke="#b5b5b5" strokeWidth={2} vectorEffect="non-scaling-stroke" />
        })}
      </svg>
      {dots.map((d) => {
        const tone = keyTone(s, d.key)
        const plain = tone === WAIT
        const look = plain ? (d.red ? 'border-[#0a58a8] bg-white text-[#272727]' : 'border-[#0a58a8] bg-[#272727] text-white') : tone
        return (
          <span key={d.key} className="absolute grid -translate-x-1/2 justify-items-center" style={{ left: `${xOf(d)}%`, top: `calc(var(--row) * ${d.depth})` }}>
            <span className={'grid h-8 w-8 place-items-center rounded-full border-2 font-mono text-[13px] font-semibold lg:h-10 lg:w-10 lg:text-[15px] ' + look}>{d.key}</span>
            <span className="font-mono text-[13px] leading-none text-[#666]">×{d.cnt}</span>
          </span>
        )
      })}
    </div>
  )
}

function Cells({ s }: { s: HashState }) {
  if (!s.cnt.length) {
    return <p className="py-4 text-center text-[15px] text-[#767676]">{s.max == null ? '아직 배열이 없어요. 먼저 가장 큰 값을 찾아요.' : ''}</p>
  }
  const W = 14
  const rows: number[][] = []
  for (let i = 0; i < s.cnt.length; i += W) rows.push(s.cnt.slice(i, i + W).map((_, j) => i + j))
  return (
    <div className="grid gap-1.5">
      {rows.map((r, k) => (
        <div key={k} className="grid gap-1" style={{ gridTemplateColumns: `repeat(${W}, minmax(0, 1fr))` }}>
          {r.map((x) => {
            const v = s.cnt[x]
            const tone = s.bucket === x ? (s.hot === 'answer' ? (v ? DONE : NOW_WEAK) : NOW) : v ? WAIT : EMPTY
            return (
              <span key={x} className="grid min-w-0 justify-items-center">
                <span className={CELL + ' h-8 w-full text-[15px] ' + tone}>{v}</span>
                <span className="font-mono text-[13px] text-[#767676]">{x}</span>
              </span>
            )
          })}
        </div>
      ))}
    </div>
  )
}

export function HashStage({ s }: { s: HashState }) {
  const n = s.a.length
  const cols = { gridTemplateColumns: `28px repeat(${n}, minmax(0, 1fr))` }
  const qSpan = Math.max(1, Math.floor(n / Math.max(1, s.q.length)))
  const note = s.mode === 'chain' ? `사슬 노드 비교 probe = ${s.probe} · 키 ${s.size}개 · 버킷 ${s.buckets.length}개`
    : s.mode === 'hashmap' ? `찾기 get ${s.get} · 넣기 put ${s.put} · 키 ${s.size}개 · table ${s.buckets.length}칸`
      : s.mode === 'tree' ? `나무 비교 compare = ${s.compare} · 키 ${s.tree.length}개 · 검은 원 = 검정, 흰 원 = 빨강 노드`
        : `배열 칸 ${s.cnt.length}개${s.max != null ? ` (0…${s.max})` : ''} · 쓴 칸 ${s.cnt.filter((v) => v > 0).length}개 · 비교 0번`
  return (
    <div className="grid h-full w-full min-w-0 content-center gap-1.5 lg:gap-2">
      <div className="grid items-center gap-1" style={cols}>
        <span className="text-[13px] text-[#666]">a</span>
        {s.a.map((v, j) => {
          const now = s.at?.src === 'a' && s.at.idx === j
          const seen = s.at?.src === 'q' || (s.at?.src === 'a' && j < s.at.idx) || (s.at == null && s.answers.length === s.q.length)
          return <span key={j} className={CELL + ' h-8 text-[15px] ' + (now ? NOW : seen ? WAIT : OUT)}>{v}</span>
        })}
      </div>
      <div className="grid items-center gap-1" style={cols}>
        <span className="text-[13px] text-[#666]">q</span>
        {s.q.map((x, i) => {
          const now = s.at?.src === 'q' && s.at.idx === i
          const ans = s.answers[i]
          const tone = now ? (ans == null ? NOW : NOW_WEAK) : ans != null ? DONE : OUT
          return (
            <span key={i} className={CELL + ' h-8 text-[15px] ' + tone} style={{ gridColumn: `span ${qSpan}` }}>
              {x} : {ans ?? '?'}
            </span>
          )
        })}
      </div>
      <div className="min-w-0 lg:pt-1">
        {s.mode === 'tree' ? <Tree s={s} /> : s.mode === 'array' ? <Cells s={s} /> : <Buckets s={s} />}
      </div>
      <p className="text-[13px] text-[#666] [word-break:keep-all]">{note}</p>
    </div>
  )
}
