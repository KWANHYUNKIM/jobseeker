// 움직이는 코테 풀이 — 트리 순회(노드 7개)의 장면 만들기.
// 같은 나무를 네 가지로: 자식 배열 + 재귀(전위·중위·후위를 한 번에) · 노드 클래스 + 재귀 · 스택으로 재귀 없이 ·
// 간선 목록 + 큐(레벨 순회와 부모 찾기). 각 장면은 그 Java(public/lectures/algo/tree.json variants[].src)와 같은 순서로 돈다.
// walk = 그 단계에서 실제로 지나가는 줄(정규식으로 찾는다), 마지막 장면의 out() = Java 의 실제 출력.
import type { GFrame } from '../frames'

export type TreeMode = 'array' | 'node' | 'stack' | 'level'
export interface TreeState {
  mode: TreeMode
  n: number
  /** 자식 배열(0 = 없음) — 레벨 순회는 빈 배열 */
  L: number[]
  R: number[]
  /** 레벨 순회의 입력 간선 */
  edges: [number, number][]
  /** 노드 v 의 그림 자리: x(0~1), d(깊이) */
  pos: { x: number; d: number }[]
  /** 지금 보는 노드(0 = 빈 자리에 들어온 호출) */
  cur: number | null
  /** 지금 장면에서 지나는 간선의 부모 쪽 */
  from: number | null
  /** 재귀 호출 스택 · 직접 만든 스택(아래 → 위). 0 = 빈 자리 호출 */
  path: number[]
  /** 스택 반복: path 의 칸마다 단계(0 처음 · 1 왼쪽 끝 · 2 오른쪽 끝) */
  steps: number[]
  pre: number[]
  ino: number[]
  post: number[]
  level: number[]
  queue: number[]
  /** parent[v] (0 = 모름, -1 = 뿌리) */
  parent: number[]
  /** 이번 장면에 적은 줄 */
  write: 'pre' | 'in' | 'post' | 'level' | 'parent' | null
  call: number
  push: number
  max: number
  check: number
}
type F = GFrame<TreeState>

const holdOf = (cap: F['cap']) => {
  const chars = cap.map((t) => (typeof t === 'string' ? t : 'b' in t ? t.b : '')).join('').replace(/\s/g, '').length
  return Math.max(1, Math.ceil((chars / 9) * 2) / 2)
}
function lineOf(src: string, re: RegExp, from = 0): number {
  const lines = src.split('\n')
  for (let i = from; i < lines.length; i++) if (re.test(lines[i])) return i + 1
  return 0
}
const gl = (walk: number[], text: string) => ({ label: `${Math.min(...walk)}${walk.length > 1 && Math.max(...walk) !== Math.min(...walk) ? '–' + Math.max(...walk) : ''}번 줄 뜻`, text })
const nums = (s: string) => s.split(',').map((x) => Number(x.trim()))

/** 소스에서 나무를 읽는다 — 자식 배열(L·R) · 노드 연결 줄(t[a].left = t[b]) · 간선 목록 */
export function parseTree(mode: TreeMode, src: string): { n: number; L: number[]; R: number[]; edges: [number, number][] } {
  if (mode === 'level') {
    const n = Number((src.match(/int n = (\d+)/) ?? [])[1] ?? 0)
    const body = (src.match(/edges = \{(.*)\};/) ?? [])[1] ?? ''
    const edges = [...body.matchAll(/\{\s*(\d+)\s*,\s*(\d+)\s*\}/g)].map((m) => [Number(m[1]), Number(m[2])] as [number, number])
    return { n, L: [], R: [], edges }
  }
  if (mode === 'node') {
    const n = Number((src.match(/i <= (\d+); i\+\+\) t\[i\] = new Node/) ?? [])[1] ?? 0)
    const L = Array(n + 1).fill(0)
    const R = Array(n + 1).fill(0)
    for (const m of src.matchAll(/t\[(\d+)\]\.(left|right) = t\[(\d+)\]/g)) (m[2] === 'left' ? L : R)[Number(m[1])] = Number(m[3])
    return { n, L, R, edges: [] }
  }
  const L = nums((src.match(/int\[\] L = \{([^}]*)\}/) ?? [])[1] ?? '')
  const R = nums((src.match(/int\[\] R = \{([^}]*)\}/) ?? [])[1] ?? '')
  return { n: L.length - 1, L, R, edges: [] }
}

