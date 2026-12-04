import java.io.*;
import java.util.*;

// 시간 O(N) · 메모리 O(N)   (번호마다 push 한 번, pop 많아야 한 번)
public class Main {
  public static void main(String[] args) throws IOException {
    BufferedReader br = new BufferedReader(new InputStreamReader(System.in));
    int n = Integer.parseInt(br.readLine().trim());
    int[] a = new int[n];
    StringTokenizer tk = new StringTokenizer(br.readLine());
    for (int i = 0; i < n; i++) a[i] = Integer.parseInt(tk.nextToken());

    int[] ans = new int[n];
    Arrays.fill(ans, -1);
    int[] st = new int[n]; // 오큰수를 아직 못 찾은 '번호'를 쌓는다
    int top = 0;
    for (int i = 0; i < n; i++) {
      while (top > 0 && a[st[top - 1]] < a[i]) ans[st[--top]] = a[i];
      st[top++] = i;
    }

    StringBuilder sb = new StringBuilder(); // 100만 개 — 한 번에 출력
    for (int x : ans) sb.append(x).append(' ');
    System.out.println(sb.toString().trim());
  }
}
