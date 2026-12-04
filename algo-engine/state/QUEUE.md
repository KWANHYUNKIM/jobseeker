# 움직이는 코테 풀이 — 대기열

한 사이클 = 맨 위 `- [ ]` 주제 하나를 끝까지(PROMPT.md). 끝나면 `- [x]` 로 바꾸고 LOG.md 에 한 줄.
순서: CEO 가 2026-12-03 "정렬말고도 자료구조도 알려주는 세션" + "BFS DFS 다익스트라 말고도 더" 라고 해서 **자료구조를 먼저**, 그다음 코테 빈출 순.
대기열이 비면 PROMPT.md 0단계(백준 분류·프로그래머스 카테고리를 보고 다음 주제를 골라 여기에 더한다).
`key` 는 주소(/lectures/algo/<key>)와 topics/<key> 폴더 이름. group 은 public/lectures/algo/index.json 의 groups key.

## 끝난 것
- [x] `bfs` BFS (graph)
- [x] `dfs` DFS (graph)
- [x] `dijkstra` 다익스트라 (shortest)
- [x] `bubble` `selection` `insertion` `quick` `merge` `counting` 정렬 6종 (sort)

## 자료구조 (group: ds)
- [x] `stack` 스택 — push/pop 그림, 배열로 만든 스택 vs ArrayDeque vs java.util.Stack(왜 안 쓰나). 괄호·후위 표기·오큰수(단조 스택)
- [x] `queue` 큐 — 원형 배열 큐 vs ArrayDeque vs LinkedList. 요세푸스·카드2·프린터 큐
- [x] `deque` 덱 — 앞뒤로 넣고 빼기, 슬라이딩 윈도우 최솟값(단조 덱), AC(백준 5430)
- [x] `hashmap` 해시맵 — 버킷·충돌 그림, HashMap vs TreeMap vs 배열 카운팅. 완주하지 못한 선수·전화번호 목록·위장
- [x] `heap` 힙·우선순위 큐 — 배열 속 완전 이진 트리 그림(위로·아래로 올리기), 최소 힙 vs 최대 힙(Comparator). 더 맵게·디스크 컨트롤러·절댓값 힙
- [x] `tree` 트리 순회 — 전위·중위·후위·레벨 순회, 배열 vs 노드 클래스, 부모 찾기
- [ ] `bst` 이진 탐색 트리 — 넣기·찾기, 치우친 트리 O(n) vs 균형 O(log n), TreeSet/TreeMap
- [ ] `union-find` 유니온 파인드 — 부모 배열 그림, 그냥 vs 경로 압축 vs 랭크. 집합의 표현·여행 가자
- [ ] `trie` 트라이 — 글자 나무, 배열 자식 vs HashMap 자식. 전화번호 목록(트라이 풀이)
- [ ] `segment-tree` 세그먼트 트리 — 구간 합 갱신, 누적 합 배열(O(1) 질의·O(n) 갱신) vs 세그먼트 트리(O(log n)·O(log n))

## 탐색 (group: search)
- [ ] `binary-search` 이진 탐색 — lower/upper bound, 정렬 배열 vs 답을 이분 탐색(파라메트릭). 수 찾기·랜선 자르기·나무 자르기·입국심사
- [ ] `two-pointer` 투 포인터 — 두 수의 합·부분합, 이중 for O(n²) vs 투 포인터 O(n)
- [ ] `sliding-window` 슬라이딩 윈도우 — 고정 길이 구간, 매번 다시 더하기 vs 한 칸씩 밀기
- [ ] `prefix-sum` 누적 합 — 1차원·2차원, 구간 합 구하기 4·5

## DP (group: dp)
- [ ] `dp-basic` DP 기초 — 피보나치 재귀(지수) vs 메모이제이션 vs 바텀업 표 그림. 1로 만들기·계단 오르기
- [ ] `knapsack` 0-1 배낭 — 2차원 표 vs 1차원 거꾸로. 평범한 배낭
- [ ] `lis` 가장 긴 증가하는 부분 수열 — O(n²) 표 vs O(n log n) 이분 탐색
- [ ] `lcs` 최장 공통 부분 수열 — 2차원 표 그림

## 그리디 · 백트래킹 (group: greedy)
- [ ] `greedy` 그리디 — 회의실 배정·동전 0, 정렬 기준이 답을 가른다(반례 그림)
- [ ] `backtracking` 백트래킹 — N과 M·N-Queen, 가지치기 있을 때와 없을 때 호출 수

## 그래프 심화 (group: graph2)
- [ ] `topological-sort` 위상 정렬 — 진입 차수 큐(칸 알고리즘) vs DFS 후위. 줄 세우기·작업
- [ ] `kruskal` 크루스칼 — 간선 정렬 + 유니온 파인드
- [ ] `prim` 프림 — 우선순위 큐로 정점 넓히기, 크루스칼과 비교
- [ ] `floyd` 플로이드-워셜 — 3중 for 표 그림, 다익스트라 V번과 비교
- [ ] `bellman-ford` 벨만-포드 — 음수 간선·음수 사이클, 다익스트라가 틀리는 그림
- [ ] `zero-one-bfs` 0-1 BFS — 덱, 숨바꼭질 3

## 문자열 · 수학 (group: string)
- [ ] `sieve` 에라토스테네스의 체 — 하나씩 나눠 보기 O(n√n) vs 체 O(n log log n)
- [ ] `kmp` KMP — 실패 함수 표, 단순 비교 O(nm) vs O(n+m)
- [ ] `bitmask` 비트마스크 — 집합을 정수 하나로, 부분집합 돌기
