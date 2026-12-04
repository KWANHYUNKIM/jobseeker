import java.io.*;
import java.util.*;

// 시간 O(N²) · 메모리 O(N)
public class Main {
  public static void main(String[] args) throws IOException {
    BufferedReader br = new BufferedReader(new InputStreamReader(System.in));
    int n = Integer.parseInt(br.readLine().trim());
    StringTokenizer st = new StringTokenizer(br.readLine());
    int[] p = new int[n];
    for (int i = 0; i < n; i++) {
      int cur = Integer.parseInt(st.nextToken()); // 한 명씩 줄에 들어온다
      int j = i - 1;
      while (j >= 0 && p[j] > cur) { // 나보다 오래 걸리는 사람은 한 칸 뒤로
        p[j + 1] = p[j];
        j--;
      }
      p[j + 1] = cur; // 받자마자 제자리에 끼워 넣기
    }

    int wait = 0, total = 0;
    for (int x : p) {
      wait += x;
      total += wait; // 앞사람들 시간 + 내 시간
    }
    System.out.println(total);
  }
}
