// 움직이는 코테 풀이 — 힙·우선순위 큐(수 7개를 넣고 3번 꺼내기)의 장면 만들기.
// 같은 일을 네 가지로: 직접 만든 최소 힙(int 배열, 바꾸기로 위·아래) · PriorityQueue 최소 · PriorityQueue 최대(비교 거꾸로) · ArrayList 에서 매번 훑기.
// 각 장면은 그 Java(public/lectures/algo/heap.json variants[].src)와 같은 순서로 돌며 남긴다.
// PriorityQueue 는 JDK siftUp/siftDownUsingComparator 와 같은 순서로 비교한다(비교 횟수 = Java 의 compare).
// walk = 그 단계에서 실제로 지나가는 줄(정규식으로 찾는다), 마지막 장면의 out() = Java 의 실제 출력.
import type { GFrame } from '../frames'

export type HeapMode = 'array' | 'pq' | 'max' | 'list'
export interface HeapState {
  mode: HeapMode
  a: number[]
  /** 지금 넣는 수: a 의 몇 번째 */
  at: number | null
  /** 힙 배열(0번 = 뿌리) 또는 리스트 */
  h: number[]
  /** 지금 움직이는 값의 칸 */
  cur: number | null
  /** 이번에 비교한 칸들 */
  pair: number[]
  /** 방금 자리를 바꾼 두 칸 */
  sw: number[]
  /** 꺼낸 값들(순서대로) */
  out: number[]
  /** 이번 장면에서 막 꺼낸 값 */
  gone: number | null
  /** 리스트 훑기: 지금까지 가장 작은 칸 · 지금 보는 칸 */
  best: number | null
  j: number | null
  phase: 'push' | 'pop' | null
  cmp: number
  swap: number
  compare: number
  shift: number
}
type F = GFrame<HeapState>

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

export function parseHeap(src: string): { a: number[]; k: number } {
  const m = src.match(/int\[\] a = \{([^}]*)\}/)
  const k = src.match(/i < (\d+); i\+\+/)
  return { a: m ? m[1].split(',').map((x) => Number(x.trim())) : [], k: k ? Number(k[1]) : 3 }
}

/** 마지막 장면 → Java 출력 모양 */
export function heapOut(s: HeapState): string {
  const head = `poll ${s.out.join(' ')}`
  const arr = `[${s.h.join(', ')}]`
  if (s.mode === 'array') return `${head} / cmp ${s.cmp} · swap ${s.swap} · heap ${arr}`
  if (s.mode === 'list') return `${head} / compare ${s.compare} · shift ${s.shift} · list ${arr}`
  return `${head} / compare ${s.compare} · heap ${arr}`
}

/** 칸 번호 → 사람 말 */
const parentOf = (k: number) => Math.floor((k - 1) / 2)

