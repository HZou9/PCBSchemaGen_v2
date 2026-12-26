#!/usr/bin/env bash
# Evaluate the base Qwen3-32B model (no fine-tuning) on the 23 ECCE tasks (15 trials, full feedback).
#
# Environment:
#   BASE_MODEL  base model (default: Qwen/Qwen3-32B)
#   TP_SIZE     vLLM tensor parallel size (default: 4)
#   PORT        vLLM port (default: 8000)
#   OUT         results folder (default: ft_results)
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
FRAMEWORK="$HERE/../ecce_framework"
BASE_MODEL="${BASE_MODEL:-Qwen/Qwen3-32B}"
TP_SIZE="${TP_SIZE:-4}"
PORT="${PORT:-8000}"
OUT="$(mkdir -p "${OUT:-ft_results}" && cd "${OUT:-ft_results}" && pwd)"

echo "[1/2] Starting vLLM for $BASE_MODEL on port $PORT"
vllm serve "$BASE_MODEL" \
    --tensor-parallel-size "$TP_SIZE" --host 0.0.0.0 --port "$PORT" \
    --dtype bfloat16 --max-model-len 8192 > "$OUT/vllm_baseline.log" 2>&1 &
VLLM_PID=$!
trap 'kill $VLLM_PID 2>/dev/null || true' EXIT
for _ in $(seq 1 600); do
    curl -sf "http://localhost:$PORT/health" >/dev/null && break
    kill -0 "$VLLM_PID" 2>/dev/null || { echo "vLLM exited, see $OUT/vllm_baseline.log"; exit 1; }
    sleep 1
done

echo "[2/2] Running 23 tasks x 15 trials"
cd "$FRAMEWORK/task"
python run_feedback_trials.py \
    --task-range 1-23 --trials 15 \
    --model "$BASE_MODEL" --feedbacks full --parallel-threads 15 \
    --base-url "http://localhost:$PORT/v1" --api-key EMPTY \
    --results-path "$OUT/baseline_results.md"
echo "Results: $OUT/baseline_results.md"
