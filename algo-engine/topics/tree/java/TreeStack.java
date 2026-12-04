import java.util.*;

public class TreeStack {
  static int[] L = {0, 2, 4, 5, 0, 0, 0, 0}; // 0 = 없음
  static int[] R = {0, 3, 0, 6, 0, 7, 0, 0};

  public static void main(String[] args) {
    StringBuilder pre = new StringBuilder(), in = new StringBuilder(), post = new StringBuilder();
    Deque<int[]> st = new ArrayDeque<>(); // {노드, 단계}
    st.push(new int[]{1, 0});
    int push = 1, max = 1;
    while (!st.isEmpty()) {
      int[] top = st.peek();
      int v = top[0];
      if (top[1] == 0) { // 처음 왔다
        pre.append(v).append(' ');
        top[1] = 1;
        if (L[v] != 0) { st.push(new int[]{L[v], 0}); push++; }
      } else if (top[1] == 1) { // 왼쪽을 다 봤다
        in.append(v).append(' ');
        top[1] = 2;
        if (R[v] != 0) { st.push(new int[]{R[v], 0}); push++; }
      } else { // 오른쪽도 다 봤다
        post.append(v).append(' ');
        st.pop();
      }
      max = Math.max(max, st.size());
    }
    System.out.println("pre " + pre.toString().trim() + " / in " + in.toString().trim()
        + " / post " + post.toString().trim() + " / push " + push + " · stack " + max);
  }
}
