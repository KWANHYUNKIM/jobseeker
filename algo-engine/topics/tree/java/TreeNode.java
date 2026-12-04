public class TreeNode {
  static class Node {
    int v;
    Node left, right; // 자식을 가리키는 참조(없으면 null)
    Node(int v) { this.v = v; }
  }
  static StringBuilder pre = new StringBuilder();
  static StringBuilder in = new StringBuilder();
  static StringBuilder post = new StringBuilder();
  static int call = 0;

  static void go(Node n) {
    call++;
    if (n == null) return; // 빈 자리면 돌아간다
    pre.append(n.v).append(' '); // 전위
    go(n.left);
    in.append(n.v).append(' '); // 중위
    go(n.right);
    post.append(n.v).append(' '); // 후위
  }

  public static void main(String[] args) {
    Node[] t = new Node[8];
    for (int i = 1; i <= 7; i++) t[i] = new Node(i);
    t[1].left = t[2]; t[1].right = t[3];
    t[2].left = t[4];
    t[3].left = t[5]; t[3].right = t[6];
    t[5].right = t[7];
    go(t[1]); // 뿌리 노드에서 시작
    System.out.println("pre " + pre.toString().trim() + " / in " + in.toString().trim()
        + " / post " + post.toString().trim() + " / call " + call);
  }
}
