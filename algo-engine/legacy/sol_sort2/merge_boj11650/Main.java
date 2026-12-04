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

    // 객체 배열 정렬은 병합 정렬 계열(TimSort) — 안정 정렬, 최악도 O(N log N)
    Arrays.sort(p, (u, v) -> u[0] != v[0]
        ? Integer.compare(u[0], v[0])   // x 가 작은 순
        : Integer.compare(u[1], v[1])); // x 가 같으면 y 가 작은 순

    StringBuilder sb = new StringBuilder();
    for (int[] q : p) sb.append(q[0]).append(' ').append(q[1]).append('\n');
    System.out.print(sb);
  }
}
