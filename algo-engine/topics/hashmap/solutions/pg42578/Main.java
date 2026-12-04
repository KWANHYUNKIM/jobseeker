import java.io.*;

// 예제 검사용: 한 줄에 "이름:종류" 들(공백으로 나눔) → solution 결과
public class Main {
  public static void main(String[] args) throws IOException {
    BufferedReader br = new BufferedReader(new InputStreamReader(System.in));
    StringBuilder sb = new StringBuilder();
    String line;
    while ((line = br.readLine()) != null) {
      if (line.isBlank()) continue;
      String[] items = line.trim().split(" ");
      String[][] clothes = new String[items.length][];
      for (int i = 0; i < items.length; i++) clothes[i] = items[i].split(":");
      sb.append(new Solution().solution(clothes)).append('\n');
    }
    System.out.print(sb);
  }
}
