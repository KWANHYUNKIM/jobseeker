// 움직이는 코테 풀이 — 스택(오큰수, 단조 스택)의 장면 만들기.
// 같은 일(오른쪽에서 처음 만나는 더 큰 수)을 네 가지로: 배열 스택 · ArrayDeque · java.util.Stack · 스택 없이 이중 for.
// 각 장면은 그 Java(public/lectures/algo/stack.json variants[].src)와 같은 순서로 돌며 남긴다.
// walk = 그 단계에서 실제로 지나가는 줄(정규식으로 찾는다), 마지막 장면의 out() = Java 의 실제 출력.
import { parseArray, type GFrame } from '../frames'

export type StackMode = 'array' | 'deque' | 'legacy' | 'naive'
export interface StackState {
  mode: StackMode
  a: number[]
  /** 지금 보는 칸 i */
  i: number | null
  /** 이중 for 의 j · 스택 버전은 방금 꺼낸 번호 */
  j: number | null
  /** 스택에 든 번호들(바닥 → 위) */
  st: number[]
  /** 배열 스택: int[] st 의 칸 그대로(null = 한 번도 안 쓴 칸) */
  slots: (number | null)[]
  top: number
  ans: number[]
  /** 오큰수를 찾은 칸 */
  found: number[]
  hot: 'cmp' | 'pop' | 'push' | 'stop' | null
  compare: number
}
type F = GFrame<StackState>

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

/** 마지막 장면 → Java 출력 모양 "7 5 7 4 4 7 -1 -1 / left [6, 7]" */
export function stackOut(s: StackState): string {
  const tail = s.mode === 'naive' ? `compare ${s.compare}` : `left [${(s.mode === 'deque' ? [...s.st].reverse() : s.st).join(', ')}]`
  return `${s.ans.join(' ')} / ${tail}`
}

