import java.io.*;

// 시간 O(T × L) · 메모리 O(1)   (L = 문자열 길이)
public class Main {
  public static void main(String[] args) throws IOException {
    BufferedReader br = new BufferedReader(new InputStreamReader(System.in));
    int t = Integer.parseInt(br.readLine().trim());
    StringBuilder sb = new StringBuilder();
    while (t-- > 0) {
      String s = br.readLine().trim();
      int depth = 0; // 괄호 한 종류뿐이라 스택 대신 '쌓인 개수'만 센다
      boolean ok = true;
      for (char c : s.toCharArray()) {
        if (c == '(') depth++;
        else if (--depth < 0) { // 짝이 없는 ')' — 빈 스택에서 pop
          ok = false;
          break;
        }
      }
      sb.append(ok && depth == 0 ? "YES" : "NO").append('\n'); // 끝에 남은 '(' 도 실패
    }
    System.out.print(sb);
  }
}
