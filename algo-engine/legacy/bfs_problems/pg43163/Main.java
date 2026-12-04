// 테스트용: 예제를 solution 에 넣어 결과를 출력
public class Main {
  public static void main(String[] args) {
    Solution s = new Solution();
    System.out.println(s.solution("hit", "cog", new String[]{"hot", "dot", "dog", "lot", "log", "cog"}));
    System.out.println(s.solution("hit", "cog", new String[]{"hot", "dot", "dog", "lot", "log"}));
  }
}
