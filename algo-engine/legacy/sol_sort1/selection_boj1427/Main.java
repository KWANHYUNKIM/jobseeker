import java.io.*;

// 시간 O(D²) · 메모리 O(D)  (D = 자릿수 ≤ 10)
public class Main {
  public static void main(String[] args) throws IOException {
    BufferedReader br = new BufferedReader(new InputStreamReader(System.in));
    char[] d = br.readLine().trim().toCharArray(); // 숫자를 글자 하나씩 자른다

    for (int i = 0; i < d.length - 1; i++) {
      int max = i;
      for (int j = i + 1; j < d.length; j++) {
        if (d[j] > d[max]) max = j; // 내림차순이라 '가장 큰 것'을 고른다
      }
      char t = d[i]; d[i] = d[max]; d[max] = t;
    }
    System.out.println(new String(d));
  }
}
