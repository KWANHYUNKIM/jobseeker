import java.util.*;

// 시간 O(W² · L) · 메모리 O(W)   (W = 단어 수, L = 단어 길이)
class Solution {
  public int solution(String begin, String target, String[] words) {
    int w = words.length;
    String[] all = Arrays.copyOf(words, w + 1);
    all[w] = begin; // begin 을 마지막 번호(w)의 정점으로 추가

    int[] dist = new int[w + 1];
    Arrays.fill(dist, -1); // -1 = 아직 안 간 단어

    Queue<Integer> q = new ArrayDeque<>();
    q.add(w);
    dist[w] = 0;
    while (!q.isEmpty()) {
      int v = q.poll();
      if (all[v].equals(target)) return dist[v]; // 처음 만난 순간이 최소 단계
      for (int next = 0; next < w; next++) {
        if (dist[next] == -1 && oneDiff(all[v], all[next])) { // 한 글자만 다르면 간선
          dist[next] = dist[v] + 1;
          q.add(next);
        }
      }
    }
    return 0; // 변환할 수 없음
  }

  static boolean oneDiff(String a, String b) {
    int diff = 0;
    for (int i = 0; i < a.length(); i++) {
      if (a.charAt(i) != b.charAt(i)) diff++;
    }
    return diff == 1;
  }
}
