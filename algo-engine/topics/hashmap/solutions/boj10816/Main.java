import java.io.*;
import java.util.*;

// 시간 O(N + M) 평균 · 메모리 O(N)
public class Main {
  public static void main(String[] args) throws IOException {
    BufferedReader br = new BufferedReader(new InputStreamReader(System.in));
    int n = Integer.parseInt(br.readLine().trim());
    Map<Integer, Integer> cnt = new HashMap<>(n * 2); // 처음부터 넉넉히 — 다시 늘리기(resize)를 줄인다
    StringTokenizer tk = new StringTokenizer(br.readLine());
    for (int i = 0; i < n; i++) {
      cnt.merge(Integer.parseInt(tk.nextToken()), 1, Integer::sum); // 카드마다 +1
    }
    int m = Integer.parseInt(br.readLine().trim());
    tk = new StringTokenizer(br.readLine());
    StringBuilder sb = new StringBuilder();
    for (int i = 0; i < m; i++) {
      int x = Integer.parseInt(tk.nextToken());
      sb.append(cnt.getOrDefault(x, 0)).append(' '); // 없으면 0장
    }
    System.out.println(sb.toString().trim());
  }
}
