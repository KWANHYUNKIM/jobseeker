#!/usr/bin/env bash
# 모든 풀이를 컴파일하고 예제를 돌려 PASS/FAIL 을 출력한다. 마지막에 최대 크기 성능 테스트.
cd "$(dirname "$0")"
pass=0; fail=0
declare -A P F

echo "== compile =="
for d in boj* pg* perf; do
  javac -nowarn -Xlint:none -encoding UTF-8 -d "$d" "$d"/*.java 2>&1 | grep -v "^Note:" || true
done

# check <폴더> <입력(\n 이스케이프)> <기대 출력>
check() {
  local dir=$1 input=$2 expected=$3
  local got
  got=$(printf '%b' "$input" | java -Xss64m -cp "$dir" Main 2>&1 | tr -d '\r' | sed 's/[[:space:]]*$//')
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

check boj2178 "4 6\n101111\n101010\n101011\n111011" "15"
check boj2178 "4 6\n110110\n110110\n111111\n111101" "9"
check boj2178 "2 25\n1011101110111011101110111\n1110111011101110111011101" "38"
check boj2178 "7 7\n1011111\n1110001\n1000001\n1000001\n1000001\n1000001\n1111111" "13"

check boj7576 "6 4\n0 0 0 0 0 0\n0 0 0 0 0 0\n0 0 0 0 0 0\n0 0 0 0 0 1" "8"
check boj7576 "6 4\n0 -1 0 0 0 0\n-1 0 0 0 0 0\n0 0 0 0 0 0\n0 0 0 0 0 1" "-1"
check boj7576 "6 4\n1 -1 0 0 0 0\n0 -1 0 0 0 0\n0 0 0 0 -1 0\n0 0 0 0 -1 1" "6"
check boj7576 "5 5\n-1 1 0 0 0\n0 -1 -1 -1 0\n0 -1 -1 -1 0\n0 -1 -1 -1 0\n0 0 0 0 0" "14"
check boj7576 "2 2\n1 -1\n-1 1" "0"

check boj7569 "5 3 1\n0 -1 0 0 0\n-1 -1 0 1 1\n0 0 0 1 1" "-1"
check boj7569 "5 3 2\n0 0 0 0 0\n0 0 0 0 0\n0 0 0 0 0\n0 0 0 0 0\n0 0 1 0 0\n0 0 0 0 0" "4"
check boj7569 "4 3 2\n1 1 1 1\n1 1 1 1\n1 1 1 1\n1 1 1 1\n-1 -1 -1 -1\n1 1 1 -1" "0"

check boj2667 "7\n0110100\n0110101\n1110101\n0000111\n0100000\n0111110\n0111000" "3\n7\n8\n9"

check boj1012 "2\n10 8 17\n0 0\n1 0\n1 1\n4 2\n4 3\n4 5\n2 4\n3 4\n7 4\n8 4\n9 4\n7 5\n8 5\n9 5\n7 6\n8 6\n9 6\n10 10 1\n5 5" "5\n1"
check boj1012 "1\n5 3 6\n0 2\n1 2\n2 2\n3 2\n4 2\n4 0" "2"

check boj1697 "5 17" "4"
check boj1697 "17 5" "12"
check boj1697 "0 0" "0"
check boj1697 "0 100000" "22"

check boj13549 "5 17" "2"
check boj13549 "17 5" "12"
check boj13549 "1 2" "0"
check boj13549 "4 6" "1"
check boj13549 "0 0" "0"

check boj2206 "6 4\n0100\n1110\n1000\n0000\n0111\n0000" "15"
check boj2206 "4 4\n0111\n1111\n1111\n1110" "-1"
check boj2206 "1 1\n0" "1"

check boj1194 "1 7\nf0.F..1" "7"
check boj1194 "5 5\n....1\n#1###\n.1.#0\n....A\n.1.#." "-1"
check boj1194 "7 8\na#c#eF.1\n.#.#.#..\n.#B#D###\n0....F.1\nC#E#A###\n.#.#.#..\nd#f#bF.1" "55"
check boj1194 "3 4\n1..0\n###.\n1..." "3"
check boj1194 "3 5\n..0..\n.###.\n..1.A" "6"
check boj1194 "4 5\n0....\n.#B#A\n.#.#.\nb#a#1" "19"
check boj1194 "1 11\nc.0.C.C.C.1" "12"
check boj1194 "3 6\n###...\n#0A.1a\n###..." "-1"

check boj1939 "3 3\n1 2 2\n3 1 3\n2 3 2\n1 3" "3"

check pg1844 "" "11\n-1"
check pg43163 "" "4\n0"

echo "== summary =="
for d in boj* pg*; do echo "$d PASS ${P[$d]:-0} FAIL ${F[$d]:-0}"; done
echo "TOTAL PASS $pass FAIL $fail"

echo "== performance (max-size input) =="
mkdir -p perf/data
for id in 7576 7569 2206 1939; do
  java -cp perf Gen $id > perf/data/$id.in
  start=$(date +%s%N)
  out=$(java -cp boj$id Main < perf/data/$id.in)
  end=$(date +%s%N)
  echo "boj$id max test: output=$out  time=$(( (end-start)/1000000 )) ms (JVM 시작 포함)"
done
start=$(date +%s%N); out=$(echo "0 100000" | java -cp boj1697 Main); end=$(date +%s%N)
echo "boj1697 0 100000: output=$out  time=$(( (end-start)/1000000 )) ms"
start=$(date +%s%N); out=$(echo "0 100000" | java -cp boj13549 Main); end=$(date +%s%N)
echo "boj13549 0 100000: output=$out  time=$(( (end-start)/1000000 )) ms"
