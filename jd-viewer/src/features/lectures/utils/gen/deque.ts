// 움직이는 코테 풀이 — 덱(슬라이딩 윈도우 최솟값: 길이 k 창이 한 칸씩 갈 때마다 창 안의 최솟값)의 장면 만들기.
// 같은 일을 네 가지로: 배열 + 두 바늘 · ArrayDeque · LinkedList (모두 단조 덱) · 덱 없이 창마다 다시 훑기.
// 각 장면은 그 Java(public/lectures/algo/deque.json variants[].src)와 같은 순서로 돌며 남긴다.
// walk = 그 단계에서 실제로 지나가는 줄(정규식으로 찾는다), 마지막 장면의 out() = Java 의 실제 출력.
import type { GFrame } from '../frames'

export type DequeMode = 'array' | 'deque' | 'linked' | 'naive'
export interface DequeState {
  mode: DequeMode
  a: number[]
  k: number
  /** 지금 넣는(보는) 칸 번호 */
  i: number | null
  /** 덱에 든 칸 번호(앞 → 뒤) */
  dq: number[]
  /** 배열 덱: int[] dq 칸 그대로(null = 한 번도 안 쓴 칸) */
  slots: (number | null)[]
  head: number
  tail: number
  /** 지금 창 [왼쪽, 오른쪽] */
  win: [number, number] | null
  /** 창마다 확정된 최솟값 */
  mins: number[]
  hot: 'front' | 'back' | 'push' | 'min' | 'scan' | null
  /** 방금 뺀 칸 번호와 어느 쪽에서 */
  gone: { idx: number; side: 'front' | 'back' } | null
  /** 다시 훑기: 지금 비교하는 칸 j 와 지금까지의 최솟값 m */
  j: number | null
  m: number | null
  popFront: number
  popBack: number
  node: number
  compare: number
}
type F = GFrame<DequeState>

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

export function parseAK(src: string): { a: number[]; k: number } {
  const m = src.match(/int\[\] a = \{([^}]*)\}/)
  const k = src.match(/int k = (\d+)/)
  return { a: m ? m[1].split(',').map((x) => Number(x.trim())) : [], k: k ? Number(k[1]) : 1 }
}

/** 마지막 장면 → Java 출력 모양 "2 2 3 3 1 1 1 3 / popFront 3 · popBack 6" */
export function dequeOut(s: DequeState): string {
  const head = s.mins.join(' ')
  if (s.mode === 'naive') return `${head} / compare ${s.compare}`
  return `${head} / popFront ${s.popFront} · popBack ${s.popBack}${s.mode === 'linked' ? ` · node ${s.node}` : ''}`
}

