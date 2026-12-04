import java.io.*;

// 시간 O(N + K) · 메모리 O(K)   (K = 8,001)
public class Main {
  public static void main(String[] args) throws IOException {
    BufferedReader br = new BufferedReader(new InputStreamReader(System.in));
    int n = Integer.parseInt(br.readLine().trim());
    int[] count = new int[8001]; // -4000..4000 → +4000 해서 0..8000 칸
    long sum = 0;
    int min = 4000, max = -4000;
    for (int i = 0; i < n; i++) {
      int x = Integer.parseInt(br.readLine().trim());
      count[x + 4000]++; // 음수도 칸 번호로 쓸 수 있게 4000 을 더한다
      sum += x;
      min = Math.min(min, x);
      max = Math.max(max, x);
    }

    long mean = Math.round((double) sum / n); // long 이라 -0 이 생기지 않는다

    int median = 0, seen = 0;
    for (int v = 0; v <= 8000; v++) {
      seen += count[v];
      if (seen >= (n + 1) / 2) { median = v - 4000; break; } // 가운데 (n+1)/2 번째
    }

    int best = 0;
    for (int v = 0; v <= 8000; v++) best = Math.max(best, count[v]);
    int mode = 0, found = 0;
    for (int v = 0; v <= 8000; v++) { // 작은 값부터 보니까 순서가 곧 크기 순
      if (count[v] == best) {
        mode = v - 4000;
        if (++found == 2) break; // 최빈값이 여럿이면 두 번째로 작은 값
      }
    }

    StringBuilder sb = new StringBuilder();
    sb.append(mean).append('\n').append(median).append('\n')
      .append(mode).append('\n').append(max - min).append('\n');
    System.out.print(sb);
  }
}
