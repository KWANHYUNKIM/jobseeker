import java.io.*;

// 시간 O(p + n) · 메모리 O(n)   (테스트마다)
public class Main {
  public static void main(String[] args) throws IOException {
    BufferedReader br = new BufferedReader(new InputStreamReader(System.in));
    int t = Integer.parseInt(br.readLine().trim());
    StringBuilder sb = new StringBuilder();
    while (t-- > 0) {
      String p = br.readLine().trim();
      int n = Integer.parseInt(br.readLine().trim());
      String body = br.readLine().trim();
      int[] a = new int[n];
      String inner = body.substring(1, body.length() - 1);
      if (n > 0) {
        String[] parts = inner.split(",");
        for (int i = 0; i < n; i++) a[i] = Integer.parseInt(parts[i]);
      }
      int head = 0, tail = n; // [head, tail) 이 남은 수
      boolean rev = false, error = false;
      for (int i = 0; i < p.length(); i++) {
        if (p.charAt(i) == 'R') {
          rev = !rev; // 실제로 뒤집지 않고 '어느 쪽이 앞인가'만 바꾼다
        } else if (head == tail) {
          error = true;
          break;
        } else if (rev) {
          tail--; // 뒤집힌 상태의 '첫 수' = 원래의 뒤
        } else {
          head++;
        }
      }
      if (error) {
        sb.append("error\n");
        continue;
      }
      sb.append('[');
      for (int c = 0; c < tail - head; c++) {
        if (c > 0) sb.append(',');
        sb.append(rev ? a[tail - 1 - c] : a[head + c]);
      }
      sb.append("]\n");
    }
    System.out.print(sb);
  }
}
