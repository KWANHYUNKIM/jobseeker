import java.util.*;

// 시간 O(n log n + n·h) · 메모리 O(n)
class Solution {
  int[][] p; // p[i] = {x, y, 번호}
  int[] L, R; // 자식 배열(-1 = 없음), 칸 = p 의 자리
  int[][] ans;
  int a, b;

  void insert(int root, int i) { // x 로 왼쪽·오른쪽을 정해 빈자리까지 내려간다
    int cur = root;
    while (true) {
      if (p[i][0] < p[cur][0]) {
        if (L[cur] == -1) { L[cur] = i; return; }
        cur = L[cur];
      } else {
        if (R[cur] == -1) { R[cur] = i; return; }
        cur = R[cur];
      }
    }
  }

  void go(int v) {
    if (v == -1) return;
    ans[0][a++] = p[v][2]; // 전위
    go(L[v]);
    go(R[v]);
    ans[1][b++] = p[v][2]; // 후위
  }

  public int[][] solution(int[][] nodeinfo) {
    int n = nodeinfo.length;
    p = new int[n][];
    for (int i = 0; i < n; i++) p[i] = new int[]{nodeinfo[i][0], nodeinfo[i][1], i + 1};
    Arrays.sort(p, (u, v) -> u[1] != v[1] ? v[1] - u[1] : u[0] - v[0]); // 위층부터
    L = new int[n];
    R = new int[n];
    Arrays.fill(L, -1);
    Arrays.fill(R, -1);
    for (int i = 1; i < n; i++) insert(0, i); // p[0] = 가장 높은 노드 = 뿌리
    ans = new int[2][n];
    go(0);
    return ans;
  }
}