export function genStackFrames(mode: StackMode, src: string): F[] {
  const a = parseArray(src)
  const n = a.length
  const f: F[] = []
  const ans: number[] = Array(n).fill(-1)
  const found: number[] = []
  const st: number[] = []
  const slots: (number | null)[] = Array(n).fill(null)
  let push = 0
  let pop = 0
  let compare = 0
  const snap = (kind: F['kind'], ev: string, walk: number[], vars: F['vars'], cap: F['cap'], glossText: string, st2: Partial<StackState> = {}) =>
    f.push({ kind, ev, walk: walk.filter((x) => x > 0), lines: [walk[walk.length - 1]], vars, ops: { push, pop, compare }, cap, gloss: gl(walk.filter((x) => x > 0), glossText), hold: holdOf(cap),
      state: { mode, a, i: null, j: null, st: [...st], slots: [...slots], top: st.length, ans: [...ans], found: [...found], hot: null, compare, ...st2 } })
  const print = lineOf(src, /System\.out\.println/)
  const L = {
    a: lineOf(src, /int\[\] a = /), fill: lineOf(src, /Arrays\.fill/), decl: lineOf(src, /(int\[\] st = |Deque<Integer> st|Stack<Integer> st)/), top: lineOf(src, /int top = 0/),
    forI: lineOf(src, /for \(int i = 0/), wh: lineOf(src, /while \((top > 0|!st\.isEmpty)/), pop: lineOf(src, /(st\[--top\]|st\.pop\(\))/), set: lineOf(src, /ans\[j\] = a\[i\]/),
    push: lineOf(src, /(st\[top\+\+\] = i|st\.push\(i\))/),
    init: lineOf(src, /ans\[i\] = -1/), forJ: lineOf(src, /for \(int j = i \+ 1/), cnt: lineOf(src, /compare\+\+/), test: lineOf(src, /if \(a\[j\] > a\[i\]\)/), found: lineOf(src, /ans\[i\] = a\[j\]/), brk: lineOf(src, /break;/),
  }
  const name = mode === 'array' ? 'int[] st' : mode === 'deque' ? 'ArrayDeque' : 'java.util.Stack'

  if (mode === 'naive') {
    snap('start', 'start', [L.a], {}, [{ b: `수 ${n}개: ${a.join(', ')}` }, { br: true }, '칸마다 오른쪽을 처음부터 다시 훑어요. 스택은 안 써요.'], '오큰수를 구할 배열이에요.')
    for (let i = 0; i < n; i++) {
      ans[i] = -1
      if (i === n - 1) {
        snap('skip', 'last', [L.forI, L.init, L.forJ], { i }, [{ b: `${i}번 칸(${a[i]})은 오른쪽에 아무것도 없어요.` }, { br: true }, '훑을 칸이 없어 -1 그대로예요.'], 'j 가 n 에 바로 닿아서 안쪽 for 는 한 번도 안 돌아요.', { i })
        break
      }
      for (let j = i + 1; j < n; j++) {
        compare++
        const head = j === i + 1 ? [L.forI, L.init] : []
        if (a[j] > a[i]) {
          ans[i] = a[j]; found.push(i)
          snap('key', 'found', [...head, L.forJ, L.cnt, L.test, L.found, L.brk], { i, j, compare }, [{ b: `${a[j]} > ${a[i]} — ${i}번 칸의 오큰수는 ${a[j]}예요.` }, { br: true }, `여기까지 ${j - i}칸을 훑었어요.`], '오른쪽에서 처음 만난 큰 수를 적고 안쪽 for 를 빠져나가요.', { i, j, hot: 'pop' })
          break
        }
        const end = j === n - 1
        snap('skip', 'scan', [...head, L.forJ, L.cnt, L.test], { i, j, compare }, [{ b: `${a[j]}은(는) ${a[i]}보다 안 커요. 한 칸 더 오른쪽으로.` }, ...(end ? [{ br: true } as const, '끝까지 못 찾아서 -1 이에요.'] : [])], '작거나 같으면 그냥 다음 칸을 봐요. 이 비교가 칸마다 되풀이돼요.', { i, j, hot: 'cmp' })
      }
    }
    snap('end', 'end', [print], { compare }, [{ b: `끝! ${ans.join(' ')}` }, { br: true }, `두 수를 ${compare}번 견줬어요. 거꾸로 줄어드는 수열이면 n²/2 번까지 늘어요.`], '답과 비교 횟수를 출력해요.')
    return f
  }

  snap('start', 'start', [L.a, L.fill, L.decl, ...(mode === 'array' ? [L.top] : [])], {}, [{ b: `수 ${n}개: ${a.join(', ')}. 답은 모두 -1 로 시작해요.` }, { br: true }, `${name} 에는 아직 오큰수를 못 찾은 칸 번호를 쌓아요.`], mode === 'array' ? 'int 배열 하나와 top(든 개수)만 있으면 스택이에요.' : mode === 'deque' ? 'ArrayDeque 를 스택처럼 써요. push·pop·peek 이 모두 맨 앞에서 일어나요.' : 'java.util.Stack 은 Vector 를 물려받아 메서드마다 잠금(synchronized)이 걸려요.')
  for (let i = 0; i < n; i++) {
    let first = true
    let pushed = false
    const head = () => (first ? [L.forI] : [])
    while (st.length) {
      const t = st[st.length - 1]
      compare++
      if (a[t] < a[i]) {
        st.pop(); pop++
        ans[t] = a[i]; found.push(t)
        snap('key', 'pop', [...head(), L.wh, L.pop, L.set], { i, j: t, top: st.length }, [{ b: `맨 위 ${a[t]}(${t}번) < ${a[i]} → 꺼내요. ${t}번의 오큰수는 ${a[i]}.` }, { br: true }, st.length ? `이제 맨 위는 ${a[st[st.length - 1]]}(${st[st.length - 1]}번)이에요.` : '스택이 비었어요.'],
          mode === 'array' ? 'top 만 한 칸 내려요. 칸의 값은 지우지 않아요(다음 push 가 덮어써요).' : '맨 위 번호를 꺼내고, 그 칸의 답을 지금 수로 적어요.', { i, j: t, hot: 'pop' })
        first = false
        continue
      }
      st.push(i); push++; slots[st.length - 1] = i
      snap('change', 'push', [...head(), L.wh, L.push], { i, top: st.length }, [{ b: `맨 위 ${a[t]} ≥ ${a[i]} → 멈추고 ${a[i]}(${i}번)을 쌓아요.` }, { br: true }, '스택은 위로 갈수록 작아요(단조 스택).'], '더 작은 수가 위에 올라가요. 아래쪽 큰 수는 계속 기다려요.', { i, j: t, hot: 'stop' })
      pushed = true
      break
    }
    if (pushed) continue
    st.push(i); push++; slots[st.length - 1] = i
    snap('change', 'push', [...head(), L.wh, L.push], { i, top: st.length }, [{ b: first ? `스택이 비어 있어서 ${a[i]}(${i}번)을 바로 쌓아요.` : `다 꺼내서 스택이 비었어요. ${a[i]}(${i}번)을 쌓아요.` }, { br: true }, first ? '아직 이 수보다 큰 수를 못 만났어요.' : `${a[i]}보다 큰 수는 왼쪽에 없었어요.`], '비었으면 while 조건이 거짓이라 바로 넣어요.', { i, hot: 'push' })
  }
  const left = mode === 'deque' ? [...st].reverse() : st
  snap('end', 'end', [print], { top: st.length }, [{ b: `끝! ${ans.join(' ')}` }, { br: true }, `스택에 남은 [${left.join(', ')}] 은 오큰수가 없어서 -1 이에요.${mode === 'deque' ? ' 덱은 위부터 찍혀요.' : ''}`], mode === 'deque' ? 'ArrayDeque 를 그대로 찍으면 맨 위(head)부터 나와요 — 배열·Stack 과 순서가 반대예요.' : '답과 스택에 남은 번호를 출력해요(바닥부터).')
  return f
}
