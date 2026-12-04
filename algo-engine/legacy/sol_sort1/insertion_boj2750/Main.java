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

    for (int i = 1; i < n; i++) {
      int cur = a[i]; // 이번에 끼워 넣을 카드
      int j = i - 1;
      while (j >= 0 && a[j] > cur) { // 나보다 큰 카드는 한 칸씩 오른쪽으로
        a[j + 1] = a[j];
        j--;
      }
      a[j + 1] = cur; // 빈자리에 끼워 넣기
    }

    StringBuilder sb = new StringBuilder();
    for (int x : a) sb.append(x).append('\n');
    System.out.print(sb);
  }
}
