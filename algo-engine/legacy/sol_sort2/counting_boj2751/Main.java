import java.io.*;

// 시간 O(N + K) · 메모리 O(K)   (K = 2,000,001)
public class Main {
  static final int OFF = 1000000; // -100만..100만 → 0..200만 칸

  public static void main(String[] args) throws IOException {
    BufferedReader br = new BufferedReader(new InputStreamReader(System.in));
    int n = Integer.parseInt(br.readLine().trim());
    boolean[] seen = new boolean[2 * OFF + 1]; // 같은 수가 없어서 개수 대신 있다/없다만
    for (int i = 0; i < n; i++) {
      seen[Integer.parseInt(br.readLine().trim()) + OFF] = true;
    }

    StringBuilder sb = new StringBuilder();
    for (int v = 0; v <= 2 * OFF; v++) { // N 이 작아도 200만 칸은 다 훑는다
      if (seen[v]) sb.append(v - OFF).append('\n');
    }
    System.out.print(sb);
  }
}
