import java.util.Arrays;

public class SelectionSorted {
  public static void main(String[] args) {
    int[] a = {1, 2, 3, 4, 5, 6, 7, 8};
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
