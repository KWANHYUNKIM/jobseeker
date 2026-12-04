import java.io.*;
import java.util.*;

// 시간 O(N log N) · 메모리 O(N)
public class Main {
  public static void main(String[] args) throws IOException {
    BufferedReader br = new BufferedReader(new InputStreamReader(System.in));
    int n = Integer.parseInt(br.readLine().trim());
    PriorityQueue<Integer> pq = new PriorityQueue<>(Collections.reverseOrder()); // 큰 값이 뿌리
    StringBuilder sb = new StringBuilder();
    for (int i = 0; i < n; i++) {
      int x = Integer.parseInt(br.readLine().trim());
      if (x > 0) pq.offer(x);
      else sb.append(pq.isEmpty() ? 0 : pq.poll()).append('\n'); // 비었으면 0
    }
    System.out.print(sb);
  }
}
