import java.io.*;
import java.util.*;

// 예제 검사용: 한 줄에 "K s1 s2 ..." → solution 결과
public class Main {
  public static void main(String[] args) throws IOException {
    BufferedReader br = new BufferedReader(new InputStreamReader(System.in));
    StringBuilder sb = new StringBuilder();
    String line;
    while ((line = br.readLine()) != null) {
      if (line.isBlank()) continue;
      int[] v = Arrays.stream(line.trim().split(" ")).mapToInt(Integer::parseInt).toArray();
      sb.append(new Solution().solution(Arrays.copyOfRange(v, 1, v.length), v[0])).append('\n');
    }
    System.out.print(sb);
  }
}
