import java.io.*;
import java.util.*;

// 시간 O(N·M) · 메모리 O(N·M)
public class Main {
  public static void main(String[] args) throws IOException {
    BufferedReader br = new BufferedReader(new InputStreamReader(System.in));
    StringTokenizer st = new StringTokenizer(br.readLine());
    int m = Integer.parseInt(st.nextToken()); // 가로
    int n = Integer.parseInt(st.nextToken()); // 세로

    int[][] box = new int[n][m];
    Queue<int[]> q = new ArrayDeque<>();
    for (int i = 0; i < n; i++) {
      st = new StringTokenizer(br.readLine());
      for (int j = 0; j < m; j++) {
        box[i][j] = Integer.parseInt(st.nextToken());
        if (box[i][j] == 1) q.add(new int[]{i, j}); // 익은 토마토를 전부 처음에 줄에 세운다
      }
    }

    int[] dx = {-1, 1, 0, 0};
    int[] dy = {0, 0, -1, 1};
    while (!q.isEmpty()) {
      int[] cur = q.poll();
      int x = cur[0], y = cur[1];
      for (int d = 0; d < 4; d++) {
        int nx = x + dx[d], ny = y + dy[d];
        if (nx < 0 || ny < 0 || nx >= n || ny >= m) continue;
        if (box[nx][ny] != 0) continue; // 안 익은 토마토(0)만 익힌다
        box[nx][ny] = box[x][y] + 1; // 칸 값 = 익은 날짜 + 1 (방문 표시 겸용)
        q.add(new int[]{nx, ny});
      }
    }

    int max = 0;
    for (int i = 0; i < n; i++) {
      for (int j = 0; j < m; j++) {
        if (box[i][j] == 0) { // 끝까지 안 익은 토마토가 있다
          System.out.println(-1);
          return;
        }
        max = Math.max(max, box[i][j]);
      }
    }
    System.out.println(max - 1); // 처음 값이 1 이었으니 1을 뺀다
  }
}
