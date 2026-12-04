public class HashChain {
  public static void main(String[] args) {
    int[] a = {10, 3, 18, 7, 3, 26, 10, 3, 15};
    int[] q = {3, 10, 5};
    int B = 8; // 버킷 8개
    int[] head = new int[B]; // 사슬의 첫 노드
    java.util.Arrays.fill(head, -1); // 빈 칸
    int[] key = new int[9], cnt = new int[9];
    int[] nxt = new int[9]; // 다음 노드
    int size = 0, probe = 0;
    for (int x : a) {
      int b = x % B; // 해시: 몇 번 칸
      int p = head[b];
      while (p != -1) {
        probe++; // 노드와 비교
        if (key[p] == x) break;
        p = nxt[p];
      }
      if (p != -1) {
        cnt[p]++; // 있으면 +1
      } else {
        key[size] = x;
        cnt[size] = 1;
        nxt[size] = head[b]; // 맨 앞에
        head[b] = size++;
      }
    }
    StringBuilder sb = new StringBuilder();
    for (int x : q) {
      int p = head[x % B];
      while (p != -1) {
        probe++;
        if (key[p] == x) break;
        p = nxt[p];
      }
      sb.append(x).append(':').append(p == -1 ? 0 : cnt[p]).append(' ');
    }
    String res = sb.toString().trim();
    System.out.println(res + " / probe " + probe + " · size " + size);
  }
}
