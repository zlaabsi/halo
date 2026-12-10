# SPDX-License-Identifier: Apache-2.0
"""CPU-only Modal uploader: pushes the final V3 Champion (merged + LoRA) and V3 ReST^EM + DPO datasets PRIVATELY to HF Hub.

Never flips repos public (private=True always). Read-only on Modal Volume v2 `/mnt/halo`.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import modal

app = modal.App("halo-pqc-v3-hub-upload")
upload_image = (
    modal.Image.debian_slim(python_version="3.12")
    .pip_install(f"modal=={modal.__version__}", "huggingface-hub>=0.28.0")
)
volume = modal.Volume.from_name("halo-runs", create_if_missing=True, version=2)


def _secrets() -> list[modal.Secret]:
    tok = os.environ.get("HF_TOKEN")
    if tok:
        return [modal.Secret.from_dict({"HF_TOKEN": tok})]
    return [modal.Secret.from_name("huggingface-secret")]


@app.function(
    image=upload_image,
    cpu=4,
    memory=16384,
    volumes={"/mnt/halo": volume},
    secrets=_secrets(),
    timeout=3600,
)
def upload_v3_artifacts_private(
    merged_vol_path: str = "/mnt/halo/models/gemma4-v3-dpo-strong-merged",
    lora_vol_path: str = "/mnt/halo/checkpoints/gemma4-v3-dpo-strong/checkpoint-60",
    sft_lora_vol_path: str = "/mnt/halo/checkpoints/gemma4-v3-from-soup55/checkpoint-35",
    repo_merged: str = "zlaabsi/gemma4-26b-a4b-crypto-v3-merged",
    repo_lora: str = "zlaabsi/gemma4-26b-a4b-crypto-v3-lora",
    repo_v3_ds: str = "zlaabsi/crypto-frontier-v3",
) -> dict:
    from huggingface_hub import HfApi

    volume.reload()
    api = HfApi(token=os.environ["HF_TOKEN"])
    uploaded: dict[str, str] = {}

    if Path(lora_vol_path).exists():
        api.create_repo(repo_lora, repo_type="model", private=True, exist_ok=True)
        api.upload_folder(
            folder_path=lora_vol_path,
            repo_id=repo_lora,
            repo_type="model",
            commit_message="Upload Crypto-V3 Champion Halo DPO Attention LoRA adapter (private)",
        )
        if Path(sft_lora_vol_path).exists():
            api.upload_folder(
                folder_path=sft_lora_vol_path,
                path_in_repo="stage_a_restem_lora",
                repo_id=repo_lora,
                repo_type="model",
                commit_message="Upload Crypto-V3 Stage-A ReST^EM Attention LoRA adapter (private)",
            )
        uploaded["lora"] = repo_lora
        print(f"[hub] Uploaded V3 LoRA -> {repo_lora} (private)", flush=True)

    if Path(merged_vol_path).exists():
        api.create_repo(repo_merged, repo_type="model", private=True, exist_ok=True)
        api.upload_folder(
            folder_path=merged_vol_path,
            repo_id=repo_merged,
            repo_type="model",
            commit_message="Upload Crypto-V3 Champion merged bf16 model (private)",
        )
        uploaded["merged"] = repo_merged
        print(f"[hub] Uploaded V3 merged bf16 -> {repo_merged} (private)", flush=True)

    api.create_repo(repo_v3_ds, repo_type="dataset", private=True, exist_ok=True)
    v3_root = Path("/mnt/halo/v3")
    files_to_push = [
        ("v3_sft.jsonl", v3_root / "v3_sft.jsonl"),
        ("v3_dpo.jsonl", v3_root / "v3_dpo.jsonl"),
        ("v3_merge_summary.json", v3_root / "v3_merge_summary.json"),
        ("summaries/shard_onpolicy_a_summary.json", v3_root / "shard_onpolicy_a_summary.json"),
        ("summaries/shard_teacher31b_pqc_summary.json", v3_root / "shard_teacher31b_pqc_summary.json"),
        ("summaries/shard_teacher31b_c1_summary.json", v3_root / "shard_teacher31b_c1_summary.json"),
    ]
    for dest, fp in files_to_push:
        if fp.exists():
            api.upload_file(
                path_or_fileobj=str(fp),
                path_in_repo=dest,
                repo_id=repo_v3_ds,
                repo_type="dataset",
                commit_message=f"Upload V3 dataset artifact {dest}",
            )
    uploaded["v3_dataset"] = repo_v3_ds
    print(f"[hub] Uploaded V3 SFT+DPO datasets -> {repo_v3_ds} (private)", flush=True)
    return uploaded


@app.local_entrypoint()
def main() -> None:
    res = upload_v3_artifacts_private.remote()
    print(json.dumps(res, indent=2))
