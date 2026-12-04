public class QueueShift {
  public static void main(String[] args) {
    int n = 8, k = 3;            // 8명이 둘러앉아 3번째마다 나간다
    int[] q = new int[n];        // 맨 앞은 늘 q[0]
    int size = 0, shift = 0;
    for (int i = 1; i <= n; i++) {
      q[size++] = i;             // 뒤에 넣기
    }

    StringBuilder sb = new StringBuilder("<");
    int rotate = 0;
    while (size > 0) {
      for (int r = 1; r < k; r++) {
        int x = q[0];            // 맨 앞을 빼고
        for (int j = 1; j < size; j++, shift++) q[j - 1] = q[j];
        q[size - 1] = x;         // 맨 뒤에 붙인다
        rotate++;
      }
      int out = q[0];            // k번째 사람
      for (int j = 1; j < size; j++, shift++) q[j - 1] = q[j];
      size--;
      sb.append(out).append(size > 0 ? ", " : ">");
    }
    System.out.println(sb + " / rotate " + rotate + " · shift " + shift);
  }
}
