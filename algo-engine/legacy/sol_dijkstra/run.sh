#!/usr/bin/env bash
# 다익스트라 풀이를 모두 컴파일하고 예제를 돌려 PASS/FAIL 을 출력한다. 마지막에 최대 크기 성능 테스트.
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
check boj1753 "5 6\n1\n5 1 1\n1 2 2\n1 3 3\n2 3 4\n2 4 5\n3 4 6" "0\n2\n3\n7\nINF"
check boj1916 "5\n8\n1 2 2\n1 3 3\n1 4 1\n1 5 10\n2 4 2\n3 4 1\n3 5 1\n4 5 3\n1 5" "4"
check boj1238 "4 8 2\n1 2 4\n1 3 2\n1 4 7\n2 1 1\n2 3 5\n3 1 2\n3 4 4\n4 2 3" "10"
check boj4485 "3\n5 5 4\n3 9 1\n3 2 7\n5\n3 7 2 0 1\n2 8 0 9 1\n1 2 1 8 1\n9 8 9 2 0\n3 6 5 1 5\n7\n9 0 5 1 1 5 3\n4 1 2 1 6 5 3\n0 7 6 1 6 8 5\n1 1 7 8 3 2 3\n9 4 0 7 6 4 1\n5 8 3 2 4 8 3\n7 4 8 4 8 3 4\n0" "Problem 1: 20\nProblem 2: 19\nProblem 3: 36"
check pg12978 "" "4\n4"
echo "== summary =="
for d in boj* pg*; do echo "$d PASS ${P[$d]:-0} FAIL ${F[$d]:-0}"; done
echo "TOTAL PASS $pass FAIL $fail"

echo "== performance (max-size random input, JVM 시작 포함) =="
python -c "
import random;random.seed(1);V,E=20000,300000
print(V,E);print(1)
for _ in range(E):print(random.randint(1,V),random.randint(1,V),random.randint(1,10))" > /tmp/dj1753.in
python -c "
import random;random.seed(2);N,M=1000,100000
print(N);print(M)
for _ in range(M):print(random.randint(1,N),random.randint(1,N),random.randint(0,99999))
print(1,N)" > /tmp/dj1916.in
python -c "
import random;random.seed(3);N,M=1000,10000
print(N,M,1)
for i in range(1,N):print(i,i+1,random.randint(1,100));print(i+1,i,random.randint(1,100))
for _ in range(M-2*(N-1)):print(random.randint(1,N),random.randint(1,N),random.randint(1,100))" > /tmp/dj1238.in
python -c "
import random;random.seed(4)
for _ in range(5):
  print(125)
  for i in range(125):print(' '.join(str(random.randint(0,9)) for _ in range(125)))
print(0)" > /tmp/dj4485.in
for id in 1753 1916 1238 4485; do
  start=$(date +%s%N); out=$(java -cp boj$id Main < /tmp/dj$id.in | tail -1 | tr -d '\r'); end=$(date +%s%N)
  echo "boj$id max: last line=$out  time=$(( (end-start)/1000000 )) ms"
done
