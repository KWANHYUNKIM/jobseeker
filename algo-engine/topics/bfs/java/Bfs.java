import java.util.*;

public class Bfs {
  static int[][] graph = {{}, {2, 3, 8}, {1, 7}, {1, 4, 5}, {3, 5}, {3, 4}, {7}, {2, 6, 8}, {1, 7}};
  static boolean[] visited = new boolean[9];

  public static void main(String[] args) {
    Queue<Integer> q = new ArrayDeque<>();
    q.add(1);
    visited[1] = true;
    while (!q.isEmpty()) {
      int v = q.poll();
      System.out.print(v + " ");
      for (int next : graph[v]) {
        if (!visited[next]) {
          q.add(next);
          visited[next] = true;
        }
      }
    }
  }
}
