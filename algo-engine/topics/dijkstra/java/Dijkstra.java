import java.util.*;

public class Dijkstra {
  public static void main(String[] args) {
    int n = 6, INF = Integer.MAX_VALUE;
    int[][] edges = {{1, 2, 2}, {1, 3, 5}, {1, 4, 1}, {2, 3, 3}, {2, 4, 2}, {3, 2, 3},
                     {3, 6, 5}, {4, 3, 3}, {4, 5, 1}, {5, 3, 1}, {5, 6, 2}};
    List<List<int[]>> g = new ArrayList<>();
    for (int i = 0; i <= n; i++) g.add(new ArrayList<>());
    for (int[] e : edges) g.get(e[0]).add(new int[]{e[1], e[2]});
    int[] dist = new int[n + 1];
    Arrays.fill(dist, INF);
    PriorityQueue<int[]> pq = new PriorityQueue<>((a, b) -> a[0] - b[0]);
    dist[1] = 0;
    pq.add(new int[]{0, 1});
    while (!pq.isEmpty()) {
      int[] cur = pq.poll();
      int d = cur[0], now = cur[1];
      if (dist[now] < d) continue;
      for (int[] e : g.get(now)) {
        int cost = d + e[1];
        if (cost < dist[e[0]]) {
          dist[e[0]] = cost;
          pq.add(new int[]{cost, e[0]});
        }
      }
    }
    System.out.println(Arrays.toString(Arrays.copyOfRange(dist, 1, n + 1)));
  }
}
