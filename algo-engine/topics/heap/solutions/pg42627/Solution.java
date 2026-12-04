import java.util.*;

// 시간 O(n log n) · 메모리 O(n)
class Solution {
  public int solution(int[][] jobs) {
    int n = jobs.length;
    Integer[] order = new Integer[n];
    for (int i = 0; i < n; i++) order[i] = i;
    Arrays.sort(order, (a, b) -> jobs[a][0] - jobs[b][0]); // 요청 시각 순
    // 대기 큐: 소요 시간 → 요청 시각 → 번호 순
    PriorityQueue<Integer> pq = new PriorityQueue<>((a, b) -> jobs[a][1] != jobs[b][1] ? jobs[a][1] - jobs[b][1]
        : jobs[a][0] != jobs[b][0] ? jobs[a][0] - jobs[b][0] : a - b);
    int time = 0, idx = 0, total = 0, done = 0;
    while (done < n) {
      while (idx < n && jobs[order[idx]][0] <= time) pq.offer(order[idx++]); // 지금까지 온 요청
      if (pq.isEmpty()) { // 디스크가 논다 → 다음 요청 시각으로 건너뛴다
        time = jobs[order[idx]][0];
        continue;
      }
      int j = pq.poll();
      time += jobs[j][1];
      total += time - jobs[j][0]; // 반환 시간 = 끝난 시각 - 요청 시각
      done++;
    }
    return total / n;
  }
}
