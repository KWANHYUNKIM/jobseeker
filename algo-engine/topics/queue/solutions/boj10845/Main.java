import java.io.*;
import java.util.*;

// 시간 O(N) · 메모리 O(N)
public class Main {
  public static void main(String[] args) throws IOException {
    BufferedReader br = new BufferedReader(new InputStreamReader(System.in));
    int n = Integer.parseInt(br.readLine().trim());
    int[] q = new int[n]; // push 가 많아야 N번 — 칸을 되돌려 쓸 필요가 없다
    int head = 0, tail = 0; // [head, tail) 이 큐에 든 것
    StringBuilder sb = new StringBuilder();
    for (int k = 0; k < n; k++) {
      StringTokenizer tk = new StringTokenizer(br.readLine());
      String cmd = tk.nextToken();
      boolean empty = head == tail;
      switch (cmd) {
        case "push" -> q[tail++] = Integer.parseInt(tk.nextToken());
        case "pop" -> sb.append(empty ? -1 : q[head++]).append('\n');
        case "size" -> sb.append(tail - head).append('\n');
        case "empty" -> sb.append(empty ? 1 : 0).append('\n');
        case "front" -> sb.append(empty ? -1 : q[head]).append('\n');
        default -> sb.append(empty ? -1 : q[tail - 1]).append('\n'); // back: 맨 뒤는 tail - 1
      }
    }
    System.out.print(sb);
  }
}
