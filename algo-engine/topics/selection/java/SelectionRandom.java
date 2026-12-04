import java.util.Arrays;

public class SelectionRandom {
  public static void main(String[] args) {
    int[] a = {7, 4, 2, 1, 8, 3, 6, 5};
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
