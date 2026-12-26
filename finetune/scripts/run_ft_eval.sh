#!/usr/bin/env bash
# Evaluate a fine-tuned Qwen3-32B LoRA adapter on the 23 ECCE tasks (15 trials, full feedback).
#
# Usage: finetune/scripts/run_ft_eval.sh <adapter_dir> [label]
#
# Environment:
#   LLAMAFACTORY_DIR  LLaMA-Factory checkout (default: ~/LLaMA-Factory)
#   BASE_MODEL        base model (default: Qwen/Qwen3-32B)
#   TP_SIZE           vLLM tensor parallel size (default: 4)
#   PORT              vLLM port (default: 8001)
#   OUT               results folder (default: ft_results)
set -euo pipefail

ADAPTER="${1:?usage: run_ft_eval.sh <adapter_dir> [label]}"
LABEL="${2:-qwen3-32b-ft}"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
FRAMEWORK="$HERE/../ecce_framework"
LLAMAFACTORY_DIR="${LLAMAFACTORY_DIR:-$HOME/LLaMA-Factory}"
BASE_MODEL="${BASE_MODEL:-Qwen/Qwen3-32B}"
TP_SIZE="${TP_SIZE:-4}"
PORT="${PORT:-8001}"
OUT="$(mkdir -p "${OUT:-ft_results}" && cd "${OUT:-ft_results}" && pwd)"
ADAPTER="$(cd "$ADAPTER" && pwd)"
MERGED="$OUT/${LABEL}-merged"

echo "[1/3] Merging $ADAPTER into $BASE_MODEL"
MERGE_YAML="$(mktemp --suffix=.yaml)"
cat > "$MERGE_YAML" <<EOF
model_name_or_path: $BASE_MODEL
adapter_name_or_path: $ADAPTER
template: qwen3
finetuning_type: lora
export_dir: $MERGED
export_size: 5
export_device: cuda
export_legacy_format: false
EOF
(cd "$LLAMAFACTORY_DIR" && llamafactory-cli export "$MERGE_YAML")
rm -f "$MERGE_YAML"

echo "[2/3] Starting vLLM on port $PORT"
vllm serve "$MERGED" --served-model-name "$LABEL" \
    --tensor-parallel-size "$TP_SIZE" --host 0.0.0.0 --port "$PORT" \
    --dtype bfloat16 --max-model-len 8192 > "$OUT/vllm_${LABEL}.log" 2>&1 &
VLLM_PID=$!
trap 'kill $VLLM_PID 2>/dev/null || true' EXIT
for _ in $(seq 1 600); do
    curl -sf "http://localhost:$PORT/health" >/dev/null && break
    kill -0 "$VLLM_PID" 2>/dev/null || { echo "vLLM exited, see $OUT/vllm_${LABEL}.log"; exit 1; }
    sleep 1
done

echo "[3/3] Running 23 tasks x 15 trials"
cd "$FRAMEWORK/task"
python run_feedback_trials.py \
    --task-range 1-23 --trials 15 \
    --model "$LABEL" --feedbacks full --parallel-threads 15 \
    --base-url "http://localhost:$PORT/v1" --api-key EMPTY \
    --results-path "$OUT/${LABEL}_results.md"
echo "Results: $OUT/${LABEL}_results.md"