/** 마지막 장면 → Java 출력 모양 */
export function treeOut(s: TreeState): string {
  if (s.mode === 'level') return `level ${s.level.join(' ')} / parent ${s.parent.slice(2).join(' ')} / check ${s.check}`
  const head = `pre ${s.pre.join(' ')} / in ${s.ino.join(' ')} / post ${s.post.join(' ')}`
  return s.mode === 'stack' ? `${head} / push ${s.push} · stack ${s.max}` : `${head} / call ${s.call}`
}

/** 그림 자리 — 이진 나무는 가로 순서 = 중위 순서, 간선만 있으면 잎을 차례로 놓고 부모는 자식들 가운데 */
function layout(n: number, kids: number[][], binary: boolean): { x: number; d: number }[] {
  const pos = Array.from({ length: n + 1 }, () => ({ x: 0, d: 0 }))
  let slot = 0
  const place = (v: number, d: number): number => {
    pos[v].d = d
    const ks = kids[v].filter((k) => k > 0)
    if (binary) {
      const [l, r] = kids[v]
      if (l > 0) place(l, d + 1)
      pos[v].x = slot++
      if (r > 0) place(r, d + 1)
      return pos[v].x
    }
    if (!ks.length) return (pos[v].x = slot++)
    const xs = ks.map((k) => place(k, d + 1))
    return (pos[v].x = xs.reduce((a, b) => a + b, 0) / xs.length)
  }
  place(1, 0)
  for (const p of pos) p.x = (p.x + 0.5) / Math.max(1, slot)
  return pos
}

