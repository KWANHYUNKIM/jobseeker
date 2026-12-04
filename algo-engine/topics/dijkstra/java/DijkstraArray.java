import java.util.*;

public class DijkstraArray {
  public static void main(String[] args) {
    int n = 6, INF = Integer.MAX_VALUE;
    int[][] edges = {{1, 2, 2}, {1, 3, 5}, {1, 4, 1}, {2, 3, 3}, {2, 4, 2}, {3, 2, 3},
                     {3, 6, 5}, {4, 3, 3}, {4, 5, 1}, {5, 3, 1}, {5, 6, 2}};
    int[][] g = new int[n + 1][n + 1];
    for (int[] e : edges) g[e[0]][e[1]] = e[2];
    int[] dist = new int[n + 1];
    boolean[] done = new boolean[n + 1];
    Arrays.fill(dist, INF);
    dist[1] = 0;
    for (int round = 0; round < n; round++) {
      int now = -1;
      for (int i = 1; i <= n; i++) {
        if (!done[i] && dist[i] != INF && (now == -1 || dist[i] < dist[now])) now = i;
      }
      if (now == -1) break;
      done[now] = true;
      for (int to = 1; to <= n; to++) {
        if (g[now][to] == 0) continue;
        int cost = dist[now] + g[now][to];
        if (cost < dist[to]) dist[to] = cost;
      }
    }
    System.out.println(Arrays.toString(Arrays.copyOfRange(dist, 1, n + 1)));
  }
}
