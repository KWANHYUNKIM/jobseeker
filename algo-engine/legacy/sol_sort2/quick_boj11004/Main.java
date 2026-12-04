import java.io.*;
import java.util.*;

// 시간 평균 O(N) · 메모리 O(N)
public class Main {
  public static void main(String[] args) throws IOException {
    BufferedReader br = new BufferedReader(new InputStreamReader(System.in), 1 << 16);
    StringTokenizer st = new StringTokenizer(br.readLine());
    int n = Integer.parseInt(st.nextToken());
    int k = Integer.parseInt(st.nextToken()) - 1; // 0번부터 세는 자리로 바꾼다
    int[] a = new int[n];
    st = new StringTokenizer(br.readLine());
    for (int i = 0; i < n; i++) a[i] = Integer.parseInt(st.nextToken());
    System.out.println(select(a, k));
  }

  // 퀵 정렬처럼 나누되, K번째가 있는 한쪽만 계속 판다 (quickselect)
  static int select(int[] a, int k) {
    Random rnd = new Random();
    int lo = 0, hi = a.length - 1;
    while (lo < hi) {
      int p = a[lo + rnd.nextInt(hi - lo + 1)]; // 기준은 무작위로 → 일부러 만든 최악 입력을 피한다
      int lt = lo, i = lo, gt = hi; // [lo,lt) 작다 · [lt,i) 같다 · (gt,hi] 크다
      while (i <= gt) {
        if (a[i] < p) swap(a, lt++, i++);
        else if (a[i] > p) swap(a, i, gt--);
        else i++; // 같은 값은 가운데에 모은다 (같은 수가 많아도 느려지지 않게)
      }
      if (k < lt) hi = lt - 1;      // 답은 작은 쪽에 있다
      else if (k > gt) lo = gt + 1; // 답은 큰 쪽에 있다
      else return a[k];             // 기준과 같은 칸 = 답
    }
    return a[lo];
  }

  static void swap(int[] a, int i, int j) {
    int t = a[i]; a[i] = a[j]; a[j] = t;
  }
}
