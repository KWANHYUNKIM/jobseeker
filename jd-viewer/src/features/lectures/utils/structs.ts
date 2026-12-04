import type { Struct } from './algo'

/** 그래프 저장 방식별 설명 — 자료구조 레일과 아래 '자료구조·정렬 비교' 표가 같이 쓴다 */
export const STRUCT_INFO: Record<Struct, { tab: string; decl: string; find: string; total: string; mem: string; trait: string }> = {
  array: {
    tab: 'int[][]',
    decl: 'static int[][] graph = {{}, {2, 3, 8}, …};',
    find: '이웃 수만큼만',
    total: 'O(V + E)',
    mem: 'O(V + E)',
    trait: '값을 코드에 직접 적어요. 줄마다 길이가 달라도 되지만, 이웃 개수를 미리 알아야 해요.',
  },
  arraylist: {
    tab: 'ArrayList',
    decl: 'List<List<Integer>> graph = new ArrayList<>();',
    find: '이웃 수만큼만 (칸이 붙어 있어 빠름)',
    total: 'O(V + E)',
    mem: 'O(V + E)',
    trait: 'add() 한 순서 = 이웃 순서. 코테에서 가장 많이 써요.',
  },
  linkedlist: {
    tab: 'LinkedList',
    decl: 'List<Integer>[] graph = new LinkedList[9];',
    find: '이웃 수만큼, 화살표를 따라가며',
    total: 'O(V + E)',
    mem: 'O(V + E) + 상자마다 주소',
    trait: '순서 규칙은 ArrayList 와 같아요. get(i) 로 꺼내면 매번 처음부터 따라가서 느려져요.',
  },
  matrix: {
    tab: 'boolean[][]',
    decl: 'boolean[][] graph = new boolean[9][9];',
    find: '노드 수만큼 (줄 전체를 훑음)',
    total: 'O(V²)',
    mem: 'O(V²) — 노드 1만 개면 약 100MB',
    trait: '1번부터 훑어서 늘 작은 번호부터 방문해요. 코테에서는 거의 안 써요.',
  },
}
export const STRUCTS: Struct[] = ['array', 'arraylist', 'linkedlist', 'matrix']
