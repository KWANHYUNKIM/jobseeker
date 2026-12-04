import java.io.*;

// 시간 O(n) · 메모리 O(n)
public class Main {
  public static void main(String[] args) throws IOException {
    BufferedReader br = new BufferedReader(new InputStreamReader(System.in));
    int n = Integer.parseInt(br.readLine().trim());
    int[] st = new int[n];
    int top = 0;
    int next = 1; // 다음에 push 할 수(오름차순으로만 넣는다)
    StringBuilder sb = new StringBuilder();
    for (int k = 0; k < n; k++) {
      int want = Integer.parseInt(br.readLine().trim());
      while (next <= want) { // want 가 맨 위에 올 때까지 넣는다
        st[top++] = next++;
        sb.append("+\n");
      }
      if (st[top - 1] != want) { // 맨 위가 아니면 그 밑에 깔린 것 — 꺼낼 수 없다
        System.out.println("NO");
        return;
      }
      top--;
      sb.append("-\n");
    }
    System.out.print(sb); // 다 성공한 뒤에 한 번에 출력
  }
}
