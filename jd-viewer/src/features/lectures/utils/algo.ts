import { paths } from '../../../utils/urls'

/** 움직이는 코테 풀이 주소 — `/lectures/algo/bfs`. 라우터는 `/lectures/*` 를 LecturesView 로 넘긴다. */
export const algoPath = (key: string) => `${paths.lectures()}/algo/${encodeURIComponent(key)}`

/** Java 소스의 `graph = {{…}, {…}}` 를 읽어 [[], [2,3,8], …] 로 */
export function parseAdjacency(src: string): number[][] | null {
  const m = src.match(/graph\s*=\s*\{([\s\S]*?)\};/)
  if (!m) return null
  const rows = [...m[1].matchAll(/\{([^{}]*)\}/g)].map((r) => r[1].split(',').map((x) => x.trim()).filter(Boolean).map(Number))
  return rows.length ? rows : null
}

/** 이웃 목록 순서대로 BFS 를 돌린 방문 순서 — 화면 Java 코드와 같은 규칙(넣을 때 도장) */
export function bfsOrder(adj: number[][], start = 1): number[] {
  const seen = new Set([start])
  const q = [start]
  const out: number[] = []
  while (q.length) {
    const v = q.shift()!
    out.push(v)
    for (const x of adj[v] ?? []) if (!seen.has(x)) { seen.add(x); q.push(x) }
  }
  return out
}

// ── 저장 방식별 BFS 장면 만들기 ───────────────────────────────────────────
// 기본(int[][])은 IT_Company 가 Java 실행 기록과 대조해 검사한 장면 목록을 그대로 쓴다. 다른 저장 방식은
// 그 방식의 Java 코드(실제로 컴파일·실행한 것)와 같은 규칙으로 여기서 한 단계씩 다시 돌린다 —
// 마지막 방문 순서는 그 코드의 실제 출력과 같아야 하고, 화면이 같지 않으면 경고를 띄운다.

export type Struct = 'array' | 'arraylist' | 'linkedlist' | 'matrix'

/** Java 소스의 `edges = {{1, 3}, …}` (입력받은 선 순서) */
export function parseEdges(src: string): [number, number][] | null {
  const m = src.match(/edges\s*=\s*\{([\s\S]*?)\};/)
  if (!m) return null
  return [...m[1].matchAll(/\{\s*(\d+)\s*,\s*(\d+)\s*\}/g)].map((r) => [Number(r[1]), Number(r[2])])
}

/** 선을 받은 순서대로 양쪽 이웃 목록 뒤에 붙인다(입력을 받으며 add 하는 것과 같다) */
export function adjFromEdges(n: number, edges: [number, number][], sorted: boolean): number[][] {
  const g: number[][] = Array.from({ length: n + 1 }, () => [])
  for (const [a, b] of edges) { g[a].push(b); g[b].push(a) }
  return sorted ? g.map((r) => [...r].sort((x, y) => x - y)) : g
}