export function genTreeFrames(mode: TreeMode, src: string): F[] {
  const { n, L, R, edges } = parseTree(mode, src)
  const f: F[] = []
  const pre: number[] = [], ino: number[] = [], post: number[] = [], level: number[] = [], queue: number[] = []
  const path: number[] = [], steps: number[] = []
  const parent = Array(n + 1).fill(0)
  let call = 0, push = 0, max = 0, check = 0
  const adj: number[][] = Array.from({ length: n + 1 }, () => [])
  for (const [a, b] of edges) { adj[a].push(b); adj[b].push(a) }
  // 그림용 자식 목록: 이진이면 [L, R], 간선이면 뿌리 1 에서 BFS 로 정한 자식(이웃 목록 순서)
  const kids: number[][] = Array.from({ length: n + 1 }, (_, v) => (mode === 'level' ? [] : [L[v] ?? 0, R[v] ?? 0]))
  if (mode === 'level') {
    const seen = new Set([1]); const q = [1]
    while (q.length) { const v = q.shift()!; for (const w of adj[v]) if (!seen.has(w)) { seen.add(w); kids[v].push(w); q.push(w) } }
  }
  const pos = layout(n, kids, mode !== 'level')
  const opsOf = (): Record<string, number> => (mode === 'level' ? { check } : mode === 'stack' ? { push } : { call })
  const snap = (kind: F['kind'], ev: string, walk: number[], vars: F['vars'], cap: F['cap'], glossText: string, st2: Partial<TreeState> = {}) => {
    const w = walk.filter((x) => x > 0)
    f.push({ kind, ev, walk: w, lines: [w[w.length - 1]], vars, ops: opsOf(), cap, gloss: gl(w, glossText), hold: holdOf(cap),
      state: { mode, n, L, R, edges, pos, cur: null, from: null, path: [...path], steps: [...steps], pre: [...pre], ino: [...ino], post: [...post],
        level: [...level], queue: [...queue], parent: [...parent], write: null, call, push, max, check, ...st2 } })
  }
  const print = lineOf(src, /System\.out\.println/)
  const list = (xs: number[]) => xs.join(' ')

  // ── 간선 목록 + 큐: 레벨 순회와 부모 찾기 ──
  if (mode === 'level') {
    const Q = { n: lineOf(src, /int n = /), edges: lineOf(src, /int\[\]\[\] edges/), adj: lineOf(src, /List<List<Integer>> adj/), mk: lineOf(src, /adj\.add\(new ArrayList/),
      fe: lineOf(src, /for \(int\[\] e : edges\)/), a1: lineOf(src, /adj\.get\(e\[0\]\)\.add/), a2: lineOf(src, /adj\.get\(e\[1\]\)\.add/),
      par: lineOf(src, /int\[\] parent = /), sb: lineOf(src, /StringBuilder level/), q: lineOf(src, /Deque<Integer> q/), offer1: lineOf(src, /q\.offer\(1\)/),
      root: lineOf(src, /parent\[1\] = -1/), ck0: lineOf(src, /int check = 0/), wh: lineOf(src, /while \(!q\.isEmpty\(\)\)/), poll: lineOf(src, /int v = q\.poll\(\)/),
      app: lineOf(src, /level\.append\(v\)/), fn: lineOf(src, /for \(int next : adj/), ck: lineOf(src, /check\+\+/), skip: lineOf(src, /if \(parent\[next\] != 0\) continue/),
      set: lineOf(src, /parent\[next\] = v/), offer: lineOf(src, /q\.offer\(next\)/), sbp: lineOf(src, /StringBuilder par/), fp: lineOf(src, /for \(int i = 2/) }
    snap('start', 'start', [Q.n, Q.edges, Q.adj, Q.mk, Q.fe, Q.a1, Q.a2], { n, '간선': edges.length },
      [{ b: `노드 ${n}개, 간선 ${edges.length}개만 있어요.` }, { br: true }, '누가 부모인지는 몰라요. 간선을 양쪽 이웃 목록에 다 적어요.'],
      '간선 (a, b) 를 a 의 이웃에도, b 의 이웃에도 적어요. 방향이 없으니까요.')
    queue.push(1); parent[1] = -1
    snap('change', 'root', [Q.par, Q.sb, Q.q, Q.offer1, Q.root, Q.ck0], { root: 1 },
      [{ b: '뿌리는 1번이라고 정해요.' }, { br: true }, '1번을 큐에 넣고 parent[1] = −1 로 표시해요.'],
      'parent 가 0 이면 아직 못 본 노드예요. 뿌리는 부모가 없어서 −1 로 둬요.', { cur: 1, write: 'parent' })
    while (queue.length) {
      const v = queue.shift()!
      level.push(v)
      snap('change', 'pop', [Q.wh, Q.poll, Q.app], { v, '층': pos[v].d },
        [{ b: `큐 맨 앞 ${v}번을 꺼내 레벨 순서에 적어요.` }, { br: true }, `${pos[v].d}층이에요. 큐에는 다음 층이 차례로 줄 서 있어요.`],
        '큐는 먼저 넣은 것부터 나와요. 그래서 위층부터, 같은 층은 왼쪽부터 읽혀요.', { cur: v, write: 'level' })
      for (const next of adj[v]) {
        check++
        if (parent[next] !== 0) {
          snap('skip', 'skip', [Q.fn, Q.ck, Q.skip], { v, next, [`parent[${next}]`]: parent[next] },
            [{ b: `이웃 ${next}번은 이미 봤어요(${parent[v] === next ? `${v}번의 부모` : next === 1 ? '뿌리' : '먼저 본 노드'}). 건너뛰어요.` }],
            '간선을 양쪽에 적었으니 이웃 중 하나는 늘 내 부모예요. 그쪽으로 되돌아가지 않아요.', { cur: v, from: next })
          continue
        }
        parent[next] = v
        queue.push(next)
        snap('key', 'found', [Q.fn, Q.ck, Q.skip, Q.set, Q.offer], { v, next, [`parent[${next}]`]: v },
          [{ b: `${next}번은 처음 닿았어요 → 부모는 ${v}번.` }, { br: true }, `parent[${next}] = ${v} 로 적고 큐 뒤에 넣어요.`],
          '뿌리에서 퍼져 나가며 처음 닿은 쪽이 곧 부모예요. 나무엔 길이 하나뿐이라서요.', { cur: next, from: v, write: 'parent' })
      }
    }
    snap('end', 'end', [Q.sbp, Q.fp, print], { check },
      [{ b: `끝! 레벨 순서 ${list(level)}` }, { br: true }, `2번부터의 부모 ${list(parent.slice(2))} · 이웃 확인 ${check}번(간선 × 2).`],
      '2번부터 n번까지 부모를 이어 붙여 출력해요(백준 11725 의 답 모양).')
    return f
  }

  // ── 스택으로 재귀 없이 ──
  if (mode === 'stack') {
    const S = { L: lineOf(src, /static int\[\] L = /), R: lineOf(src, /static int\[\] R = /), sb: lineOf(src, /StringBuilder pre = /), st: lineOf(src, /Deque<int\[\]> st/),
      p1: lineOf(src, /st\.push\(new int\[\]\{1, 0\}\)/), cnt: lineOf(src, /int push = 1, max = 1/), wh: lineOf(src, /while \(!st\.isEmpty\(\)\)/),
      top: lineOf(src, /int\[\] top = st\.peek\(\)/), v: lineOf(src, /int v = top\[0\]/), if0: lineOf(src, /if \(top\[1\] == 0\)/), pre: lineOf(src, /pre\.append\(v\)/),
      t1: lineOf(src, /top\[1\] = 1;/), pl: lineOf(src, /if \(L\[v\] != 0\)/), if1: lineOf(src, /else if \(top\[1\] == 1\)/), in: lineOf(src, /in\.append\(v\)/),
      t2: lineOf(src, /top\[1\] = 2;/), pr: lineOf(src, /if \(R\[v\] != 0\)/), el: lineOf(src, /\} else \{/), post: lineOf(src, /post\.append\(v\)/),
      pop: lineOf(src, /st\.pop\(\)/), mx: lineOf(src, /max = Math\.max/) }
    path.push(1); steps.push(0); push = 1; max = 1
    snap('start', 'start', [S.L, S.R, S.sb, S.st, S.p1, S.cnt], { n, push },
      [{ b: '재귀 대신 스택을 직접 만들어요.' }, { br: true }, '스택 칸마다 {노드, 단계}. 뿌리 1번을 단계 0 으로 넣어요.'],
      '재귀가 몰래 쓰던 "어디까지 했나" 를 단계 숫자로 적어 둬요. 0 처음 · 1 왼쪽 끝 · 2 오른쪽 끝.', { cur: 1 })
    const head = [S.wh, S.top, S.v, S.if0]
    while (path.length) {
      const v = path[path.length - 1]
      const step = steps[steps.length - 1]
      if (step === 0) {
        pre.push(v); steps[steps.length - 1] = 1
        const c = L[v]
        if (c) { path.push(c); steps.push(0); push++ }
        max = Math.max(max, path.length)
        snap(c ? 'key' : 'change', 's0', [...head, S.pre, S.t1, S.pl, S.mx], { v, '단계': '0 → 1', [`L[${v}]`]: c },
          [{ b: `${v}번에 처음 왔어요 → 전위에 ${v}.` }, { br: true }, c ? `왼쪽 자식 ${c}번을 스택 위에 넣어요.` : `L[${v}] = 0 — 왼쪽이 비어 넣지 않아요.`],
          '단계 0 은 "막 들어왔다" 예요. 적고, 단계를 1 로 올리고, 왼쪽 자식이 있으면 위에 쌓아요.', { cur: v, from: c || null, write: 'pre' })
      } else if (step === 1) {
        ino.push(v); steps[steps.length - 1] = 2
        const c = R[v]
        if (c) { path.push(c); steps.push(0); push++ }
        max = Math.max(max, path.length)
        snap(c ? 'key' : 'change', 's1', [...head, S.if1, S.in, S.t2, S.pr, S.mx], { v, '단계': '1 → 2', [`R[${v}]`]: c },
          [{ b: `${v}번의 왼쪽이 끝났어요 → 중위에 ${v}.` }, { br: true }, c ? `오른쪽 자식 ${c}번을 스택 위에 넣어요.` : `R[${v}] = 0 — 오른쪽이 비어 넣지 않아요.`],
          '왼쪽 자식이 스택에서 다 빠지면 다시 내가 맨 위예요. 그때가 중위 자리예요.', { cur: v, from: c || null, write: 'in' })
      } else {
        post.push(v); path.pop(); steps.pop()
        max = Math.max(max, path.length)
        snap('change', 's2', [...head, S.if1, S.el, S.post, S.pop, S.mx], { v, '단계': 2 },
          [{ b: `${v}번은 양쪽이 다 끝났어요 → 후위에 ${v}.` }, { br: true }, path.length ? `스택에서 빼요. 다시 ${path[path.length - 1]}번 차례예요.` : '스택이 비었어요.'],
          '단계 2 면 할 일이 없어요. 적고 스택에서 빼요. 재귀의 return 과 같아요.', { cur: v, write: 'post' })
      }
    }
    snap('end', 'end', [print], { push, stack: max },
      [{ b: `끝! 전위 ${list(pre)}` }, { br: true }, `중위 ${list(ino)} · 후위 ${list(post)} — 재귀와 똑같아요. push ${push}번, 스택은 많아야 ${max}칸.`],
      '세 순서와 횟수를 출력해요. 빈 자리는 넣지 않아서 push 가 노드 수와 같아요.')
    return f
  }

  // ── 재귀(자식 배열 · 노드 클래스) ──
  const isNode = mode === 'node'
  const goLine = lineOf(src, /static void go\(/)
  const G = isNode
    ? { decl: [lineOf(src, /Node\[\] t = new Node/), lineOf(src, /t\[i\] = new Node\(i\)/), ...src.split('\n').map((l, i) => (/t\[\d+\]\.(left|right) = /.test(l) ? i + 1 : 0)).filter(Boolean)],
        main: lineOf(src, /^\s+go\(t\[1\]\);/), nul: lineOf(src, /if \(n == null\) return/), pre: lineOf(src, /pre\.append\(n\.v\)/), goL: lineOf(src, /go\(n\.left\)/),
        in: lineOf(src, /in\.append\(n\.v\)/), goR: lineOf(src, /go\(n\.right\)/), post: lineOf(src, /post\.append\(n\.v\)/) }
    : { decl: [lineOf(src, /static int\[\] L = /), lineOf(src, /static int\[\] R = /)],
        main: lineOf(src, /^\s+go\(1\);/), nul: lineOf(src, /if \(v == 0\) return/), pre: lineOf(src, /pre\.append\(v\)/), goL: lineOf(src, /go\(L\[v\]\)/),
        in: lineOf(src, /in\.append\(v\)/), goR: lineOf(src, /go\(R\[v\]\)/), post: lineOf(src, /post\.append\(v\)/) }
  const callL = lineOf(src, /call\+\+/, goLine)
  const ret = lineOf(src, /^ {2}\}$/, goLine)
  const empty = isNode ? 'null' : '0'
  const leftName = (v: number) => (isNode ? `${v}번의 left` : `L[${v}]`)
  const rightName = (v: number) => (isNode ? `${v}번의 right` : `R[${v}]`)

  snap('start', 'start', G.decl, { n },
    [{ b: `노드 ${n}개짜리 이진 나무예요.` }, { br: true }, isNode ? '노드마다 객체를 만들고 left · right 참조로 이어요.' : `L[v] 는 왼쪽 자식, R[v] 는 오른쪽 자식, ${empty} 은 없음이에요.`],
    isNode ? '노드 7개를 만들고, 부모의 left · right 에 자식 노드를 걸어요. 안 건 칸은 null 이에요.' : '배열 두 줄이면 나무 전체가 적혀요. 칸 번호가 노드 번호예요.')

  const go = (v: number, from: number | null, via: number, side: string) => {
    call++
    path.push(v)
    if (v === 0) {
      snap('skip', 'null', [via, callL, G.nul], { v: empty, call },
        [{ b: `${side} = ${empty} — 빈 자리예요.` }, { br: true }, '아무것도 안 하고 바로 돌아가요.'],
        `빈 자리도 함수는 한 번 불려요. 그래서 호출은 노드 수 × 2 + 1 번이에요.`, { cur: from, from: null })
      path.pop()
      return
    }
    pre.push(v)
    snap(call === 1 ? 'change' : 'key', 'enter', [via, callL, G.nul, G.pre], { v, call },
      [{ b: `${v}번에 들어왔어요 → 전위에 ${v}.` }, { br: true }, `호출 스택: ${path.join(' → ')}`],
      '들어오자마자 적으면 전위(나 → 왼쪽 → 오른쪽)예요.', { cur: v, from, write: 'pre' })
    go(L[v], v, G.goL, leftName(v))
    ino.push(v)
    snap('change', 'in', [G.in], { v },
      [{ b: `${v}번의 왼쪽이 끝나 돌아왔어요 → 중위에 ${v}.` }, { br: true }, '이제 오른쪽으로 가요.'],
      '왼쪽을 다 보고 적으면 중위(왼쪽 → 나 → 오른쪽)예요.', { cur: v, write: 'in' })
    go(R[v], v, G.goR, rightName(v))
    post.push(v)
    path.pop()
    snap('change', 'post', [G.post, ret], { v },
      [{ b: `${v}번은 양쪽이 다 끝났어요 → 후위에 ${v}.` }, { br: true }, from ? `부모 ${from}번으로 돌아가요.` : '뿌리까지 끝났어요.'],
      '양쪽 다 보고 적으면 후위(왼쪽 → 오른쪽 → 나)예요. 함수가 끝나 부른 곳으로 돌아가요.', { cur: v, write: 'post' })
  }
  go(1, null, G.main, '뿌리')
  snap('end', 'end', [print], { call },
    [{ b: `끝! 전위 ${list(pre)}` }, { br: true }, `중위 ${list(ino)} · 후위 ${list(post)} · 호출 ${call}번(빈 자리 ${call - n}번 포함).`],
    '세 순서와 호출 횟수를 출력해요. 함수 한 번 돌며 적는 자리만 다르게 해서 세 순서를 다 얻었어요.')
  return f
}
