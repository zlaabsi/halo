# SPDX-License-Identifier: Apache-2.0
"""Submit a self-contained vLLM evaluation job (PQC Frontier + general anti-regression) on Hugging Face Jobs (1x H200).

Uses an inline xz+base64 code bundle (~160 KB) + pinned upstream ACVP/CCTV vector fetch + SHA-256 verification so
the job runs without requiring HF private storage quota. Full results are emitted with structured markers to job logs.
"""

from __future__ import annotations

import argparse
import base64
import io
import os
import shlex
import tarfile
from pathlib import Path

from huggingface_hub import Volume, run_job

EXPECTED_TEST_SHA256 = "e66857d73f44e60e9afa490b71cdc786aa757148655bc7dbfa8f47ed97831167"

BUNDLE_PATHS = [
    "pqc/__init__.py",
    "pqc/pqc_lab",
    "pqc/pqc_verify",
    "pqc/pqc_env",
    "pqc/pqc_tasks",
    "pqc/eval",
    "pqc/sources",
    "jinja-templates/gemma4/gemma4-chat.jinja",
    "jinja-templates/gemma4/gemma4-reasoning-effort.jinja",
]


def make_code_bundle_b64(repo_root: Path) -> str:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:xz") as tar:
        for rel in BUNDLE_PATHS:
            full = repo_root / rel
            if full.exists():
                tar.add(full, arcname=rel, filter=lambda ti: None if "__pycache__" in ti.name else ti)
    return base64.b64encode(buf.getvalue()).decode("ascii")


