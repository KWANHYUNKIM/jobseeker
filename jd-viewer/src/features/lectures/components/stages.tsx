import type { ArrayState, GraphState } from '../utils/frames'

// 그림 칸(작업 공간 ②열) — 그래프(BFS·DFS·다익스트라)와 배열(정렬 6종). 색: 코랄 = 지금, 파랑 = 기다림, 초록 = 끝/확정.

export interface Scene {
  directed?: boolean
  viewBox: number[]
  r: number
  levelLabels?: string[]
  nodes: { id: number; x: number; y: number }[]
  edges: number[][]
}

const same = (e: [number, number] | null, a: number, b: number, directed?: boolean) =>
  !!e && ((e[0] === a && e[1] === b) || (!directed && e[0] === b && e[1] === a))

export function GraphStage({ scene, s, dim, introStep }: { scene: Scene; s: GraphState; dim?: boolean; introStep?: number }) {
  const pos = Object.fromEntries(scene.nodes.map((n) => [n.id, n]))
  const levelY = [...new Set(scene.nodes.map((n) => n.y))]
  const R = scene.r
  const wait = s.wait ?? s.queue.filter((x): x is number => typeof x === 'number')
  return (
    <svg viewBox={scene.viewBox.join(' ')} className={'block h-full w-full transition-opacity ' + (dim ? 'opacity-40' : '')} role="img" aria-label={`그래프: 노드 ${scene.nodes.length}개`}>
      <defs>
        <marker id="arw" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="#b5b5b5" /></marker>
        <marker id="arw-now" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="var(--color-accent)" /></marker>
      </defs>
      {(scene.levelLabels ?? []).length > 0 && levelY.map((y, l) => scene.levelLabels![l] ? <text key={y} x={2} y={y + 5} className="fill-[#767676] text-[13px]">{scene.levelLabels![l]}</text> : null)}
      {scene.edges.map(([a, b, w]) => {
        const on = same(s.edge, a, b, scene.directed)
        const tree = s.tree.some(([x, y]) => same([x, y], a, b, scene.directed))
        const stroke = on ? (s.edgeMode === 'skip' ? '#b5b5b5' : 'var(--color-accent)') : tree ? '#1b7a44' : introStep === 2 ? '#3c377a' : '#d4d4d4'
        const p = pos[a], q = pos[b]
        if (!scene.directed) {
          return <line key={`${a}-${b}`} x1={p.x} y1={p.y} x2={q.x} y2={q.y} stroke={stroke} strokeWidth={on ? 3.5 : tree ? 2.5 : 2} strokeDasharray={on && s.edgeMode === 'skip' ? '6 5' : undefined} />
        }
        // 방향 있는 선: 화살표 + 무게, 서로 반대 방향 선이 있으면 살짝 휘게
        const dx = q.x - p.x, dy = q.y - p.y, len = Math.hypot(dx, dy)
        const sx = p.x + (dx / len) * R, sy = p.y + (dy / len) * R
        const ex = q.x - (dx / len) * (R + 3), ey = q.y - (dy / len) * (R + 3)
        const rev = scene.edges.some(([x, y]) => x === b && y === a)
        const bend = rev ? 16 : 0
        const mx = (sx + ex) / 2 - (dy / len) * bend, my = (sy + ey) / 2 + (dx / len) * bend
        // 무게 글자는 선의 1/3 지점(가운데에서 엇갈리는 선끼리 글자가 겹치지 않게), 선 바깥쪽으로 조금
        const t = 0.36, u = 1 - t
        const lx = u * u * sx + 2 * u * t * mx + t * t * ex - (dy / len) * 9, ly = u * u * sy + 2 * u * t * my + t * t * ey + (dx / len) * 9
        return (
          <g key={`${a}-${b}`}>
            <path d={`M${sx},${sy} Q${mx},${my} ${ex},${ey}`} fill="none" stroke={stroke} strokeWidth={on ? 3.5 : 2} strokeDasharray={on && s.edgeMode === 'skip' ? '6 5' : undefined} markerEnd={`url(#${on && s.edgeMode !== 'skip' ? 'arw-now' : 'arw'})`} />
            <text x={lx} y={ly + 4} textAnchor="middle" stroke="#fff" strokeWidth={4} paintOrder="stroke" className={'font-mono text-[13px] font-semibold ' + (on ? 'fill-(--color-accent)' : 'fill-[#666]')}>{w}</text>
          </g>
        )
      })}
      {scene.nodes.map((n) => {
        const st = s.cur === n.id ? 'now' : s.done.includes(n.id) ? 'done' : wait.includes(n.id) ? 'wait' : 'idle'
        const fill = st === 'now' ? 'var(--color-accent)' : st === 'done' ? '#1b7a44' : '#ffffff'
        const stroke = st === 'now' ? 'var(--color-accent)' : st === 'done' ? '#1b7a44' : st === 'wait' ? '#0a58a8' : introStep === 1 ? '#3c377a' : '#b5b5b5'
        const qpos = s.queue.indexOf(n.id)
        return (
          <g key={n.id}>
            <circle cx={n.x} cy={n.y} r={R} fill={fill} stroke={stroke} strokeWidth={st === 'idle' ? 2 : 3} />
            <text x={n.x} y={n.y} textAnchor="middle" dominantBaseline="central" className="font-mono text-[15px] font-semibold" fill={st === 'now' || st === 'done' ? '#fff' : '#272727'}>{n.id}</text>
            {st === 'wait' && qpos >= 0 && !s.dist && (
              <g><circle cx={n.x + 15} cy={n.y - 15} r={11} fill="#0a58a8" stroke="#fff" strokeWidth={2} /><text x={n.x + 15} y={n.y - 14.5} textAnchor="middle" dominantBaseline="central" fill="#fff" className="font-mono text-[13px] font-semibold">{qpos + 1}</text></g>
            )}
            {st === 'now' && (
              <g><rect x={n.x - 42} y={n.y - 11} width={22} height={22} rx={6} fill="var(--color-accent)" /><text x={n.x - 31} y={n.y + 0.5} textAnchor="middle" dominantBaseline="central" fill="#fff" className="font-mono text-[13px] font-semibold">v</text></g>
            )}
            {s.dist && (
              <text x={n.x + R + 4} y={n.y + R + 6} textAnchor="start" stroke="#fff" strokeWidth={4} paintOrder="stroke" className={'font-mono text-[13px] font-semibold ' + (st === 'done' ? 'fill-[#1b7a44]' : 'fill-[#0a58a8]')}>{s.dist[n.id] == null ? '∞' : s.dist[n.id]}</text>
            )}
          </g>
        )
      })}
    </svg>
  )
}

