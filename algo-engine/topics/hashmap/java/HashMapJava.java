import java.util.HashMap;
import java.util.Map;

public class HashMapJava {
  public static void main(String[] args) {
    int[] a = {10, 3, 18, 7, 3, 26, 10, 3, 15};
    int[] q = {3, 10, 5};
    // 속: table 16칸
    Map<Integer, Integer> map = new HashMap<>();
    int put = 0, get = 0;
    for (int x : a) {
      int c = map.getOrDefault(x, 0);
      get++;
      map.put(x, c + 1);
      put++;
    }
    StringBuilder sb = new StringBuilder();
    for (int x : q) {
      sb.append(x).append(':').append(map.getOrDefault(x, 0)).append(' ');
      get++;
    }
    String res = sb.toString().trim();
    System.out.println(res + " / get " + get + " · put " + put + " · size " + map.size());
  }
}
