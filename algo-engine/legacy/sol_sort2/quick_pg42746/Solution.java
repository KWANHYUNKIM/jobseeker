import java.util.*;

// 시간 O(N log N · L) · 메모리 O(N)   (L = 숫자 길이, 최대 4자리)
class Solution {
  public String solution(int[] numbers) {
    String[] s = new String[numbers.length];
    for (int i = 0; i < numbers.length; i++) s[i] = String.valueOf(numbers[i]);

    // 비교 규칙만 바꾼다: 두 수를 이어 붙여 봐서 더 큰 순서가 앞
    Arrays.sort(s, (x, y) -> (y + x).compareTo(x + y));

    if (s[0].equals("0")) return "0"; // 전부 0이면 "000"이 아니라 "0"
    StringBuilder sb = new StringBuilder();
    for (String t : s) sb.append(t);
    return sb.toString();
  }
}
