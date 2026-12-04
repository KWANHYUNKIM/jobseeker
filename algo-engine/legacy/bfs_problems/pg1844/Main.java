// 테스트용: 예제를 solution 에 넣어 결과를 출력
public class Main {
  public static void main(String[] args) {
    Solution s = new Solution();
    System.out.println(s.solution(new int[][]{{1,0,1,1,1},{1,0,1,0,1},{1,0,1,1,1},{1,1,1,0,1},{0,0,0,0,1}}));
    System.out.println(s.solution(new int[][]{{1,0,1,1,1},{1,0,1,0,1},{1,0,1,1,1},{1,1,1,0,0},{0,0,0,0,1}}));
  }
}
