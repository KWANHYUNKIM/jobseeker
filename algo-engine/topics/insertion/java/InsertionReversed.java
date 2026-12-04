import java.util.Arrays;

public class InsertionReversed {
  public static void main(String[] args) {
    int[] a = {8, 7, 6, 5, 4, 3, 2, 1};
    for (int i = 1; i < a.length; i++) {
      for (int j = i; j > 0; j--) {
        if (a[j] < a[j - 1]) {
          int t = a[j]; a[j] = a[j - 1]; a[j - 1] = t;
        } else break;
      }
    }
    System.out.println(Arrays.toString(a));
  }
}
