import java.io.*;
import java.util.*;

// 시간 O(M·N·H) · 메모리 O(M·N·H)
public class Main {
  public static void main(String[] args) throws IOException {
    BufferedReader br = new BufferedReader(new InputStreamReader(System.in));
    StringTokenizer st = new StringTokenizer(br.readLine());
    int m = Integer.parseInt(st.nextToken()); // 가로
    int n = Integer.parseInt(st.nextToken()); // 세로
    int h = Integer.parseInt(st.nextToken()); // 높이(층)

    int[][][] box = new int[h][n][m];
    Queue<int[]> q = new ArrayDeque<>();
    for (int z = 0; z < h; z++) {
      for (int i = 0; i < n; i++) {
        st = new StringTokenizer(br.readLine());
        for (int j = 0; j < m; j++) {
          box[z][i][j] = Integer.parseInt(st.nextToken());
          if (box[z][i][j] == 1) q.add(new int[]{z, i, j}); // 익은 토마토 전부 출발점
        }
      }
    }

    int[] dz = {0, 0, 0, 0, -1, 1}; // 위·아래 층까지 6방향
    int[] dx = {-1, 1, 0, 0, 0, 0};
    int[] dy = {0, 0, -1, 1, 0, 0};
    while (!q.isEmpty()) {
      int[] cur = q.poll();
      int z = cur[0], x = cur[1], y = cur[2];
      for (int d = 0; d < 6; d++) {
        int nz = z + dz[d], nx = x + dx[d], ny = y + dy[d];
        if (nz < 0 || nx < 0 || ny < 0 || nz >= h || nx >= n || ny >= m) continue;
        if (box[nz][nx][ny] != 0) continue;
        box[nz][nx][ny] = box[z][x][y] + 1; // 익은 날짜 기록 = 방문 표시
        q.add(new int[]{nz, nx, ny});
      }
    }

    int max = 0;
    for (int[][] floor : box) {
      for (int[] row : floor) {
        for (int v : row) {
          if (v == 0) { // 못 익은 토마토가 남았다
            System.out.println(-1);
            return;
          }
          max = Math.max(max, v);
        }
      }
    }
    System.out.println(max - 1);
  }
}
