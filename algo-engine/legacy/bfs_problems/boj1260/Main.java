import java.io.*;
import java.util.*;

// 시간 O(N + M log M) · 메모리 O(N + M)
public class Main {
  static List<Integer>[] graph;
  static boolean[] visited;
  static StringBuilder sb = new StringBuilder();

  public static void main(String[] args) throws IOException {
    BufferedReader br = new BufferedReader(new InputStreamReader(System.in));
    StringTokenizer st = new StringTokenizer(br.readLine());
    int n = Integer.parseInt(st.nextToken());
    int m = Integer.parseInt(st.nextToken());
    int start = Integer.parseInt(st.nextToken());

    graph = new ArrayList[n + 1];
    for (int i = 1; i <= n; i++) graph[i] = new ArrayList<>();
    for (int i = 0; i < m; i++) {
      st = new StringTokenizer(br.readLine());
      int a = Integer.parseInt(st.nextToken());
      int b = Integer.parseInt(st.nextToken());
      graph[a].add(b); // 양방향 간선
      graph[b].add(a);
    }
    for (int i = 1; i <= n; i++) Collections.sort(graph[i]); // 작은 번호부터 방문하도록 정렬

    visited = new boolean[n + 1];
    dfs(start);
    sb.append('\n');

    visited = new boolean[n + 1]; // BFS 용으로 방문 기록 초기화
    bfs(start);
    System.out.println(sb);
  }

  static void dfs(int v) {
    visited[v] = true;
    sb.append(v).append(' ');
    for (int next : graph[v]) {
      if (!visited[next]) dfs(next); // 갈 수 있는 곳이면 바로 깊게 들어간다
    }
  }

  static void bfs(int start) {
    Queue<Integer> q = new ArrayDeque<>();
    q.add(start);
    visited[start] = true;
    while (!q.isEmpty()) {
      int v = q.poll();
      sb.append(v).append(' ');
      for (int next : graph[v]) {
        if (!visited[next]) {
          q.add(next);
          visited[next] = true; // 줄에 세울 때 방문 표시 (중복 추가 방지)
        }
      }
    }
  }
}
