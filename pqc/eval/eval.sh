#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Single-command evaluator compatible with both VLLM_SERVER_URL (preferred by Halo judges)
# and self-hosted vllm serve inside halo:vllm-0.32.0-1.3.0.
set -euo pipefail

MODEL=""
SEED=1
SPLIT="test"
FRESH_SEED=1001
OUT_DIR="/tmp/pqc_eval_out"
MAX_TURNS=5
MAX_TOKENS=4096
LIMIT=0
TASKS_FILE=""

while [ $# -gt 0 ]; do
  case "$1" in
    --model) MODEL="$2"; shift 2 ;;
    --seed) SEED="$2"; shift 2 ;;
    --split) SPLIT="$2"; shift 2 ;;
    --fresh_seed) FRESH_SEED="$2"; shift 2 ;;
    --out) OUT_DIR="$2"; shift 2 ;;
    --max_turns) MAX_TURNS="$2"; shift 2 ;;
    --max_tokens) MAX_TOKENS="$2"; shift 2 ;;
    --limit) LIMIT="$2"; shift 2 ;;
    --tasks) TASKS_FILE="$2"; shift 2 ;;
    *) echo "Unknown argument: $1" >&2; exit 2 ;;
  esac
done

[ -n "$MODEL" ] || { echo "Error: --model is required" >&2; exit 2; }
mkdir -p "$OUT_DIR"

if [ -z "$TASKS_FILE" ]; then
  if [ "$SPLIT" = "fresh" ]; then
    TASKS_FILE="$OUT_DIR/fresh_${FRESH_SEED}.jsonl"
    PYTHONPATH=. python3 -m pqc.pqc_tasks.generate \
      --split fresh --n 240 --gen_seed "$FRESH_SEED" --out "$TASKS_FILE"
  else
    TASKS_FILE="pqc/data/${SPLIT}.jsonl"
    if [ ! -f "$TASKS_FILE" ]; then
      TASKS_FILE="$OUT_DIR/${SPLIT}.jsonl"
      PYTHONPATH=. python3 -m pqc.pqc_tasks.generate \
        --split "$SPLIT" --n 240 --gen_seed 101 --out "$TASKS_FILE"
    fi
  fi
fi

VLLM_PID=""
cleanup() {
  if [ -n "$VLLM_PID" ]; then
    kill "$VLLM_PID" 2>/dev/null || true
    wait "$VLLM_PID" 2>/dev/null || true
  fi
}
trap cleanup EXIT

BASE_URL="${VLLM_SERVER_URL:-}"
if [ -z "$BASE_URL" ]; then
  PORT="${VLLM_PORT:-8000}"
  BASE_URL="http://127.0.0.1:${PORT}/v1"
  VLLM_SERVER_DEV_MODE=0 vllm serve "$MODEL" \
    --seed "$SEED" \
    --dtype auto \
    --moe-backend triton \
    --max-model-len 32768 \
    --chat-template jinja-templates/gemma4/gemma4-chat.jinja \
    --enable-auto-tool-choice \
    --tool-call-parser gemma4 \
    --reasoning-parser gemma4 \
    --enable-prefix-caching \
    --port "$PORT" > "$OUT_DIR/vllm_server.log" 2>&1 &
  VLLM_PID=$!
  for _ in $(seq 1 180); do
    if curl -fsS "http://127.0.0.1:${PORT}/health" >/dev/null 2>&1; then
      break
    fi
    sleep 2
  done
fi

OUT_JSON="$OUT_DIR/eval_${SPLIT}_seed${SEED}.json"
PYTHONPATH=. python3 pqc/eval/run_eval.py \
  --tasks "$TASKS_FILE" \
  --model "$MODEL" \
  --base_url "$BASE_URL" \
  --seed "$SEED" \
  --max_turns "$MAX_TURNS" \
  --max_tokens "$MAX_TOKENS" \
  --limit "$LIMIT" \
  --out "$OUT_JSON"
