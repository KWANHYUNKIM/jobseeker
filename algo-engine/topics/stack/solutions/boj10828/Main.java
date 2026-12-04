import java.io.*;
import java.util.*;

// 시간 O(N) · 메모리 O(N)
public class Main {
  public static void main(String[] args) throws IOException {
    BufferedReader br = new BufferedReader(new InputStreamReader(System.in));
    int n = Integer.parseInt(br.readLine().trim());
    int[] st = new int[n]; // 명령이 N개라 많아야 N개 들어간다
    int top = 0;
    StringBuilder sb = new StringBuilder();
    for (int k = 0; k < n; k++) {
      StringTokenizer tk = new StringTokenizer(br.readLine());
      String cmd = tk.nextToken();
      switch (cmd) {
        case "push" -> st[top++] = Integer.parseInt(tk.nextToken());
        case "pop" -> sb.append(top == 0 ? -1 : st[--top]).append('\n'); // 비었으면 -1
        case "size" -> sb.append(top).append('\n');
        case "empty" -> sb.append(top == 0 ? 1 : 0).append('\n');
        default -> sb.append(top == 0 ? -1 : st[top - 1]).append('\n'); // top: 보기만, 빼지 않는다
      }
    }
    System.out.print(sb);
  }
}
