import java.util.TreeMap;

public class TreeMapJava {
  static int compare = 0;

  public static void main(String[] args) {
    int[] a = {10, 3, 18, 7, 3, 26, 10, 3, 15};
    int[] q = {3, 10, 5};
    // 속: 레드-블랙 나무
    TreeMap<Integer, Integer> map = new TreeMap<>((u, v) -> {
      compare++; // 한 층
      return Integer.compare(u, v);
    });
    for (int x : a) {
      Integer c = map.get(x); // 뿌리부터
      map.put(x, c == null ? 1 : c + 1);
    }
    StringBuilder sb = new StringBuilder();
    for (int x : q) {
      Integer c = map.get(x);
      sb.append(x).append(':').append(c == null ? 0 : c).append(' ');
    }
    String res = sb.toString().trim();
    System.out.println(res + " / compare " + compare + " · keys " + map.keySet());
  }
}
