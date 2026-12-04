import java.io.*;
import java.util.*;

// 시간 O(N log N) · 메모리 O(N)
public class Main {
  public static void main(String[] args) throws IOException {
    BufferedReader br = new BufferedReader(new InputStreamReader(System.in));
    int n = Integer.parseInt(br.readLine().trim());
    int[][] p = new int[n][2];
    for (int i = 0; i < n; i++) {
      StringTokenizer st = new StringTokenizer(br.readLine());
      p[i][0] = Integer.parseInt(st.nextToken());
      p[i][1] = Integer.parseInt(st.nextToken());
    }

    // 기준이 두 개: x 먼저, x가 같으면 y
    Arrays.sort(p, (a, b) -> a[0] != b[0]
        ? Integer.compare(a[0], b[0])
        : Integer.compare(a[1], b[1]));

    StringBuilder sb = new StringBuilder();
    for (int[] q : p) sb.append(q[0]).append(' ').append(q[1]).append('\n');
    System.out.print(sb);
  }
}
