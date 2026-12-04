// 움직이는 코테 풀이 — 해시맵(수마다 몇 번 나왔나 세고, 물어본 수의 개수 답하기)의 장면 만들기.
// 같은 일을 네 가지로: 직접 만든 해시(버킷 8개 + 체이닝) · HashMap(속 table 16칸) · TreeMap(레드-블랙 나무) · 배열 카운팅.
// 각 장면은 그 Java(public/lectures/algo/hashmap.json variants[].src)와 같은 순서로 돌며 남긴다.
// walk = 그 단계에서 실제로 지나가는 줄(정규식으로 찾는다), 마지막 장면의 out() = Java 의 실제 출력.
import type { GFrame } from '../frames'

export type HashMode = 'chain' | 'hashmap' | 'tree' | 'array'
export interface HashNode { key: number; cnt: number }
export interface TreeDot { key: number; cnt: number; red: boolean; depth: number; rank: number; parent: number | null }
export interface HashState {
  mode: HashMode
  a: number[]
  q: number[]
  /** 지금 보는 수: a 의 몇 번째(src 'a') 또는 q 의 몇 번째(src 'q') */
  at: { src: 'a' | 'q'; idx: number } | null
  x: number | null
  /** 체이닝·HashMap: 버킷마다 사슬(앞 → 뒤) */
  buckets: HashNode[][]
  /** 지금 연 버킷(배열 카운팅은 칸 번호) */
  bucket: number | null
  /** 이번 단계에서 비교한 키들(사슬·나무 길) — 마지막이 지금 보는 것 */
  path: number[]
  /** 이번 단계에서 찾은(같은) 키 */
  hit: number | null
  /** 방금 새로 만든 키 */
  fresh: number | null
  tree: TreeDot[]
  cnt: number[]
  max: number | null
  /** 물어본 수의 답(q 순서) */
  answers: number[]
  hot: 'hash' | 'walk' | 'inc' | 'new' | 'answer' | 'max' | null
  probe: number
  get: number
  put: number
  compare: number
  size: number
}
type F = GFrame<HashState>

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

const nums = (src: string, name: string) => {
  const m = src.match(new RegExp(`int\\[\\] ${name} = \\{([^}]*)\\}`))
  return m ? m[1].split(',').map((x) => Number(x.trim())) : []
}
export function parseHash(src: string): { a: number[]; q: number[]; B: number } {
  const b = src.match(/int B = (\d+)/)
  return { a: nums(src, 'a'), q: nums(src, 'q'), B: b ? Number(b[1]) : 16 }
}
/** HashMap 이 키를 담는 칸 — JDK 의 hash(): (h ^ h >>> 16) & (table 길이 − 1). Integer 의 h 는 값 그대로 */
export const javaBucket = (x: number, len = 16) => ((x ^ (x >>> 16)) & (len - 1))

/** 마지막 장면 → Java 출력 모양 */
export function hashOut(s: HashState): string {
  const res = s.q.map((x, i) => `${x}:${s.answers[i] ?? '?'}`).join(' ')
  if (s.mode === 'chain') return `${res} / probe ${s.probe} · size ${s.size}`
  if (s.mode === 'hashmap') return `${res} / get ${s.get} · put ${s.put} · size ${s.size}`
  if (s.mode === 'tree') return `${res} / compare ${s.compare} · keys [${[...s.tree].sort((u, v) => u.key - v.key).map((d) => d.key).join(', ')}]`
  return `${res} / cells ${s.cnt.length}`
}

