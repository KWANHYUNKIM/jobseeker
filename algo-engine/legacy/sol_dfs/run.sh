#!/usr/bin/env bash
# DFS 풀이를 모두 컴파일하고 예제를 돌려 PASS/FAIL 을 출력한다. (기본 스택 크기 그대로 실행)
cd "$(dirname "$0")"
pass=0; fail=0
declare -A P F
echo "== compile =="
for d in boj* pg*; do
  javac -nowarn -Xlint:none -encoding UTF-8 -d "$d" "$d"/*.java 2>&1 | grep -v "^Note:" || true
done
check() {
  local dir=$1 input=$2 expected=$3 got
  got=$(printf '%b' "$input" | java -cp "$dir" Main 2>&1 | tr -d '\r' | sed 's/[[:space:]]*$//')
  expected=$(printf '%b' "$expected" | sed 's/[[:space:]]*$//')
  if [ "$got" == "$expected" ]; then
    echo "PASS $dir"; pass=$((pass+1)); P[$dir]=$(( ${P[$dir]:-0} + 1 ))
  else
    echo "FAIL $dir  input=[$input] expected=[$expected] got=[$got]"; fail=$((fail+1)); F[$dir]=$(( ${F[$dir]:-0} + 1 ))
  fi
}
echo "== examples =="
check boj1260 "4 5 1\n1 2\n1 3\n1 4\n2 4\n3 4" "1 2 4 3\n1 2 3 4"
check boj1260 "5 5 3\n5 4\n5 2\n1 2\n3 4\n3 1" "3 1 2 5 4\n3 1 4 2 5"
check boj1260 "1000 1 1000\n999 1000" "1000 999\n1000 999"
check boj2606 "7\n6\n1 2\n2 3\n1 5\n5 2\n5 6\n4 7" "4"
check boj11724 "6 5\n1 2\n2 5\n5 1\n3 4\n4 6" "2"
check boj11724 "6 8\n1 2\n2 5\n5 1\n3 4\n4 6\n5 4\n2 4\n2 3" "1"
check boj10026 "5\nRRRBB\nGGBBB\nBBBRR\nBBRRR\nRRRRR" "4 3"
check pg43165 "" "5\n2"
check pg43162 "" "2\n1"
echo "== summary =="
for d in boj* pg*; do echo "$d PASS ${P[$d]:-0} FAIL ${F[$d]:-0}"; done
echo "TOTAL PASS $pass FAIL $fail"

echo "== 최대 깊이 재귀 (기본 스택) =="
# 11724: 1-2-3-…-1000 일자 사슬 → 재귀 깊이 1,000
python -c "n=1000;print(n,n-1);[print(i,i+1) for i in range(1,n)]" > /tmp/dfs_chain.in
echo "boj11724 chain 1000: $(java -cp boj11724 Main < /tmp/dfs_chain.in 2>&1 | head -c 200)"
# 10026: 100×100 전부 R → 한 덩어리, 재귀 깊이 최대 10,000
python -c "print(100);[print('R'*100) for _ in range(100)]" > /tmp/dfs_grid.in
echo "boj10026 100x100 all R: $(java -cp boj10026 Main < /tmp/dfs_grid.in 2>&1 | head -c 200)"
# 참고: 10만 길이 사슬 (11724 코드에 N 제한만 풀어 시험) → 기본 스택에서 넘치는지
python -c "n=100000;print(n,n-1);[print(i,i+1) for i in range(1,n)]" > /tmp/dfs_chain100k.in
echo "chain 100000 (default stack): $(java -cp boj11724 Main < /tmp/dfs_chain100k.in 2>&1 | head -1 | head -c 120)"
