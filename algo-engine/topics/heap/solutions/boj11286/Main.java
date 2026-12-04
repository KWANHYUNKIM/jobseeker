import java.io.*;
import java.util.*;

// 시간 O(N log N) · 메모리 O(N)
public class Main {
  public static void main(String[] args) throws IOException {
    BufferedReader br = new BufferedReader(new InputStreamReader(System.in));
    int n = Integer.parseInt(br.readLine().trim());
    PriorityQueue<Integer> pq = new PriorityQueue<>((a, b) -> {
      int x = Math.abs(a), y = Math.abs(b);
      if (x != y) return Integer.compare(x, y); // 절댓값이 작은 것 먼저
      return Integer.compare(a, b);             // 같으면 음수 먼저
    });
    StringBuilder sb = new StringBuilder();
    for (int i = 0; i < n; i++) {
      int x = Integer.parseInt(br.readLine().trim());
      if (x != 0) pq.offer(x);
      else sb.append(pq.isEmpty() ? 0 : pq.poll()).append('\n');
    }
    System.out.print(sb);
  }
}