// ── TreeMap 과 같은 레드-블랙 나무(java.util.TreeMap.fixAfterInsertion 그대로) ──
interface RB { key: number; cnt: number; red: boolean; l: RB | null; r: RB | null; p: RB | null }
class RBTree {
  root: RB | null = null
  /** 뿌리부터 내려가며 비교한 키들과 찾은 노드 */
  find(x: number): { path: number[]; node: RB | null } {
    const path: number[] = []
    let t = this.root
    while (t) {
      path.push(t.key)
      if (x < t.key) t = t.l
      else if (x > t.key) t = t.r
      else return { path, node: t }
    }
    return { path, node: null }
  }
  /** put — 비어 있으면 compare(x, x) 한 번(JDK 의 형 검사), 아니면 내려간 만큼 */
  put(x: number, v: number): { path: number[]; made: boolean } {
    if (!this.root) {
      this.root = { key: x, cnt: v, red: false, l: null, r: null, p: null }
      return { path: [x], made: true }
    }
    const path: number[] = []
    let t: RB = this.root
    for (;;) {
      path.push(t.key)
      if (x === t.key) { t.cnt = v; return { path, made: false } }
      const nx: RB | null = x < t.key ? t.l : t.r
      if (!nx) break
      t = nx
    }
    const e: RB = { key: x, cnt: v, red: true, l: null, r: null, p: t }
    if (x < t.key) t.l = e
    else t.r = e
    this.fix(e)
    return { path, made: true }
  }
  private rotL(p: RB) {
    const r = p.r!
    p.r = r.l
    if (r.l) r.l.p = p
    r.p = p.p
    if (!p.p) this.root = r
    else if (p.p.l === p) p.p.l = r
    else p.p.r = r
    r.l = p
    p.p = r
  }
  private rotR(p: RB) {
    const l = p.l!
    p.l = l.r
    if (l.r) l.r.p = p
    l.p = p.p
    if (!p.p) this.root = l
    else if (p.p.r === p) p.p.r = l
    else p.p.l = l
    l.r = p
    p.p = l
  }
  private fix(x0: RB) {
    let x: RB | null = x0
    const red = (n: RB | null | undefined) => !!n && n.red
    while (x && x !== this.root && red(x.p)) {
      const par: RB = x.p!
      const g: RB = par.p!
      if (par === g.l) {
        const y = g.r
        if (red(y)) { par.red = false; y!.red = false; g.red = true; x = g }
        else {
          if (x === par.r) { x = par; this.rotL(x) }
          x.p!.red = false; x.p!.p!.red = true; this.rotR(x.p!.p!)
        }
      } else {
        const y = g.l
        if (red(y)) { par.red = false; y!.red = false; g.red = true; x = g }
        else {
          if (x === par.l) { x = par; this.rotR(x) }
          x.p!.red = false; x.p!.p!.red = true; this.rotL(x.p!.p!)
        }
      }
    }
    if (this.root) this.root.red = false
  }
  dots(): TreeDot[] {
    const out: TreeDot[] = []
    const walk = (n: RB | null, depth: number) => {
      if (!n) return
      walk(n.l, depth + 1)
      out.push({ key: n.key, cnt: n.cnt, red: n.red, depth, rank: out.length, parent: n.p ? n.p.key : null })
      walk(n.r, depth + 1)
    }
    walk(this.root, 0)
    return out
  }
}

