import java.util.Arrays;

public class MergeSorted {
  static int[] a = {1, 2, 3, 4, 5, 6, 7, 8};
  static int[] tmp = new int[a.length];

  static void sort(int lo, int hi) {
    if (lo >= hi) return;
    int mid = (lo + hi) / 2;
    sort(lo, mid);
    sort(mid + 1, hi);
    int i = lo, j = mid + 1, k = lo;
    while (i <= mid && j <= hi) {
      tmp[k++] = a[i] <= a[j] ? a[i++] : a[j++];
    }
    while (i <= mid) tmp[k++] = a[i++];
    while (j <= hi) tmp[k++] = a[j++];
    for (k = lo; k <= hi; k++) a[k] = tmp[k];
  }

  public static void main(String[] args) {
    sort(0, a.length - 1);
    System.out.println(Arrays.toString(a));
  }
}
