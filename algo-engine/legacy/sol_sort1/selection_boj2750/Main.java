import java.io.*;
import java.util.*;

// 시간 O(N²) · 메모리 O(N)
public class Main {
  public static void main(String[] args) throws IOException {
    BufferedReader br = new BufferedReader(new InputStreamReader(System.in));
    int n = Integer.parseInt(new StringTokenizer(br.readLine()).nextToken());
    int[] a = new int[n];
    for (int i = 0; i < n; i++) {
      a[i] = Integer.parseInt(new StringTokenizer(br.readLine()).nextToken());
    }

    for (int i = 0; i < n - 1; i++) {
      int min = i; // i번 자리에 올 후보
      for (int j = i + 1; j < n; j++) {
        if (a[j] < a[min]) min = j; // 남은 것 중 가장 작은 것 찾기
      }
      int t = a[i]; a[i] = a[min]; a[min] = t; // 한 바퀴에 딱 한 번 교환
    }

    StringBuilder sb = new StringBuilder();
    for (int x : a) sb.append(x).append('\n');
    System.out.print(sb);
  }
}
