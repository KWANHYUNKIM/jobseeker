import java.io.*;
import java.util.*;

// 시간 O(N·M) · 메모리 O(N)   (N ≤ 50)
public class Main {
  public static void main(String[] args) throws IOException {
    BufferedReader br = new BufferedReader(new InputStreamReader(System.in));
    StringTokenizer tk = new StringTokenizer(br.readLine());
    int n = Integer.parseInt(tk.nextToken());
    int m = Integer.parseInt(tk.nextToken());
    Deque<Integer> dq = new ArrayDeque<>();
    for (int i = 1; i <= n; i++) dq.offerLast(i);
    tk = new StringTokenizer(br.readLine());
    int moves = 0;
    for (int t = 0; t < m; t++) {
      int want = Integer.parseInt(tk.nextToken());
      int pos = 0; // 지금 덱에서 want 의 자리(앞에서 몇 번째)
      for (int x : dq) {
        if (x == want) break;
        pos++;
      }
      int left = pos, right = dq.size() - pos; // 왼쪽으로 pos번 or 오른쪽으로 size-pos번
      if (left <= right) {
        for (int r = 0; r < left; r++) dq.offerLast(dq.pollFirst()); // 2번 연산
        moves += left;
      } else {
        for (int r = 0; r < right; r++) dq.offerFirst(dq.pollLast()); // 3번 연산
        moves += right;
      }
      dq.pollFirst(); // 1번 연산: 뽑기
    }
    System.out.println(moves);
  }
}
