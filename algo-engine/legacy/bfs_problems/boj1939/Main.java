import java.io.*;
import java.util.*;

// 시간 O((N + M) · log C) · 메모리 O(N + M)   (C = 최대 중량 1e9)
public class Main {
  static int n;
  static List<int[]>[] graph; // graph[a] 안에 {b, 중량제한}

  public static void main(String[] args) throws IOException {
    BufferedReader br = new BufferedReader(new InputStreamReader(System.in));
    StringTokenizer st = new StringTokenizer(br.readLine());
    n = Integer.parseInt(st.nextToken());
    int m = Integer.parseInt(st.nextToken());
    graph = new ArrayList[n + 1];
    for (int i = 1; i <= n; i++) graph[i] = new ArrayList<>();
    int maxC = 0;
    for (int i = 0; i < m; i++) {
      st = new StringTokenizer(br.readLine());
      int a = Integer.parseInt(st.nextToken());
      int b = Integer.parseInt(st.nextToken());
      int c = Integer.parseInt(st.nextToken());
      graph[a].add(new int[]{b, c});
      graph[b].add(new int[]{a, c});
      maxC = Math.max(maxC, c);
    }
    st = new StringTokenizer(br.readLine());
    int from = Integer.parseInt(st.nextToken());
    int to = Integer.parseInt(st.nextToken());
    int lo = 1, hi = maxC, answer = 0;
    while (lo <= hi) {
      int mid = lo + (hi - lo) / 2; // 이 무게를 실어도 갈 수 있을까?
      if (canGo(from, to, mid)) {
        answer = mid; // 된다 → 더 무겁게 시도
        lo = mid + 1;
      } else {
        hi = mid - 1; // 안 된다 → 더 가볍게
      }
    }
    System.out.println(answer);
  }

  // 중량제한 >= w 인 다리만 써서 from 에서 to 로 갈 수 있는지 BFS
  static boolean canGo(int from, int to, int w) {
    boolean[] visited = new boolean[n + 1];
    Queue<Integer> q = new ArrayDeque<>();
    q.add(from);
    visited[from] = true;
    while (!q.isEmpty()) {
      int v = q.poll();
      if (v == to) return true;
      for (int[] e : graph[v]) {
        if (e[1] >= w && !visited[e[0]]) { // 버틸 수 있는 다리만 건넌다
          q.add(e[0]);
          visited[e[0]] = true;
        }
      }
    }
    return false;
  }
}
