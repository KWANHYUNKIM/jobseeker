// 움직이는 코테 풀이 — 큐(요세푸스: n명이 둘러앉아 k번째마다 나간다)의 장면 만들기.
// 같은 일을 네 가지로: 원형 배열 큐 · ArrayDeque · LinkedList · 배열 앞으로 당기기.
// 각 장면은 그 Java(public/lectures/algo/queue.json variants[].src)와 같은 순서로 돌며 남긴다.
// walk = 그 단계에서 실제로 지나가는 줄(정규식으로 찾는다), 마지막 장면의 out() = Java 의 실제 출력.
import type { GFrame } from '../frames'

export type QueueMode = 'circle' | 'deque' | 'linked' | 'shift'
export interface QueueState {
  mode: QueueMode
  n: number
  k: number
  /** 원형 큐·당기기: int[] q 의 칸 그대로(null = 한 번도 안 쓴 칸) */
  slots: (number | null)[]
  /** 줄(앞 → 뒤) */
  items: number[]
  head: number
  tail: number
  size: number
  /** 나간 순서 */
  out: number[]
  /** 이번 바퀴에서 센 수(1 … k) */
  r: number | null
  hot: 'offer' | 'rotate' | 'out' | null
  /** 방금 다룬 사람 */
  moved: number | null
  /** 방금 들어간 칸(원형 큐·당기기) */
  at: number | null
  rotate: number
  wrap: number
  node: number
  shift: number
}
type F = GFrame<QueueState>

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

export function parseNK(src: string): { n: number; k: number } {
  const m = src.match(/int n = (\d+), k = (\d+)/)
  return m ? { n: Number(m[1]), k: Number(m[2]) } : { n: 0, k: 1 }
}

/** 마지막 장면 → Java 출력 모양 "<3, 6, 1, 5, 2, 8, 4, 7> / rotate 16 · wrap 3" */
export function queueOut(s: QueueState): string {
  const tail = s.mode === 'circle' ? ` · wrap ${s.wrap}` : s.mode === 'linked' ? ` · node ${s.node}` : s.mode === 'shift' ? ` · shift ${s.shift}` : ''
  return `<${s.out.join(', ')}> / rotate ${s.rotate}${tail}`
}

