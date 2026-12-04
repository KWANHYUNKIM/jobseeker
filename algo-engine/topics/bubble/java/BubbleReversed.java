import java.util.Arrays;

public class BubbleReversed {
  public static void main(String[] args) {
    int[] a = {8, 7, 6, 5, 4, 3, 2, 1};
    int n = a.length;
    for (int i = 0; i < n - 1; i++) {
      boolean swapped = false;
      for (int j = 0; j < n - 1 - i; j++) {
        if (a[j] > a[j + 1]) {
          int t = a[j]; a[j] = a[j + 1]; a[j + 1] = t;
          swapped = true;
        }
      }
      if (!swapped) break;
    }
    System.out.println(Arrays.toString(a));
  }
}
