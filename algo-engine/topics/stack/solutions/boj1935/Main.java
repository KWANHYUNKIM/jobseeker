import java.io.*;

// 시간 O(L) · 메모리 O(L)   (L = 식 길이 ≤ 100)
public class Main {
  public static void main(String[] args) throws IOException {
    BufferedReader br = new BufferedReader(new InputStreamReader(System.in));
    int n = Integer.parseInt(br.readLine().trim());
    String expr = br.readLine().trim();
    int[] val = new int[n];
    for (int i = 0; i < n; i++) val[i] = Integer.parseInt(br.readLine().trim());

    double[] st = new double[expr.length()]; // 나눗셈이 있어 실수로 쌓는다
    int top = 0;
    for (char c : expr.toCharArray()) {
      if (c >= 'A' && c <= 'Z') {
        st[top++] = val[c - 'A']; // 피연산자는 그냥 쌓는다
        continue;
      }
      double b = st[--top]; // 먼저 꺼낸 것이 '오른쪽' 수
      double a = st[--top];
      st[top++] = switch (c) {
        case '+' -> a + b;
        case '-' -> a - b;
        case '*' -> a * b;
        default -> a / b;
      };
    }
    System.out.printf("%.2f%n", st[0]);
  }
}
