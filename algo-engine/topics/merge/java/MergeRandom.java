import java.util.Arrays;

public class MergeRandom {
  static int[] a = {7, 4, 2, 1, 8, 3, 6, 5};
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
