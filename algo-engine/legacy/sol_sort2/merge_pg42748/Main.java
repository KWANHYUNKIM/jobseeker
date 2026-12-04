import java.util.*;
public class Main {
  public static void main(String[] args) {
    int[] got = new Solution().solution(new int[]{1, 5, 2, 6, 3, 7, 4},
        new int[][]{{2, 5, 3}, {4, 4, 1}, {1, 7, 3}});
    String g = Arrays.toString(got);
    System.out.println(g);
    System.out.println(g.equals("[5, 6, 3]") ? "ALLOK" : "FAILED");
  }
}
