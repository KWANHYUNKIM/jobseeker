import java.util.*;

public class BfsArrayListSorted {
  // 선(간선)을 이 순서로 입력받았다
  static int[][] edges = {{1, 3}, {3, 5}, {1, 2}, {7, 8}, {4, 5}, {1, 8}, {2, 7}, {6, 7}, {3, 4}};
  static List<List<Integer>> graph = new ArrayList<>();
  static boolean[] visited = new boolean[9];

  public static void main(String[] args) {
    for (int i = 0; i <= 8; i++) graph.add(new ArrayList<>());
    for (int[] e : edges) {
      graph.get(e[0]).add(e[1]);
      graph.get(e[1]).add(e[0]);
    }
    for (List<Integer> l : graph) Collections.sort(l);
    Queue<Integer> q = new ArrayDeque<>();
    q.add(1);
    visited[1] = true;
    while (!q.isEmpty()) {
      int v = q.poll();
      System.out.print(v + " ");
      for (int next : graph.get(v)) {
        if (!visited[next]) {
          q.add(next);
          visited[next] = true;
        }
      }
    }
  }
}
