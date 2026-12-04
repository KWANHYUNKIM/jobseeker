import java.util.*;

// 시간 O(n·m) · 메모리 O(n·m)
class Solution {
  public int solution(int[][] maps) {
    int n = maps.length, m = maps[0].length;
    int[] dx = {-1, 1, 0, 0};
    int[] dy = {0, 0, -1, 1};
    int[][] dist = new int[n][m]; // 0 이면 아직 안 간 칸

    Queue<int[]> q = new ArrayDeque<>();
    q.add(new int[]{0, 0});
    dist[0][0] = 1; // 시작 칸도 센다
    while (!q.isEmpty()) {
      int[] cur = q.poll();
      int x = cur[0], y = cur[1];
      for (int d = 0; d < 4; d++) {
        int nx = x + dx[d], ny = y + dy[d];
        if (nx < 0 || ny < 0 || nx >= n || ny >= m) continue;
        if (maps[nx][ny] == 0 || dist[nx][ny] != 0) continue; // 벽이거나 이미 방문
        dist[nx][ny] = dist[x][y] + 1;
        q.add(new int[]{nx, ny});
      }
    }
    return dist[n - 1][m - 1] == 0 ? -1 : dist[n - 1][m - 1]; // 못 갔으면 -1
  }
}
