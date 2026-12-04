import type { ComponentType } from 'react'
import { StackStage } from './stages/StackStage'
import { QueueStage } from './stages/QueueStage'
import { DequeStage } from './stages/DequeStage'
import { HashStage } from './stages/HashStage'
import { HeapStage } from './stages/HeapStage'
import { TreeStage } from './stages/TreeStage'

/** 새 그림 종류(스택·큐·힙·트리·격자·DP 표 …) — algo-engine 루프가 components/stages/<이름>.tsx 를 만들고 여기 등록한다.
 *  spec.scene.type 이 키. 받는 것: s = 지금 장면의 state, scene = spec.scene. (그래프·배열은 stages.tsx 기본 그림) */
// eslint-disable-next-line @typescript-eslint/no-explicit-any
export const EXTRA_STAGES: Record<string, ComponentType<{ s: any; scene: any }>> = {
  stack: StackStage,
  queue: QueueStage,
  deque: DequeStage,
  hash: HashStage,
  heap: HeapStage,
  tree: TreeStage,
}
