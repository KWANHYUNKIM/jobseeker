// 움직이는 코테 풀이 — DFS · 다익스트라 · 정렬 6종의 장면 만들기.
// 각 장면은 그 Java 코드(public/lectures/algo/<key>.json variants[].src, 이 PC 의 JDK 로 실행한 원문)와 같은 순서로
// 한 단계씩 돌며 남긴다. walk = 그 단계에서 실제로 지나가는 Java 줄 번호(마지막 줄에서 그림이 바뀐다).
// 마지막 장면의 결과는 그 코드의 실제 출력(stdout)과 같아야 하고, 화면이 같지 않으면 경고한다(AlgoReel).

type Tok = string | { b: string } | { br: true }

export interface GraphState {
  cur: number | null
  edge: [number, number] | null
  edgeMode: 'check' | 'skip' | null
  /** 줄(큐) · 스택 · 우선순위 큐에 든 것 — 화면 아래 띠 */
  queue: (number | string)[]
  /** 파란색(기다림)으로 칠할 노드. 없으면 queue 의 숫자 */
  wait?: number[]
  order: number[]
  tree: [number, number][]
  done: number[]
  /** 다익스트라: 노드마다 지금까지 알려진 거리(null = ∞) */
  dist?: (number | null)[]
}
export interface ArrayState {
  a: number[]
  cmp?: number[]
  swap?: number[]
  fin?: number[]
  piv?: number
  rng?: [number, number]
  marks?: Record<number, string>
  tmp?: (number | null)[]
  count?: number[]
  bk?: number
  ai?: number
  out?: number[]
}
export interface GFrame<S = GraphState | ArrayState> {
  kind: 'start' | 'change' | 'key' | 'skip' | 'end'
  ev: string
  walk: number[]
  lines: number[]
  vars: Record<string, number | string>
  ops: Record<string, number>
  cap: Tok[]
  gloss: { label: string; text: string } | null
  state: S
  hold: number
}

const holdOf = (cap: Tok[]) => {
  const chars = cap.map((t) => (typeof t === 'string' ? t : 'b' in t ? t.b : '')).join('').replace(/\s/g, '').length
  return Math.max(1, Math.ceil((chars / 9) * 2) / 2)
}
/** 소스에서 정규식에 처음 맞는 줄 번호(1부터). from 이후에서 찾을 수 있다. */
function lineOf(src: string, re: RegExp, from = 0): number {
  const lines = src.split('\n')
  for (let i = from; i < lines.length; i++) if (re.test(lines[i])) return i + 1
  return 0
}
const gl = (walk: number[], text: string) => ({ label: `${Math.min(...walk)}${walk.length > 1 && Math.max(...walk) !== Math.min(...walk) ? '–' + Math.max(...walk) : ''}번 줄 뜻`, text })

