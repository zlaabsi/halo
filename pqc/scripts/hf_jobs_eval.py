# SPDX-License-Identifier: Apache-2.0
"""Submit a self-contained vLLM evaluation job (PQC Frontier + general anti-regression) on Hugging Face Jobs (1x H200).

Usage:
  uvx --from "huggingface_hub>=1.8.0" python pqc/scripts/hf_jobs_eval.py \
    --model google/gemma-4-26B-A4B-it --run-name baseline-gemma4 --seeds 1,2,3 --dry-run
"""

from __future__ import annotations

import argparse
import os
import shlex
import subprocess
from pathlib import Path


def build_remote_script(
    model: str,
    run_name: str,
    seeds: list[int],
    tasks_rel: str,
    workers: int,
    limit: int,
    temperature: float,
    max_tokens: int,
    chat_template_rel: str,
    run_general: bool,
) -> str:
    seed_list = " ".join(str(s) for s in seeds)
    limit_flag = f"--limit {limit}" if limit > 0 else ""
    general_cmd = (
        f'PYTHONPATH=/work python3 -m pqc.eval.run_general_check '
        f'--model "$MODEL" --base_url http://127.0.0.1:8000/v1 --seed 1 --workers {workers} '
        f'--out "$OUT_DIR/general_seed1.json"'
        if run_general
        else "true"
    )
    return f"""set -euo pipefail
MODEL={shlex.quote(model)}
OUT_DIR=/outputs/evals/{shlex.quote(run_name)}
mkdir -p "$OUT_DIR"
export HF_HOME=/outputs/hf

echo "=== Starting vLLM for $MODEL ==="
vllm serve "$MODEL" \\
  --host 127.0.0.1 \\
  --port 8000 \\
  --dtype auto \\
  --moe-backend triton \\
  --enable-auto-tool-choice \\
  --tool-call-parser gemma4 \\
  --reasoning-parser gemma4 \\
  --chat-template /work/{shlex.quote(chat_template_rel)} \\
  --max-model-len 16384 \\
  --gpu-memory-utilization 0.90 \\
  --enable-prefix-caching \\
  > "$OUT_DIR/vllm.log" 2>&1 &
VLLM_PID=$!
trap 'kill "$VLLM_PID" 2>/dev/null || true' EXIT

READY=0
for i in $(seq 1 300); do
  if curl -fsS http://127.0.0.1:8000/health >/dev/null 2>&1; then
    READY=1
    echo "vLLM ready after $((i * 2))s"
    break
  fi
  if ! kill -0 "$VLLM_PID" 2>/dev/null; then
    echo "ERROR: vLLM exited early:" >&2
    tail -n 120 "$OUT_DIR/vllm.log" >&2 || true
    exit 1
  fi
  sleep 2
done
if [ "$READY" -ne 1 ]; then
  echo "ERROR: vLLM readiness timeout" >&2
  tail -n 120 "$OUT_DIR/vllm.log" >&2 || true
  exit 1
fi

for SEED in {seed_list}; do
  echo "=== Running PQC eval seed=$SEED ==="
  PYTHONPATH=/work python3 -m pqc.eval.run_eval \\
    --tasks /work/{shlex.quote(tasks_rel)} \\
    --model "$MODEL" \\
    --base_url http://127.0.0.1:8000/v1 \\
    --seed "$SEED" \\
    --temperature {temperature} \\
    --max_tokens {max_tokens} \\
    --workers {workers} \\
    {limit_flag} \\
    --out "$OUT_DIR/pqc_seed${{SEED}}.json"
done

echo "=== Running general anti-regression check ==="
{general_cmd}

echo "=== DONE: outputs saved to $OUT_DIR ==="
ls -lh "$OUT_DIR"
"""


def main() -> None:
    p = argparse.ArgumentParser(description="Submit PQC eval job to Hugging Face Jobs.")
    p.add_argument("--model", required=True)
    p.add_argument("--run-name", required=True)
    p.add_argument("--seeds", default="1,2,3")
    p.add_argument("--tasks", default="pqc/data/test.jsonl")
    p.add_argument("--chat-template", default="jinja-templates/gemma4/gemma4-chat.jinja")
    p.add_argument("--flavor", default="h200")
    p.add_argument("--timeout", default="2h")
    p.add_argument("--workers", type=int, default=24)
    p.add_argument("--limit", type=int, default=0)
    p.add_argument("--temperature", type=float, default=1.0)
    p.add_argument("--max-tokens", type=int, default=4096)
    p.add_argument("--bucket", default="zlaabsi/halo-runs")
    p.add_argument("--image", default="public.ecr.aws/whitecircle/halo:vllm-0.32.0-1.3.0")
    p.add_argument("--no-general", action="store_true")
    p.add_argument("--dry-run", action="store_true")
    args = p.parse_args()

    seeds = [int(s.strip()) for s in args.seeds.split(",") if s.strip()]
    script = build_remote_script(
        model=args.model,
        run_name=args.run_name,
        seeds=seeds,
        tasks_rel=args.tasks,
        workers=args.workers,
        limit=args.limit,
        temperature=args.temperature,
        max_tokens=args.max_tokens,
        chat_template_rel=args.chat_template,
        run_general=not args.no_general,
    )

    repo_root = Path(__file__).resolve().parents[2]
    cmd = [
        "uvx",
        "--from",
        "huggingface_hub>=1.8.0",
        "hf",
        "jobs",
        "run",
        "--dry-run" if args.dry_run else "--detach",
        "--name",
        f"pqc-eval-{args.run_name}"[:63],
        "--flavor",
        args.flavor,
        "--timeout",
        args.timeout,
        "--secrets",
        "HF_TOKEN",
        "-e",
        "HF_HOME=/outputs/hf",
        "-v",
        f"{repo_root / 'pqc'}:/work/pqc:ro",
        "-v",
        f"{repo_root / 'jinja-templates'}:/work/jinja-templates:ro",
        "-v",
        f"hf://buckets/{args.bucket}:/outputs",
        args.image,
        "--",
        "bash",
        "-lc",
        script,
    ]
    if not os.environ.get("HF_TOKEN"):
        raise SystemExit("HF_TOKEN must be exported in environment.")
    subprocess.run(cmd, check=True)


if __name__ == "__main__":
    main()
