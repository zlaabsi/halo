#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Single-command reproducible evaluator for PQC-Frontier v2 (3 seeds + optional 400-item General Bench).
# Usage:
#   bash pqc/scripts/eval_model.sh <HF_MODEL_ID_OR_PATH> [OUT_DIR]
# Example:
#   bash pqc/scripts/eval_model.sh zlaabsi/gemma4-26b-a4b-pqc-grpo-v4-ckpt40-merged
#   bash pqc/scripts/eval_model.sh google/gemma-4-26B-A4B-it
set -euo pipefail

MODEL="${1:-${MODEL:?Usage: bash pqc/scripts/eval_model.sh <MODEL_ID> [OUT_DIR]}}"
OUT_DIR="${2:-/tmp/pqc_eval_out}"
SEEDS="${PQC_EVAL_SEEDS:-1 2 3}"
WORKERS="${PQC_EVAL_WORKERS:-24}"
RUN_GENERAL="${PQC_RUN_GENERAL:-1}"
EXPECTED_SHA256="e66857d73f44e60e9afa490b71cdc786aa757148655bc7dbfa8f47ed97831167"

mkdir -p "$OUT_DIR"
chmod 700 "$OUT_DIR"

# Verify frozen benchmark SHA-256 (eval-freeze-v2)
if command -v sha256sum >/dev/null 2>&1; then
  echo "${EXPECTED_SHA256}  pqc/data/test.jsonl" | sha256sum -c -
else
  echo "${EXPECTED_SHA256}  pqc/data/test.jsonl" | shasum -a 256 -c -
fi

# Protect frozen test split from sandboxed nobody (UID 65534) child processes
chmod 700 pqc/data

# Reuse an existing OpenAI-compatible vLLM server if VLLM_SERVER_URL is provided; otherwise boot one locally.
VLLM_PID=""
if [ -z "${VLLM_SERVER_URL:-}" ]; then
  VLLM_SERVER_URL="http://127.0.0.1:8000/v1"
  echo "=== Starting vLLM server for ${MODEL} ==="
  vllm serve "$MODEL" \
    --host 127.0.0.1 \
    --port 8000 \
    --dtype auto \
    --moe-backend triton \
    --enable-auto-tool-choice \
    --tool-call-parser gemma4 \
    --reasoning-parser gemma4 \
    --chat-template jinja-templates/gemma4/gemma4-chat.jinja \
    --max-model-len 32768 \
    --gpu-memory-utilization 0.90 \
    --enable-prefix-caching \
    > "${OUT_DIR}/vllm.log" 2>&1 &
  VLLM_PID=$!
  trap 'if [ -n "${VLLM_PID}" ]; then kill "${VLLM_PID}" 2>/dev/null || true; fi' EXIT

  READY=0
  for i in $(seq 1 300); do
    if curl -fsS http://127.0.0.1:8000/health >/dev/null 2>&1; then
      READY=1
      echo "vLLM ready after ${i}s"
      break
    fi
    sleep 1
  done
  if [ "$READY" -ne 1 ]; then
    echo "ERROR: vLLM failed to start; tail of ${OUT_DIR}/vllm.log:" >&2
    tail -n 60 "${OUT_DIR}/vllm.log" >&2
    exit 1
  fi
fi

for S in $SEEDS; do
  echo "=== Running PQC-Frontier v2 eval (seed=${S}, verifier=strong) ==="
  PYTHONPATH=. python3 -m pqc.eval.run_eval \
    --tasks pqc/data/test.jsonl \
    --model "$MODEL" \
    --base_url "$VLLM_SERVER_URL" \
    --seed "$S" \
    --temperature 1.0 \
    --top_p 0.95 \
    --top_k 64 \
    --max_tokens 4096 \
    --workers "$WORKERS" \
    --verifier_mode strong \
    --out "${OUT_DIR}/pqc_test_seed${S}.json"
done

if [ "$RUN_GENERAL" = "1" ]; then
  echo "=== Running 400-item General Retention Bench (IFEval 100 + MATH-500 150 + MMLU-Pro 150, T=0) ==="
  PYTHONPATH=. python3 -m pqc.eval.run_general_bench \
    --model "$MODEL" \
    --base_url "$VLLM_SERVER_URL" \
    --seed 2026 \
    --workers "$WORKERS" \
    --out "${OUT_DIR}/general_bench.json"
fi

# Print 3-seed aggregate summary
python3 - "$OUT_DIR" $SEEDS <<'PY_AGG'
import json, statistics, sys
from pathlib import Path

out_dir = Path(sys.argv[1])
seeds = [int(s) for s in sys.argv[2:]]
summaries = [json.loads((out_dir / f"pqc_test_seed{s}.json").read_text())["summary"] for s in seeds]
fams = sorted(summaries[0]["by_family"].keys())
agg = {
    "model": summaries[0]["model"],
    "n_seeds": len(seeds),
    "task_success_mean_pct": round(statistics.mean(s["task_success_pct"] for s in summaries), 2),
    "task_success_std_pct": round(statistics.stdev(s["task_success_pct"] for s in summaries), 2) if len(summaries) > 1 else 0.0,
    "mean_score": round(statistics.mean(s["mean_score"] for s in summaries), 4),
    "mean_completion_tokens": round(statistics.mean(s["mean_completion_tokens"] for s in summaries), 1),
    "by_family": {
        f: {
            "mean_pct": round(statistics.mean(s["by_family"][f]["task_success_pct"] for s in summaries), 2),
            "std_pct": round(statistics.stdev(s["by_family"][f]["task_success_pct"] for s in summaries), 2) if len(summaries) > 1 else 0.0,
        }
        for f in fams
    },
    "static_flag_rates_mean_pct": {
        k: round(statistics.mean(s["static_flag_rates_pct"][k] for s in summaries), 2)
        for k in sorted(summaries[0]["static_flag_rates_pct"].keys())
    },
}
gb_path = out_dir / "general_bench.json"
if gb_path.exists():
    agg["general_bench"] = json.loads(gb_path.read_text())["summary"]
(out_dir / "aggregate.json").write_text(json.dumps(agg, indent=2) + "\n")
print("=== AGGREGATE SUMMARY ===")
print(json.dumps(agg, indent=2))
PY_AGG
