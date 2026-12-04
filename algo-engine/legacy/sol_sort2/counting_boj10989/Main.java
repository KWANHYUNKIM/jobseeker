import java.io.*;

// 시간 O(N + K) · 메모리 O(K)   (K = 10,000)
public class Main {
  public static void main(String[] args) throws IOException {
    BufferedReader br = new BufferedReader(new InputStreamReader(System.in), 1 << 16);
    int n = Integer.parseInt(br.readLine().trim());
    int[] count = new int[10001]; // 수 1,000만 개를 저장하지 않고 '몇 번 나왔나'만 센다
    for (int i = 0; i < n; i++) {
      count[Integer.parseInt(br.readLine().trim())]++;
    }

    BufferedWriter bw = new BufferedWriter(new OutputStreamWriter(System.out), 1 << 16);
    for (int v = 1; v <= 10000; v++) {
      if (count[v] == 0) continue;
      String line = v + "\n"; // 같은 값은 글자를 한 번만 만든다
      for (int c = 0; c < count[v]; c++) bw.write(line); // 센 만큼 그대로 출력
    }
    bw.flush();
  }
}
