public class TreeArray {
  // 자식 배열: v 의 왼쪽 자식 L[v], 오른쪽 자식 R[v] (0 = 없음)
  static int[] L = {0, 2, 4, 5, 0, 0, 0, 0};
  static int[] R = {0, 3, 0, 6, 0, 7, 0, 0};
  static StringBuilder pre = new StringBuilder();
  static StringBuilder in = new StringBuilder();
  static StringBuilder post = new StringBuilder();
  static int call = 0;

  static void go(int v) {
    call++;
    if (v == 0) return; // 빈 자리면 돌아간다
    pre.append(v).append(' '); // 전위: 들어오자마자
    go(L[v]);
    in.append(v).append(' '); // 중위: 왼쪽을 다 본 뒤
    go(R[v]);
    post.append(v).append(' '); // 후위: 양쪽을 다 본 뒤
  }

  public static void main(String[] args) {
    go(1); // 뿌리 1 에서 시작
    System.out.println("pre " + pre.toString().trim() + " / in " + in.toString().trim()
        + " / post " + post.toString().trim() + " / call " + call);
  }
}