def build_remote_script(
    b64_bundle: str,
    model: str,
    run_name: str,
    seeds: list[int],
    split: str,
    fresh_seed: int,
    workers: int,
    limit: int,
    temperature: float,
    max_tokens: int,
    chat_template_rel: str,
    run_general: bool,
    probe_only: bool = False,
) -> str:
    seed_list = " ".join(str(s) for s in seeds)
    limit_flag = f"--limit {limit}" if limit > 0 else ""
    if split == "test":
        gen_cmd = (
            "PYTHONPATH=/work python3 -m pqc.pqc_tasks.generate --split test --n 240 --gen_seed 101 "
            "--skip-validate --out /work/pqc/data/test.jsonl\n"
            f'echo "{EXPECTED_TEST_SHA256}  /work/pqc/data/test.jsonl" | sha256sum -c -\n'
            'TASKS_FILE="/work/pqc/data/test.jsonl"'
        )
    elif split == "val":
        gen_cmd = (
            "PYTHONPATH=/work python3 -m pqc.pqc_tasks.generate --split val --n 240 --gen_seed 77 "
            "--skip-validate --out /work/pqc/data/val.jsonl\n"
            'TASKS_FILE="/work/pqc/data/val.jsonl"'
        )
    else:
        gen_cmd = (
            f"PYTHONPATH=/work python3 -m pqc.pqc_tasks.generate --split fresh --n 240 --gen_seed {fresh_seed} "
            f"--skip-validate --out /work/pqc/data/fresh_{fresh_seed}.jsonl\n"
            f'TASKS_FILE="/work/pqc/data/fresh_{fresh_seed}.jsonl"'
        )

    bootstrap = f"""set -euo pipefail
mkdir -p /work/pqc/data /tmp/eval_out
python3 - <<'PY_BOOT'
import base64, io, tarfile, urllib.request
from pathlib import Path

b64 = '''{b64_bundle}'''
with tarfile.open(fileobj=io.BytesIO(base64.b64decode(b64)), mode='r:xz') as tf:
    tf.extractall('/work')

acvp_sha = 'c719d09ba78c58c8a2083f0967c23fafb2e088bc'
cctv_sha = 'b88c4b206254ac543df240097e0f1fcc6a664821'
downloads = []
for grp in ('ML-KEM-keyGen-FIPS203', 'ML-KEM-encapDecap-FIPS203'):
    for f in ('prompt.json', 'expectedResults.json'):
        downloads.append((
            f'https://raw.githubusercontent.com/usnistgov/ACVP-Server/{{acvp_sha}}/gen-val/json-files/{{grp}}/{{f}}',
            Path(f'/work/pqc/third_party/acvp/{{grp}}/{{f}}'),
        ))
for sub in ('intermediate', 'strcmp', 'unluckysample'):
    for ps in ('ML-KEM-512', 'ML-KEM-768', 'ML-KEM-1024'):
        downloads.append((
            f'https://raw.githubusercontent.com/C2SP/CCTV/{{cctv_sha}}/ML-KEM/{{sub}}/{{ps}}.txt',
            Path(f'/work/pqc/third_party/cctv/ML-KEM/{{sub}}/{{ps}}.txt'),
        ))
for ps in ('ML-KEM-512', 'ML-KEM-768', 'ML-KEM-1024'):
    downloads.append((
        f'https://raw.githubusercontent.com/C2SP/CCTV/{{cctv_sha}}/ML-KEM/modulus/{{ps}}.txt.gz',
        Path(f'/work/pqc/third_party/cctv/ML-KEM/modulus/{{ps}}.txt.gz'),
    ))
for url, dst in downloads:
    dst.parent.mkdir(parents=True, exist_ok=True)
    urllib.request.urlretrieve(url, dst)
print(f'Bootstrapped /work + {{len(downloads)}} pinned ACVP/CCTV files OK')
PY_BOOT

{gen_cmd}
chmod 700 /work/pqc/data /tmp/eval_out
mkdir -p "/outputs/evals/{run_name}" 2>/dev/null || true
"""
    if probe_only:
        return bootstrap + '\necho "PROBE_BUNDLE_SHA256_OK"\n'

    general_block = (
        f"""
echo "=== Running real general capability benchmark (150 MMLU-Pro + 150 MATH-500 + 100 IFEval, T=0) ==="
python3 -c "import datasets" 2>/dev/null || pip install -q datasets
PYTHONPATH=/work python3 -m pqc.eval.run_general_bench \\
  --model "$MODEL" --base_url http://127.0.0.1:8000/v1 --seed 2026 --workers {workers} \\
  --out "/tmp/eval_out/general_bench.json"
if [ -d /outputs ]; then
  mkdir -p "/outputs/evals/{run_name}"
  cp "/tmp/eval_out/general_bench.json" "/outputs/evals/{run_name}/general_bench.json"
fi
echo "===PQC_RESULT_BEGIN:general_bench==="
python3 -c "import json; d=json.load(open('/tmp/eval_out/general_bench.json')); print(json.dumps(d['summary']))"
echo "===PQC_RESULT_END:general_bench==="
"""
        if run_general
        else ""
    )

    return bootstrap + f"""
MODEL={shlex.quote(model)}
echo "=== Starting vLLM for $MODEL ({run_name}) ==="
vllm serve "$MODEL" \\
  --host 127.0.0.1 \\
  --port 8000 \\
  --dtype auto \\
  --moe-backend triton \\
  --enable-auto-tool-choice \\
  --tool-call-parser gemma4 \\
  --reasoning-parser gemma4 \\
  --chat-template /work/{shlex.quote(chat_template_rel)} \\
  --max-model-len 32768 \\
  --gpu-memory-utilization 0.90 \\
  --enable-prefix-caching \\
  > /tmp/eval_out/vllm.log 2>&1 &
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
    tail -n 120 /tmp/eval_out/vllm.log >&2 || true
    exit 1
  fi
  sleep 2
done
if [ "$READY" -ne 1 ]; then
  echo "ERROR: vLLM readiness timeout" >&2
  tail -n 120 /tmp/eval_out/vllm.log >&2 || true
  exit 1
fi

for SEED in {seed_list}; do
  echo "=== Running PQC eval split={split} seed=$SEED ==="
  PYTHONPATH=/work python3 -m pqc.eval.run_eval \\
    --tasks "$TASKS_FILE" \\
    --model "$MODEL" \\
    --base_url http://127.0.0.1:8000/v1 \\
    --seed "$SEED" \\
    --temperature {temperature} \\
    --max_tokens {max_tokens} \\
    --workers {workers} \\
    {limit_flag} \\
    --out "/tmp/eval_out/pqc_{split}_seed${{SEED}}.json"
  if [ -d /outputs ]; then
    mkdir -p "/outputs/evals/{run_name}"
    cp "/tmp/eval_out/pqc_{split}_seed${{SEED}}.json" "/outputs/evals/{run_name}/pqc_{split}_seed${{SEED}}.json"
  fi
  echo "===PQC_RESULT_BEGIN:pqc_{split}_seed${{SEED}}==="
  python3 -c "import json; d=json.load(open('/tmp/eval_out/pqc_{split}_seed${{SEED}}.json')); print(json.dumps(d['summary']))"
  echo "===PQC_RESULT_END:pqc_{split}_seed${{SEED}}==="
done
{general_block}
echo "=== ALL EVALS COMPLETE ==="
"""


