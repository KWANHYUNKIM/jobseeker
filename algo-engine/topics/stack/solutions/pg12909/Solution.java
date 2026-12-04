// 시간 O(n) · 메모리 O(1)
class Solution {
  boolean solution(String s) {
    int depth = 0; // 아직 안 닫힌 '(' 개수 = 스택 높이
    for (int i = 0; i < s.length(); i++) {
      if (s.charAt(i) == '(') depth++;
      else if (--depth < 0) return false; // 닫을 '(' 가 없다
    }
    return depth == 0; // 다 닫혔어야 한다
  }
}
