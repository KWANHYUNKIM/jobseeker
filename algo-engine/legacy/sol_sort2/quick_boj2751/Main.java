import java.io.*;
import java.util.*;

// 시간 평균 O(N log N) · 메모리 O(N)
public class Main {
  static int[] a;

  public static void main(String[] args) throws IOException {
    BufferedReader br = new BufferedReader(new InputStreamReader(System.in));
    int n = Integer.parseInt(br.readLine().trim());
    a = new int[n];
    for (int i = 0; i < n; i++) a[i] = Integer.parseInt(br.readLine().trim());

    Random rnd = new Random();
    for (int i = n - 1; i > 0; i--) { // 먼저 골고루 섞기 → 정렬된 입력이 와도 최악 O(N²)을 피한다
      int j = rnd.nextInt(i + 1);
      int t = a[i]; a[i] = a[j]; a[j] = t;
    }
    quick(0, n - 1);

    StringBuilder sb = new StringBuilder();
    for (int x : a) sb.append(x).append('\n');
    System.out.print(sb);
  }

  static void quick(int start, int end) { // 위 퀵 정렬 코드 그대로
    if (start >= end) return;
    int pivot = start, left = start + 1, right = end;
    while (left <= right) {
      while (left <= end && a[left] <= a[pivot]) left++;   // 기준 이하는 왼쪽에 둔다
      while (right > start && a[right] >= a[pivot]) right--; // 기준 이상은 오른쪽에 둔다
      if (left > right) {
        int t = a[right]; a[right] = a[pivot]; a[pivot] = t; // 엇갈림 → 기준이 제자리로
      } else {
        int t = a[left]; a[left] = a[right]; a[right] = t;
      }
    }
    quick(start, right - 1);
    quick(right + 1, end);
  }
}
