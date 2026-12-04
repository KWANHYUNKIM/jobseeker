import java.util.Arrays;

public class QuickSorted {
  static int[] a = {1, 2, 3, 4, 5, 6, 7, 8};

  static void quick(int start, int end) {
    if (start >= end) return;
    int pivot = start, left = start + 1, right = end;
    while (left <= right) {
      while (left <= end && a[left] <= a[pivot]) left++;
      while (right > start && a[right] >= a[pivot]) right--;
      if (left > right) {
        int t = a[right]; a[right] = a[pivot]; a[pivot] = t;
      } else {
        int t = a[left]; a[left] = a[right]; a[right] = t;
      }
    }
    quick(start, right - 1);
    quick(right + 1, end);
  }

  public static void main(String[] args) {
    quick(0, a.length - 1);
    System.out.println(Arrays.toString(a));
  }
}