def main() -> None:
    p = argparse.ArgumentParser(description="Submit PQC eval job to Hugging Face Jobs (no private storage needed).")
    p.add_argument("--model", required=True)
    p.add_argument("--run-name", required=True)
    p.add_argument("--seeds", default="1,2,3")
    p.add_argument("--split", default="test", choices=["test", "val", "fresh"])
    p.add_argument("--fresh-seed", type=int, default=1001)
    p.add_argument("--chat-template", default="jinja-templates/gemma4/gemma4-chat.jinja")
    p.add_argument("--flavor", default="h200")
    p.add_argument("--timeout", default="2h")
    p.add_argument("--workers", type=int, default=24)
    p.add_argument("--limit", type=int, default=0)
    p.add_argument("--temperature", type=float, default=1.0)
    p.add_argument("--max-tokens", type=int, default=4096)
    p.add_argument("--image", default="public.ecr.aws/whitecircle/halo:vllm-0.32.0-1.3.0")
    p.add_argument("--bucket", default="zlaabsi/halo-runs", help="HF bucket to mount at /outputs for saving full per-item eval trajectories")
    p.add_argument("--no-general", action="store_true")
    p.add_argument("--probe-only", action="store_true")
    args = p.parse_args()

    token = os.environ.get("HF_TOKEN")
    if not token:
        raise SystemExit("HF_TOKEN must be exported in environment.")

    repo_root = Path(__file__).resolve().parents[2]
    b64 = make_code_bundle_b64(repo_root)
    print(f"Code bundle base64 size: {len(b64)} bytes")

    seeds = [int(s.strip()) for s in args.seeds.split(",") if s.strip()]
    script = build_remote_script(
        b64_bundle=b64,
        model=args.model,
        run_name=args.run_name,
        seeds=seeds,
        split=args.split,
        fresh_seed=args.fresh_seed,
        workers=args.workers,
        limit=args.limit,
        temperature=args.temperature,
        max_tokens=args.max_tokens,
        chat_template_rel=args.chat_template,
        run_general=not args.no_general,
        probe_only=args.probe_only,
    )

    volumes = [Volume(type="bucket", source=args.bucket, mount_path="/outputs")] if args.bucket else None
    job = run_job(
        image="python:3.12-slim" if args.probe_only else args.image,
        command=["bash", "-lc", script],
        flavor="cpu-basic" if args.probe_only else args.flavor,
        timeout="3m" if args.probe_only else args.timeout,
        env={"HF_HOME": "/tmp/hf"},
        secrets={"HF_TOKEN": token},
        volumes=volumes,
        token=token,
    )
    print(f"Submitted HF Job: {job.id} ({job.url})")


if __name__ == "__main__":
    main()