/** 코드에서 BFS 의 각 줄이 몇 번째 줄인지 — 저장 방식마다 줄 번호가 다르다 */
export function codeAnchors(src: string) {
  const lines = src.split('\n')
  const at = (re: RegExp) => lines.findIndex((l) => re.test(l)) + 1
  return {
    add1: at(/q\.add\(1\)/), vis1: at(/visited\[1\] = true/), loop: at(/while \(!q\.isEmpty/), poll: at(/q\.poll\(\)/),
    print: at(/System\.out\.print/), each: at(/for \(int next/), test: at(/if \(.*visited\[next\]/), addNext: at(/q\.add\(next\)/),
    visNext: at(/visited\[next\] = true/),
  }
}
export type Anchors = ReturnType<typeof codeAnchors>

/** 장면 하나가 지나가는 줄 순서(디버거처럼 한 줄씩) */
export function walkFor(ev: string | undefined, a: Anchors): number[] | null {
  switch (ev) {
    case 'start': return [a.add1, a.vis1]
    case 'poll': return [a.loop, a.poll]
    case 'print': return [a.print]
    case 'push': return [a.each, a.test, a.addNext, a.visNext]
    case 'skip':
    case 'scan': return [a.each, a.test]
    case 'end': return [a.loop]
    default: return null
  }
}

export interface GenFrame {
  kind: 'start' | 'change' | 'key' | 'skip' | 'end'
  ev: 'start' | 'poll' | 'print' | 'push' | 'skip' | 'scan' | 'end'
  lines: number[]
  vars: Record<string, number | string>
  ops: Record<string, number>
  cap: (string | { b: string } | { br: true })[]
  gloss: { label: string; text: string } | null
  state: { cur: number | null; edge: [number, number] | null; edgeMode: 'check' | 'skip' | null; queue: number[]; order: number[]; tree: [number, number][]; done: number[] }
  hold: number
}

export const EACH_GLOSS: Record<Struct, string> = {
  array: 'graph[v] 에 적힌 순서대로 이웃을 하나씩 꺼내요.',
  arraylist: 'graph.get(v) 목록을 앞에서부터 하나씩 꺼내요. 목록 순서 = 줄 서는 순서예요.',
  linkedlist: 'graph[v] 의 첫 상자부터 화살표를 따라 이웃을 하나씩 꺼내요.',
  matrix: '1번부터 8번까지 모든 노드를 하나씩 봐요. 이웃인지 아직 몰라서 다 봐야 해요.',
}

/** 저장 방식의 이웃 순서로 BFS 를 돌려 장면 목록을 만든다. matrix 는 1..n 을 다 훑고, 선이 없는 칸도 장면으로 남긴다. */
export function genBfsFrames(struct: Struct, adj: number[][], src: string): GenFrame[] {
  const a = codeAnchors(src)
  const n = adj.length - 1
  const f: GenFrame[] = []
  const visited = new Set<number>([1])
  const q = [1]
  const order: number[] = []
  const tree: [number, number][] = []
  const done: number[] = []
  let pop = 0
  let check = 0
  const hold = (cap: GenFrame['cap'], min = 1) => {
    const chars = cap.map((t) => (typeof t === 'string' ? t : 'b' in t ? t.b : '')).join('').replace(/\s/g, '').length
    return Math.max(min, Math.ceil((chars / 9) * 2) / 2)
  }
  const gl = (lines: string, text: string) => ({ label: `↳ ${lines}번 줄 뜻`, text })
  const push = (fr: Omit<GenFrame, 'hold' | 'ops' | 'state'> & { state: Partial<GenFrame['state']> }, min = 1) =>
    f.push({
      ...fr,
      ops: { pop, check },
      state: { cur: null, edge: null, edgeMode: null, queue: [...q], order: [...order], tree: [...tree], done: [...done], ...fr.state },
      hold: fr.ev === 'scan' ? 0.6 : hold(fr.cap, min),
    })

  push({ kind: 'start', ev: 'start', lines: [a.vis1, a.add1], vars: {}, cap: [{ b: '1번에서 출발해요. 1번을 줄(큐)에 세워요.' }, { br: true }, "바로 도장(visited)을 찍어요. '찾음' 표시예요."], gloss: gl(`${a.add1}–${a.vis1}`, '1번을 줄에 세우고, 바로 도장을 찍어요.'), state: {} })
  while (q.length) {
    const v = q.shift()!
    pop++
    push({ kind: 'change', ev: 'poll', lines: [a.poll], vars: { v }, cap: [{ b: `줄 맨 앞의 ${v}번 차례예요. ${v}번을 꺼내요.` }], gloss: gl(`${a.poll}`, '줄 맨 앞 노드를 꺼내서 v라고 불러요.'), state: { cur: v } })
    order.push(v)
    push({ kind: 'change', ev: 'print', lines: [a.print], vars: { v }, cap: [{ b: `${v}번을 방문 순서에 적어요.` }, { br: true }, `지금까지 ${order.join(', ')}.`], gloss: gl(`${a.print}`, 'v의 번호를 화면에 적어요.'), state: { cur: v } })
    const scan: [number, boolean][] = struct === 'matrix' ? Array.from({ length: n }, (_, i) => [i + 1, adj[v].includes(i + 1)]) : adj[v].map((x) => [x, true])
    for (const [next, isEdge] of scan) {
      check++
      if (!isEdge) {
        push({ kind: 'skip', ev: 'scan', lines: [a.test], vars: { v, next }, cap: [{ b: `${v}번과 ${next}번 사이에는 선이 없어요.` }, { br: true }, `graph[${v}][${next}] = false — 그냥 지나가요.`], gloss: gl(`${a.each}–${a.test}`, '선이 없으면(false) 안으로 들어가지 않아요. 행렬은 이 칸까지 다 봐야 해요.'), state: { cur: v } })
      } else if (visited.has(next)) {
        push({ kind: 'skip', ev: 'skip', lines: [a.test], vars: { v, next }, cap: [{ b: `이웃 ${next}번은 이미 도장이 있어요. 건너뛰어요.` }], gloss: gl(`${a.each}–${a.test}`, '도장이 있으면 안으로 들어가지 않아요. 두 번 줄 서지 않게요.'), state: { cur: v, edge: [v, next], edgeMode: 'skip' } }, 1.5)
      } else {
        visited.add(next)
        q.push(next)
        tree.push([v, next])
        push({ kind: 'key', ev: 'push', lines: [a.visNext, a.addNext], vars: { v, next }, cap: [{ b: `이웃 ${next}번은 처음이에요. 줄 맨 뒤에 세우고 도장을 찍어요.` }, { br: true }, `이제 줄: ${q.join(', ')}`], gloss: gl(`${a.addNext}–${a.visNext}`, '줄 맨 뒤에 세우고, 바로 도장을 찍어요. 두 번 줄 서지 않게요.'), state: { cur: v, edge: [v, next], edgeMode: 'check' } })
      }
    }
    done.push(v)
  }
  push({ kind: 'end', ev: 'end', lines: [a.loop], vars: { 'q.isEmpty()': 'true' }, cap: [{ b: `줄이 비었으니 끝! 방문 순서는 ${order.join(' ')}.` }, { br: true }, '진짜 Java를 돌린 결과와 같아요.'], gloss: gl(`${a.loop}`, '줄이 비어서 반복을 멈춰요.'), state: { done: [...done] } })
  return f
}
