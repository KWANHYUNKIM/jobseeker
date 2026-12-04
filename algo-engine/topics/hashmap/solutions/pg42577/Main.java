import java.io.*;

// 예제 검사용: 한 줄에 전화번호들(공백으로 나눔) → solution 결과
public class Main {
  public static void main(String[] args) throws IOException {
    BufferedReader br = new BufferedReader(new InputStreamReader(System.in));
    StringBuilder sb = new StringBuilder();
    String line;
    while ((line = br.readLine()) != null) {
      if (line.isBlank()) continue;
      sb.append(new Solution().solution(line.trim().split(" "))).append('\n');
    }
    System.out.print(sb);
  }
}
