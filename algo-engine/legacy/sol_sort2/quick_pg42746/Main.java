public class Main {
  static int fail = 0;
  static void check(String got, String want) {
    System.out.println((got.equals(want) ? "ok " : "NG ") + got + " / " + want);
    if (!got.equals(want)) fail++;
  }
  public static void main(String[] args) {
    Solution s = new Solution();
    check(s.solution(new int[]{6, 10, 2}), "6210");
    check(s.solution(new int[]{3, 30, 34, 5, 9}), "9534330");
    check(s.solution(new int[]{0, 0, 0}), "0");
    System.out.println(fail == 0 ? "ALLOK" : "FAILED");
  }
}
