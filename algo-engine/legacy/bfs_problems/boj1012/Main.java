import java.io.*;
import java.util.*;

// 시간 O(T·M·N) · 메모리 O(M·N)
public class Main {
  public static void main(String[] args) throws IOException {
    BufferedReader br = new BufferedReader(new InputStreamReader(System.in));
    int t = Integer.parseInt(br.readLine().trim());
    int[] dx = {-1, 1, 0, 0};
    int[] dy = {0, 0, -1, 1};
    StringBuilder sb = new StringBuilder();

    while (t-- > 0) {
      StringTokenizer st = new StringTokenizer(br.readLine());
      int m = Integer.parseInt(st.nextToken()); // 가로
      int n = Integer.parseInt(st.nextToken()); // 세로
      int k = Integer.parseInt(st.nextToken());
      boolean[][] field = new boolean[m][n];
      for (int i = 0; i < k; i++) {
        st = new StringTokenizer(br.readLine());
        field[Integer.parseInt(st.nextToken())][Integer.parseInt(st.nextToken())] = true; // 배추 위치
      }

      boolean[][] visited = new boolean[m][n];
      int worms = 0;
      for (int x = 0; x < m; x++) {
        for (int y = 0; y < n; y++) {
          if (!field[x][y] || visited[x][y]) continue;
          worms++; // 새 배추 덩어리 = 지렁이 한 마리
          Queue<int[]> q = new ArrayDeque<>();
          q.add(new int[]{x, y});
          visited[x][y] = true;
          while (!q.isEmpty()) {
            int[] cur = q.poll();
            for (int d = 0; d < 4; d++) {
              int nx = cur[0] + dx[d], ny = cur[1] + dy[d];
              if (nx < 0 || ny < 0 || nx >= m || ny >= n) continue;
              if (!field[nx][ny] || visited[nx][ny]) continue;
              visited[nx][ny] = true; // 붙어 있는 배추는 같은 덩어리
              q.add(new int[]{nx, ny});
            }
          }
        }
      }
      sb.append(worms).append('\n');
    }
    System.out.print(sb);
  }
}
