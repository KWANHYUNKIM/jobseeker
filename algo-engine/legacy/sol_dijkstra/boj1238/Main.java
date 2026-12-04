import java.io.*;
import java.util.*;

// 시간 O(M log N) · 메모리 O(N + M)   (다익스트라 2번)
public class Main {
  static int n;

  public static void main(String[] args) throws IOException {
    BufferedReader br = new BufferedReader(new InputStreamReader(System.in));
    StringTokenizer st = new StringTokenizer(br.readLine());
    n = Integer.parseInt(st.nextToken());
    int m = Integer.parseInt(st.nextToken());
    int x = Integer.parseInt(st.nextToken());

    List<int[]>[] g = new ArrayList[n + 1];
    List<int[]>[] rev = new ArrayList[n + 1];
    for (int i = 1; i <= n; i++) {
      g[i] = new ArrayList<>();
      rev[i] = new ArrayList<>();
    }
    for (int i = 0; i < m; i++) {
      st = new StringTokenizer(br.readLine());
      int a = Integer.parseInt(st.nextToken());
      int b = Integer.parseInt(st.nextToken());
      int t = Integer.parseInt(st.nextToken());
      g[a].add(new int[]{b, t});
      rev[b].add(new int[]{a, t}); // 화살표를 거꾸로 뒤집은 그래프
    }

    int[] back = dijkstra(g, x); // X → 각 집 (돌아가는 길)
    int[] go = dijkstra(rev, x); // 뒤집은 그래프에서 X → i = 원래 i → X (가는 길)
    int answer = 0;
    for (int i = 1; i <= n; i++) answer = Math.max(answer, go[i] + back[i]);
    System.out.println(answer);
  }

  static int[] dijkstra(List<int[]>[] g, int start) {
    int[] dist = new int[n + 1];
    Arrays.fill(dist, Integer.MAX_VALUE);
    PriorityQueue<int[]> pq = new PriorityQueue<>((a, b) -> a[0] - b[0]);
    dist[start] = 0;
    pq.add(new int[]{0, start});
    while (!pq.isEmpty()) {
      int[] cur = pq.poll();
      int d = cur[0], now = cur[1];
      if (dist[now] < d) continue;
      for (int[] e : g[now]) {
        int cost = d + e[1];
        if (cost < dist[e[0]]) {
          dist[e[0]] = cost;
          pq.add(new int[]{cost, e[0]});
        }
      }
    }
    return dist;
  }
}
