# SPDX-License-Identifier: Apache-2.0
"""Submit Gemma-4 26B-A4B LoRA SFT + PEFT merge job on Hugging Face Jobs (1x or 2x H200).

Usage:
  uvx --from "huggingface_hub>=1.8.0" python pqc/scripts/hf_jobs_sft.py \
    --dataset zlaabsi/pqc-frontier-sft@train \
    --hub-model-id zlaabsi/gemma4-26b-a4b-pqc-sft-lora \
    --flavor h200x2 --max-steps 5 --dry-run
"""

from __future__ import annotations

import argparse
import os
import shlex
from pathlib import Path

from huggingface_hub import Volume, run_job


def main() -> None:
    p = argparse.ArgumentParser(description="Submit Halo Gemma-4 26B-A4B SFT LoRA job to HF Jobs.")
    p.add_argument("--dataset", default="zlaabsi/pqc-frontier-sft@train")
    p.add_argument("--hub-model-id", default="zlaabsi/gemma4-26b-a4b-pqc-sft-lora")
    p.add_argument("--merged-hub-id", default="zlaabsi/gemma4-26b-a4b-pqc-sft-merged")
    p.add_argument("--bucket", default="zlaabsi/halo-runs")
    p.add_argument("--run-name", default="gemma4-pqc-sft")
    p.add_argument("--flavor", default="h200x2", choices=["h200", "h200x2", "h200x4", "h200x8"])
    p.add_argument("--timeout", default="3h")
    p.add_argument("--epochs", type=float, default=2.0)
    p.add_argument("--max-steps", type=int, default=-1, help="Set e.g. 5 for smoke dry-run.")
    p.add_argument("--lr", type=float, default=1.0e-4)
    p.add_argument("--lora-r", type=int, default=32)
    p.add_argument("--lora-alpha", type=int, default=64)
    p.add_argument("--image", default="public.ecr.aws/whitecircle/halo:hopper-1.3.0")
    p.add_argument("--merge", action="store_true", help="Also merge LoRA adapter after SFT and save to bucket.")
    p.add_argument("--dry-run", action="store_true")
    args = p.parse_args()

    nproc = 1 if args.flavor == "h200" else int(args.flavor.split("x")[1])
    grad_accum = max(1, 16 // nproc)

    cfg_yaml = f"""model_name_or_path: google/gemma-4-26B-A4B-it
moe_balancing: none

dataset:
- {args.dataset}
conversation_field: messages
tools_field: tools
test_size: 0.02

expert_parallel_size: 1
attn_implementation: sdpa
packing: true
max_length: 8192
gradient_checkpointing: true
gradient_checkpointing_kwargs:
  use_reentrant: false

per_device_train_batch_size: 1
per_device_eval_batch_size: 1
gradient_accumulation_steps: {grad_accum}
num_train_epochs: {args.epochs}
{"max_steps: " + str(args.max_steps) if args.max_steps > 0 else ""}

learning_rate: {args.lr}
lr_scheduler_type: cosine
warmup_steps: {2 if args.max_steps > 0 else 8}

use_peft: true
lora_r: {args.lora_r}
lora_alpha: {args.lora_alpha}
lora_target_modules:
- q_proj
- k_proj
- v_proj
- o_proj

save_strategy: steps
save_steps: {5 if args.max_steps > 0 else 24}
eval_strategy: steps
eval_steps: {5 if args.max_steps > 0 else 24}
save_total_limit: 3
save_only_model: true
output_dir: /outputs/checkpoints/{args.run_name}
push_to_hub: true
hub_model_id: {args.hub_model_id}
hub_private_repo: true
seed: 42

logging_steps: 1
logging_first_step: true
report_to: none
remove_unused_columns: false
dataloader_num_workers: 2

chat_template: /outputs/templates/gemma4-chat.jinja
force_chat_template: true
assistant_message_template: "<|turn>model\\n"
pad_token: <pad>
"""

    merge_block = ""
    if args.merge:
        merge_block = f"""
echo "=== Merging PEFT adapter on local NVMe and uploading private merged model ==="
python3 scripts/after_training/merge_peft_adapters.py \\
  --adapter_dir /outputs/checkpoints/{shlex.quote(args.run_name)} \\
  --output_dir /tmp/{shlex.quote(args.run_name)}-merged \\
  --streaming
cp /outputs/templates/gemma4-chat.jinja /tmp/{shlex.quote(args.run_name)}-merged/chat_template.jinja || true
python3 - <<'PY_UP'
import os
from huggingface_hub import HfApi
api = HfApi(token=os.environ["HF_TOKEN"])
repo = {args.merged_hub_id!r}
api.create_repo(repo, repo_type="model", private=True, exist_ok=True)
api.upload_folder(folder_path="/tmp/{args.run_name}-merged", repo_id=repo, repo_type="model")
print("Uploaded merged model to:", repo)
PY_UP
"""

    script = f"""set -euo pipefail
cat <<'YAML_EOF' > /tmp/sft_pqc.yaml
{cfg_yaml}
YAML_EOF

echo "=== Launching Halo SFT ({args.flavor}, nproc={nproc}) ==="
torchrun --nproc_per_node={nproc} scripts/training/sft.py /tmp/sft_pqc.yaml
{merge_block}
echo "=== SFT COMPLETE ==="
"""

    if args.dry_run:
        print("=== DRY RUN CONFIG ===")
        print(cfg_yaml)
        return

    token = os.environ.get("HF_TOKEN")
    if not token:
        raise SystemExit("HF_TOKEN must be exported.")

    job = run_job(
        image=args.image,
        command=["bash", "-lc", script],
        flavor=args.flavor,
        timeout=args.timeout,
        env={
            "PYTORCH_CUDA_ALLOC_CONF": "expandable_segments:True",
            "HF_HOME": "/tmp/hf",
        },
        secrets={"HF_TOKEN": token},
        volumes=[Volume(type="bucket", source=args.bucket, mount_path="/outputs")],
        token=token,
    )
    print(f"Submitted HF SFT Job: {job.id} ({job.url})")


if __name__ == "__main__":
    main()
