import java.io.*;
import java.util.*;

// 시간 O(N log N) · 메모리 O(N)
public class Main {
  public static void main(String[] args) throws IOException {
    BufferedReader br = new BufferedReader(new InputStreamReader(System.in));
    int n = Integer.parseInt(br.readLine().trim());
    List<Integer> list = new ArrayList<>(n);
    for (int i = 0; i < n; i++) {
      list.add(Integer.parseInt(new StringTokenizer(br.readLine()).nextToken()));
    }

    // 삽입 정렬로는 100만² = 1조 번이라 시간 초과.
    // Collections.sort 는 TimSort(병합 + 작은 조각은 삽입 정렬) → 최악도 O(N log N)
    Collections.sort(list);

    StringBuilder sb = new StringBuilder();
    for (int x : list) sb.append(x).append('\n'); // 100만 줄은 모아서 한 번에 출력
    System.out.print(sb);
  }
}
