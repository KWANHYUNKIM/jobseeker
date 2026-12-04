import java.util.*;

// 시간 O(C·L·k) · 메모리 O(L)  (C = 명령 수, L = 자른 길이, k ≤ L)
class Solution {
  public int[] solution(int[] array, int[][] commands) {
    int[] answer = new int[commands.length];
    for (int c = 0; c < commands.length; c++) {
      int i = commands[c][0], j = commands[c][1], k = commands[c][2];
      int[] part = Arrays.copyOfRange(array, i - 1, j); // 원본은 그대로 두고 복사

      // 선택 정렬은 앞자리부터 확정되니까 k번째 자리까지만 고르면 끝
      for (int x = 0; x < k; x++) {
        int min = x;
        for (int y = x + 1; y < part.length; y++) {
          if (part[y] < part[min]) min = y;
        }
        int t = part[x]; part[x] = part[min]; part[min] = t;
      }
      answer[c] = part[k - 1];
    }
    return answer;
  }
}

// 로컬 실행용 (제출할 때는 Solution 만)
public class Main {
  public static void main(String[] args) {
    int[] r = new Solution().solution(new int[]{1, 5, 2, 6, 3, 7, 4},
        new int[][]{{2, 5, 3}, {4, 4, 1}, {1, 7, 3}});
    System.out.println(Arrays.toString(r));
  }
}
