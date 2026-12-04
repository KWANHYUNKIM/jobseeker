import java.io.*;

// 시간 O(D + 10) · 메모리 O(10)   (D = 자릿수, 최대 10)
public class Main {
  public static void main(String[] args) throws IOException {
    BufferedReader br = new BufferedReader(new InputStreamReader(System.in));
    String s = br.readLine().trim(); // 숫자를 글자로 읽는다
    int[] count = new int[10];       // 0~9 각 숫자가 몇 번 나왔나
    for (int i = 0; i < s.length(); i++) count[s.charAt(i) - '0']++;

    StringBuilder sb = new StringBuilder();
    for (int d = 9; d >= 0; d--) {   // 큰 숫자부터 = 내림차순
      for (int c = 0; c < count[d]; c++) sb.append(d);
    }
    System.out.println(sb);
  }
}
