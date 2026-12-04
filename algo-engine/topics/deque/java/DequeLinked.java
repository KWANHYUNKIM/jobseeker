import java.util.*;

public class DequeLinked {
  public static void main(String[] args) {
    int[] a = {4, 2, 7, 3, 8, 5, 1, 6, 9, 3};
    int k = 3;                   // 창 크기: 연속한 3칸
    int n = a.length;
    // 앞뒤 양쪽 약속(Deque), 속은 노드 사슬
    Deque<Integer> dq = new LinkedList<>();
    int popFront = 0, popBack = 0, node = 0;
    StringBuilder sb = new StringBuilder();
    for (int i = 0; i < n; i++) {
      // 앞: 창을 벗어난 번호는 앞에서 뺀다
      if (!dq.isEmpty() && dq.peekFirst() <= i - k) {
        dq.pollFirst();
        popFront++;
      }
      // 뒤: 새 값보다 크거나 같은 것은 다시 답이 될 수 없다
      while (!dq.isEmpty() && a[dq.peekLast()] >= a[i]) {
        dq.pollLast();
        popBack++;
      }
      dq.offerLast(i);           // 뒤에 넣기 — 노드를 새로 만든다
      node++;
      if (i >= k - 1) {
        sb.append(a[dq.peekFirst()]).append(' '); // 맨 앞 = 창의 최솟값
      }
    }
    System.out.println(sb.toString().trim() + " / popFront " + popFront + " · popBack " + popBack + " · node " + node);
  }
}
