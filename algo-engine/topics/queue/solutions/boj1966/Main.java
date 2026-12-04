import java.io.*;
import java.util.*;

// 시간 O(N²) · 메모리 O(N)   (N ≤ 100, 중요도 1~9)
public class Main {
  public static void main(String[] args) throws IOException {
    BufferedReader br = new BufferedReader(new InputStreamReader(System.in));
    int t = Integer.parseInt(br.readLine().trim());
    StringBuilder sb = new StringBuilder();
    while (t-- > 0) {
      StringTokenizer tk = new StringTokenizer(br.readLine());
      int n = Integer.parseInt(tk.nextToken());
      int m = Integer.parseInt(tk.nextToken());
      int[] pri = new int[n];
      int[] cnt = new int[10]; // 중요도별 남은 문서 수
      Queue<Integer> q = new ArrayDeque<>(); // 문서 '번호'를 줄 세운다
      tk = new StringTokenizer(br.readLine());
      for (int i = 0; i < n; i++) {
        pri[i] = Integer.parseInt(tk.nextToken());
        cnt[pri[i]]++;
        q.offer(i);
      }
      int top = 9, printed = 0;
      while (true) {
        while (cnt[top] == 0) top--; // 남은 것 중 가장 높은 중요도
        int d = q.poll();
        if (pri[d] < top) { q.offer(d); continue; } // 더 중요한 게 있으면 뒤로
        printed++;
        cnt[top]--;
        if (d == m) break; // 궁금한 문서가 인쇄됐다
      }
      sb.append(printed).append('\n');
    }
    System.out.print(sb);
  }
}
