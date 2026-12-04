import java.io.*;
import java.util.*;

// 시간 O(N) · 메모리 O(N)
public class Main {
  public static void main(String[] args) throws IOException {
    BufferedReader br = new BufferedReader(new InputStreamReader(System.in));
    int n = Integer.parseInt(br.readLine().trim());
    List<List<Integer>> adj = new ArrayList<>();
    for (int i = 0; i <= n; i++) adj.add(new ArrayList<>());
    for (int i = 0; i < n - 1; i++) {
      StringTokenizer st = new StringTokenizer(br.readLine());
      int a = Integer.parseInt(st.nextToken()), b = Integer.parseInt(st.nextToken());
      adj.get(a).add(b); // 방향을 모르니 양쪽에
      adj.get(b).add(a);
    }
    int[] parent = new int[n + 1]; // 0 = 아직 모름
    Deque<Integer> q = new ArrayDeque<>();
    q.offer(1);
    parent[1] = -1; // 뿌리
    while (!q.isEmpty()) {
      int v = q.poll();
      for (int next : adj.get(v)) {
        if (parent[next] != 0) continue; // 내 부모 쪽
        parent[next] = v; // 처음 닿은 쪽이 부모
        q.offer(next);
      }
    }
    StringBuilder sb = new StringBuilder();
    for (int i = 2; i <= n; i++) sb.append(parent[i]).append('\n');
    System.out.print(sb);
  }
}
