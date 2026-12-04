import java.util.*;

public class QueueLinked {
  public static void main(String[] args) {
    int n = 8, k = 3;            // 8명이 둘러앉아 3번째마다 나간다
    // 칸마다 노드(값 + 앞뒤 연결)를 새로 만든다
    Queue<Integer> q = new LinkedList<>();
    int node = 0;                // 만든 노드 수
    for (int i = 1; i <= n; i++) {
      q.offer(i);                // 뒤에 노드 하나 붙이기
      node++;
    }

    StringBuilder sb = new StringBuilder("<");
    int rotate = 0;
    while (!q.isEmpty()) {
      for (int r = 1; r < k; r++) {
        q.offer(q.poll());       // 앞 노드를 떼고 뒤에 새 노드
        node++;
        rotate++;
      }
      int out = q.poll();        // k번째 사람
      sb.append(out).append(q.isEmpty() ? ">" : ", ");
    }
    System.out.println(sb + " / rotate " + rotate + " · node " + node);
  }
}
