import java.io.*;
import java.util.*;

// 시간 O(N·M) · 메모리 O(N·M)
public class Main {
  public static void main(String[] args) throws IOException {
    BufferedReader br = new BufferedReader(new InputStreamReader(System.in));
    StringTokenizer st = new StringTokenizer(br.readLine());
    int n = Integer.parseInt(st.nextToken());
    int m = Integer.parseInt(st.nextToken());

    char[][] map = new char[n][];
    for (int i = 0; i < n; i++) map[i] = br.readLine().trim().toCharArray(); // 붙어 있는 숫자는 한 줄을 통째로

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
        if (nx < 0 || ny < 0 || nx >= n || ny >= m) continue; // 지도 밖
        if (map[nx][ny] == '0' || dist[nx][ny] != 0) continue; // 벽이거나 이미 방문
        dist[nx][ny] = dist[x][y] + 1; // 한 칸 더 왔다
        q.add(new int[]{nx, ny});
      }
    }
    System.out.println(dist[n - 1][m - 1]);
  }
}
