// 시간 O(2^N) · 메모리 O(N)   (N = 숫자 개수)
class Solution {
  int[] nums;
  int target;

  public int solution(int[] numbers, int target) {
    this.nums = numbers;
    this.target = target;
    return dfs(0, 0);
  }

  // i 번째 숫자에 + 또는 - 를 붙일 차례, 지금까지 합은 sum
  int dfs(int i, int sum) {
    if (i == nums.length) return sum == target ? 1 : 0; // 끝까지 왔으면 답인지 확인
    return dfs(i + 1, sum + nums[i]) + dfs(i + 1, sum - nums[i]); // 두 갈래를 모두 가 본다
  }
}
