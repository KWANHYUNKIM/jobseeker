import java.io.*;
import java.util.*;

// 시간 O(N log N) · 메모리 O(N)
public class Main {
  static int[] a, tmp;

  public static void main(String[] args) throws IOException {
    BufferedReader br = new BufferedReader(new InputStreamReader(System.in));
    int n = Integer.parseInt(br.readLine().trim());
    a = new int[n];
    tmp = new int[n]; // 합칠 때 잠깐 쓰는 빈 줄 (한 번만 만든다)
    for (int i = 0; i < n; i++) a[i] = Integer.parseInt(br.readLine().trim());

    sort(0, n - 1);

    StringBuilder sb = new StringBuilder();
    for (int x : a) sb.append(x).append('\n');
    System.out.print(sb);
  }

  static void sort(int lo, int hi) { // 위 병합 정렬 코드 그대로
    if (lo >= hi) return;
    int mid = (lo + hi) / 2;
    sort(lo, mid);      // 왼쪽 반 정렬
    sort(mid + 1, hi);  // 오른쪽 반 정렬
    int i = lo, j = mid + 1, k = lo;
    while (i <= mid && j <= hi) {
      tmp[k++] = a[i] <= a[j] ? a[i++] : a[j++]; // 두 줄 맨 앞 중 작은 것부터
    }
    while (i <= mid) tmp[k++] = a[i++];
    while (j <= hi) tmp[k++] = a[j++];
    for (k = lo; k <= hi; k++) a[k] = tmp[k];
  }
}
