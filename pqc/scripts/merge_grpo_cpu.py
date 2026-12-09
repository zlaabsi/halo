# SPDX-License-Identifier: Apache-2.0
"""Streaming-merge a PEFT LoRA checkpoint from HF bucket onto local NVMe using cheap cpu-xl ($0.04) and upload to HF."""

from __future__ import annotations

import argparse
import os
import shlex
from huggingface_hub import Volume, run_job


def main() -> None:
    p = argparse.ArgumentParser(description="Streaming-merge Halo PEFT LoRA checkpoint on HF Jobs cpu-xl.")
    p.add_argument("--adapter-bucket-path", required=True, help="Path inside bucket, e.g. checkpoints/pqc-grpo-main-v2/checkpoint-80")
    p.add_argument("--output-hub-id", required=True, help="Target private HF model repo ID")
    p.add_argument("--bucket", default="zlaabsi/halo-runs")
    p.add_argument("--flavor", default="cpu-xl")
    p.add_argument("--timeout", default="25m")
    args = p.parse_args()

    token = os.environ.get("HF_TOKEN")
    if not token:
        raise SystemExit("HF_TOKEN must be exported.")

    script = f"""set -euo pipefail
mkdir -p /tmp/merged_out
echo "=== Streaming merge /outputs/{args.adapter_bucket_path} -> /tmp/merged_out ==="
python3 scripts/after_training/merge_peft_adapters.py \\
  --adapter_dir /outputs/{shlex.quote(args.adapter_bucket_path)} \\
  --output_dir /tmp/merged_out \\
  --streaming
cp /outputs/templates/gemma4-chat.jinja /tmp/merged_out/chat_template.jinja || true
python3 - <<'PY_UP'
import os
from huggingface_hub import HfApi
api = HfApi(token=os.environ["HF_TOKEN"])
repo = {args.output_hub_id!r}
api.create_repo(repo, repo_type="model", private=True, exist_ok=True)
api.upload_folder(folder_path="/tmp/merged_out", repo_id=repo, repo_type="model")
print("UPLOADED MERGED MODEL:", repo)
PY_UP
echo "=== MERGE COMPLETE ==="
"""
    job = run_job(
        image="public.ecr.aws/whitecircle/halo:hopper-1.3.0",
        command=["bash", "-lc", script],
        flavor=args.flavor,
        timeout=args.timeout,
        env={"HF_HOME": "/tmp/hf"},
        secrets={"HF_TOKEN": token},
        volumes=[Volume(type="bucket", source=args.bucket, mount_path="/outputs")],
        token=token,
    )
    print(f"Submitted CPU streaming merge job: {job.id} ({job.url})")


if __name__ == "__main__":
    main()