export function genQueueFrames(mode: QueueMode, src: string): F[] {
  const { n, k } = parseNK(src)
  const f: F[] = []
  const slots: (number | null)[] = Array(n).fill(null)
  const items: number[] = []
  const out: number[] = []
  let head = 0
  let tail = 0
  let offer = 0
  let poll = 0
  let rotate = 0
  let wrap = 0
  let node = 0
  let shift = 0
  const snap = (kind: F['kind'], ev: string, walk: number[], vars: F['vars'], cap: F['cap'], glossText: string, st2: Partial<QueueState> = {}) => {
    const w = walk.filter((x) => x > 0)
    f.push({ kind, ev, walk: w, lines: [w[w.length - 1]], vars, ops: { offer, poll, rotate }, cap, gloss: gl(w, glossText), hold: holdOf(cap),
      state: { mode, n, k, slots: [...slots], items: [...items], head, tail, size: items.length, out: [...out], r: null, hot: null, moved: null, at: null, rotate, wrap, node, shift, ...st2 } })
  }
  const forR = lineOf(src, /for \(int r = 1/)
  const outL = lineOf(src, /int out = /)
  const L = {
    nk: lineOf(src, /int n = \d+, k = \d+/), decl: lineOf(src, /(int\[\] q = |Queue<Integer> q)/), ht: lineOf(src, /int (head|size) = 0/), node0: lineOf(src, /int node = 0/),
    forI: lineOf(src, /for \(int i = 1/), put: lineOf(src, /(q\[tail\] = i|q\[size\+\+\] = i|q\.offer\(i\))/), tail1: lineOf(src, /tail = \(tail \+ 1\) % n/), size1: lineOf(src, /size\+\+;/), node1: lineOf(src, /node\+\+/),
    wh: lineOf(src, /while \(/), forR,
    x: lineOf(src, /int x = q\[(head|0)\]/), head1: lineOf(src, /head = \(head \+ 1\) % n/, forR), wrap1: lineOf(src, /if \(head == 0\) wrap\+\+/, forR), putX: lineOf(src, /(q\[tail\] = x|q\[size - 1\] = x)/),
    tail2: lineOf(src, /tail = \(tail \+ 1\) % n/, forR), sh1: lineOf(src, /for \(int j = 1/, forR), offPoll: lineOf(src, /q\.offer\(q\.poll\(\)\)/), node2: lineOf(src, /node\+\+/, forR), rot: lineOf(src, /rotate\+\+/),
    out: outL, head2: lineOf(src, /head = \(head \+ 1\) % n/, outL), wrap2: lineOf(src, /if \(head == 0\) wrap\+\+/, outL), sh2: lineOf(src, /for \(int j = 1/, outL),
    sizeDec: lineOf(src, /size--/), app: lineOf(src, /sb\.append\(out\)/), print: lineOf(src, /System\.out\.println/),
  }
  const name = mode === 'circle' ? '원형 배열 int[] q' : mode === 'deque' ? 'ArrayDeque' : mode === 'linked' ? 'LinkedList' : 'int[] q(앞 = q[0])'

  snap('start', 'start', [L.nk, L.decl, L.ht, L.node0], {}, [{ b: `${n}명이 둘러앉았어요. ${k}번째 사람마다 나가요.` }, { br: true }, `${name} 에 1번부터 ${n}번까지 줄을 세워요.`],
    mode === 'circle' ? 'int 칸 n개와 바늘 두 개(head = 뺄 자리, tail = 넣을 자리)면 큐예요.'
      : mode === 'deque' ? 'Queue 약속(offer·poll)만 쓰고, 속은 ArrayDeque 의 원형 배열이에요.'
        : mode === 'linked' ? 'LinkedList 는 넣을 때마다 노드(값 + 앞뒤 연결)를 하나씩 새로 만들어요.'
          : '맨 앞을 늘 q[0] 에 두는 가장 쉬운 방법이에요. 대신 뺄 때마다 당겨야 해요.')

  // 1) 줄 세우기
  for (let i = 1; i <= n; i++) {
    items.push(i); offer++
    let at: number | null = null
    if (mode === 'circle') { at = tail; slots[tail] = i; tail = (tail + 1) % n }
    if (mode === 'shift') { at = items.length - 1; slots[at] = i }
    if (mode === 'linked') node++
    const walk = mode === 'circle' ? [L.forI, L.put, L.tail1, L.size1] : mode === 'linked' ? [L.forI, L.put, L.node1] : [L.forI, L.put]
    snap('change', 'offer', walk, { i, ...(mode === 'circle' ? { tail } : {}), size: items.length },
      [{ b: `${i}번을 줄 맨 뒤에 넣어요(offer).` }, { br: true }, mode === 'circle' ? (tail === 0 ? `tail 이 끝에 닿아서 ${n} % ${n} = 0 번 칸으로 돌아와요.` : `tail 이 ${tail}번 칸으로 한 칸 가요.`) : mode === 'linked' ? `노드를 ${node}개 만들었어요.` : `지금 ${items.length}명이 줄에 있어요.`],
      mode === 'circle' ? 'q[tail] 에 쓰고 tail 을 한 칸 옮겨요. % n 이 끝에서 0으로 감아 줘요.' : mode === 'shift' ? 'size 번 칸에 쓰고 size 를 하나 늘려요.' : 'offer 는 맨 뒤에 붙여요.',
      { hot: 'offer', moved: i, at })
  }

  // 2) k번째마다 내보내기
  while (items.length) {
    for (let r = 1; r < k; r++) {
      const x = items.shift()!
      items.push(x)
      poll++; offer++; rotate++
      const walk = r === 1 ? [L.wh, L.forR] : [L.forR]
      if (mode === 'circle') {
        head = (head + 1) % n
        const wrapped = head === 0
        if (wrapped) wrap++
        const at = tail
        slots[tail] = x; tail = (tail + 1) % n
        walk.push(L.x, L.head1, L.wrap1, L.putX, L.tail2, L.rot)
        snap('change', 'rotate', walk, { r, head, tail, rotate }, [{ b: `${r}번째: ${x}번은 살아남아요. 앞에서 빼서 뒤로 보내요.` }, { br: true }, wrapped ? `head 가 끝을 지나 0번 칸으로 감겼어요(wrap ${wrap}).` : `칸은 옮기지 않아요. head·tail 바늘만 한 칸씩 가요.`],
          '앞(head)에서 읽고 뒤(tail)에 써요. 가운데 칸은 하나도 안 움직여요.', { r, hot: 'rotate', moved: x, at })
      } else if (mode === 'shift') {
        const moves = items.length - 1
        shift += moves
        items.forEach((v, j) => { slots[j] = v })
        const at = items.length - 1
        walk.push(L.x, L.sh1, L.putX, L.rot)
        snap('change', 'rotate', walk, { r, size: items.length, shift }, [{ b: `${r}번째: ${x}번은 살아남아요. 맨 앞을 빼서 뒤로 보내요.` }, { br: true }, `빈 q[0] 을 메우려고 ${moves}명을 한 칸씩 당겼어요(지금까지 ${shift}번).`],
          '맨 앞이 늘 q[0] 이라, 빼면 나머지를 모두 한 칸씩 당겨야 해요. 사람이 많을수록 느려요.', { r, hot: 'rotate', moved: x, at })
      } else {
        if (mode === 'linked') node++
        walk.push(L.offPoll, ...(mode === 'linked' ? [L.node2] : []), L.rot)
        snap('change', 'rotate', walk, { r, rotate, ...(mode === 'linked' ? { node } : {}) }, [{ b: `${r}번째: ${x}번은 살아남아요. 앞에서 빼서(poll) 뒤로(offer).` }, { br: true }, mode === 'linked' ? `앞 노드는 버리고 뒤에 새 노드를 만들었어요(노드 ${node}개째).` : '속의 원형 배열에서 head·tail 만 한 칸씩 가요.'],
          mode === 'linked' ? 'poll 은 앞 노드를 떼고, offer 는 새 노드를 만들어 뒤에 이어요.' : 'poll 로 앞에서 꺼낸 값을 바로 offer 로 뒤에 넣어요.', { r, hot: 'rotate', moved: x })
      }
    }
    const who = items.shift()!
    out.push(who); poll++
    let walk: number[]
    if (mode === 'circle') {
      head = (head + 1) % n
      if (head === 0) wrap++
      walk = [L.forR, L.out, L.head2, L.wrap2, L.sizeDec, L.app]
    } else if (mode === 'shift') {
      shift += items.length
      for (let j = 0; j < n; j++) if (j < items.length) slots[j] = items[j]
      walk = [L.forR, L.out, L.sh2, L.sizeDec, L.app]
    } else walk = [L.forR, L.out, L.app]
    snap('key', 'out', walk, { r: k, out: who, size: items.length, ...(mode === 'shift' ? { shift } : {}) },
      [{ b: `${k}번째 ${who}번이 나가요. 나간 순서: ${out.join(', ')}` }, { br: true }, items.length ? `남은 ${items.length}명이 다시 1부터 세요.` : '모두 나갔어요.'],
      mode === 'shift' ? `빼고 나서 남은 ${items.length}명을 또 당겨요. size 를 줄이고 답에 적어요.` : 'poll 로 빼고 다시 넣지 않아요. 그게 \'나간다\'예요.', { r: k, hot: 'out', moved: who })
  }
  const tailTxt = mode === 'circle' ? `head 가 ${wrap}바퀴 감겼어요.` : mode === 'linked' ? `노드를 ${node}개 만들었어요(사람은 ${n}명인데).` : mode === 'shift' ? `칸을 ${shift}번 당겼어요. 원형 큐는 0번이에요.` : '횟수는 원형 배열 큐와 같아요.'
  snap('end', 'end', [L.print], { rotate }, [{ b: `끝! <${out.join(', ')}>` }, { br: true }, `뒤로 보내기 ${rotate}번. ${tailTxt}`], '나간 순서와 센 횟수를 출력해요.')
  return f
}
