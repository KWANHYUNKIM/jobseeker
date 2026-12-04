import java.io.*;
import java.util.*;

// 시간 O(N² + K log K) · 메모리 O(N²)   (K = 단지 수)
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

    visited = new boolean[n][n];
    List<Integer> sizes = new ArrayList<>();
    for (int i = 0; i < n; i++) {
      for (int j = 0; j < n; j++) {
        if (map[i][j] == '1' && !visited[i][j]) sizes.add(bfs(i, j)); // 새 단지 발견
      }
    }
    Collections.sort(sizes); // 오름차순 출력

    StringBuilder sb = new StringBuilder();
    sb.append(sizes.size()).append('\n');
    for (int s : sizes) sb.append(s).append('\n');
    System.out.print(sb);
  }

  static int bfs(int sx, int sy) {
    Queue<int[]> q = new ArrayDeque<>();
    q.add(new int[]{sx, sy});
    visited[sx][sy] = true;
    int count = 1; // 이 단지의 집 수
    while (!q.isEmpty()) {
      int[] cur = q.poll();
      for (int d = 0; d < 4; d++) {
        int nx = cur[0] + dx[d], ny = cur[1] + dy[d];
        if (nx < 0 || ny < 0 || nx >= n || ny >= n) continue;
        if (map[nx][ny] != '1' || visited[nx][ny]) continue;
        visited[nx][ny] = true;
        q.add(new int[]{nx, ny});
        count++; // 줄에 세울 때 한 집씩 센다
      }
    }
    return count;
  }
}
