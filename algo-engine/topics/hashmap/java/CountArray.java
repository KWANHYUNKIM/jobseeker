public class CountArray {
  public static void main(String[] args) {
    int[] a = {10, 3, 18, 7, 3, 26, 10, 3, 15};
    int[] q = {3, 10, 5};
    int max = 0;
    for (int x : a) {
      max = Math.max(max, x);
    }
    int[] cnt = new int[max + 1]; // 칸 = 값
    for (int x : a) {
      cnt[x]++;
    }
    StringBuilder sb = new StringBuilder();
    for (int x : q) {
      sb.append(x).append(':').append(x <= max ? cnt[x] : 0).append(' ');
    }
    System.out.println(sb.toString().trim() + " / cells " + cnt.length);
  }
}
