import java.io.*;
import java.util.*;

// 시간 O(n) · 메모리 O(n)
public class Main {
  static int[] in, post, where; // where[v] = 중위에서 v 의 자리
  static StringBuilder sb = new StringBuilder();

  // 중위 [is..ie] 와 후위 [ps..pe] 가 같은 서브트리
  static void build(int is, int ie, int ps, int pe) {
    if (is > ie) return;
    int root = post[pe]; // 후위의 맨 끝 = 뿌리
    sb.append(root).append(' '); // 전위: 뿌리 먼저
    int k = where[root];
    int leftSize = k - is; // 중위에서 뿌리 왼쪽 칸 수
    build(is, k - 1, ps, ps + leftSize - 1);
    build(k + 1, ie, ps + leftSize, pe - 1);
  }

  public static void main(String[] args) throws IOException {
    BufferedReader br = new BufferedReader(new InputStreamReader(System.in));
    int n = Integer.parseInt(br.readLine().trim());
    in = new int[n];
    post = new int[n];
    where = new int[n + 1];
    StringTokenizer a = new StringTokenizer(br.readLine()), b = new StringTokenizer(br.readLine());
    for (int i = 0; i < n; i++) {
      in[i] = Integer.parseInt(a.nextToken());
      where[in[i]] = i;
    }
    for (int i = 0; i < n; i++) post[i] = Integer.parseInt(b.nextToken());
    // 한 줄로 치우친 나무면 재귀가 10만 층 — 스택을 넉넉히 준 스레드에서 돈다
    Thread t = new Thread(null, () -> build(0, n - 1, 0, n - 1), "", 1 << 26);
    t.start();
    try { t.join(); } catch (InterruptedException e) { return; }
    System.out.println(sb.toString().trim());
  }
}
