public class DequeArray {
  public static void main(String[] args) {
    int[] a = {4, 2, 7, 3, 8, 5, 1, 6, 9, 3};
    int k = 3;                   // 창 크기: 연속한 3칸
    int n = a.length;
    int[] dq = new int[n];       // 덱: 칸 '번호'를 담는다
    int head = 0, tail = 0;      // [head, tail) 이 덱에 든 것
    int popFront = 0, popBack = 0;
    StringBuilder sb = new StringBuilder();
    for (int i = 0; i < n; i++) {
      // 앞: 창을 벗어난 번호는 앞에서 뺀다
      if (head < tail && dq[head] <= i - k) {
        head++;
        popFront++;
      }
      // 뒤: 새 값보다 크거나 같은 것은 다시 답이 될 수 없다
      while (head < tail && a[dq[tail - 1]] >= a[i]) {
        tail--;
        popBack++;
      }
      dq[tail++] = i;            // 뒤에 넣기
      if (i >= k - 1) {
        sb.append(a[dq[head]]).append(' '); // 맨 앞 = 창의 최솟값
      }
    }
    System.out.println(sb.toString().trim() + " / popFront " + popFront + " · popBack " + popBack);
  }
}
