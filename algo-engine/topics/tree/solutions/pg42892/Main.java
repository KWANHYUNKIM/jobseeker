import java.io.*;
import java.util.*;

// 예제 검사용: 한 줄에 "x1 y1 x2 y2 ..." → 전위 한 줄, 후위 한 줄
public class Main {
  public static void main(String[] args) throws IOException {
    BufferedReader br = new BufferedReader(new InputStreamReader(System.in));
    StringBuilder sb = new StringBuilder();
    String line;
    while ((line = br.readLine()) != null) {
      if (line.isBlank()) continue;
      int[] v = Arrays.stream(line.trim().split(" ")).mapToInt(Integer::parseInt).toArray();
      int[][] info = new int[v.length / 2][];
      for (int i = 0; i < info.length; i++) info[i] = new int[]{v[2 * i], v[2 * i + 1]};
      for (int[] row : new Solution().solution(info)) {
        for (int x : row) sb.append(x).append(' ');
        sb.setLength(sb.length() - 1);
        sb.append('\n');
      }
    }
    System.out.print(sb);
  }
}
