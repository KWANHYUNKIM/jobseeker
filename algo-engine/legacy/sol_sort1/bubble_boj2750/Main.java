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
      boolean swapped = false;
      for (int j = 0; j < n - 1 - i; j++) {
        if (a[j] > a[j + 1]) { // 이웃끼리 비교해서 큰 것을 뒤로
          int t = a[j]; a[j] = a[j + 1]; a[j + 1] = t;
          swapped = true;
        }
      }
      if (!swapped) break; // 한 바퀴 동안 한 번도 안 바뀌면 이미 정렬 끝
    }

    StringBuilder sb = new StringBuilder();
    for (int x : a) sb.append(x).append('\n'); // 한 줄에 하나씩
    System.out.print(sb);
  }
}
