import java.io.*;
import java.util.*;

// 시간 O(E log V) · 메모리 O(V + E)
public class Main {
  public static void main(String[] args) throws IOException {
    BufferedReader br = new BufferedReader(new InputStreamReader(System.in));
    StringTokenizer st = new StringTokenizer(br.readLine());
    int v = Integer.parseInt(st.nextToken());
    int e = Integer.parseInt(st.nextToken());
    int start = Integer.parseInt(br.readLine().trim());

    List<int[]>[] g = new ArrayList[v + 1];
    for (int i = 1; i <= v; i++) g[i] = new ArrayList<>();
    for (int i = 0; i < e; i++) {
      st = new StringTokenizer(br.readLine());
      int a = Integer.parseInt(st.nextToken());
      int b = Integer.parseInt(st.nextToken());
      int w = Integer.parseInt(st.nextToken());
      g[a].add(new int[]{b, w}); // 방향 있는 간선: a → b 한쪽만
    }

    int INF = Integer.MAX_VALUE;
    int[] dist = new int[v + 1];
    Arrays.fill(dist, INF);
    PriorityQueue<int[]> pq = new PriorityQueue<>((x, y) -> x[0] - y[0]);
    dist[start] = 0;
    pq.add(new int[]{0, start});
    while (!pq.isEmpty()) {
      int[] cur = pq.poll();
      int d = cur[0], now = cur[1];
      if (dist[now] < d) continue; // 이미 더 짧게 확정된 낡은 항목은 건너뛴다
      for (int[] ed : g[now]) {
        int cost = d + ed[1];
        if (cost < dist[ed[0]]) {
          dist[ed[0]] = cost;
          pq.add(new int[]{cost, ed[0]});
        }
      }
    }

    StringBuilder sb = new StringBuilder();
    for (int i = 1; i <= v; i++) sb.append(dist[i] == INF ? "INF" : dist[i]).append('\n');
    System.out.print(sb);
  }
}
