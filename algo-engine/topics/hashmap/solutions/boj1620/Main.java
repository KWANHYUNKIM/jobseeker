import java.io.*;
import java.util.*;

// 시간 O(N + M) 평균 · 메모리 O(N)
public class Main {
  public static void main(String[] args) throws IOException {
    BufferedReader br = new BufferedReader(new InputStreamReader(System.in));
    StringTokenizer tk = new StringTokenizer(br.readLine());
    int n = Integer.parseInt(tk.nextToken()), m = Integer.parseInt(tk.nextToken());
    String[] name = new String[n + 1];          // 번호 → 이름: 배열이면 충분
    Map<String, Integer> num = new HashMap<>(); // 이름 → 번호: 해시맵
    for (int i = 1; i <= n; i++) {
      name[i] = br.readLine().trim();
      num.put(name[i], i);
    }
    StringBuilder sb = new StringBuilder();
    for (int i = 0; i < m; i++) {
      String s = br.readLine().trim();
      if (Character.isDigit(s.charAt(0))) sb.append(name[Integer.parseInt(s)]); // 숫자면 이름
      else sb.append(num.get(s));                                               // 이름이면 번호
      sb.append('\n');
    }
    System.out.print(sb);
  }
}
