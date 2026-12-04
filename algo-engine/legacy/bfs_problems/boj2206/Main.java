import java.io.*;
import java.util.*;

// 시간 O(N·M·2) · 메모리 O(N·M·2)
public class Main {
  public static void main(String[] args) throws IOException {
    BufferedReader br = new BufferedReader(new InputStreamReader(System.in));
    StringTokenizer st = new StringTokenizer(br.readLine());
    int n = Integer.parseInt(st.nextToken());
    int m = Integer.parseInt(st.nextToken());
    char[][] map = new char[n][];
    for (int i = 0; i < n; i++) map[i] = br.readLine().trim().toCharArray();

    int[] dx = {-1, 1, 0, 0};
    int[] dy = {0, 0, -1, 1};
    // visited[x][y][0] = 벽 안 부수고 도착, [1] = 이미 하나 부수고 도착
    boolean[][][] visited = new boolean[n][m][2];

    Queue<int[]> q = new ArrayDeque<>(); // {x, y, 부순 횟수, 지나온 칸 수}
    q.add(new int[]{0, 0, 0, 1});
    visited[0][0][0] = true;
    while (!q.isEmpty()) {
      int[] cur = q.poll();
      int x = cur[0], y = cur[1], broken = cur[2], dist = cur[3];
      if (x == n - 1 && y == m - 1) { // 처음 도착한 순간이 최단
        System.out.println(dist);
        return;
      }
      for (int d = 0; d < 4; d++) {
        int nx = x + dx[d], ny = y + dy[d];
        if (nx < 0 || ny < 0 || nx >= n || ny >= m) continue;
        if (map[nx][ny] == '0' && !visited[nx][ny][broken]) {
          visited[nx][ny][broken] = true; // 빈 칸: 상태 그대로 이동
          q.add(new int[]{nx, ny, broken, dist + 1});
        } else if (map[nx][ny] == '1' && broken == 0 && !visited[nx][ny][1]) {
          visited[nx][ny][1] = true; // 벽: 아직 안 부쉈을 때만 부수고 이동
          q.add(new int[]{nx, ny, 1, dist + 1});
        }
      }
    }
    System.out.println(-1);
  }
}
