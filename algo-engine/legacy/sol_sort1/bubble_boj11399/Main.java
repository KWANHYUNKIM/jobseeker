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

    // 버블 정렬: 걸리는 시간이 짧은 사람이 앞으로 오게
    for (int i = 0; i < n - 1; i++) {
      boolean swapped = false;
      for (int j = 0; j < n - 1 - i; j++) {
        if (p[j] > p[j + 1]) {
          int t = p[j]; p[j] = p[j + 1]; p[j + 1] = t;
          swapped = true;
        }
      }
      if (!swapped) break;
    }

    int wait = 0, total = 0;
    for (int x : p) {
      wait += x;     // 이 사람이 끝날 때까지 걸린 시간(앞사람 몫 포함)
      total += wait; // 모두의 기다린 시간을 더한다
    }
    System.out.println(total);
  }
}
