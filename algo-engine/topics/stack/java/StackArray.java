import java.util.Arrays;

public class StackArray {
  public static void main(String[] args) {
    int[] a = {6, 3, 5, 2, 1, 4, 7, 2};
    int n = a.length;
    int[] ans = new int[n];
    Arrays.fill(ans, -1);  // 못 찾으면 -1
    int[] st = new int[n]; // 스택 칸 n개
    int top = 0;           // 든 개수

    for (int i = 0; i < n; i++) {
      while (top > 0 && a[st[top - 1]] < a[i]) {
        int j = st[--top]; // pop
        ans[j] = a[i];     // j 의 답
      }
      st[top++] = i;       // push
    }

    StringBuilder sb = new StringBuilder();
    for (int x : ans) sb.append(x).append(' ');
    String left = Arrays.toString(Arrays.copyOf(st, top));
    System.out.println(sb + "/ left " + left);
  }
}
