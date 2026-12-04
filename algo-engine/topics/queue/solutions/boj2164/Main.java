import java.io.*;

// 시간 O(N) · 메모리 O(N)
public class Main {
  public static void main(String[] args) throws IOException {
    BufferedReader br = new BufferedReader(new InputStreamReader(System.in));
    int n = Integer.parseInt(br.readLine().trim());
    int[] q = new int[n]; // 원형 큐 — 카드는 줄기만 해서 n칸이면 넘치지 않는다
    for (int i = 0; i < n; i++) q[i] = i + 1;
    int head = 0, tail = 0, size = n; // 꽉 찬 상태라 tail 은 다시 0
    while (size > 1) {
      head = (head + 1) % n; // 맨 위 카드 버리기
      size--;
      int x = q[head]; // 그다음 맨 위 카드를
      head = (head + 1) % n;
      q[tail] = x; // 맨 아래로
      tail = (tail + 1) % n;
    }
    System.out.println(q[head]);
  }
}
