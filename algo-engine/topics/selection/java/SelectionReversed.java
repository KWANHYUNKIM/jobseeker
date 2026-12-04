import java.util.Arrays;

public class SelectionReversed {
  public static void main(String[] args) {
    int[] a = {8, 7, 6, 5, 4, 3, 2, 1};
    for (int i = 0; i < a.length; i++) {
      int min = i;
      for (int j = i + 1; j < a.length; j++) {
        if (a[j] < a[min]) min = j;
      }
      int t = a[i]; a[i] = a[min]; a[min] = t;
    }
    System.out.println(Arrays.toString(a));
  }
}
