import java.util.*;

public class StackDeque {
  public static void main(String[] args) {
    int[] a = {6, 3, 5, 2, 1, 4, 7, 2};
    int n = a.length;
    int[] ans = new int[n];
    Arrays.fill(ans, -1); // 못 찾으면 -1
    // 맨 앞(head)을 맨 위로 쓴다
    Deque<Integer> st = new ArrayDeque<>();

    for (int i = 0; i < n; i++) {
      while (!st.isEmpty() && a[st.peek()] < a[i]) {
        int j = st.pop();   // 앞에서 꺼냄
        ans[j] = a[i];      // j 의 답
      }
      st.push(i);           // 앞에 넣음
    }

    StringBuilder sb = new StringBuilder();
    for (int x : ans) sb.append(x).append(' ');
    // 덱은 맨 위(앞)부터 찍힌다
    System.out.println(sb + "/ left " + st);
  }
}
