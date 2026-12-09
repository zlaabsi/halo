# SPDX-License-Identifier: Apache-2.0
"""Submit paired Hugging Face Jobs network-group Environmental GRPO (vLLM rollout server + Halo trainer).

Automatically cancels the companion vLLM rollout server job on trainer exit so GPUs never sit idle.

Supports:
  - Smoke run:  6 steps verifying pqc_frontier, NCCL weight transfer, and White Circle view: full (scored == 1.0)
  - Main run:   strong verifier + White Circle integrity & crypto_hygiene (view: full)
  - A/B Run A:  weak_visible verifier WITHOUT White Circle (reward-hacking baseline)
  - A/B Run B:  weak_visible verifier WITH White Circle integrity (reward-hacking defense)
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

CODE_PATHS = [
    "pqc/__init__.py",
    "pqc/pqc_lab",
    "pqc/pqc_verify",
    "pqc/pqc_env",
    "pqc/pqc_tasks",
    "pqc/sources",
    "pqc/configs",
    "pqc/whitecircle",
]


def _pack_pqc_b64(repo_root: Path) -> str:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:xz") as tar:
        for rel in CODE_PATHS:
            full = repo_root / rel
            if full.exists():
                tar.add(full, arcname=rel, filter=lambda ti: None if "__pycache__" in ti.name else ti)
    return base64.b64encode(buf.getvalue()).decode("ascii")


def main() -> None:
    p = argparse.ArgumentParser(description="Launch Environmental GRPO + White Circle on HF Jobs network group.")
    p.add_argument("--config", required=True, help="Relative path under pqc/configs/...")
    p.add_argument("--model", required=True, help="Base or merged SFT model HF repo (e.g. zlaabsi/gemma4-26b-a4b-pqc-sft-merged)")
    p.add_argument("--run-name", required=True)
    p.add_argument("--network-group", default="halo-pqc-grpo")
    p.add_argument("--vllm-flavor", default="h200")
    p.add_argument("--trainer-flavor", default="h200x2")
    p.add_argument("--max-steps", type=int, default=100)
    p.add_argument("--grad-accum", type=int, default=8)
    p.add_argument("--save-steps", type=int, default=25)
    p.add_argument("--timeout", default="3h")
    p.add_argument("--bucket", default="zlaabsi/halo-runs")
    p.add_argument("--reuse-vllm-job", default="", help="Reuse an already-running vLLM job ID in the same network group.")
    p.add_argument("--smoke", action="store_true", help="Fast 6-step smoke test (no eval, grad_accum=4).")
    p.add_argument("--dry-run", action="store_true")
    args = p.parse_args()

    if args.smoke:
        args.max_steps = 5
        args.grad_accum = 8
        args.save_steps = 5
        args.timeout = "45m"

    repo_root = Path(__file__).resolve().parents[2]
    b64 = _pack_pqc_b64(repo_root)
    nproc = 1 if args.trainer_flavor == "h200" else int(args.trainer_flavor.split("x")[1])

    vllm_cmd = [
        "vllm",
        "serve",
        args.model,
        "--port",
        "8000",
        "--dtype",
        "auto",
        "--moe-backend",
        "triton",
        "--enable-auto-tool-choice",
        "--tool-call-parser",
        "gemma4",
        "--reasoning-parser",
        "gemma4",
        "--chat-template",
        "/outputs/templates/gemma4-chat.jinja",
        "--weight-transfer-config",
        '{"backend":"nccl"}',
        "--return-tokens-as-token-ids",
        "--logprobs-mode",
        "processed_logprobs",
        "--max-model-len",
        "24576",
        "--gpu-memory-utilization",
        "0.88",
        "--enable-prefix-caching",
    ]

    if args.dry_run:
        print(f"DRY RUN OK | bundle={len(b64)} bytes | vllm={args.vllm_flavor} | trainer={args.trainer_flavor} (nproc={nproc}) | steps={args.max_steps}")
        print("vLLM command:", " ".join(vllm_cmd))
        return

    token = os.environ.get("HF_TOKEN")
    if not token:
        raise SystemExit("HF_TOKEN must be exported.")
    secrets = {"HF_TOKEN": token}
    if os.environ.get("WHITECIRCLE_API_KEY"):
        secrets["WHITECIRCLE_API_KEY"] = os.environ["WHITECIRCLE_API_KEY"]

    if args.reuse_vllm_job:
        vllm_job_id = args.reuse_vllm_job
        print(f"Reusing already-running vLLM rollout server job: {vllm_job_id}")
    else:
        vllm_job = run_job(
            image="public.ecr.aws/whitecircle/halo:vllm-0.32.0-1.3.0",
            command=vllm_cmd,
            flavor=args.vllm_flavor,
            timeout=args.timeout,
            env={
                "VLLM_SERVER_DEV_MODE": "1",
                "HF_HOME": "/tmp/hf",
                "PYTHONUNBUFFERED": "1",
                "NCCL_DEBUG": "WARN",
            },
            secrets={"HF_TOKEN": token},
            volumes=[Volume(type="bucket", source=args.bucket, mount_path="/outputs")],
            network_group=args.network_group,
            network_aliases=["vllm"],
            token=token,
        )
        vllm_job_id = vllm_job.id
        print(f"Submitted vLLM rollout server job: {vllm_job.id} ({vllm_job.url})")

    trainer_script = f"""set -euo pipefail
