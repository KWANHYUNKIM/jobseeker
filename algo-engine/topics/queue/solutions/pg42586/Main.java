import java.io.*;
import java.util.*;

// 예제 검사용: 두 줄(progresses, speeds — 공백으로 구분)마다 solution 결과
public class Main {
  public static void main(String[] args) throws IOException {
    BufferedReader br = new BufferedReader(new InputStreamReader(System.in));
    StringBuilder sb = new StringBuilder();
    String a;
    while ((a = br.readLine()) != null) {
      if (a.isBlank()) continue;
      int[] p = Arrays.stream(a.trim().split(" ")).mapToInt(Integer::parseInt).toArray();
      int[] s = Arrays.stream(br.readLine().trim().split(" ")).mapToInt(Integer::parseInt).toArray();
      sb.append(Arrays.toString(new Solution().solution(p, s))).append('\n');
    }
    System.out.print(sb);
  }
}
