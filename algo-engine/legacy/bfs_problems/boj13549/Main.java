import java.io.*;
import java.util.*;

// 시간 O(L) · 메모리 O(L)   (L = 100,001 칸, 0-1 BFS)
public class Main {
  static final int MAX = 100000;

  public static void main(String[] args) throws IOException {
    BufferedReader br = new BufferedReader(new InputStreamReader(System.in));
    StringTokenizer st = new StringTokenizer(br.readLine());
    int n = Integer.parseInt(st.nextToken());
    int k = Integer.parseInt(st.nextToken());

    int[] dist = new int[MAX + 1];
    Arrays.fill(dist, Integer.MAX_VALUE); // 아직 모르는 시간 = 무한대

    ArrayDeque<Integer> dq = new ArrayDeque<>();
    dq.add(n);
    dist[n] = 0;
    while (!dq.isEmpty()) {
      int x = dq.pollFirst();
      // 비용이 0/1 로 섞여서 "줄 세울 때 방문 표시" 대신 더 짧으면 갱신한다
      if (x * 2 <= MAX && dist[x * 2] > dist[x]) {
        dist[x * 2] = dist[x];
        dq.offerFirst(x * 2); // 0초 이동은 줄 맨 앞에
      }
      int[] walks = {x - 1, x + 1};
      for (int next : walks) {
        if (next < 0 || next > MAX) continue;
        if (dist[next] > dist[x] + 1) {
          dist[next] = dist[x] + 1;
          dq.offerLast(next); // 1초 이동은 줄 맨 뒤에
        }
      }
    }
    System.out.println(dist[k]);
  }
}
