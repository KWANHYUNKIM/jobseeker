import java.io.*;
import java.util.*;

// 예제 검사용: 한 줄에 "요청,소요 요청,소요 ..." → solution 결과
public class Main {
  public static void main(String[] args) throws IOException {
    BufferedReader br = new BufferedReader(new InputStreamReader(System.in));
    StringBuilder sb = new StringBuilder();
    String line;
    while ((line = br.readLine()) != null) {
      if (line.isBlank()) continue;
      String[] items = line.trim().split(" ");
      int[][] jobs = new int[items.length][];
      for (int i = 0; i < items.length; i++) jobs[i] = Arrays.stream(items[i].split(",")).mapToInt(Integer::parseInt).toArray();
      sb.append(new Solution().solution(jobs)).append('\n');
    }
    System.out.print(sb);
  }
}
