import java.util.*;

// 시간 O(n) · 메모리 O(n)
class Solution {
  int[] solution(int[] progresses, int[] speeds) {
    Queue<Integer> q = new ArrayDeque<>(); // 기능마다 '끝나는 날'을 순서대로
    for (int i = 0; i < progresses.length; i++) {
      q.offer((100 - progresses[i] + speeds[i] - 1) / speeds[i]); // 올림 나눗셈
    }
    List<Integer> ans = new ArrayList<>();
    while (!q.isEmpty()) {
      int day = q.poll(); // 맨 앞 기능이 끝나는 날에 배포
      int count = 1;
      while (!q.isEmpty() && q.peek() <= day) { // 그때 이미 끝난 뒤 기능도 같이
        q.poll();
        count++;
      }
      ans.add(count);
    }
    return ans.stream().mapToInt(Integer::intValue).toArray();
  }
}