export function genHashFrames(mode: HashMode, src: string): F[] {
  const { a, q, B } = parseHash(src)
  const f: F[] = []
  const nb = mode === 'chain' ? B : 16
  const buckets: HashNode[][] = Array.from({ length: nb }, () => [])
  const tree = new RBTree()
  let cnt: number[] = []
  let max: number | null = null
  const answers: number[] = []
  let probe = 0, get = 0, put = 0, compare = 0, size = 0
  const opsOf = (): Record<string, number> => (mode === 'chain' ? { probe } : mode === 'hashmap' ? { get, put } : mode === 'tree' ? { compare } : { cells: cnt.length })
  const snap = (kind: F['kind'], ev: string, walk: number[], vars: F['vars'], cap: F['cap'], glossText: string, st2: Partial<HashState> = {}) => {
    const w = walk.filter((x) => x > 0)
    f.push({ kind, ev, walk: w, lines: [w[w.length - 1]], vars, ops: opsOf(), cap, gloss: gl(w, glossText), hold: holdOf(cap),
      state: { mode, a, q, at: null, x: null, buckets: buckets.map((c) => c.map((n) => ({ ...n }))), bucket: null, path: [], hit: null, fresh: null,
        tree: tree.dots(), cnt: [...cnt], max, answers: [...answers], hot: null, probe, get, put, compare, size, ...st2 } })
  }
  const L0 = { a: lineOf(src, /int\[\] a = /), q: lineOf(src, /int\[\] q = /), sb: lineOf(src, /StringBuilder sb/), forX: lineOf(src, /for \(int x : a\)/),
    forQ: lineOf(src, /for \(int x : q\)/), app: lineOf(src, /sb\.append\(x\)/), res: lineOf(src, /String res = /), print: lineOf(src, /System\.out\.println/) }
  const res = () => q.map((x, i) => `${x}:${answers[i]}`).join(' ')

  if (mode === 'chain') {
    const L = { ...L0, B: lineOf(src, /int B = /), head: lineOf(src, /int\[\] head = /), fill: lineOf(src, /Arrays\.fill/), decl: lineOf(src, /int\[\] key = /),
      size: lineOf(src, /int size = 0/), b: lineOf(src, /int b = x % B/), p: lineOf(src, /int p = head\[b\]/), wh: lineOf(src, /while \(p != -1\)/),
      pr: lineOf(src, /probe\+\+/), ifEq: lineOf(src, /if \(key\[p\] == x\) break/), nx: lineOf(src, /p = nxt\[p\]/), ifP: lineOf(src, /if \(p != -1\)/),
      inc: lineOf(src, /cnt\[p\]\+\+/), k1: lineOf(src, /key\[size\] = x/), c1: lineOf(src, /cnt\[size\] = 1/), n1: lineOf(src, /nxt\[size\] = head\[b\]/),
      h1: lineOf(src, /head\[b\] = size\+\+/) }
    const fq = L.forQ
    const Q = { p: lineOf(src, /int p = head\[x % B\]/, fq), wh: lineOf(src, /while \(p != -1\)/, fq), pr: lineOf(src, /probe\+\+/, fq), ifEq: lineOf(src, /if \(key\[p\] == x\) break/, fq), nx: lineOf(src, /p = nxt\[p\]/, fq) }
    snap('start', 'start', [L.a, L.q, L.B, L.head, L.fill, L.decl, L.size], { B, n: a.length },
      [{ b: `수 ${a.length}개가 몇 번씩 나왔나 세요.` }, { br: true }, `서랍(버킷) ${B}개를 두고, 수 % ${B} 번 서랍에 넣어요.`],
      `버킷 ${B}개는 모두 비었어요(-1). 노드는 key·cnt·nxt 세 배열의 같은 칸이에요.`)
    /** 사슬을 앞에서부터 따라가며 x 를 찾는다 — 장면을 남기고 찾은 노드(없으면 null)를 돌려준다 */
    const walkChain = (x: number, b: number, at: HashState['at'], W: { wh: number; pr: number; ifEq: number; nx: number }) => {
      const path: number[] = []
      for (const node of buckets[b]) {
        probe++
        path.push(node.key)
        const same = node.key === x
        snap('change', 'walk', [W.wh, W.pr, W.ifEq, ...(same ? [] : [W.nx])], { x, b, '노드 키': node.key, probe },
          [{ b: same ? `${b}번 사슬에서 ${x} 를 찾았어요.` : `${b}번 사슬의 ${node.key} 는 ${x} 가 아니에요.` }, { br: true }, same ? `비교 ${path.length}번 만에 찾았어요.` : '충돌이에요. 다음 노드로 가요.'],
          same ? '노드의 키가 x 와 같으면 멈춰요(break).' : '키가 다르면 nxt 로 다음 노드에 가요. 같은 서랍에 다른 수가 섞인 것이 충돌이에요.',
          { at, x, bucket: b, path: [...path], hit: same ? x : null, hot: 'walk' })
        if (same) return node
      }
      return null
    }
    a.forEach((x, i) => {
      const b = x % B
      const at = { src: 'a' as const, idx: i }
      snap('change', 'hash', [L.forX, L.b, L.p], { x, 'x % B': b },
        [{ b: `${x} % ${B} = ${b} → ${b}번 서랍을 바로 열어요.` }, { br: true }, buckets[b].length ? `서랍에 이미 ${buckets[b].map((n) => n.key).join(', ')} 이 있어요.` : '서랍이 비어 있어요.'],
        '해시 함수로 서랍 번호를 계산해요. 처음부터 훑지 않고 한 번에 가요.', { at, x, bucket: b, hot: 'hash' })
      const node = walkChain(x, b, at, L)
      if (node) {
        node.cnt++
        snap('key', 'inc', [L.ifP, L.inc], { x, cnt: node.cnt },
          [{ b: `${x} 는 이미 있어요. 개수 ${node.cnt - 1} → ${node.cnt}.` }],
          '이미 있는 키는 새로 만들지 않고 개수만 +1 해요.', { at, x, bucket: b, hit: x, hot: 'inc' })
      } else {
        buckets[b].unshift({ key: x, cnt: 1 })
        size++
        snap('change', 'new', [L.wh, L.ifP, L.k1, L.c1, L.n1, L.h1], { x, b, size },
          [{ b: `${x} 는 처음이에요. ${b}번 사슬 맨 앞에 새 노드.` }, { br: true }, buckets[b].length > 1 ? `${b}번 서랍에 ${buckets[b].length}개가 모였어요(충돌).` : `키 ${size}개째예요.`],
          '새 노드를 만들고, 원래 첫 노드를 nxt 로 이은 뒤 head[b] 가 새 노드를 가리켜요.', { at, x, bucket: b, fresh: x, hot: 'new' })
      }
    })
    q.forEach((x, i) => {
      const b = x % B
      const at = { src: 'q' as const, idx: i }
      snap('change', 'hash', [...(i === 0 ? [L.sb] : []), L.forQ, Q.p], { x, 'x % B': b },
        [{ b: `${x} 는 몇 번? ${x} % ${B} = ${b}번 서랍을 열어요.` }],
        '찾을 때도 같은 해시로 서랍부터 골라요.', { at, x, bucket: b, hot: 'hash' })
      const node = walkChain(x, b, at, Q)
      answers.push(node ? node.cnt : 0)
      snap('key', 'answer', [...(node ? [] : [Q.wh]), L.app], { x, '답': answers[i] },
        [{ b: node ? `${x} 는 ${node.cnt}번 나왔어요.` : `${b}번 사슬에 ${x} 가 없어요. 0번.` }],
        '사슬 끝(-1)까지 못 찾았으면 0, 찾았으면 그 노드의 cnt 를 답에 적어요.', { at, x, bucket: b, hit: node ? x : null, hot: 'answer' })
    })
    snap('end', 'end', [L0.res, L0.print], { probe, size }, [{ b: `끝! ${res()}` }, { br: true }, `노드 비교 ${probe}번. 2번 서랍(10·18·26)이 길어서 비교가 늘었어요.`], '답과 비교 횟수, 키 개수를 출력해요.')
    return f
  }

  if (mode === 'hashmap') {
    const L = { ...L0, decl: lineOf(src, /Map<Integer, Integer> map/), ops: lineOf(src, /int put = 0/), getL: lineOf(src, /int c = map\.getOrDefault/),
      g1: lineOf(src, /get\+\+/), putL: lineOf(src, /map\.put\(x, c \+ 1\)/), p1: lineOf(src, /put\+\+/) }
    const g2 = lineOf(src, /get\+\+/, L.forQ)
    snap('start', 'start', [L.a, L.q, L.decl, L.ops], { n: a.length },
      [{ b: `수 ${a.length}개가 몇 번씩 나왔나 HashMap 으로 세요.` }, { br: true }, '속에는 서랍 16칸(table)이 있어요.'],
      'HashMap 은 처음 넣을 때 table 16칸을 만들어요. 칸 번호는 hashCode 로 계산해요.')
    const chainOf = (x: number) => buckets[javaBucket(x)]
    a.forEach((x, i) => {
      const b = javaBucket(x)
      const at = { src: 'a' as const, idx: i }
      const node = chainOf(x).find((n) => n.key === x)
      const path = node ? chainOf(x).slice(0, chainOf(x).indexOf(node) + 1).map((n) => n.key) : chainOf(x).map((n) => n.key)
      get++
      snap('change', 'hash', [L.forX, L.getL, L.g1], { x, '칸': b, c: node ? node.cnt : 0, get },
        [{ b: `${x} → ${b}번 칸을 열어요.` }, { br: true }, node ? `있어요. 지금 ${node.cnt}개.` : chainOf(x).length ? `${chainOf(x)[0].key} 만 있고 ${x} 는 없어요. 0.` : '비어 있어요. 0.'],
        `getOrDefault 는 칸 (h ^ h >>> 16) & 15 = ${b} 를 바로 열어 같은 키를 찾아요. 없으면 0 을 돌려줘요.`, { at, x, bucket: b, path, hit: node ? x : null, hot: 'hash' })
      put++
      if (node) node.cnt++
      else { chainOf(x).push({ key: x, cnt: 1 }); size++ }
      snap(node ? 'key' : 'change', node ? 'inc' : 'new', [L.putL, L.p1], { x, '개수': node ? node.cnt : 1, size },
        [{ b: node ? `${x} 의 개수 ${node.cnt - 1} → ${node.cnt}.` : `${x} 를 ${b}번 칸에 새로 넣어요.` }, { br: true }, !node && chainOf(x).length > 1 ? `${b}번 칸 사슬 뒤에 이어요(충돌).` : node ? '같은 키라 값만 바꿔요.' : `키 ${size}개째예요.`],
        node ? 'put 은 같은 키가 있으면 값만 바꿔요.' : 'put 은 없는 키면 Node 를 만들어 그 칸 사슬 뒤에 이어요.', { at, x, bucket: b, hit: node ? x : null, fresh: node ? null : x, hot: node ? 'inc' : 'new' })
    })
    q.forEach((x, i) => {
      const b = javaBucket(x)
      const at = { src: 'q' as const, idx: i }
      const node = chainOf(x).find((n) => n.key === x)
      const path = node ? chainOf(x).slice(0, chainOf(x).indexOf(node) + 1).map((n) => n.key) : chainOf(x).map((n) => n.key)
      answers.push(node ? node.cnt : 0)
      get++
      snap('key', 'answer', [...(i === 0 ? [L.sb] : []), L.forQ, L.app, g2], { x, '칸': b, '답': answers[i], get },
        [{ b: node ? `${x} → ${b}번 칸, ${node.cnt}번 나왔어요.` : `${x} → ${b}번 칸은 비었어요. 0번.` }],
        '찾을 때도 칸 번호를 계산해 바로 열어요. 없으면 getOrDefault 의 기본값 0 이에요.', { at, x, bucket: b, path, hit: node ? x : null, hot: 'answer' })
    })
    snap('end', 'end', [L0.res, L0.print], { get, put, size }, [{ b: `끝! ${res()}` }, { br: true }, `찾기 ${get} · 넣기 ${put}. 칸 하나에 키가 거의 하나라 한 번에 찾았어요.`], '답과 호출 횟수, 키 개수를 출력해요.')
    return f
  }

  if (mode === 'tree') {
    const L = { ...L0, st: lineOf(src, /static int compare/), decl: lineOf(src, /new TreeMap/), cmp: lineOf(src, /compare\+\+/), ret: lineOf(src, /return Integer\.compare/),
      getL: lineOf(src, /Integer c = map\.get\(x\)/), putL: lineOf(src, /map\.put\(x/) }
    const getQ = lineOf(src, /Integer c = map\.get\(x\)/, L.forQ)
    const cmpW = (n: number) => (n ? [L.cmp, L.ret] : [])
    snap('start', 'start', [L.st, L.a, L.q, L.decl], { n: a.length },
      [{ b: `수 ${a.length}개가 몇 번씩 나왔나 TreeMap 으로 세요.` }, { br: true }, '키를 크기로 줄 세운 나무예요.'],
      '비교 함수에서 compare 를 세요. 나무 한 층을 내려갈 때마다 비교가 한 번이에요.')
    a.forEach((x, i) => {
      const at = { src: 'a' as const, idx: i }
      const g = tree.find(x)
      compare += g.path.length
      snap('change', 'hash', [L.forX, L.getL, ...cmpW(g.path.length)], { x, '비교': g.path.length, compare },
        [{ b: g.path.length ? `${x} 를 찾아 ${g.path.join(' → ')} 로 내려가요.` : '나무가 비어 있어요. 비교 없이 null.' }, { br: true }, g.node ? `있어요. 지금 ${g.node.cnt}개.` : '없어요(null).'],
        'get 은 뿌리부터 작으면 왼쪽, 크면 오른쪽으로 내려가요.', { at, x, path: g.path, hit: g.node ? x : null, hot: 'walk' })
      const v = g.node ? g.node.cnt + 1 : 1
      const p = tree.put(x, v)
      compare += p.path.length
      if (p.made) size++
      snap(p.made ? 'change' : 'key', p.made ? 'new' : 'inc', [L.putL, ...cmpW(p.path.length)], { x, '개수': v, '비교': p.path.length, compare },
        [{ b: p.made ? `${x} 를 새 잎으로 달아요.` : `${x} 의 개수 ${v - 1} → ${v}.` }, { br: true }, p.made ? (size === 1 ? '첫 키예요. 비어 있어도 비교를 한 번 해요(형 검사).' : '줄이 기울면 색을 바꾸고 돌려서 높이를 맞춰요.') : `put 도 ${p.path.length}번 비교하며 다시 내려가요.`],
        p.made ? 'put 은 다시 내려가 빈자리에 빨간 노드를 달고, 레드-블랙 규칙대로 색·회전을 고쳐요.' : 'put 은 같은 키를 다시 찾아 값만 바꿔요.',
        { at, x, path: p.path, hit: p.made ? null : x, fresh: p.made ? x : null, hot: p.made ? 'new' : 'inc' })
    })
    q.forEach((x, i) => {
      const at = { src: 'q' as const, idx: i }
      const g = tree.find(x)
      compare += g.path.length
      answers.push(g.node ? g.node.cnt : 0)
      snap('key', 'answer', [...(i === 0 ? [L.sb] : []), L.forQ, getQ, ...cmpW(g.path.length), L.app], { x, '비교': g.path.length, '답': answers[i], compare },
        [{ b: g.node ? `${x} 는 ${g.node.cnt}번 나왔어요.` : `${g.path.join(' → ')} 끝까지 가도 ${x} 가 없어요. 0번.` }, { br: true }, `${g.path.length}번 비교했어요.`],
        '찾을 때도 뿌리부터 내려가요. 빈자리에 닿으면 없는 거예요.', { at, x, path: g.path, hit: g.node ? x : null, hot: 'answer' })
    })
    snap('end', 'end', [L0.res, L0.print], { compare, size }, [{ b: `끝! ${res()}` }, { br: true }, `비교 ${compare}번. 키는 작은 것부터 ${tree.dots().map((d) => d.key).join(' ')} 로 줄 서 있어요.`], '답과 비교 횟수, 정렬된 키를 출력해요.')
    return f
  }

  // 배열 카운팅
  const L = { ...L0, max: lineOf(src, /int max = 0/), mm: lineOf(src, /max = Math\.max/), alloc: lineOf(src, /int\[\] cnt = new int/), inc: lineOf(src, /cnt\[x\]\+\+/) }
  const forC = lineOf(src, /for \(int x : a\)/, L.alloc)
  snap('start', 'start', [L.a, L.q, L.max], { n: a.length },
    [{ b: `수 ${a.length}개가 몇 번씩 나왔나 배열로 세요.` }, { br: true }, '값을 그대로 칸 번호로 써요.'],
    '먼저 가장 큰 값을 알아야 배열 길이를 정해요.')
  max = Math.max(...a)
  snap('change', 'max', [L.forX, L.mm], { max }, [{ b: `${a.length}개를 훑어 가장 큰 값은 ${max}.` }, { br: true }, `칸 0…${max} 가 필요해요.`],
    '한 바퀴 돌며 가장 큰 값을 기억해요.', { hot: 'max', at: { src: 'a', idx: a.indexOf(max) } })
  cnt = Array(max + 1).fill(0)
  snap('change', 'alloc', [L.alloc], { cells: cnt.length }, [{ b: `int 칸 ${cnt.length}개를 0 으로 만들어요.` }, { br: true }, `수는 ${new Set(a).size}종류인데 칸은 ${cnt.length}개예요.`],
    '값 자체가 칸 번호라서 해시도 비교도 필요 없어요. 대신 가장 큰 값만큼 칸을 잡아요.')
  a.forEach((x, i) => {
    cnt[x]++
    if (cnt[x] === 1) size++
    snap(cnt[x] > 1 ? 'key' : 'change', 'inc', [forC, L.inc], { x, [`cnt[${x}]`]: cnt[x] },
      [{ b: `cnt[${x}]++ → ${cnt[x]}.` }, { br: true }, cnt[x] > 1 ? `${x} 는 ${cnt[x]}번째예요.` : '서랍을 열 필요 없이 칸 번호 = 값이에요.'],
      '값 x 칸을 바로 1 올려요. 비교가 한 번도 없어요.', { at: { src: 'a', idx: i }, x, bucket: x, hot: 'inc' })
  })
  q.forEach((x, i) => {
    answers.push(x <= max! ? cnt[x] : 0)
    snap('key', 'answer', [...(i === 0 ? [L.sb] : []), L.forQ, L.app], { x, '답': answers[i] },
      [{ b: `cnt[${x}] = ${answers[i]}. ${x} 는 ${answers[i]}번 나왔어요.` }],
      'max 보다 크면 칸이 없으니 0, 아니면 cnt[x] 를 그대로 읽어요.', { at: { src: 'q', idx: i }, x, bucket: x <= max! ? x : null, hit: answers[i] ? x : null, hot: 'answer' })
  })
  snap('end', 'end', [L0.res, L0.print], { cells: cnt.length }, [{ b: `끝! ${res()}` }, { br: true }, `비교 0번. 대신 칸 ${cnt.length}개 중 ${cnt.length - size}개는 한 번도 안 썼어요.`], '답과 배열 칸 수를 출력해요.')
  return f
}
