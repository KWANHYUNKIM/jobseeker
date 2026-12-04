import java.io.*;
import java.util.*;

// 시간 O(N²) · 메모리 O(N)
public class Main {
  public static void main(String[] args) throws IOException {
    BufferedReader br = new BufferedReader(new InputStreamReader(System.in));
    int n = Integer.parseInt(br.readLine().trim());
    StringTokenizer st = new StringTokenizer(br.readLine());
    int[] p = new int[n];
    for (int i = 0; i < n; i++) p[i] = Integer.parseInt(st.nextToken());

    int wait = 0, total = 0;
    for (int i = 0; i < n; i++) {
      int min = i;
      for (int j = i + 1; j < n; j++) {
        if (p[j] < p[min]) min = j; // 남은 사람 중 가장 빨리 끝나는 사람
      }
      int t = p[i]; p[i] = p[min]; p[min] = t; // i번째 차례로 세운다
      wait += p[i];  // 고르자마자 바로 기다린 시간 계산
      total += wait;
    }
    System.out.println(total);
  }
}
