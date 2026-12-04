import java.io.*;
import java.util.*;

// 시간 O(L) · 메모리 O(L)   (L = 100,001 칸)
public class Main {
  static final int MAX = 100000;

  public static void main(String[] args) throws IOException {
    BufferedReader br = new BufferedReader(new InputStreamReader(System.in));
    StringTokenizer st = new StringTokenizer(br.readLine());
    int n = Integer.parseInt(st.nextToken());
    int k = Integer.parseInt(st.nextToken());

    int[] dist = new int[MAX + 1];
    Arrays.fill(dist, -1); // -1 = 아직 안 간 위치

    Queue<Integer> q = new ArrayDeque<>();
    q.add(n);
    dist[n] = 0;
    while (!q.isEmpty()) {
      int x = q.poll();
      if (x == k) break; // 처음 꺼낸 순간이 최단 시간
      int[] nexts = {x - 1, x + 1, x * 2}; // 걷기 두 가지 + 순간이동
      for (int next : nexts) {
        if (next < 0 || next > MAX) continue; // 범위 밖은 갈 필요 없다
        if (dist[next] != -1) continue;
        dist[next] = dist[x] + 1;
        q.add(next);
      }
    }
    System.out.println(dist[k]);
  }
}
