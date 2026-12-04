import java.util.*;

public class QueueDeque {
  public static void main(String[] args) {
    int n = 8, k = 3;            // 8명이 둘러앉아 3번째마다 나간다
    // 큐 약속(Queue)만 쓰고 속은 ArrayDeque(원형 배열)
    Queue<Integer> q = new ArrayDeque<>();
    for (int i = 1; i <= n; i++) {
      q.offer(i);                // 뒤에 넣기
    }

    StringBuilder sb = new StringBuilder("<");
    int rotate = 0;
    while (!q.isEmpty()) {
      for (int r = 1; r < k; r++) {
        q.offer(q.poll());       // 앞에서 빼서 뒤로
        rotate++;
      }
      int out = q.poll();        // k번째 사람
      sb.append(out).append(q.isEmpty() ? ">" : ", ");
    }
    System.out.println(sb + " / rotate " + rotate);
  }
}
