// 테스트용: 예제를 solution 에 넣어 결과를 출력
public class Main {
  public static void main(String[] args) {
    Solution s = new Solution();
    System.out.println(s.solution(5, new int[][]{{1, 2, 1}, {2, 3, 3}, {5, 2, 2}, {1, 4, 2}, {5, 3, 1}, {5, 4, 2}}, 3));
    System.out.println(s.solution(6, new int[][]{{1, 2, 1}, {1, 3, 2}, {2, 3, 2}, {3, 4, 3}, {3, 5, 2}, {3, 5, 3}, {5, 6, 1}}, 4));
  }
}
