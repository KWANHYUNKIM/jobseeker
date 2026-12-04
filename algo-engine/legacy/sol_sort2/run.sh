#!/bin/bash
# 모든 예제 PASS/FAIL 확인
cd "$(dirname "$0")"
total=0; pass=0
for d in */; do
  [ "$d" == "perf/" ] && continue
  d=${d%/}
  rm -f $d/*.class
  javac -encoding UTF-8 -d $d $d/*.java || { echo "COMPILE FAIL $d"; continue; }
  if ls $d/ex*.in >/dev/null 2>&1; then
    for f in $d/ex*.in; do
      total=$((total+1)); exp=${f%.in}.out
      got=$(java -cp $d Main < $f | tr -d '\r')
      if [ "$got" == "$(tr -d '\r' < $exp)" ]; then pass=$((pass+1)); echo "PASS $d $(basename $f)"; else echo "FAIL $d $(basename $f)"; echo "$got" | head -5; fi
    done
  else
    total=$((total+1)); out=$(java -cp $d Main | tr -d '\r')
    if echo "$out" | grep -q ALLOK; then pass=$((pass+1)); echo "PASS $d harness"; else echo "FAIL $d harness"; echo "$out"; fi
  fi
done
echo "== $pass / $total PASS"

# 최대 크기 성능 확인 (perf/gen.py 로 입력 생성, perf/expect.py 로 정답 생성)
perf() { # perf <dir> <input> [jvm옵션]
  local d=$1 f=perf/$2; shift 2
  local t0=$(date +%s%N)
  java "$@" -cp $d Main < $f.in | tr -d '\r' > perf/got.txt
  local ms=$(( ($(date +%s%N) - t0) / 1000000 ))
  if cmp -s perf/got.txt $f.out; then r=PASS; else r=FAIL; fi
  echo "PERF $r $d $(basename $f) ${ms}ms"
}
if [ -f perf/2751_random.out ]; then
  for k in 2751_random 2751_sorted; do perf quick_boj2751 $k; perf merge_boj2751 $k; perf counting_boj2751 $k; done
  for k in 11004_random 11004_sorted 11004_same; do perf quick_boj11004 $k; done
  for k in 1517_reversed 1517_random; do perf merge_boj1517 $k; done
  perf counting_boj10989 10989_max -Xmx512m
fi
