// 움직이는 코테 풀이 등록부 — 주제(key)마다 "장면 만들기 · 결과 글자 · 왼쪽 칸 종류"를 한 줄씩 적는다.
// 새 주제(자료구조·알고리즘)는 algo-engine 루프가 utils/gen/<key>.ts 에 생성기를 쓰고 여기 한 줄을 더한다.
// 규칙: 생성기의 마지막 장면을 out() 으로 바꾼 글자가 그 Java 의 실제 출력(variants[].stdout)과 같아야 한다 — frames.test.ts 가 전부 대조.
import { adjFromEdges, genBfsFrames, parseAdjacency, parseEdges, type Struct } from './algo'
import { arrOut, distOut, genDfsFrames, genDijkstraFrames, genSortFrames, parseArray, parseWeighted, type ArrayState, type GraphState, type SortKind } from './frames'
import { genStackFrames, stackOut, type StackMode, type StackState } from './gen/stack'
import { genQueueFrames, queueOut, type QueueMode, type QueueState } from './gen/queue'
import { dequeOut, genDequeFrames, type DequeMode, type DequeState } from './gen/deque'
import { genHashFrames, hashOut, type HashMode, type HashState } from './gen/hashmap'
import { genHeapFrames, heapOut, type HeapMode, type HeapState } from './gen/heap'
import { genTreeFrames, treeOut, type TreeMode, type TreeState } from './gen/tree'

export interface ReelVariant { struct: string; sorted: boolean | null; file: string; src: string; stdout: string; label?: string }
export interface ReelSpecLite { meta: { V?: number }; frames?: unknown[] }
// eslint-disable-next-line @typescript-eslint/no-explicit-any
type AnyState = any
export interface ReelDef {
  /** 왼쪽 칸: 그래프 저장 방식(BFS·DFS) · 다익스트라 방식 · 입력 배열 · spec.options 목록 */
  rail: 'storage' | 'dijkstra' | 'input' | 'options'
  /** 처음 고른 칸(variants[].struct) */
  first: string
  gen: (v: ReelVariant, spec: ReelSpecLite) => unknown[]
  out: (last: AnyState) => string
  /** 그래프 저장 방식 칸이 쓰는 이웃 목록 */
  adj?: (v: ReelVariant, spec: ReelSpecLite) => number[][]
}

const graphAdj = (v: ReelVariant, spec: ReelSpecLite) =>
  v.struct === 'array' ? (parseAdjacency(v.src) ?? [[]]) : adjFromEdges(spec.meta.V ?? 8, parseEdges(v.src) ?? [], v.struct !== 'matrix' && !!v.sorted)
const sortDef = (k: SortKind): ReelDef => ({
  rail: 'input', first: 'random', gen: (v) => genSortFrames(k, parseArray(v.src), v.src), out: (s: ArrayState) => arrOut(k, s),
})

export const REELS: Record<string, ReelDef> = {
  bfs: { rail: 'storage', first: 'array', adj: graphAdj, gen: (v, spec) => genBfsFrames(v.struct as Struct, graphAdj(v, spec), v.src), out: (s: GraphState) => s.order.join(' ') },
  dfs: { rail: 'storage', first: 'array', adj: graphAdj, gen: (v, spec) => genDfsFrames(v.struct as Struct, graphAdj(v, spec), v.src), out: (s: GraphState) => s.order.join(' ') },
  dijkstra: { rail: 'dijkstra', first: 'pq', gen: (v, spec) => genDijkstraFrames(v.struct as 'pq' | 'array', spec.meta.V ?? 6, parseWeighted(v.src), v.src), out: (s: GraphState) => distOut(s.dist) },
  bubble: sortDef('bubble'),
  selection: sortDef('selection'),
  insertion: sortDef('insertion'),
  quick: sortDef('quick'),
  merge: sortDef('merge'),
  counting: sortDef('counting'),
  stack: { rail: 'options', first: 'array', gen: (v) => genStackFrames(v.struct as StackMode, v.src), out: (s: StackState) => stackOut(s) },
  queue: { rail: 'options', first: 'circle', gen: (v) => genQueueFrames(v.struct as QueueMode, v.src), out: (s: QueueState) => queueOut(s) },
  deque: { rail: 'options', first: 'array', gen: (v) => genDequeFrames(v.struct as DequeMode, v.src), out: (s: DequeState) => dequeOut(s) },
  hashmap: { rail: 'options', first: 'chain', gen: (v) => genHashFrames(v.struct as HashMode, v.src), out: (s: HashState) => hashOut(s) },
  heap: { rail: 'options', first: 'array', gen: (v) => genHeapFrames(v.struct as HeapMode, v.src), out: (s: HeapState) => heapOut(s) },
  tree: { rail: 'options', first: 'array', gen: (v) => genTreeFrames(v.struct as TreeMode, v.src), out: (s: TreeState) => treeOut(s) },
}