export function genDequeFrames(mode: DequeMode, src: string): F[] {
  const { a, k } = parseAK(src)
  const n = a.length
  const f: F[] = []
  const dq: number[] = []
  const slots: (number | null)[] = Array(n).fill(null)
  const mins: number[] = []
  let head = 0
  let tail = 0
  let popFront = 0
  let popBack = 0
  let push = 0
  let node = 0
  let compare = 0
  const snap = (kind: F['kind'], ev: string, walk: number[], vars: F['vars'], cap: F['cap'], glossText: string, st2: Partial<DequeState> = {}) => {
    const w = walk.filter((x) => x > 0)
    f.push({ kind, ev, walk: w, lines: [w[w.length - 1]], vars, ops: mode === 'naive' ? { compare } : { push, popFront, popBack }, cap, gloss: gl(w, glossText), hold: holdOf(cap),
      state: { mode, a, k, i: null, dq: [...dq], slots: [...slots], head, tail, win: null, mins: [...mins], hot: null, gone: null, j: null, m: null, popFront, popBack, node, compare, ...st2 } })
  }
  const L = {
    a: lineOf(src, /int\[\] a = /), k: lineOf(src, /int k = /), n: lineOf(src, /int n = /), decl: lineOf(src, /(int\[\] dq = |Deque<Integer> dq)/),
    ht: lineOf(src, /int head = 0/), cnt: lineOf(src, /int (popFront|compare) = 0/), sb: lineOf(src, /StringBuilder sb/),
    forI: lineOf(src, /for \(int i = /), ifF: lineOf(src, /(dq\[head\]|dq\.peekFirst\(\)) <= i - k/), popF: lineOf(src, /(^\s*head\+\+;|dq\.pollFirst\(\))/), pf: lineOf(src, /popFront\+\+/),
    wh: lineOf(src, /while \(/), popB: lineOf(src, /(^\s*tail--;|dq\.pollLast\(\))/), pb: lineOf(src, /popBack\+\+/),
    push: lineOf(src, /(dq\[tail\+\+\] = i|dq\.offerLast\(i\))/), node: lineOf(src, /node\+\+/), ifMin: lineOf(src, /if \(i >= k - 1\)/), app: lineOf(src, /sb\.append\(a\[dq/),
    m: lineOf(src, /int m = a\[/), forJ: lineOf(src, /for \(int j = /), cmp: lineOf(src, /compare\+\+/), ifJ: lineOf(src, /if \(a\[j\] < m\)/), appN: lineOf(src, /sb\.append\(m\)/),
    print: lineOf(src, /System\.out\.println/),
  }
  const name = mode === 'array' ? 'int[] dq + head·tail' : mode === 'deque' ? 'ArrayDeque' : mode === 'linked' ? 'LinkedList' : '덱 없이'
  snap('start', 'start', [L.a, L.k, L.n, L.decl, L.ht, L.cnt, L.sb], { n, k },
    [{ b: `수 ${n}개에서 연속한 ${k}칸(창)마다 가장 작은 수를 구해요.` }, { br: true }, mode === 'naive' ? '창이 한 칸 갈 때마다 창 안을 처음부터 다시 훑어요.' : `${name} 에 칸 '번호'를 담아요. 맨 앞이 늘 창의 최솟값이에요.`],
    mode === 'array' ? '덱 칸 n개와 바늘 두 개(head = 맨 앞, tail = 맨 뒤 다음 칸)를 준비해요.'
      : mode === 'deque' ? 'Deque 약속(앞뒤 양쪽 넣고 빼기)만 쓰고, 속은 ArrayDeque 의 원형 배열이에요.'
        : mode === 'linked' ? 'LinkedList 도 Deque 약속을 지켜요. 넣을 때마다 노드를 새로 만들어요.'
          : '덱 없이 창마다 다시 비교해요. 비교 횟수를 세요.')

  if (mode === 'naive') {
    for (let i = k - 1; i < n; i++) {
      const lo = i - k + 1
      let m = a[lo]
      snap('change', 'first', [L.forI, L.m], { i, m }, [{ b: `창 [${lo}…${i}] 를 봐요.` }, { br: true }, `첫 칸 a[${lo}] = ${m} 을 일단 최솟값으로 둬요.`],
        '창의 첫 칸으로 시작해요. 앞 창에서 구한 것은 버리고 처음부터예요.', { i, win: [lo, i], hot: 'scan', j: lo, m })
      for (let j = lo + 1; j <= i; j++) {
        compare++
        const smaller = a[j] < m
        if (smaller) m = a[j]
        snap('change', 'compare', [L.forJ, L.cmp, L.ifJ], { j, 'a[j]': a[j], m, compare },
          [{ b: `a[${j}] = ${a[j]} 와 ${smaller ? `더 작아서 m = ${m}` : `m = ${m} 비교, 그대로`}.` }, { br: true }, `비교 ${compare}번째예요.`],
          '창 안 칸을 하나씩 m 과 비교해요. 더 작으면 바꿔요.', { i, win: [lo, i], hot: 'scan', j, m })
      }
      mins.push(m)
      snap('key', 'min', [L.appN], { i, m }, [{ b: `창 [${lo}…${i}] 의 최솟값은 ${m}.` }, { br: true }, `지금까지: ${mins.join(' ')}`],
        '찾은 최솟값을 답에 적어요.', { i, win: [lo, i], hot: 'min', m })
    }
    snap('end', 'end', [L.print], { compare }, [{ b: `끝! ${mins.join(' ')}` }, { br: true }, `비교 ${compare}번. 창마다 ${k - 1}번씩, 앞 창에서 본 칸을 또 봤어요.`], '답과 비교 횟수를 출력해요.')
    return f
  }

  for (let i = 0; i < n; i++) {
    let pre = [L.forI, L.ifF]
    const lo = Math.max(0, i - k + 1)
    const win: [number, number] = [lo, i]
    if (dq.length && dq[0] <= i - k) {
      const g = dq.shift()!
      head++; popFront++
      snap('change', 'front', [...pre, L.popF, L.pf], { i, 'dq 앞': g, 'i - k': i - k, popFront },
        [{ b: `칸 ${g} 는 창 [${lo}…${i}] 밖이에요. 앞에서 빼요.` }, { br: true }, '오래된 것은 늘 맨 앞에 있어요.'],
        mode === 'array' ? '맨 앞 번호가 i − k 이하면 창을 벗어났어요. head 를 한 칸 옮겨 버려요.' : '맨 앞 번호가 i − k 이하면 창을 벗어났어요. pollFirst 로 앞에서 빼요.',
        { i, win, hot: 'front', gone: { idx: g, side: 'front' } })
      pre = []
    }
    while (dq.length && a[dq[dq.length - 1]] >= a[i]) {
      const g = dq.pop()!
      tail--; popBack++
      snap('change', 'back', [...pre, L.wh, L.popB, L.pb], { i, 'a[i]': a[i], '뒤 값': a[g], popBack },
        [{ b: `뒤의 ${a[g]}(칸 ${g}) ≥ 새 값 ${a[i]}. 뒤에서 빼요.` }, { br: true }, `${a[i]} 가 더 작고 더 오래 남아서 ${a[g]} 는 다시 답이 될 수 없어요.`],
        mode === 'array' ? '뒤(dq[tail − 1])의 값이 새 값보다 크거나 같으면 tail 을 줄여 버려요.' : '뒤(peekLast)의 값이 새 값보다 크거나 같으면 pollLast 로 버려요.',
        { i, win, hot: 'back', gone: { idx: g, side: 'back' } })
      pre = []
    }
    dq.push(i); push++
    if (mode === 'array') slots[tail] = i
    tail++
    if (mode === 'linked') node++
    snap('change', 'push', [...pre, L.wh, L.push, ...(mode === 'linked' ? [L.node] : [])], { i, 'a[i]': a[i], size: dq.length, ...(mode === 'linked' ? { node } : {}) },
      [{ b: `칸 ${i}(값 ${a[i]}) 를 뒤에 넣어요.` }, { br: true }, `덱 값(앞 → 뒤): ${dq.map((x) => a[x]).join(' ≤ ')} — 늘 커지는 순서예요.`],
      mode === 'array' ? 'dq[tail] 에 번호를 쓰고 tail 을 한 칸 옮겨요.' : mode === 'linked' ? 'offerLast 가 노드를 하나 만들어 뒤에 이어요.' : 'offerLast 로 뒤에 넣어요.',
      { i, win, hot: 'push' })
    if (i >= k - 1) {
      mins.push(a[dq[0]])
      snap('key', 'min', [L.ifMin, L.app], { i, '최솟값': a[dq[0]] },
        [{ b: `창 [${lo}…${i}] 의 최솟값은 맨 앞 ${a[dq[0]]}.` }, { br: true }, `지금까지: ${mins.join(' ')}`],
        '창이 다 찼으면 맨 앞 번호의 값을 답에 적어요. 훑지 않아요.', { i, win, hot: 'min' })
    }
  }
  const tailTxt = mode === 'linked' ? ` 노드는 ${node}개 만들었어요.` : ''
  snap('end', 'end', [L.print], { popFront, popBack }, [{ b: `끝! ${mins.join(' ')}` }, { br: true }, `넣기 ${push} · 앞 빼기 ${popFront} · 뒤 빼기 ${popBack}. 칸마다 한 번 들어가고 많아야 한 번 나가요.${tailTxt}`],
    '답과 뺀 횟수를 출력해요.')
  return f
}
