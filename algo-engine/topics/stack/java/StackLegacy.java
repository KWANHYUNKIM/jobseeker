import java.util.*;

public class StackLegacy {
  public static void main(String[] args) {
    int[] a = {6, 3, 5, 2, 1, 4, 7, 2};
    int n = a.length;
    int[] ans = new int[n];
    Arrays.fill(ans, -1); // 못 찾으면 -1
    // Vector 를 물려받은 옛 클래스
    Stack<Integer> st = new Stack<>();

    for (int i = 0; i < n; i++) {
      while (!st.isEmpty() && a[st.peek()] < a[i]) {
        int j = st.pop();   // 뒤에서 꺼냄
        ans[j] = a[i];      // j 의 답
      }
      st.push(i);           // 뒤에 붙임
    }

    StringBuilder sb = new StringBuilder();
    for (int x : ans) sb.append(x).append(' ');
    // Stack 은 바닥부터 찍힌다
    System.out.println(sb + "/ left " + st);
  }
}
