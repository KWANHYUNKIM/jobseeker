import java.util.*;

// 시간 O(R log N) · 메모리 O(N + R)   (R = 도로 수)
class Solution {
  public int solution(int N, int[][] road, int K) {
    List<int[]>[] g = new ArrayList[N + 1];
    for (int i = 1; i <= N; i++) g[i] = new ArrayList<>();
    for (int[] r : road) {
      g[r[0]].add(new int[]{r[1], r[2]}); // 도로는 양방향
      g[r[1]].add(new int[]{r[0], r[2]});
    }

    int[] dist = new int[N + 1];
    Arrays.fill(dist, Integer.MAX_VALUE);
    PriorityQueue<int[]> pq = new PriorityQueue<>((a, b) -> a[0] - b[0]);
    dist[1] = 0;
    pq.add(new int[]{0, 1});
    while (!pq.isEmpty()) {
      int[] cur = pq.poll();
      int d = cur[0], now = cur[1];
      if (dist[now] < d) continue;
      for (int[] e : g[now]) {
        int cost = d + e[1];
        if (cost <= K && cost < dist[e[0]]) { // K 를 넘는 길은 더 볼 필요가 없다
          dist[e[0]] = cost;
          pq.add(new int[]{cost, e[0]});
        }
      }
    }

    int answer = 0;
    for (int i = 1; i <= N; i++) {
      if (dist[i] <= K) answer++; // 1번 마을(거리 0)도 포함
    }
    return answer;
  }
}
