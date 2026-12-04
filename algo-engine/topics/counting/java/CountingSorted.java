public class CountingSorted {
  public static void main(String[] args) {
    int[] a = {0, 1, 1, 2, 2, 3, 3, 4, 4, 5};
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
