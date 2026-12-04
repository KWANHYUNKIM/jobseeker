import java.io.*;

// 시간 O(N²) · 메모리 O(N²)
public class Main {
  static int n;
  static char[][] map;
  static boolean[][] visited;
  static int[] dx = {-1, 1, 0, 0};
  static int[] dy = {0, 0, -1, 1};

  public static void main(String[] args) throws IOException {
    BufferedReader br = new BufferedReader(new InputStreamReader(System.in));
    n = Integer.parseInt(br.readLine().trim());
    map = new char[n][];
    for (int i = 0; i < n; i++) map[i] = br.readLine().trim().toCharArray();

    int normal = countRegions();
    for (int i = 0; i < n; i++) {
      for (int j = 0; j < n; j++) {
        if (map[i][j] == 'G') map[i][j] = 'R'; // 적록색약: 초록을 빨강으로 바꿔 같은 색으로 본다
      }
    }
    int weak = countRegions();
    System.out.println(normal + " " + weak);
  }

  static int countRegions() {
    visited = new boolean[n][n]; // 두 번째 셀 때는 도장을 새로
    int regions = 0;
    for (int i = 0; i < n; i++) {
      for (int j = 0; j < n; j++) {
        if (!visited[i][j]) {
          dfs(i, j);
          regions++;
        }
      }
    }
    return regions;
  }

  static void dfs(int x, int y) {
    visited[x][y] = true;
    for (int d = 0; d < 4; d++) {
      int nx = x + dx[d], ny = y + dy[d];
      if (nx < 0 || ny < 0 || nx >= n || ny >= n) continue;
      if (visited[nx][ny] || map[nx][ny] != map[x][y]) continue; // 같은 색만 이어서 간다
      dfs(nx, ny);
    }
  }
}
