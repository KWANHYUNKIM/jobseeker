import java.io.*;
import java.util.*;

// 시간 O(n) · 메모리 O(n)
public class Main {
  static List<int[]>[] adj;
  static int n;

  // start 에서 모든 노드까지의 거리 (스택으로, 재귀 없이)
  static int[] far(int start) {
    int[] dist = new int[n + 1];
    Arrays.fill(dist, -1);
    Deque<Integer> st = new ArrayDeque<>();
    st.push(start);
    dist[start] = 0;
    while (!st.isEmpty()) {
      int v = st.pop();
      for (int[] e : adj[v]) {
        if (dist[e[0]] != -1) continue;
        dist[e[0]] = dist[v] + e[1];
        st.push(e[0]);
      }
    }
    return dist;
  }

  static int argmax(int[] d) {
    int best = 1;
    for (int i = 1; i <= n; i++) if (d[i] > d[best]) best = i;
    return best;
  }

  @SuppressWarnings("unchecked")
  public static void main(String[] args) throws IOException {
    BufferedReader br = new BufferedReader(new InputStreamReader(System.in));
    n = Integer.parseInt(br.readLine().trim());
    adj = new List[n + 1];
    for (int i = 0; i <= n; i++) adj[i] = new ArrayList<>();
    for (int i = 0; i < n - 1; i++) {
      StringTokenizer st = new StringTokenizer(br.readLine());
      int a = Integer.parseInt(st.nextToken()), b = Integer.parseInt(st.nextToken()), w = Integer.parseInt(st.nextToken());
      adj[a].add(new int[]{b, w}); // 지름은 위아래 없이 다니니 양쪽에
      adj[b].add(new int[]{a, w});
    }
    int u = argmax(far(1)); // 1 에서 가장 먼 노드 = 지름의 한쪽 끝
    int[] d = far(u);
    System.out.println(d[argmax(d)]); // 그 끝에서 가장 먼 거리 = 지름
  }
}
