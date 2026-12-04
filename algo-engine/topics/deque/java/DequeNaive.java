public class DequeNaive {
  public static void main(String[] args) {
    int[] a = {4, 2, 7, 3, 8, 5, 1, 6, 9, 3};
    int k = 3;                   // 창 크기: 연속한 3칸
    int n = a.length;
    int compare = 0;
    StringBuilder sb = new StringBuilder();
    // 덱 없이: 창마다 k칸을 처음부터 다시 훑는다
    for (int i = k - 1; i < n; i++) {
      int m = a[i - k + 1];      // 창의 첫 칸
      for (int j = i - k + 2; j <= i; j++) {
        compare++;
        if (a[j] < m) m = a[j];
      }
      sb.append(m).append(' ');
    }
    System.out.println(sb.toString().trim() + " / compare " + compare);
  }
}
