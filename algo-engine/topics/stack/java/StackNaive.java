public class StackNaive {
  public static void main(String[] args) {
    int[] a = {6, 3, 5, 2, 1, 4, 7, 2};
    int n = a.length;
    int[] ans = new int[n];
    int compare = 0;         // 견준 횟수

    for (int i = 0; i < n; i++) {
      ans[i] = -1;           // 못 찾으면 -1
      for (int j = i + 1; j < n; j++) {
        compare++;
        if (a[j] > a[i]) {
          ans[i] = a[j];     // 처음 만난 큰 수
          break;
        }
      }
    }

    StringBuilder sb = new StringBuilder();
    for (int x : ans) sb.append(x).append(' ');
    System.out.println(sb + "/ compare " + compare);
  }
}
