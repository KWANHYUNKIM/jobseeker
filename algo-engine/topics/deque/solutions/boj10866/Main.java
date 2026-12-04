import java.io.*;
import java.util.*;

// 시간 O(N) · 메모리 O(N)
public class Main {
  public static void main(String[] args) throws IOException {
    BufferedReader br = new BufferedReader(new InputStreamReader(System.in));
    int n = Integer.parseInt(br.readLine().trim());
    int[] d = new int[2 * n + 1]; // 가운데서 시작 — 앞으로 n번, 뒤로 n번 넣어도 넘치지 않는다
    int head = n, tail = n; // [head, tail) 이 덱에 든 것
    StringBuilder sb = new StringBuilder();
    for (int k = 0; k < n; k++) {
      StringTokenizer tk = new StringTokenizer(br.readLine());
      String cmd = tk.nextToken();
      boolean empty = head == tail;
      switch (cmd) {
        case "push_front" -> d[--head] = Integer.parseInt(tk.nextToken()); // 앞은 한 칸 왼쪽에
        case "push_back" -> d[tail++] = Integer.parseInt(tk.nextToken());
        case "pop_front" -> sb.append(empty ? -1 : d[head++]).append('\n');
        case "pop_back" -> sb.append(empty ? -1 : d[--tail]).append('\n');
        case "size" -> sb.append(tail - head).append('\n');
        case "empty" -> sb.append(empty ? 1 : 0).append('\n');
        case "front" -> sb.append(empty ? -1 : d[head]).append('\n');
        default -> sb.append(empty ? -1 : d[tail - 1]).append('\n'); // back
      }
    }
    System.out.print(sb);
  }
}
