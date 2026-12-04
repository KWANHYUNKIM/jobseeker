import java.util.*;

public class TreeLevel {
  public static void main(String[] args) {
    int n = 7;
    int[][] edges = {{4, 2}, {1, 2}, {3, 1}, {5, 3}, {3, 6}, {7, 5}}; // 누가 부모인지 모른다
    List<List<Integer>> adj = new ArrayList<>();
    for (int i = 0; i <= n; i++) adj.add(new ArrayList<>());
    for (int[] e : edges) {
      adj.get(e[0]).add(e[1]);
      adj.get(e[1]).add(e[0]);
    }
    int[] parent = new int[n + 1]; // 0 = 아직 모름
    StringBuilder level = new StringBuilder();
    Deque<Integer> q = new ArrayDeque<>();
    q.offer(1);
    parent[1] = -1; // 뿌리는 1
    int check = 0;
    while (!q.isEmpty()) {
      int v = q.poll();
      level.append(v).append(' ');
      for (int next : adj.get(v)) {
        check++;
        if (parent[next] != 0) continue; // 이미 본 노드(내 부모)
        parent[next] = v;
        q.offer(next);
      }
    }
    StringBuilder par = new StringBuilder();
    for (int i = 2; i <= n; i++) par.append(parent[i]).append(' ');
    System.out.println("level " + level.toString().trim() + " / parent " + par.toString().trim() + " / check " + check);
  }
}
