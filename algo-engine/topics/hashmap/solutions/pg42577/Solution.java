import java.util.*;

// 시간 O(n · L²) (L = 번호 길이 ≤ 20) · 메모리 O(n · L)
class Solution {
  public boolean solution(String[] phone_book) {
    Set<String> set = new HashSet<>(Arrays.asList(phone_book)); // 번호 전부를 서랍에
    for (String s : phone_book) {
      for (int len = 1; len < s.length(); len++) { // 자기 자신(전체 길이)은 빼고
        if (set.contains(s.substring(0, len))) return false; // 앞부분이 다른 번호다
      }
    }
    return true;
  }
}
