import java.io.*;
import java.util.*;

// 시간 O(N² log N) · 메모리 O(N²)   (테스트 케이스마다)
public class Main {
  public static void main(String[] args) throws IOException {
    BufferedReader br = new BufferedReader(new InputStreamReader(System.in));
    int[] dx = {-1, 1, 0, 0};
    int[] dy = {0, 0, -1, 1};
    StringBuilder sb = new StringBuilder();
    int tc = 0;
    while (true) {
      int n = Integer.parseInt(br.readLine().trim());
      if (n == 0) break; // 0 이 나오면 입력 끝
      int[][] cost = new int[n][n];
      for (int i = 0; i < n; i++) {
        StringTokenizer st = new StringTokenizer(br.readLine());
        for (int j = 0; j < n; j++) cost[i][j] = Integer.parseInt(st.nextToken());
      }

      int[][] dist = new int[n][n];
      for (int[] row : dist) Arrays.fill(row, Integer.MAX_VALUE);
      PriorityQueue<int[]> pq = new PriorityQueue<>((a, b) -> a[0] - b[0]);
      dist[0][0] = cost[0][0]; // 출발 칸의 값도 낸다
      pq.add(new int[]{dist[0][0], 0, 0});
      while (!pq.isEmpty()) {
        int[] cur = pq.poll();
        int d = cur[0], x = cur[1], y = cur[2];
        if (dist[x][y] < d) continue;
        for (int k = 0; k < 4; k++) {
          int nx = x + dx[k], ny = y + dy[k];
          if (nx < 0 || ny < 0 || nx >= n || ny >= n) continue;
          int nd = d + cost[nx][ny]; // 칸에 들어갈 때 그 칸 값만큼 든다
          if (nd < dist[nx][ny]) {
            dist[nx][ny] = nd;
            pq.add(new int[]{nd, nx, ny});
          }
        }
      }
      sb.append("Problem ").append(++tc).append(": ").append(dist[n - 1][n - 1]).append('\n');
    }
    System.out.print(sb);
  }
}
