import java.io.*;
import java.util.*;

// 시간 O(N·K) · 메모리 O(N)
public class Main {
  public static void main(String[] args) throws IOException {
    BufferedReader br = new BufferedReader(new InputStreamReader(System.in));
    StringTokenizer tk = new StringTokenizer(br.readLine());
    int n = Integer.parseInt(tk.nextToken());
    int k = Integer.parseInt(tk.nextToken());
    Queue<Integer> q = new ArrayDeque<>();
    for (int i = 1; i <= n; i++) q.offer(i);

    StringBuilder sb = new StringBuilder("<");
    while (!q.isEmpty()) {
      for (int r = 1; r < k; r++) q.offer(q.poll()); // 살아남은 k-1명은 뒤로
      sb.append(q.poll()); // k번째는 나간다
      if (!q.isEmpty()) sb.append(", ");
    }
    System.out.println(sb.append('>'));
  }
}
