public class CountingRandom {
  public static void main(String[] args) {
    int[] a = {3, 1, 4, 1, 5, 2, 3, 0, 2, 4};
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