export function genHeapFrames(mode: HeapMode, src: string): F[] {
  const { a, k: polls } = parseHeap(src)
  const f: F[] = []
  const h: number[] = []
  const out: number[] = []
  let cmp = 0, swap = 0, compare = 0, shift = 0
  const opsOf = (): Record<string, number> => (mode === 'array' ? { cmp, swap } : mode === 'list' ? { compare, shift } : { compare })
  const snap = (kind: F['kind'], ev: string, walk: number[], vars: F['vars'], cap: F['cap'], glossText: string, st2: Partial<HeapState> = {}) => {
    const w = walk.filter((x) => x > 0)
    f.push({ kind, ev, walk: w, lines: [w[w.length - 1]], vars, ops: opsOf(), cap, gloss: gl(w, glossText), hold: holdOf(cap),
      state: { mode, a, at: null, h: [...h], cur: null, pair: [], sw: [], out: [...out], gone: null, best: null, j: null, phase: null, cmp, swap, compare, shift, ...st2 } })
  }
  const aLine = lineOf(src, /int\[\] a = /)
  const print = lineOf(src, /System\.out\.println/)
  const res = () => out.join(' ')

  // ── ArrayList 에서 매번 훑기 ──
  if (mode === 'list') {
    const L = { decl: lineOf(src, /new ArrayList/), ops: lineOf(src, /int compare = 0/), add: lineOf(src, /list\.add\(x\)/), sb: lineOf(src, /StringBuilder sb/),
      forI: lineOf(src, /for \(int i = 0; i < /), best: lineOf(src, /int best = 0/), forJ: lineOf(src, /for \(int j = 1/), c: lineOf(src, /compare\+\+/),
      ifB: lineOf(src, /if \(list\.get\(j\) < list\.get\(best\)\)/), sh: lineOf(src, /shift \+= /), rm: lineOf(src, /list\.remove\(best\)/) }
    snap('start', 'start', [aLine, L.decl, L.ops], { n: a.length },
      [{ b: `수 ${a.length}개를 넣고, 가장 작은 것부터 ${polls}번 꺼내요.` }, { br: true }, '힙 없이 그냥 줄(ArrayList)에 담아요.'],
      '빈 리스트와 비교·당김 횟수를 0 으로 준비해요.')
    a.forEach((x, i) => {
      h.push(x)
      snap('change', 'push', [L.add], { x, size: h.length },
        [{ b: `${x} 를 줄 끝에 붙여요.` }, { br: true }, '넣을 때는 비교가 없어요. 빨라요.'],
        'add 는 끝 칸에 놓기만 해요(O(1)).', { at: i, cur: h.length - 1, phase: 'push' })
    })
    for (let i = 0; i < polls; i++) {
      let best = 0
      snap('change', 'pass', [...(i === 0 ? [L.sb] : []), L.forI, L.best], { i, best },
        [{ b: `${i + 1}번째 꺼내기. 가장 작은 칸을 처음부터 찾아요.` }, { br: true }, `일단 0번 칸 ${h[0]} 이 가장 작다고 둬요.`],
        '줄은 순서가 뒤죽박죽이라 끝까지 다 봐야 가장 작은 것을 알아요.', { best, phase: 'pop' })
      for (let j = 1; j < h.length; j++) {
        compare++
        const smaller = h[j] < h[best]
        if (smaller) best = j
        snap(smaller ? 'key' : 'skip', 'scan', [L.forJ, L.c, L.ifB], { j, best, compare },
          [{ b: smaller ? `${h[j]} 이 더 작아요 → 후보를 ${j}번 칸으로.` : `${h[j]} 은 후보 ${h[best]} 보다 안 작아요.` }],
          '칸마다 지금 후보와 비교해요. 칸이 n개면 n − 1 번이에요.', { best, j, pair: [j, best], phase: 'pop' })
      }
      const moved = h.length - 1 - best
      shift += moved
      const v = h.splice(best, 1)[0]
      out.push(v)
      snap('change', 'take', [L.sh, L.rm], { '꺼낸 값': v, shift },
        [{ b: `${v} 를 꺼내요.` }, { br: true }, moved ? `뒤의 ${moved}칸이 한 칸씩 앞으로 당겨져요.` : '맨 끝이라 당길 칸이 없어요.'],
        'remove(칸 번호)는 그 칸을 빼고 뒤 칸들을 앞으로 당겨요(System.arraycopy).', { gone: v, phase: 'pop' })
    }
    snap('end', 'end', [print], { compare, shift },
      [{ b: `끝! 꺼낸 순서 ${res()}` }, { br: true }, `비교 ${compare}번 · 당김 ${shift}칸. 꺼낼 때마다 줄 전체를 훑었어요.`], '꺼낸 값과 횟수, 남은 줄을 출력해요.')
    return f
  }

  // ── 힙(직접 만든 것 · PriorityQueue 최소 · 최대) ──
  const isMax = mode === 'max'
  /** u 가 v 보다 위(뿌리 쪽)에 있어야 하나 */
  const before = (u: number, v: number) => (isMax ? u > v : u < v)
  const word = isMax ? '큰' : '작은'
  const adj = isMax ? '커요' : '작아요'
  const ifAdj = isMax ? '크면' : '작으면'
  const P = mode === 'array'
    ? (() => {
        const wh = lineOf(src, /while \(k > 0\)/)
        const ifR = lineOf(src, /if \(c \+ 1 < size\)/)
        const pick = lineOf(src, /if \(h\[c \+ 1\] < h\[c\]\) c\+\+/)
        const sw = [lineOf(src, /int t = h\[i\]/), lineOf(src, /swap\+\+/)]
        return {
          decl: [lineOf(src, /static int\[\] h = /), lineOf(src, /static int size = 0/)],
          put: (first: boolean) => [lineOf(src, /for \(int x : a\) push\(x\)/), lineOf(src, /int k = size\+\+/), lineOf(src, /h\[k\] = x/), ...(first ? [wh] : [])],
          up: (moved: boolean) => [wh, lineOf(src, /int p = \(k - 1\) \/ 2/), lineOf(src, /cmp\+\+/, wh), lineOf(src, /if \(h\[p\] <= h\[k\]\) break/), ...(moved ? [lineOf(src, /sw\(p, k\)/), ...sw, lineOf(src, /k = p;/)] : [])],
          take: (i: number) => [...(i === 0 ? [lineOf(src, /StringBuilder sb/)] : []), lineOf(src, /sb\.append\(pop\(\)\)/), lineOf(src, /int top = h\[0\]/), lineOf(src, /h\[0\] = h\[--size\]/), lineOf(src, /int k = 0/)],
          kids: () => [lineOf(src, /while \(2 \* k \+ 1 < size\)/), lineOf(src, /int c = 2 \* k \+ 1/), ifR, lineOf(src, /cmp\+\+/, ifR), pick],
          down: (head: boolean, moved: boolean) => [...(head ? [lineOf(src, /while \(2 \* k \+ 1 < size\)/), lineOf(src, /int c = 2 \* k \+ 1/), ifR] : []), lineOf(src, /cmp\+\+/, pick),
            lineOf(src, /if \(h\[k\] <= h\[c\]\) break/), ...(moved ? [lineOf(src, /sw\(k, c\)/), ...sw, lineOf(src, /k = c;/)] : [])],
          end: [lineOf(src, /int\[\] left/), print],
        }
      })()
    : (() => {
        const offer = lineOf(src, /pq\.offer\(x\)/)
        const poll = lineOf(src, /pq\.poll\(\)/)
        const c = [lineOf(src, /compare\+\+/), lineOf(src, /return Integer\.compare/)]
        return {
          decl: [lineOf(src, /new PriorityQueue/)],
          put: () => [offer],
          up: () => [offer, ...c],
          take: (i: number) => [...(i === 0 ? [lineOf(src, /StringBuilder sb/)] : []), lineOf(src, /for \(int i = 0; i < /), poll],
          kids: () => [poll, ...c],
          down: () => [poll, ...c],
          end: [print],
        }
      })()
  const pqNote = mode === 'array' ? '' : ' PriorityQueue 는 바꾸지 않고 상대를 한 칸 옮긴 뒤 마지막에 한 번 적지만, 자리는 똑같아요.'
  const count = () => { if (mode === 'array') cmp++; else compare++ }

  snap('start', 'start', [aLine, ...P.decl], { n: a.length },
    [{ b: `수 ${a.length}개를 넣고, 가장 ${word} 것부터 ${polls}번 꺼내요.` }, { br: true }, '힙은 배열 한 줄인데, 나무처럼 읽어요.'],
    `${isMax ? '비교를 거꾸로 준 PriorityQueue 예요. 큰 값이 뿌리(0번 칸)에 와요.' : '0번 칸이 뿌리예요. k번 칸의 자식은 2k+1 · 2k+2, 부모는 (k−1)/2 예요.'}`)

  a.forEach((x, i) => {
    h.push(x)
    let k = h.length - 1
    snap('change', 'put', P.put(k === 0), { x, k },
      [{ b: `${x} 를 맨 끝 ${k}번 칸에 넣어요.` }, { br: true }, k === 0 ? '첫 값이라 바로 뿌리예요. 비교할 부모가 없어요.' : `부모는 (${k} − 1) / 2 = ${parentOf(k)}번 칸 ${h[parentOf(k)]} 이에요.`],
      k === 0 ? 'k = 0 이면 while (k > 0) 에 안 들어가요.' : '나무 모양(빈칸 없이 왼쪽부터)을 지키려고 늘 맨 끝에 넣어요.', { at: i, cur: k, phase: 'push' })
    while (k > 0) {
      const p = parentOf(k)
      count()
      if (!before(h[k], h[p])) {
        snap('skip', 'stay', P.up(false), { k, p, [`h[${p}]`]: h[p], [`h[${k}]`]: h[k] },
          [{ b: `부모 ${h[p]} 이 ${x} 보다 ${isMax ? '크거나' : '작거나'} 같아요. 여기서 멈춰요.` }, { br: true }, '위로 올리기 끝.'],
          `부모가 이미 ${isMax ? '크거나' : '작거나'} 같으면 규칙(부모가 자식보다 앞선다)이 맞으니 멈춰요.${mode === 'array' ? '' : ' 비교 함수가 0 이상을 돌려준 거예요.'}`, { at: i, cur: k, pair: [p, k], phase: 'push' })
        break
      }
      ;[h[p], h[k]] = [h[k], h[p]]
      if (mode === 'array') swap++
      snap('key', 'up', P.up(true), { k, p, x },
        [{ b: `${x} 가 부모 ${h[k]} 보다 ${adj}. 자리를 바꿔 위로 올라가요.` }, { br: true }, p === 0 ? `${x} 가 뿌리가 됐어요.` : `이제 ${p}번 칸이에요.`],
        `자식이 부모보다 ${ifAdj} 바꾸고, 바뀐 자리(k = p)에서 다시 부모와 비교해요.${pqNote}`, { at: i, cur: p, pair: [p, k], sw: [p, k], phase: 'push' })
      k = p
    }
  })

  for (let i = 0; i < polls; i++) {
    const top = h[0]
    const last = h.pop()!
    if (h.length) h[0] = last
    out.push(top)
    snap('change', 'take', P.take(i), { top, size: h.length },
      [{ b: `뿌리 ${top} 를 꺼내요(가장 ${word} 값).` }, { br: true }, h.length ? `빈 뿌리에 맨 끝 값 ${last} 를 옮겨요.` : '힙이 비었어요.'],
      '맨 끝 값을 뿌리로 옮기면 나무 모양은 그대로예요. 대신 순서가 틀렸으니 아래로 내려 보내요.', { gone: top, cur: h.length ? 0 : null, phase: 'pop' })
    let k = 0
    while (2 * k + 1 < h.length) {
      let c = 2 * k + 1
      const hasR = c + 1 < h.length
      if (hasR) {
        count()
        const pickR = before(h[c + 1], h[c])
        snap('change', 'kids', P.kids(), { k, '왼쪽': h[c], '오른쪽': h[c + 1] },
          [{ b: `두 자식 ${h[c]} · ${h[c + 1]} 중 더 ${word} 것은 ${pickR ? h[c + 1] : h[c]}.` }],
          `더 ${word} 자식과 바꿔야 그 자식이 다른 자식보다도 위에 설 수 있어요.`, { cur: k, pair: [c, c + 1], phase: 'pop' })
        if (pickR) c++
      }
      count()
      if (!before(h[c], h[k])) {
        snap('skip', 'stay', P.down(!hasR, false), { k, c, [`h[${k}]`]: h[k], [`h[${c}]`]: h[c] },
          [{ b: `${h[k]} 이 자식 ${h[c]} 보다 ${isMax ? '크거나' : '작거나'} 같아요. 여기서 멈춰요.` }, { br: true }, `다시 뿌리에 가장 ${word} ${h[0]} 이 있어요.`],
          '부모가 자식보다 앞서면 규칙이 맞으니 멈춰요.', { cur: k, pair: [k, c], phase: 'pop' })
        break
      }
      ;[h[k], h[c]] = [h[c], h[k]]
      if (mode === 'array') swap++
      snap('key', 'down', P.down(!hasR, true), { k, c },
        [{ b: `${h[c]} 가 자식 ${h[k]} 보다 ${isMax ? '작아요' : '커요'}. 자리를 바꿔 아래로 내려가요.` }, { br: true }, 2 * c + 1 < h.length ? `이제 ${c}번 칸에서 다시 봐요.` : `${c}번 칸은 잎(자식 없음)이라 끝이에요.`],
        `바뀐 자리(k = c)에서 다시 자식들과 비교해요. 한 층씩 내려가니 많아야 나무 높이(log n)번이에요.${pqNote}`, { cur: c, pair: [k, c], sw: [k, c], phase: 'pop' })
      k = c
    }
  }
  snap('end', 'end', P.end, mode === 'array' ? { cmp, swap } : { compare },
    [{ b: `끝! 꺼낸 순서 ${res()}` }, { br: true }, `비교 ${mode === 'array' ? cmp : compare}번. 남은 힙 배열은 [${h.join(', ')}] — 정렬된 게 아니라 뿌리만 가장 ${adj}.`],
    '꺼낸 값과 비교 횟수, 남은 힙 배열을 출력해요.')
  return f
}
