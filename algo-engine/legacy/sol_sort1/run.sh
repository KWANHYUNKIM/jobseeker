#!/usr/bin/env bash
# 정렬 3편(버블·선택·삽입) 풀이 예제 검사 + 최대 크기 성능 검사
cd "$(dirname "$0")"
pass=0; fail=0
check() { # dir input expected
  local got; got=$(printf '%b' "$2" | java -cp "$1" Main | tr -d '\r')
  local exp; exp=$(printf '%b' "$3")
  if [ "$got" == "$exp" ]; then echo "PASS $1"; pass=$((pass+1)); else echo "FAIL $1"; echo " got: $got"; echo " exp: $exp"; fail=$((fail+1)); fi
}
for d in */; do d=${d%/}; javac -encoding UTF-8 -d "$d" "$d/Main.java" || { echo "COMPILE FAIL $d"; fail=$((fail+1)); }; done

for s in bubble selection insertion; do check ${s}_boj2750 '5\n5\n2\n3\n4\n1\n' '1\n2\n3\n4\n5'; done
for s in bubble selection insertion; do check ${s}_boj11399 '5\n3 1 4 3 2\n' '32'; done
check bubble_boj1517 '3\n3 2 1\n' '3'
check insertion_boj2751 '5\n5\n4\n3\n2\n1\n' '1\n2\n3\n4\n5'
check insertion_boj11650 '5\n3 4\n1 1\n1 -1\n2 2\n3 3\n' '1 -1\n1 1\n2 2\n3 3\n3 4'
check selection_boj1427 '2143\n' '4321'
check selection_boj1427 '999998999\n' '999999998'
check selection_boj1427 '61423\n' '64321'
check selection_boj1427 '500613009\n' '965310000'
for s in bubble selection; do check ${s}_pg42748 '' '[5, 6, 3]'; done

# 1517 추가: 작은 무작위 입력 200개를 진짜 버블 정렬 교환 횟수와 비교
ok=1
for t in $(seq 1 200); do
  inp=$(python -c "import random;n=random.randint(1,8);a=[random.randint(-3,3) for _ in range(n)];print(n);print(*a)")
  exp=$(echo "$inp" | python -c "import sys;d=sys.stdin.read().split();n=int(d[0]);a=list(map(int,d[1:]));c=0
for i in range(n):
  for j in range(n-1-i):
    if a[j]>a[j+1]:a[j],a[j+1]=a[j+1],a[j];c+=1
print(c)")
  got=$(echo "$inp" | java -cp bubble_boj1517 Main | tr -d '\r')
  [ "$got" == "$exp" ] || { ok=0; echo "1517 mismatch: $inp got $got exp $exp"; break; }
done
if [ $ok == 1 ]; then echo "PASS bubble_boj1517 (무작위 200개 = 진짜 버블 교환 수)"; pass=$((pass+1)); else fail=$((fail+1)); fi
echo "== 예제 PASS $pass / FAIL $fail"

# 최대 크기 성능 (입력은 직접 생성)
mkdir -p perf
python -c "
import random
n=500000;print(n);print(*range(n,0,-1))" > perf/1517_rev.txt          # 거꾸로 = 교환 최대
python -c "
import random
n=500000;print(n);print(*[random.randint(-10**9,10**9) for _ in range(n)])" > perf/1517_rand.txt
python -c "
import random
a=random.sample(range(-1000000,1000001),1000000);print(len(a));print('\n'.join(map(str,a)))" > perf/2751.txt
python -c "
import random
s=set()
while len(s)<100000:s.add((random.randint(-100000,100000),random.randint(-100000,100000)))
print(len(s));print('\n'.join(f'{x} {y}' for x,y in s))" > perf/11650.txt
perf() { # dir file
  local t0=$(date +%s%N); local out; out=$(java -cp "$1" Main < "$2" | tail -c 40 | tr '\n' ' '); local t1=$(date +%s%N)
  echo "PERF $1 $(basename $2): $(( (t1-t0)/1000000 )) ms (JVM 시작 포함) … 끝부분: $out"
}
perf bubble_boj1517 perf/1517_rev.txt
perf bubble_boj1517 perf/1517_rand.txt
perf insertion_boj2751 perf/2751.txt
perf insertion_boj11650 perf/11650.txt
