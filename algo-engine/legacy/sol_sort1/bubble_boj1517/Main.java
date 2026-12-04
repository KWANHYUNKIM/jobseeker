import java.io.*;
import java.util.*;

// 시간 O(N log N) · 메모리 O(N)
public class Main {
  static int[] a, tmp;
  static long swaps = 0; // 최대 약 1,250억 → long

  public static void main(String[] args) throws IOException {
    BufferedReader br = new BufferedReader(new InputStreamReader(System.in));
    int n = Integer.parseInt(br.readLine().trim());
    a = new int[n];
    tmp = new int[n];
    StringTokenizer st = new StringTokenizer(br.readLine());
    for (int i = 0; i < n; i++) {
      while (!st.hasMoreTokens()) st = new StringTokenizer(br.readLine());
      a[i] = Integer.parseInt(st.nextToken());
    }
    mergeSort(0, n - 1);
    System.out.println(swaps);
  }

  static void mergeSort(int lo, int hi) {
    if (lo >= hi) return;
    int mid = (lo + hi) >>> 1;
    mergeSort(lo, mid);
    mergeSort(mid + 1, hi);
    int i = lo, j = mid + 1, k = lo;
    while (i <= mid && j <= hi) {
      if (a[i] <= a[j]) tmp[k++] = a[i++]; // 같으면 왼쪽 먼저 (같은 값은 안 바꿈)
      else {
        swaps += mid - i + 1; // 오른쪽 수가 왼쪽에 남은 수를 모두 뛰어넘는다
        tmp[k++] = a[j++];
      }
    }
    while (i <= mid) tmp[k++] = a[i++];
    while (j <= hi) tmp[k++] = a[j++];
    for (k = lo; k <= hi; k++) a[k] = tmp[k];
  }
}
