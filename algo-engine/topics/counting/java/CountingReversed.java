public class CountingReversed {
  public static void main(String[] args) {
    int[] a = {5, 4, 4, 3, 3, 2, 2, 1, 1, 0};
    int[] count = new int[6];
    for (int x : a) {
      count[x]++;
    }
    StringBuilder sb = new StringBuilder();
    for (int v = 0; v < count.length; v++) {
      for (int c = 0; c < count[v]; c++) {
        sb.append(v).append(' ');
      }
    }
    System.out.println(sb.toString().trim());
  }
}
