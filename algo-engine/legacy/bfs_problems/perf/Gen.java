import java.io.*;
import java.util.*;

// 성능 테스트용 최대 크기 입력 생성기: java Gen 7576|2206|1939 > 파일
public class Gen {
  public static void main(String[] args) {
    StringBuilder sb = new StringBuilder();
    switch (args[0]) {
      case "7576" -> {
        sb.append("1000 1000\n");
        for (int i = 0; i < 1000; i++) {
          for (int j = 0; j < 1000; j++) sb.append(i == 0 && j == 0 ? "1" : "0").append(j < 999 ? ' ' : '\n');
        }
      }
      case "2206" -> {
        sb.append("1000 1000\n");
        String row = "0".repeat(1000);
        for (int i = 0; i < 1000; i++) sb.append(row).append('\n');
      }
      case "1939" -> {
        Random r = new Random(42);
        int n = 10000, m = 100000;
        sb.append(n).append(' ').append(m).append('\n');
        for (int i = 0; i < m; i++) {
          sb.append(r.nextInt(n) + 1).append(' ').append(r.nextInt(n) + 1).append(' ')
            .append(r.nextInt(1_000_000_000) + 1).append('\n');
        }
        sb.append("1 ").append(n).append('\n');
      }
      case "7569" -> {
        sb.append("100 100 100\n");
        for (int z = 0; z < 100; z++)
          for (int i = 0; i < 100; i++)
            for (int j = 0; j < 100; j++) sb.append(z + i + j == 0 ? "1" : "0").append(j < 99 ? ' ' : '\n');
      }
    }
    System.out.print(sb);
  }
}
