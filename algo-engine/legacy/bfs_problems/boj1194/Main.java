import java.io.*;
import java.util.*;

// 시간 O(N·M·64) · 메모리 O(N·M·64)
public class Main {
  public static void main(String[] args) throws IOException {
    BufferedReader br = new BufferedReader(new InputStreamReader(System.in));
    StringTokenizer st = new StringTokenizer(br.readLine());
    int n = Integer.parseInt(st.nextToken());
    int m = Integer.parseInt(st.nextToken());
    char[][] map = new char[n][];
    int sx = 0, sy = 0;
    for (int i = 0; i < n; i++) {
      map[i] = br.readLine().trim().toCharArray();
      for (int j = 0; j < m; j++) {
        if (map[i][j] == '0') { sx = i; sy = j; } // 민식이 출발 위치
      }
    }

    int[] dx = {-1, 1, 0, 0};
    int[] dy = {0, 0, -1, 1};
    // 열쇠 6개를 비트로: keys 의 i번째 비트가 1 이면 'a'+i 열쇠 보유
    boolean[][][] visited = new boolean[n][m][64];

    Queue<int[]> q = new ArrayDeque<>(); // {x, y, 열쇠 비트, 이동 횟수}
    q.add(new int[]{sx, sy, 0, 0});
    visited[sx][sy][0] = true;
    while (!q.isEmpty()) {
      int[] cur = q.poll();
      int x = cur[0], y = cur[1], keys = cur[2], dist = cur[3];
      if (map[x][y] == '1') { // 출구에 처음 닿은 순간이 최소 이동
        System.out.println(dist);
        return;
      }
      for (int d = 0; d < 4; d++) {
        int nx = x + dx[d], ny = y + dy[d];
        if (nx < 0 || ny < 0 || nx >= n || ny >= m) continue;
        char c = map[nx][ny];
        if (c == '#') continue;
        if (c >= 'A' && c <= 'F' && (keys & (1 << (c - 'A'))) == 0) continue; // 맞는 열쇠가 없는 문
        int nkeys = keys;
        if (c >= 'a' && c <= 'f') nkeys = keys | (1 << (c - 'a')); // 열쇠 줍기
        if (visited[nx][ny][nkeys]) continue;
        visited[nx][ny][nkeys] = true;
        q.add(new int[]{nx, ny, nkeys, dist + 1});
      }
    }
    System.out.println(-1);
  }
}
