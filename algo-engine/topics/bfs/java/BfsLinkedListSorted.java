import java.util.*;

public class BfsLinkedListSorted {
  // 선(간선)을 이 순서로 입력받았다
  static int[][] edges = {{1, 3}, {3, 5}, {1, 2}, {7, 8}, {4, 5}, {1, 8}, {2, 7}, {6, 7}, {3, 4}};
  @SuppressWarnings("unchecked")
  static List<Integer>[] graph = new LinkedList[9];
  static boolean[] visited = new boolean[9];

  public static void main(String[] args) {
    for (int i = 0; i <= 8; i++) graph[i] = new LinkedList<>();
    for (int[] e : edges) {
      graph[e[0]].add(e[1]);
      graph[e[1]].add(e[0]);
    }
    for (List<Integer> l : graph) Collections.sort(l);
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
