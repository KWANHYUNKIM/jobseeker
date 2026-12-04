import java.io.*;
import java.util.*;

// 시간 O(N) · 메모리 O(N)
public class Main {
  static int[] L = new int[26], R = new int[26]; // -1 = 자식 없음
  static StringBuilder pre = new StringBuilder(), in = new StringBuilder(), post = new StringBuilder();

  static void go(int v) {
    if (v == -1) return;
    pre.append((char) ('A' + v)); // 들어오자마자
    go(L[v]);
    in.append((char) ('A' + v)); // 왼쪽을 다 본 뒤
    go(R[v]);
    post.append((char) ('A' + v)); // 양쪽을 다 본 뒤
  }

  static int id(String s) { return s.charAt(0) == '.' ? -1 : s.charAt(0) - 'A'; }

  public static void main(String[] args) throws IOException {
    BufferedReader br = new BufferedReader(new InputStreamReader(System.in));
    int n = Integer.parseInt(br.readLine().trim());
    for (int i = 0; i < n; i++) {
      StringTokenizer st = new StringTokenizer(br.readLine());
      int v = id(st.nextToken());
      L[v] = id(st.nextToken());
      R[v] = id(st.nextToken());
    }
    go(0); // 뿌리는 늘 A
    System.out.println(pre + "\n" + in + "\n" + post);
  }
}
