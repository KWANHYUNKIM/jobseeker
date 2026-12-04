import java.io.*;
import java.util.*;

// 시간 O(N + M) · 메모리 O(N + M)
public class Main {
  static List<Integer>[] graph;
  static boolean[] visited;
  static int count = 0;

  public static void main(String[] args) throws IOException {
    BufferedReader br = new BufferedReader(new InputStreamReader(System.in));
    int n = Integer.parseInt(br.readLine().trim());
    int m = Integer.parseInt(br.readLine().trim());

    graph = new ArrayList[n + 1];
    for (int i = 1; i <= n; i++) graph[i] = new ArrayList<>();
    for (int i = 0; i < m; i++) {
      StringTokenizer st = new StringTokenizer(br.readLine());
      int a = Integer.parseInt(st.nextToken());
      int b = Integer.parseInt(st.nextToken());
      graph[a].add(b); // 연결은 양쪽 방향
      graph[b].add(a);
    }

    visited = new boolean[n + 1];
    dfs(1);
    System.out.println(count - 1); // 1번 컴퓨터 자신은 빼고 센다
  }

  static void dfs(int v) {
    visited[v] = true;
    count++; // 감염된 컴퓨터 한 대 추가
    for (int next : graph[v]) {
      if (!visited[next]) dfs(next);
    }
  }
}
