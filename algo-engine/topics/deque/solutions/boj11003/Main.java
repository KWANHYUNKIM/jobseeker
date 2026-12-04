import java.io.*;

// 시간 O(N) · 메모리 O(N)   (N ≤ 500만 — 입력·출력을 바이트로 직접 다룬다)
public class Main {
  static DataInputStream in = new DataInputStream(new BufferedInputStream(System.in, 1 << 16));

  static int next() throws IOException {
    int c = in.read();
    while (c <= ' ') c = in.read();
    boolean neg = c == '-';
    if (neg) c = in.read();
    int r = 0;
    while (c >= '0' && c <= '9') {
      r = r * 10 + (c - '0');
      c = in.read();
    }
    return neg ? -r : r;
  }

  public static void main(String[] args) throws IOException {
    int n = next(), l = next();
    int[] a = new int[n];
    int[] dq = new int[n]; // 단조 덱 — 칸 번호, 값이 앞에서 뒤로 커진다
    int head = 0, tail = 0;
    StringBuilder sb = new StringBuilder(n * 4);
    PrintWriter out = new PrintWriter(new BufferedWriter(new OutputStreamWriter(System.out), 1 << 16));
    for (int i = 0; i < n; i++) {
      a[i] = next();
      if (head < tail && dq[head] <= i - l) head++; // 창 밖은 앞에서
      while (head < tail && a[dq[tail - 1]] >= a[i]) tail--; // 다시 답이 될 수 없는 것은 뒤에서
      dq[tail++] = i;
      sb.append(a[dq[head]]).append(' '); // i < L 이어도 있는 칸까지의 최솟값
      if (sb.length() > 1 << 16) {
        out.write(sb.toString());
        sb.setLength(0);
      }
    }
    out.write(sb.toString().trim());
    out.println();
    out.flush();
  }
}