/** 배열(정렬) — 막대 높이 = 값. 계수 정렬은 바구니 그림. 병합 정렬은 아래에 tmp 줄. */
export function ArrayStage({ s, counting }: { s: ArrayState; counting?: boolean }) {
  if (counting) {
    const max = Math.max(3, ...(s.count ?? []))
    return (
      <div className="grid h-full content-center gap-5 justify-items-center">
        <Row label="입력 a" cells={s.a.map((v, i) => ({ v, tone: s.ai === i ? 'now' : 'idle' }))} />
        <div className="flex items-end gap-3">
          {(s.count ?? []).map((c, v) => (
            <div key={v} className="grid justify-items-center gap-1 text-[13px] text-[#666]">
              <div className={'grid w-9 place-items-center rounded-md border font-mono text-[15px] font-semibold text-[#272727] transition-[height] ' + (s.bk === v ? 'border-(--color-accent) bg-(--color-accent-weak)' : 'border-[#0a58a8]')} style={{ height: 14 + (c / max) * 70 }}>{c}</div>
              <span className="font-mono">{v}</span>
            </div>
          ))}
        </div>
        <p className="-mt-3 text-[13px] text-[#666]">count[값] = 그 값이 몇 개인지</p>
        <Row label="결과" cells={s.a.map((_, i) => ({ v: i < (s.out ?? []).length ? s.out![i] : null, tone: i < (s.out ?? []).length ? 'done' : 'empty' }))} />
      </div>
    )
  }
  const max = Math.max(...s.a, 1)
  const inR = (i: number) => !s.rng || (i >= s.rng[0] && i <= s.rng[1])
  return (
    <div className="flex h-full flex-col justify-center gap-2">
      <div className="flex flex-1 items-end justify-center gap-2" style={{ minHeight: 120 }}>
        {s.a.map((v, i) => {
          const tone = s.swap?.includes(i) ? 'border-(--color-accent) bg-(--color-accent) text-white' : s.cmp?.includes(i) ? 'border-(--color-accent) bg-(--color-accent-weak) text-[#272727]' : s.piv === i ? 'border-[#3c377a] border-dashed bg-white text-[#272727]' : s.fin?.includes(i) ? 'border-[#1b7a44] bg-[#e8f4ec] text-[#272727]' : 'border-[#0a58a8] bg-white text-[#272727]'
          return (
            <div key={i} className={'flex w-10 flex-col items-center justify-end ' + (inR(i) ? '' : 'opacity-30')} style={{ height: '100%' }}>
              <div className={'flex w-full items-end justify-center rounded-t-md border-2 pb-1 font-mono text-[15px] font-semibold transition-[height] ' + tone} style={{ height: `${18 + (v / max) * 72}%` }}>{v}</div>
            </div>
          )
        })}
      </div>
      <div className="flex justify-center gap-2 font-mono text-[13px] text-[#3c377a]">
        {s.a.map((_, i) => <span key={i} className="w-10 text-center">{s.marks?.[i] ?? ''}</span>)}
      </div>
      <div className="flex justify-center gap-2 font-mono text-[13px] text-[#767676]">
        {s.a.map((_, i) => <span key={i} className="w-10 text-center">{i}</span>)}
      </div>
      {s.tmp && (
        <div className="mt-1 flex items-center justify-center gap-2">
          <span className="w-10 text-right text-[13px] text-[#666]">tmp</span>
          {s.tmp.map((v, i) => <span key={i} className={'grid h-7 w-10 place-items-center rounded-md border font-mono text-[15px] ' + (v == null ? 'border-dashed border-[#d4d4d4] text-transparent' : 'border-[#3c377a] text-[#272727]')}>{v ?? '·'}</span>)}
        </div>
      )}
    </div>
  )
}

function Row({ label, cells }: { label: string; cells: { v: number | null; tone: 'now' | 'idle' | 'done' | 'empty' }[] }) {
  return (
    // 칸 수만큼 폭을 나눠 담는다 — 10칸이어도 폰 폭(390)에서 넘치지 않게, 넓은 화면에서는 한 칸 최대 32px
    <div className="grid w-full items-center gap-2" style={{ gridTemplateColumns: '48px minmax(0, 1fr)', maxWidth: 56 + cells.length * 36 }}>
      <span className="text-right text-[13px] text-[#666]">{label}</span>
      <div className="grid gap-1" style={{ gridTemplateColumns: `repeat(${cells.length}, minmax(0, 1fr))` }}>
        {cells.map((c, i) => (
          <span key={i} className={'grid h-8 place-items-center rounded-md border font-mono text-[15px] font-semibold ' + (c.tone === 'now' ? 'border-(--color-accent) bg-(--color-accent) text-white' : c.tone === 'done' ? 'border-[#1b7a44] text-[#272727]' : c.tone === 'empty' ? 'border-dashed border-[#d4d4d4] text-transparent' : 'border-[#d4d4d4] text-[#272727]')}>{c.v ?? '·'}</span>
        ))}
      </div>
    </div>
  )
}

