public class Dfs {
  static int[][] graph = {{}, {2, 3, 8}, {1, 7}, {1, 4, 5}, {3, 5}, {3, 4}, {7}, {2, 6, 8}, {1, 7}};
  static boolean[] visited = new boolean[9];

  static void dfs(int v) {
    visited[v] = true;
    System.out.print(v + " ");
    for (int next : graph[v]) {
      if (!visited[next]) {
        dfs(next);
      }
    }
  }

  public static void main(String[] args) {
    dfs(1);
  }
}
