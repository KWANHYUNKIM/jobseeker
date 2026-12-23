#!/usr/bin/env bash
# 한 판(학습 → 평가 → 비교)을 사람 없이 끝까지 돈다. Git Bash 에서:
#   bash backend/llm_train/round.sh <판 이름> <기준 실행 결과.json> [바탕 모델 폴더 이름, 기본 Qwen3-4B]
# 학습하는 동안에는 우리 쪽 생성 작업을 멈춰 GPU 를 비운다(운영 서비스는 건드리지 않는다).
set -euo pipefail
ROUND="$1"; BASE_RUN="$2"; BASE_MODEL="${3:-Qwen3-4B}"
REPO="C:/Users/farmin/jobseeker"; BE="$REPO/backend"; LT="C:/Users/farmin/llm-train"
PY="$BE/.venv/Scripts/python.exe"; VPY="$LT/.venv/Scripts/python.exe"
OUT="$LT/rounds/$ROUND"; mkdir -p "$OUT"
log() { printf '[round %s] %s %s\n' "$ROUND" "$(date +%H:%M:%S)" "$*" | tee -a "$OUT/round.log"; }

cd "$BE"
log "2단계: 두 번째 선생님 확인"
PYTHONIOENCODING=utf-8 "$PY" -m llm_train.make_sft --second >> "$OUT/round.log" 2>&1
log "학습 예제 $(wc -l < var/llm_train/sft.jsonl)개"

log "GPU 비우기: 우리가 올린 모델 내리기"
for m in qwen3:14b qwen2.5:14b bge-m3:latest; do ollama stop "$m" >/dev/null 2>&1 || true; done

log "학습"
HF_HUB_DISABLE_SYMLINKS_WARNING=1 "$VPY" llm_train/train.py --base "$LT/base/$BASE_MODEL" \
  --data "$BE/var/llm_train/sft.jsonl" --out "$OUT/adapter" --max-len 3072 >> "$OUT/train.log" 2>&1

log "Ollama 등록"
PYTHONIOENCODING=utf-8 "$VPY" llm_train/export.py --adapter "$OUT/adapter" --base "$LT/base/$BASE_MODEL" \
  --llama "$LT/llama.cpp" --bin "$LT/llama-bin" --name "jobseeker-review:$ROUND" >> "$OUT/round.log" 2>&1

log "평가"
PYTHONIOENCODING=utf-8 "$PY" -m llm_train.evaluate run --model "jobseeker-review:$ROUND" --set eval > "$OUT/eval.log" 2>&1
CAND_RUN=$(grep -o '\[eval\] .*\.json' "$OUT/eval.log" | tail -1 | cut -d' ' -f2)
log "비교"
PYTHONIOENCODING=utf-8 "$PY" -m llm_train.evaluate compare "$BASE_RUN" "$CAND_RUN" > "$OUT/compare.md" 2>&1
PYTHONIOENCODING=utf-8 "$PY" -m llm_train.evaluate pairs "$BASE_RUN" "$CAND_RUN" >> "$OUT/round.log" 2>&1
PYTHONIOENCODING=utf-8 "$PY" -m llm_train.evaluate history > /dev/null 2>&1 || true
log "ROUND_DONE $CAND_RUN"
