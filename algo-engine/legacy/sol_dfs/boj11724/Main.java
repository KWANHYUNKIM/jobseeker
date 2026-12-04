import java.io.*;
import java.util.*;

// 시간 O(N + M) · 메모리 O(N + M)
public class Main {
  static List<Integer>[] graph;
  static boolean[] visited;

  public static void main(String[] args) throws IOException {
    BufferedReader br = new BufferedReader(new InputStreamReader(System.in));
    StringTokenizer st = new StringTokenizer(br.readLine());
    int n = Integer.parseInt(st.nextToken());
    int m = Integer.parseInt(st.nextToken());

    graph = new ArrayList[n + 1];
    for (int i = 1; i <= n; i++) graph[i] = new ArrayList<>();
    for (int i = 0; i < m; i++) {
      st = new StringTokenizer(br.readLine());
      int u = Integer.parseInt(st.nextToken());
      int v = Integer.parseInt(st.nextToken());
      graph[u].add(v);
      graph[v].add(u);
    }

    visited = new boolean[n + 1];
    int components = 0;
    for (int i = 1; i <= n; i++) {
      if (!visited[i]) { // 아직 안 칠한 정점 = 새 덩어리의 시작
        dfs(i);
        components++;
      }
    }
    System.out.println(components);
  }

  static void dfs(int v) {
    visited[v] = true;
    for (int next : graph[v]) {
      if (!visited[next]) dfs(next); // 깊이는 최대 N(1,000)이라 재귀로 충분
    }
  }
}