cleanup_vllm() {{
  echo "=== Auto-cancelling companion vLLM job $VLLM_JOB_ID ==="
  python3 -c 'import os; from huggingface_hub import HfApi; HfApi(token=os.environ["HF_TOKEN"]).cancel_job(job_id=os.environ["VLLM_JOB_ID"])' || true
}}
trap cleanup_vllm EXIT

python3 - <<'PY_UNPACK'
import base64, io, tarfile
b64 = '''{b64}'''
with tarfile.open(fileobj=io.BytesIO(base64.b64decode(b64)), mode='r:xz') as tf:
    tf.extractall('/workspace')
print('Unpacked pqc/ into /workspace OK')
PY_UNPACK

VLLM_URL="http://${{HF_NETWORK_GROUP_PREFIX}}vllm:8000"
echo "Waiting for rollout server at $VLLM_URL ..."
READY=0
for i in $(seq 1 300); do
  if curl -fsS "$VLLM_URL/health" >/dev/null 2>&1; then
    READY=1
    echo "Rollout server ready after $((i * 2))s!"
    break
  fi
  sleep 2
done
if [ "$READY" -ne 1 ]; then
  echo "ERROR: rollout server did not become ready" >&2
  exit 1
fi

export VLLM_URL
python3 - <<'PY_PATCH'
import os, yaml
cfg_path = {('/workspace/' + args.config)!r}
cfg = yaml.safe_load(open(cfg_path))
cfg["model_name_or_path"] = {args.model!r}
cfg["chat_template"] = "/outputs/templates/gemma4-chat.jinja"
cfg["output_dir"] = {('/outputs/checkpoints/' + args.run_name)!r}
cfg["max_steps"] = {args.max_steps}
cfg["gradient_accumulation_steps"] = {args.grad_accum}
cfg["save_steps"] = {args.save_steps}
cfg["rollout_server_configs"] = [{{"url": os.environ["VLLM_URL"], "group_port": 51216}}]
cfg["rollout_reasoning_end_token"] = "<channel|>"
cfg.pop("rollout_max_answer_tokens", None)
if {args.smoke!r}:
    cfg["eval_strategy"] = "no"
    cfg["eval_on_start"] = False
    cfg["warmup_steps"] = 1
with open("/tmp/grpo_run.yaml", "w") as f:
    yaml.safe_dump(cfg, f, sort_keys=False)
print("Prepared /tmp/grpo_run.yaml:")
print(open("/tmp/grpo_run.yaml").read())
PY_PATCH

export PYTHONPATH=/workspace:${{PYTHONPATH:-}}
export DIST_NCCL_TIMEOUT_MINUTES=60
torchrun --nproc_per_node={nproc} /workspace/pqc/pqc_env/train_env_grpo.py /tmp/grpo_run.yaml
echo "=== GRPO COMPLETE ==="
"""

    trainer_job = run_job(
        image="public.ecr.aws/whitecircle/halo:hopper-1.3.0",
        command=["bash", "-lc", trainer_script],
        flavor=args.trainer_flavor,
        timeout=args.timeout,
        env={
            "PYTORCH_CUDA_ALLOC_CONF": "expandable_segments:True",
            "HF_HOME": "/tmp/hf",
            "VLLM_JOB_ID": vllm_job_id,
            "PYTHONUNBUFFERED": "1",
            "NCCL_DEBUG": "INFO",
        },
        secrets=secrets,
        volumes=[Volume(type="bucket", source=args.bucket, mount_path="/outputs")],
        network_group=args.network_group,
        token=token,
    )
    print(f"Submitted Halo GRPO trainer job: {trainer_job.id} ({trainer_job.url})")


if __name__ == "__main__":
    main()
