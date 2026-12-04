import java.util.*;

// 시간 O(C · N log N) · 메모리 O(N)   (C = 명령 수)
class Solution {
  public int[] solution(int[] array, int[][] commands) {
    int[] answer = new int[commands.length];
    for (int c = 0; c < commands.length; c++) {
      int i = commands[c][0], j = commands[c][1], k = commands[c][2];
      int[] part = Arrays.copyOfRange(array, i - 1, j); // i번째~j번째 (1번부터 세기) 잘라 새 배열로
      Arrays.sort(part);                                 // 원본 array 는 그대로 둔다
      answer[c] = part[k - 1];                           // k번째 수
    }
    return answer;
  }
}
