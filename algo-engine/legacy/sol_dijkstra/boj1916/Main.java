import java.io.*;
import java.util.*;

// 시간 O(M log N) · 메모리 O(N + M)
public class Main {
  public static void main(String[] args) throws IOException {
    BufferedReader br = new BufferedReader(new InputStreamReader(System.in));
    int n = Integer.parseInt(br.readLine().trim());
    int m = Integer.parseInt(br.readLine().trim());

    List<int[]>[] g = new ArrayList[n + 1];
    for (int i = 1; i <= n; i++) g[i] = new ArrayList<>();
    for (int i = 0; i < m; i++) {
      StringTokenizer st = new StringTokenizer(br.readLine());
      int a = Integer.parseInt(st.nextToken());
      int b = Integer.parseInt(st.nextToken());
      int c = Integer.parseInt(st.nextToken());
      g[a].add(new int[]{b, c}); // 버스는 한 방향
    }
    StringTokenizer st = new StringTokenizer(br.readLine());
    int from = Integer.parseInt(st.nextToken());
    int to = Integer.parseInt(st.nextToken());

    int[] dist = new int[n + 1];
    Arrays.fill(dist, Integer.MAX_VALUE);
    PriorityQueue<int[]> pq = new PriorityQueue<>((x, y) -> x[0] - y[0]);
    dist[from] = 0;
    pq.add(new int[]{0, from});
    while (!pq.isEmpty()) {
      int[] cur = pq.poll();
      int d = cur[0], now = cur[1];
      if (dist[now] < d) continue; // 낡은 항목 건너뛰기 (없으면 0.5초 안에 못 들어올 수 있다)
      if (now == to) break; // 도착 도시가 확정되면 바로 끝
      for (int[] e : g[now]) {
        int cost = d + e[1];
        if (cost < dist[e[0]]) {
          dist[e[0]] = cost;
          pq.add(new int[]{cost, e[0]});
        }
      }
    }
    System.out.println(dist[to]);
  }
}
