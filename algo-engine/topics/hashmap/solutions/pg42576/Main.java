import java.io.*;

// 예제 검사용: 한 줄에 "참가자들|완주자들"(공백으로 나눔) → solution 결과
public class Main {
  public static void main(String[] args) throws IOException {
    BufferedReader br = new BufferedReader(new InputStreamReader(System.in));
    StringBuilder sb = new StringBuilder();
    String line;
    while ((line = br.readLine()) != null) {
      if (line.isBlank()) continue;
      String[] part = line.split("\\|");
      String[] p = part[0].trim().split(" ");
      String[] c = part.length > 1 && !part[1].isBlank() ? part[1].trim().split(" ") : new String[0];
      sb.append(new Solution().solution(p, c)).append('\n');
    }
    System.out.print(sb);
  }
}
