import java.util.*;

// 시간 O(C·L²) · 메모리 O(L)  (C = 명령 수 ≤ 50, L = 자른 길이 ≤ 100)
class Solution {
  public int[] solution(int[] array, int[][] commands) {
    int[] answer = new int[commands.length];
    for (int c = 0; c < commands.length; c++) {
      int i = commands[c][0], j = commands[c][1], k = commands[c][2];
      int[] part = Arrays.copyOfRange(array, i - 1, j); // i~j번째 (1부터 셈) 잘라 새 배열로

      for (int x = 0; x < part.length - 1; x++) { // 자른 조각만 버블 정렬
        boolean swapped = false;
        for (int y = 0; y < part.length - 1 - x; y++) {
          if (part[y] > part[y + 1]) {
            int t = part[y]; part[y] = part[y + 1]; part[y + 1] = t;
            swapped = true;
          }
        }
        if (!swapped) break;
      }
      answer[c] = part[k - 1]; // k번째 → 칸 번호는 k-1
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
