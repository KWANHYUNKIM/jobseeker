import java.util.*;

// 시간 O(n) · 메모리 O(종류 수)
class Solution {
  public int solution(String[][] clothes) {
    Map<String, Integer> kind = new HashMap<>();
    for (String[] c : clothes) kind.merge(c[1], 1, Integer::sum); // 종류마다 몇 벌
    int answer = 1;
    for (int k : kind.values()) answer *= k + 1; // 그 종류에서 하나 고르기 + 안 입기
    return answer - 1; // 모두 안 입는 한 가지는 뺀다
  }
}
