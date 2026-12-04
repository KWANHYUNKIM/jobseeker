import java.util.*;

// 시간 O(n log n) · 메모리 O(n)
class Solution {
  public int solution(int[] scoville, int K) {
    PriorityQueue<Integer> pq = new PriorityQueue<>();
    for (int s : scoville) pq.offer(s);
    int mix = 0;
    while (pq.peek() < K) { // 가장 안 매운 것이 K 미만이면 아직
      if (pq.size() < 2) return -1; // 섞을 짝이 없다
      int a = pq.poll(), b = pq.poll(); // 가장 안 매운 두 개
      long c = a + 2L * b; // int 로 더하면 넘칠 수 있다(K 미만 둘 → 3K)
      pq.offer((int) Math.min(c, Integer.MAX_VALUE));
      mix++;
    }
    return mix;
  }
}