// ── DFS (재귀) ───────────────────────────────────────────────────────────
export function genDfsFrames(struct: 'array' | 'arraylist' | 'linkedlist' | 'matrix', adj: number[][], src: string): GFrame<GraphState>[] {
  const L = {
    mark: lineOf(src, /visited\[v\] = true/), print: lineOf(src, /System\.out\.print/), each: lineOf(src, /for \(int next/),
    test: lineOf(src, /if \(.*visited\[next\]/), call: lineOf(src, /dfs\(next\)/), main: lineOf(src, /^\s+dfs\(1\);/),
    ret: lineOf(src, /^ {2}\}$/, lineOf(src, /static void dfs/)),
  }
  const n = adj.length - 1
  const f: GFrame<GraphState>[] = []
  const visited = new Set<number>()
  const stack: number[] = []
  const order: number[] = []
  const tree: [number, number][] = []
  const done: number[] = []
  let visits = 0
  let checks = 0
  const push = (kind: GFrame['kind'], ev: string, walk: number[], vars: GFrame['vars'], cap: Tok[], glossText: string, st: Partial<GraphState> = {}) =>
    f.push({ kind, ev, walk, lines: [walk[walk.length - 1]], vars, ops: { pop: visits, check: checks }, cap, gloss: gl(walk, glossText), hold: holdOf(cap),
      state: { cur: stack.at(-1) ?? null, edge: null, edgeMode: null, queue: [...stack].reverse(), wait: [...stack], order: [...order], tree: [...tree], done: [...done], ...st } })
  function dfs(v: number) {
    visited.add(v); stack.push(v); visits++; order.push(v)
    push(visits === 1 ? 'start' : 'change', 'enter', [L.mark, L.print], { v },
      [{ b: `dfs(${v}) 에 들어왔어요. ${v}번에 도장을 찍고 출력해요.` }, { br: true }, `스택(지금 호출 중인 함수들): ${[...stack].join(' → ')}`],
      '들어오자마자 도장을 찍고 번호를 적어요.')
    const scan: [number, boolean][] = struct === 'matrix' ? Array.from({ length: n }, (_, i) => [i + 1, adj[v].includes(i + 1)]) : adj[v].map((x) => [x, true])
    for (const [next, isEdge] of scan) {
      checks++
      if (!isEdge) {
        push('skip', 'scan', [L.each, L.test], { v, next }, [{ b: `${v}번과 ${next}번 사이엔 선이 없어요.` }, { br: true }, `graph[${v}][${next}] = false — 지나가요.`], '선이 없으면 들어가지 않아요. 행렬은 이 칸까지 다 봐요.')
      } else if (visited.has(next)) {
        push('skip', 'skip', [L.each, L.test], { v, next }, [{ b: `이웃 ${next}번은 이미 도장이 있어요. 건너뛰어요.` }], '도장이 있으면 다시 들어가지 않아요.', { edge: [v, next], edgeMode: 'skip' })
      } else {
        tree.push([v, next])
        push('key', 'descend', [L.each, L.test, L.call], { v, next }, [{ b: `이웃 ${next}번은 처음이에요. 바로 더 깊이 들어가요.` }, { br: true }, `${v}번 일은 잠깐 멈추고 dfs(${next}) 를 불러요.`], '처음 보는 이웃이면 그 자리에서 바로 dfs 를 불러요(한 길로 끝까지).', { edge: [v, next], edgeMode: 'check' })
        dfs(next)
      }
    }
    stack.pop(); done.push(v)
    push('change', 'back', [L.ret], { v }, [{ b: `${v}번의 이웃을 다 봤어요. 왔던 곳으로 돌아가요.` }, { br: true }, stack.length ? `다시 ${stack.at(-1)}번 차례예요.` : '스택이 비었어요.'], '함수가 끝나면 부른 곳(한 칸 위)으로 돌아가요.')
  }
  dfs(1)
  push('end', 'end', [L.main], {}, [{ b: `끝! 방문 순서는 ${order.join(' ')}.` }, { br: true }, '진짜 Java를 돌린 결과와 같아요.'], 'dfs(1) 이 끝나면 모든 일이 끝나요.')
  return f
}

// ── 다익스트라 ────────────────────────────────────────────────────────────
export function parseWeighted(src: string): [number, number, number][] {
  const m = src.match(/edges\s*=\s*\{([\s\S]*?)\};/)
  if (!m) return []
  return [...m[1].matchAll(/\{\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\}/g)].map((r) => [Number(r[1]), Number(r[2]), Number(r[3])])
}
const fmtDist = (d: (number | null)[]) => `[${d.slice(1).map((x) => (x == null ? '∞' : x)).join(', ')}]`

export function genDijkstraFrames(kind: 'pq' | 'array', n: number, edges: [number, number, number][], src: string): GFrame<GraphState>[] {
  const f: GFrame<GraphState>[] = []
  const dist: (number | null)[] = Array(n + 1).fill(null)
  const done: number[] = []
  let pops = 0
  let relax = 0
  const snap = (kindF: GFrame['kind'], ev: string, walk: number[], vars: GFrame['vars'], cap: Tok[], glossText: string, st: Partial<GraphState>) =>
    f.push({ kind: kindF, ev, walk, lines: [walk[walk.length - 1]], vars, ops: { pop: pops, check: relax }, cap, gloss: gl(walk, glossText), hold: holdOf(cap),
      state: { cur: null, edge: null, edgeMode: null, queue: [], order: [...done], tree: [], done: [...done], dist: [...dist], wait: dist.map((d, i) => (d != null && i > 0 && !done.includes(i) ? i : -1)).filter((x) => x > 0), ...st } })
  const out = edges.reduce<[number, number][][]>((g, [a, b, w]) => { g[a].push([b, w]); return g }, Array.from({ length: n + 1 }, () => []))

  if (kind === 'pq') {
    const L = {
      d1: lineOf(src, /dist\[1\] = 0/), add: lineOf(src, /pq\.add\(new int\[\]\{0, 1\}\)/), loop: lineOf(src, /while \(!pq\.isEmpty/), poll: lineOf(src, /pq\.poll\(\)/),
      stale: lineOf(src, /if \(dist\[now\] < d\)/), each: lineOf(src, /for \(int\[\] e : g/), cost: lineOf(src, /int cost = d \+/), test: lineOf(src, /if \(cost < dist/),
      upd: lineOf(src, /dist\[e\[0\]\] = cost/), push: lineOf(src, /pq\.add\(new int\[\]\{cost/), print: lineOf(src, /System\.out\.println/),
    }
    const pq: [number, number][] = []
    const show = () => [...pq].sort((x, y) => x[0] - y[0] || x[1] - y[1]).map(([d, v]) => `(${d},${v})`)
    dist[1] = 0; pq.push([0, 1])
    snap('start', 'start', [L.d1, L.add], {}, [{ b: '1번의 거리는 0이에요. 나머지는 아직 ∞(모름).' }, { br: true }, '(거리 0, 1번)을 우선순위 큐에 넣어요.'], '시작 노드 거리를 0으로 두고 큐에 넣어요.', { queue: show() })
    while (pq.length) {
      pq.sort((x, y) => x[0] - y[0] || x[1] - y[1])
      const [d, now] = pq.shift()!
      pops++
      if (dist[now]! < d) {
        snap('skip', 'stale', [L.loop, L.poll, L.stale], { d, now }, [{ b: `(${d},${now}) 는 낡은 값이에요. 건너뛰어요.` }, { br: true }, `${now}번은 이미 ${dist[now]}로 더 짧게 확정됐어요.`], '큐에 남은 옛 거리가 지금 거리보다 길면 버려요.', { cur: now, queue: show() })
        continue
      }
      done.push(now)
      snap('change', 'pick', [L.loop, L.poll, L.stale], { d, now }, [{ b: `가장 가까운 ${now}번(거리 ${d})을 꺼내 확정해요.` }, { br: true }, '음수 길이 없으니 더 짧아질 수 없어요.'], '큐에서 거리가 가장 작은 것을 꺼내요.', { cur: now, queue: show() })
      for (const [to, w] of out[now]) {
        relax++
        const cost = d + w
        const before = dist[to]
        if (before == null || cost < before) {
          dist[to] = cost; pq.push([cost, to])
          snap('key', 'relax', [L.each, L.cost, L.test, L.upd, L.push], { now, to, cost }, [{ b: `${now}→${to} 로 가면 ${d}+${w} = ${cost}. 더 짧아서 고쳐요.` }, { br: true }, `${to}번 거리 ${before == null ? '∞' : before} → ${cost}, 큐에 (${cost},${to})`], '더 짧은 길을 찾으면 거리를 고치고 큐에 넣어요.', { cur: now, edge: [now, to], edgeMode: 'check', queue: show() })
        } else {
          snap('skip', 'keep', [L.each, L.cost, L.test], { now, to, cost }, [{ b: `${now}→${to} 는 ${d}+${w} = ${cost}. 지금 ${before}보다 안 짧아요.` }], '더 짧지 않으면 그대로 둬요.', { cur: now, edge: [now, to], edgeMode: 'skip', queue: show() })
        }
      }
    }
    snap('end', 'end', [L.print], {}, [{ b: `끝! 1번에서 각 노드까지 ${fmtDist(dist)}.` }, { br: true }, '진짜 Java를 돌린 결과와 같아요.'], '거리 배열을 출력해요.', { queue: [] })
  } else {
    const L = {
      d1: lineOf(src, /dist\[1\] = 0/), round: lineOf(src, /for \(int round/), pick: lineOf(src, /for \(int i = 1; i <= n/), pickIf: lineOf(src, /if \(!done\[i\]/),
      mark: lineOf(src, /done\[now\] = true/), each: lineOf(src, /for \(int to = 1/), none: lineOf(src, /if \(g\[now\]\[to\] == 0\)/), cost: lineOf(src, /int cost = dist\[now\] \+/),
      upd: lineOf(src, /if \(cost < dist\[to\]\)/), brk: lineOf(src, /if \(now == -1\) break/), print: lineOf(src, /System\.out\.println/),
    }
    const g: number[][] = Array.from({ length: n + 1 }, () => Array(n + 1).fill(0))
    for (const [a, b, w] of edges) g[a][b] = w
    dist[1] = 0
    snap('start', 'start', [L.d1], {}, [{ b: '1번의 거리는 0이에요. 나머지는 ∞.' }, { br: true }, '큐 없이, 매번 표 전체를 훑어 가장 가까운 노드를 찾아요.'], '시작 노드 거리를 0으로 둬요.', {})
    for (let round = 0; round < n; round++) {
      let now = -1
      for (let i = 1; i <= n; i++) { relax++; if (!done.includes(i) && dist[i] != null && (now === -1 || dist[i]! < dist[now]!)) now = i }
      if (now === -1) { snap('end', 'stop', [L.round, L.pick, L.pickIf, L.brk], { round }, [{ b: '남은 노드에 갈 수 없어서 멈춰요.' }], '더 고를 노드가 없으면 멈춰요.', {}); break }
      pops++
      done.push(now)
      snap('change', 'pick', [L.round, L.pick, L.pickIf, L.mark], { round, now }, [{ b: `${n}칸을 다 훑어 가장 가까운 ${now}번(거리 ${dist[now]})을 골라 확정해요.` }, { br: true }, '이 훑기가 매번 V번이라 O(V²)이에요.'], '확정 안 된 노드 중 거리가 가장 작은 것을 표를 다 훑어 찾아요.', { cur: now })
      for (let to = 1; to <= n; to++) {
        relax++
        if (g[now][to] === 0) continue
        const cost = dist[now]! + g[now][to]
        const before = dist[to]
        if (before == null || cost < before) {
          dist[to] = cost
          snap('key', 'relax', [L.each, L.none, L.cost, L.upd], { now, to, cost }, [{ b: `${now}→${to} 로 가면 ${cost}. 더 짧아서 고쳐요.` }, { br: true }, `${to}번 거리 ${before == null ? '∞' : before} → ${cost}`], '더 짧은 길이면 거리를 고쳐요.', { cur: now, edge: [now, to], edgeMode: 'check' })
        } else {
          snap('skip', 'keep', [L.each, L.none, L.cost, L.upd], { now, to, cost }, [{ b: `${now}→${to} 는 ${cost}. 지금 ${before}보다 안 짧아요.` }], '더 짧지 않으면 그대로 둬요.', { cur: now, edge: [now, to], edgeMode: 'skip' })
        }
      }
    }
    snap('end', 'end', [L.print], {}, [{ b: `끝! 1번에서 각 노드까지 ${fmtDist(dist)}.` }, { br: true }, '진짜 Java를 돌린 결과와 같아요.'], '거리 배열을 출력해요.', {})
  }
  return f
}
/** 다익스트라 마지막 장면의 거리 → Java 출력 모양 "[0, 2, 3, 1, 2, 4]" */
export const distOut = (d: (number | null)[] | undefined) => (d ? `[${d.slice(1).map((x) => (x == null ? 2147483647 : x)).join(', ')}]` : '')

// ── 정렬 ─────────────────────────────────────────────────────────────────
export type SortKind = 'bubble' | 'selection' | 'insertion' | 'quick' | 'merge' | 'counting'
export function parseArray(src: string): number[] {
  const m = src.match(/int\[\] a = \{([^}]*)\}/)
  return m ? m[1].split(',').map((x) => Number(x.trim())) : []
}
export const arrOut = (kind: SortKind, s: ArrayState) => (kind === 'counting' ? (s.out ?? []).join(' ') : `[${s.a.join(', ')}]`)

export function genSortFrames(kind: SortKind, input: number[], src: string): GFrame<ArrayState>[] {
  const f: GFrame<ArrayState>[] = []
  const a = [...input]
  const n = a.length
  let cmp = 0
  let sw = 0
  const fin = new Set<number>()
  const snap = (k: GFrame['kind'], ev: string, walk: number[], vars: GFrame['vars'], cap: Tok[], glossText: string, st: Partial<ArrayState> = {}) =>
    f.push({ kind: k, ev, walk, lines: [walk[walk.length - 1]], vars, ops: { pop: cmp, check: sw }, cap, gloss: gl(walk, glossText), hold: holdOf(cap), state: { a: [...a], fin: [...fin], ...st } })
  const print = lineOf(src, /System\.out\.println/)

  if (kind === 'bubble') {
    const L = { i: lineOf(src, /for \(int i = 0; i < n - 1/), flag: lineOf(src, /boolean swapped = false/), j: lineOf(src, /for \(int j = 0;/), cmp: lineOf(src, /if \(a\[j\] > a\[j \+ 1\]\)/), sw: lineOf(src, /int t = a\[j\]; a\[j\] = a\[j \+ 1\]/), set: lineOf(src, /swapped = true/), brk: lineOf(src, /if \(!swapped\) break/) }
    snap('start', 'start', [lineOf(src, /int\[\] a = /)], {}, [{ b: `정렬할 숫자 ${n}개: ${a.join(', ')}` }], '정렬할 배열이에요.')
    for (let i = 0; i < n - 1; i++) {
      let swapped = false
      snap('change', 'pass', [L.i, L.flag], { i }, [{ b: `${i + 1}번째 바퀴를 시작해요.` }, { br: true }, '이번 바퀴가 끝나면 가장 큰 수가 맨 뒤로 가요.'], '바퀴마다 "바꾼 적 있나" 표시를 끄고 시작해요.')
      for (let j = 0; j < n - 1 - i; j++) {
        cmp++
        if (a[j] > a[j + 1]) {
          ;[a[j], a[j + 1]] = [a[j + 1], a[j]]; sw++; swapped = true
          snap('key', 'swap', [L.j, L.cmp, L.sw, L.set], { i, j }, [{ b: `${a[j + 1]}이(가) ${a[j]}보다 커서 자리를 바꿔요.` }], '앞이 더 크면 두 칸을 바꿔요.', { swap: [j, j + 1] })
        } else {
          snap('skip', 'cmp', [L.j, L.cmp], { i, j }, [{ b: `${a[j]}와(과) ${a[j + 1]}: 이미 작은 게 앞이라 그대로.` }], '앞이 더 작으면 그대로 둬요.', { cmp: [j, j + 1] })
        }
      }
      fin.add(n - 1 - i)
      if (!swapped) {
        a.forEach((_, x) => fin.add(x))
        snap('change', 'stop', [L.brk], { i }, [{ b: '이번 바퀴에 한 번도 안 바꿨어요 → 이미 정렬됨, 멈춰요.' }], '한 번도 안 바꿨으면 바로 끝내요(최선 O(n)).')
        break
      }
      snap('change', 'passEnd', [L.brk], { i }, [{ b: `가장 큰 ${a[n - 1 - i]}이(가) 맨 뒤에 자리 잡았어요.` }], '바꾼 적이 있으면 다음 바퀴로 가요.')
    }
  } else if (kind === 'selection') {
    const L = { i: lineOf(src, /for \(int i = 0; i < a\.length/), min: lineOf(src, /int min = i/), j: lineOf(src, /for \(int j = i \+ 1/), cmp: lineOf(src, /if \(a\[j\] < a\[min\]\)/), sw: lineOf(src, /int t = a\[i\]; a\[i\] = a\[min\]/) }
    snap('start', 'start', [lineOf(src, /int\[\] a = /)], {}, [{ b: `정렬할 숫자 ${n}개: ${a.join(', ')}` }], '정렬할 배열이에요.')
    for (let i = 0; i < n; i++) {
      let min = i
      snap('change', 'pass', [L.i, L.min], { i, min }, [{ b: `${i}번 자리에 올 가장 작은 수를 찾아요.` }, { br: true }, '일단 지금 칸을 가장 작다고 둬요.'], '아직 정렬 안 된 칸 중 첫 칸을 후보로 둬요.', { marks: { [i]: 'i' } })
      for (let j = i + 1; j < n; j++) {
        cmp++
        const smaller = a[j] < a[min]
        if (smaller) min = j
        snap(smaller ? 'key' : 'skip', 'cmp', [L.j, L.cmp], { i, j, min }, [{ b: smaller ? `${a[j]}이(가) 더 작아요 → 후보를 ${j}번 칸으로.` : `${a[j]}은(는) 후보 ${a[min]}보다 안 작아요.` }], '남은 칸을 끝까지 다 봐야 가장 작은 걸 알아요.', { cmp: [j], marks: { [i]: 'i', [min]: 'min' } })
      }
      ;[a[i], a[min]] = [a[min], a[i]]; sw++; fin.add(i)
      snap('change', 'swap', [L.sw], { i, min }, [{ b: `가장 작은 ${a[i]}을(를) ${i}번 자리로 옮겨요.` }], '찾은 가장 작은 수를 앞자리와 바꿔요.', { swap: i === min ? [i] : [i, min] })
    }
  } else if (kind === 'insertion') {
    const L = { i: lineOf(src, /for \(int i = 1/), j: lineOf(src, /for \(int j = i; j > 0/), cmp: lineOf(src, /if \(a\[j\] < a\[j - 1\]\)/), sw: lineOf(src, /int t = a\[j\]; a\[j\] = a\[j - 1\]/), brk: lineOf(src, /else break/) }
    let sorted = 0
    snap('start', 'start', [lineOf(src, /int\[\] a = /)], {}, [{ b: `정렬할 숫자 ${n}개: ${a.join(', ')}` }, { br: true }, '맨 앞 한 칸은 이미 정렬됐다고 봐요.'], '정렬할 배열이에요.', { fin: [0] })
    for (let i = 1; i < n; i++) {
      snap('change', 'pass', [L.i], { i }, [{ b: `${a[i]}을(를) 집어서 앞쪽 알맞은 자리에 끼워요.` }], '다음 카드 한 장을 집어요.', { cmp: [i], fin: [...Array(sorted + 1).keys()] })
      for (let j = i; j > 0; j--) {
        cmp++
        if (a[j] < a[j - 1]) {
          ;[a[j], a[j - 1]] = [a[j - 1], a[j]]; sw++
          snap('key', 'swap', [L.j, L.cmp, L.sw], { i, j }, [{ b: `${a[j - 1]}이(가) ${a[j]}보다 작아서 한 칸 앞으로.` }], '앞 칸보다 작으면 한 칸 앞으로 옮겨요.', { swap: [j - 1, j], fin: [...Array(sorted + 1).keys()] })
        } else {
          snap('skip', 'stop', [L.j, L.cmp, L.brk], { i, j }, [{ b: `${a[j - 1]}이(가) 더 작아요 → 여기서 멈춰요.` }], '앞 칸이 더 작으면 제자리를 찾은 거예요.', { cmp: [j - 1, j], fin: [...Array(sorted + 1).keys()] })
          break
        }
      }
      sorted = i
    }
    a.forEach((_, x) => fin.add(x))
  } else if (kind === 'quick') {
    const L = { enter: lineOf(src, /if \(start >= end\) return/), init: lineOf(src, /int pivot = start/), outer: lineOf(src, /while \(left <= right\)/), ml: lineOf(src, /while \(left <= end/), mr: lineOf(src, /while \(right > start/), cross: lineOf(src, /if \(left > right\)/), ps: lineOf(src, /int t = a\[right\]; a\[right\] = a\[pivot\]/), lr: lineOf(src, /int t = a\[left\]; a\[left\] = a\[right\]/), recL: lineOf(src, /quick\(start, right - 1\)/), recR: lineOf(src, /quick\(right \+ 1, end\)/) }
    const quick = (start: number, end: number) => {
      if (start >= end) { if (start === end) fin.add(start); return }
      const pivot = start
      let left = start + 1
      let right = end
      const hl = () => ({ rng: [start, end] as [number, number], piv: pivot, marks: { [left]: 'L', [right]: right === left ? 'L R' : 'R' } })
      snap('change', 'part', [L.enter, L.init], { start, end }, [{ b: `[${start}..${end}] 구간. 맨 앞 ${a[pivot]}이(가) 기준(피벗)이에요.` }, { br: true }, 'L은 피벗보다 큰 수를, R은 작은 수를 찾아요.'], '구간 맨 앞을 기준으로 정해요.', hl())
      while (left <= right) {
        while (left <= end && (cmp++, a[left] <= a[pivot])) left++
        while (right > start && (cmp++, a[right] >= a[pivot])) right--
        if (left > right) {
          ;[a[right], a[pivot]] = [a[pivot], a[right]]; sw++; fin.add(right)
          snap('key', 'place', [L.outer, L.ml, L.mr, L.cross, L.ps], { left, right }, [{ b: `L·R이 엇갈렸어요 → 피벗 ${a[right]}을(를) ${right}번에 놓고 확정.` }, { br: true }, '왼쪽은 모두 작고, 오른쪽은 모두 커요.'], '엇갈리면 피벗을 R 자리로 보내요.', { rng: [start, end], swap: [pivot, right] })
        } else {
          ;[a[left], a[right]] = [a[right], a[left]]; sw++
          snap('key', 'swap', [L.outer, L.ml, L.mr, L.cross, L.lr], { left, right }, [{ b: `${a[right]}와(과) ${a[left]}을(를) 바꿔요.` }, { br: true }, '큰 건 오른쪽, 작은 건 왼쪽으로.'], '아직 안 엇갈렸으면 L·R 자리를 바꿔요.', { ...hl(), swap: [left, right] })
        }
      }
      quick(start, right - 1)
      quick(right + 1, end)
    }
    snap('start', 'start', [lineOf(src, /static int\[\] a = /)], {}, [{ b: `정렬할 숫자 ${n}개: ${a.join(', ')}` }], '정렬할 배열이에요.')
    quick(0, n - 1)
    a.forEach((_, x) => fin.add(x))
  } else if (kind === 'merge') {
    const L = { enter: lineOf(src, /if \(lo >= hi\) return/), mid: lineOf(src, /int mid =/), init: lineOf(src, /int i = lo, j = mid \+ 1/), loop: lineOf(src, /while \(i <= mid && j <= hi\)/), pick: lineOf(src, /tmp\[k\+\+\] = a\[i\] <= a\[j\]/), ri: lineOf(src, /while \(i <= mid\) tmp/), rj: lineOf(src, /while \(j <= hi\) tmp/), copy: lineOf(src, /for \(k = lo; k <= hi; k\+\+\)/) }
    const tmp: (number | null)[] = Array(n).fill(null)
    const sort = (lo: number, hi: number) => {
      if (lo >= hi) return
      const mid = Math.floor((lo + hi) / 2)
      snap('change', 'split', [L.enter, L.mid], { lo, mid, hi }, [{ b: `[${lo}..${hi}]를 반으로 나눠요: [${lo}..${mid}] / [${mid + 1}..${hi}]` }], '가운데를 정해 두 묶음으로 나눠요.', { rng: [lo, hi], marks: { [mid]: 'mid' }, tmp: [...tmp] })
      sort(lo, mid)
      sort(mid + 1, hi)
      let i = lo
      let j = mid + 1
      let k = lo
      for (let x = lo; x <= hi; x++) tmp[x] = null
      while (i <= mid && j <= hi) {
        cmp++
        const takeI = a[i] <= a[j]
        snap('key', 'pick', [L.init, L.loop, L.pick], { i, j, k }, [{ b: `앞끼리 비교: ${a[i]} vs ${a[j]} → ${takeI ? a[i] : a[j]}을(를) 먼저 꺼내요.` }], '두 묶음의 맨 앞 중 작은 것을 tmp 에 적어요.', { rng: [lo, hi], cmp: [i, j], marks: { [i]: 'i', [j]: 'j' }, tmp: [...tmp.slice(0, k), takeI ? a[i] : a[j], ...tmp.slice(k + 1)] })
        tmp[k++] = takeI ? a[i++] : a[j++]; sw++
      }
      while (i <= mid) { tmp[k++] = a[i++]; sw++ }
      while (j <= hi) { tmp[k++] = a[j++]; sw++ }
      for (k = lo; k <= hi; k++) a[k] = tmp[k]!
      snap('change', 'copy', [L.ri, L.rj, L.copy], { lo, hi }, [{ b: `[${lo}..${hi}] 합치기 끝: ${a.slice(lo, hi + 1).join(' ')}` }], '남은 것을 마저 적고, tmp 를 원래 배열로 옮겨요.', { rng: [lo, hi], fin: Array.from({ length: hi - lo + 1 }, (_, x) => x + lo), tmp: [...tmp] })
    }
    snap('start', 'start', [lineOf(src, /static int\[\] a = /)], {}, [{ b: `정렬할 숫자 ${n}개: ${a.join(', ')}` }], '정렬할 배열이에요.', { tmp: [...tmp] })
    sort(0, n - 1)
    a.forEach((_, x) => fin.add(x))
  } else {
    const L = { x: lineOf(src, /for \(int x : a\)/), inc: lineOf(src, /count\[x\]\+\+/), v: lineOf(src, /for \(int v = 0/), c: lineOf(src, /for \(int c = 0/), app: lineOf(src, /sb\.append\(v\)/) }
    const k = Number((src.match(/new int\[(\d+)\]/) ?? [])[1] ?? 6)
    const count = Array(k).fill(0)
    const out: number[] = []
    snap('start', 'start', [lineOf(src, /int\[\] a = /), lineOf(src, /int\[\] count = /)], {}, [{ b: `값은 0~${k - 1} 뿐이라 바구니 ${k}개를 준비해요.` }], '값마다 바구니(개수 칸)를 하나씩 만들어요.', { count: [...count], out: [] })
    a.forEach((x, idx) => { count[x]++; sw++; snap('key', 'count', [L.x, L.inc], { x }, [{ b: `${x}을(를) 읽었어요 → ${x}번 바구니 +1` }], '읽은 값의 바구니 개수를 1 올려요. 비교는 한 번도 안 해요.', { ai: idx, bk: x, count: [...count], out: [...out] }) })
    for (let v = 0; v < k; v++) for (let c = 0; c < count[v]; c++) { out.push(v); sw++; snap('change', 'emit', [L.v, L.c, L.app], { v, c }, [{ b: `${v}번 바구니에서 하나 꺼내 적어요.` }], '작은 값의 바구니부터 개수만큼 꺼내 적어요.', { bk: v, count: [...count], out: [...out] }) }
    snap('end', 'end', [print], {}, [{ b: `끝! ${out.join(' ')}` }, { br: true }, '비교 0번 — 진짜 Java를 돌린 결과와 같아요.'], '모은 결과를 출력해요.', { count: [...count], out: [...out] })
    return f
  }
  snap('end', 'end', [print], {}, [{ b: `끝! [${a.join(', ')}]` }, { br: true }, `비교 ${cmp}번 · ${kind === 'merge' ? '옮겨 쓰기' : '자리 바꿈'} ${sw}번. 진짜 Java를 돌린 결과와 같아요.`], '정렬된 배열을 출력해요.', { fin: a.map((_, x) => x) })
  return f
}
