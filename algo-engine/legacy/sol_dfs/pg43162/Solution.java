// 시간 O(n²) · 메모리 O(n)   (인접 행렬을 한 줄씩 다 훑는다)
class Solution {
  int[][] computers;
  boolean[] visited;

  public int solution(int n, int[][] computers) {
    this.computers = computers;
    visited = new boolean[n];
    int networks = 0;
    for (int i = 0; i < n; i++) {
      if (!visited[i]) { // 아직 안 간 컴퓨터 = 새 네트워크
        dfs(i);
        networks++;
      }
    }
    return networks;
  }

  void dfs(int v) {
    visited[v] = true;
    for (int next = 0; next < computers.length; next++) {
      if (computers[v][next] == 1 && !visited[next]) dfs(next); // 행렬에서 1 이면 연결
    }
  }
}
