import java.util.ArrayList;
import java.util.List;

public class ListScan {
  public static void main(String[] args) {
    int[] a = {5, 3, 8, 1, 9, 2, 7};
    List<Integer> list = new ArrayList<>();
    int compare = 0, shift = 0;
    for (int x : a) list.add(x); // 넣기: 끝에 붙이기만
    StringBuilder sb = new StringBuilder();
    for (int i = 0; i < 3; i++) {
      int best = 0; // 가장 작은 값의 칸
      for (int j = 1; j < list.size(); j++) {
        compare++;
        if (list.get(j) < list.get(best)) best = j;
      }
      shift += list.size() - 1 - best; // 뒤 칸들이 한 칸씩 당겨진다
      sb.append(list.remove(best)).append(' ');
    }
    System.out.println("poll " + sb.toString().trim() + " / compare " + compare + " · shift " + shift + " · list " + list);
  }
}
