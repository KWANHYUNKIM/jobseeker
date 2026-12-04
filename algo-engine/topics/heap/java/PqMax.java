import java.util.PriorityQueue;

public class PqMax {
  static int compare = 0;

  public static void main(String[] args) {
    int[] a = {5, 3, 8, 1, 9, 2, 7};
    // 큰 값이 먼저 — y 와 x 를 바꿔 비교한다
    PriorityQueue<Integer> pq = new PriorityQueue<>((x, y) -> {
      compare++;
      return Integer.compare(y, x);
    });
    for (int x : a) pq.offer(x); // 넣기: 끝에 두고 위로
    StringBuilder sb = new StringBuilder();
    for (int i = 0; i < 3; i++) {
      sb.append(pq.poll()).append(' '); // 꺼내기: 뿌리를 빼고 아래로
    }
    System.out.println("poll " + sb.toString().trim() + " / compare " + compare + " · heap " + pq);
  }
}
