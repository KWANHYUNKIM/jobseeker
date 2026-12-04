import java.util.Arrays;

public class BubbleRandom {
  public static void main(String[] args) {
    int[] a = {7, 4, 2, 1, 8, 3, 6, 5};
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
