public class HeapArray {
  static int[] h = new int[16]; // 0번 칸이 뿌리
  static int size = 0, cmp = 0, swap = 0;

  static void sw(int i, int j) {
    int t = h[i]; h[i] = h[j]; h[j] = t;
    swap++;
  }

  static void push(int x) {
    int k = size++;
    h[k] = x; // 맨 끝 칸에 넣고
    while (k > 0) { // 위로 올리기
      int p = (k - 1) / 2; // 부모 칸
      cmp++;
      if (h[p] <= h[k]) break;
      sw(p, k);
      k = p;
    }
  }

  static int pop() {
    int top = h[0]; // 가장 작은 값
    h[0] = h[--size]; // 맨 끝을 뿌리로
    int k = 0;
    while (2 * k + 1 < size) { // 아래로 내리기
      int c = 2 * k + 1; // 왼쪽 자식
      if (c + 1 < size) {
        cmp++;
        if (h[c + 1] < h[c]) c++; // 더 작은 자식
      }
      cmp++;
      if (h[k] <= h[c]) break;
      sw(k, c);
      k = c;
    }
    return top;
  }

  public static void main(String[] args) {
    int[] a = {5, 3, 8, 1, 9, 2, 7};
    for (int x : a) push(x);
    StringBuilder sb = new StringBuilder();
    for (int i = 0; i < 3; i++) sb.append(pop()).append(' ');
    int[] left = java.util.Arrays.copyOf(h, size);
    System.out.println("poll " + sb.toString().trim() + " / cmp " + cmp + " · swap " + swap + " · heap " + java.util.Arrays.toString(left));
  }
}
