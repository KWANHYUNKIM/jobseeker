public class QueueCircle {
  public static void main(String[] args) {
    int n = 8, k = 3;            // 8명이 둘러앉아 3번째마다 나간다
    int[] q = new int[n];        // 원형 큐 칸 n개
    int head = 0, tail = 0, size = 0;
    for (int i = 1; i <= n; i++) {
      q[tail] = i;               // offer: 뒤(tail)에 넣기
      tail = (tail + 1) % n;     // 끝에 닿으면 0번 칸으로
      size++;
    }

    StringBuilder sb = new StringBuilder("<");
    int rotate = 0, wrap = 0;
    while (size > 0) {
      for (int r = 1; r < k; r++) {
        int x = q[head];         // poll: 앞(head)에서 빼기
        head = (head + 1) % n;
        if (head == 0) wrap++;   // head 가 한 바퀴 돌았다
        q[tail] = x;             // 뒤로 보낸다
        tail = (tail + 1) % n;
        rotate++;
      }
      int out = q[head];         // k번째 사람
      head = (head + 1) % n;
      if (head == 0) wrap++;
      size--;
      sb.append(out).append(size > 0 ? ", " : ">");
    }
    System.out.println(sb + " / rotate " + rotate + " · wrap " + wrap);
  }
}
