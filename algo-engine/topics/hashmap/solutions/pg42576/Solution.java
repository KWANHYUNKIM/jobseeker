import java.util.*;

// 시간 O(n) · 메모리 O(n)
class Solution {
  public String solution(String[] participant, String[] completion) {
    Map<String, Integer> cnt = new HashMap<>();
    for (String p : participant) cnt.merge(p, 1, Integer::sum); // 이름마다 +1
    for (String c : completion) cnt.merge(c, -1, Integer::sum); // 완주한 사람은 -1
    for (Map.Entry<String, Integer> e : cnt.entrySet()) {
      if (e.getValue() > 0) return e.getKey(); // 남은 한 명(동명이인도 개수로 갈린다)
    }
    return "";
  }
}
