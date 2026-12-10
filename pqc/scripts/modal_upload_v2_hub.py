# SPDX-License-Identifier: Apache-2.0
"""CPU-only Modal uploader: pushes the final V2 Champion (merged + LoRA) and ReST^EM dataset PRIVATELY to HF Hub.

Never flips repos public (private=True always). Read-only on Modal Volume v2 `/mnt/halo`.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import modal

app = modal.App("halo-pqc-v2-hub-upload")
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
def upload_v2_artifacts_private(
    merged_vol_path: str = "/mnt/halo/models/gemma4-v2-restem-r1-merged",
    lora_vol_path: str = "/mnt/halo/checkpoints/gemma4-v2-restem-r1/checkpoint-24",
    restem_r1_path: str = "/mnt/halo/restem_v2/round_1/restem_sft.jsonl",
    restem_r2_path: str = "/mnt/halo/restem_v2/round_2/restem_sft.jsonl",
    repo_merged: str = "zlaabsi/gemma4-26b-a4b-crypto-v2-merged",
    repo_lora: str = "zlaabsi/gemma4-26b-a4b-crypto-v2-lora",
    repo_restem_ds: str = "zlaabsi/crypto-frontier-restem-v2",
) -> dict:
    from huggingface_hub import HfApi

    volume.reload()
    api = HfApi(token=os.environ["HF_TOKEN"])
    uploaded = {}

    if Path(lora_vol_path).exists():
        api.create_repo(repo_lora, repo_type="model", private=True, exist_ok=True)
        api.upload_folder(
            folder_path=lora_vol_path,
            repo_id=repo_lora,
            repo_type="model",
            commit_message="Upload Crypto-V2 Champion Attention LoRA adapter (private)",
        )
        uploaded["lora"] = repo_lora
        print(f"[hub] Uploaded LoRA -> {repo_lora} (private)", flush=True)

    if Path(merged_vol_path).exists():
        api.create_repo(repo_merged, repo_type="model", private=True, exist_ok=True)
        api.upload_folder(
            folder_path=merged_vol_path,
            repo_id=repo_merged,
            repo_type="model",
            commit_message="Upload Crypto-V2 Champion merged bf16 model (private)",
        )
        uploaded["merged"] = repo_merged
        print(f"[hub] Uploaded merged bf16 -> {repo_merged} (private)", flush=True)

    # Also upload the verified on-policy ReST^EM multi-turn dataset (R1 + R2) privately for 100% open-source reproducibility
    api.create_repo(repo_restem_ds, repo_type="dataset", private=True, exist_ok=True)
    for tag, p in (("round_1/restem_sft.jsonl", restem_r1_path), ("round_2/restem_sft.jsonl", restem_r2_path)):
        fp = Path(p)
        if fp.exists():
            api.upload_file(
                path_or_fileobj=str(fp),
                path_in_repo=tag,
                repo_id=repo_restem_ds,
                repo_type="dataset",
                commit_message=f"Upload verified on-policy ReST^EM {tag}",
            )
            summ = fp.parent / "restem_summary.json"
            if summ.exists():
                api.upload_file(
                    path_or_fileobj=str(summ),
                    path_in_repo=tag.replace("restem_sft.jsonl", "restem_summary.json"),
                    repo_id=repo_restem_ds,
                    repo_type="dataset",
                    commit_message=f"Upload ReST^EM summary for {tag}",
                )
    uploaded["restem_dataset"] = repo_restem_ds
    print(f"[hub] Uploaded verified ReST^EM dataset -> {repo_restem_ds} (private)", flush=True)
    return uploaded


@app.local_entrypoint()
def main(
    merged_vol_path: str = "/mnt/halo/models/gemma4-v2-restem-r1-merged",
    lora_vol_path: str = "/mnt/halo/checkpoints/gemma4-v2-restem-r1/checkpoint-24",
    repo_merged: str = "zlaabsi/gemma4-26b-a4b-crypto-v2-merged",
    repo_lora: str = "zlaabsi/gemma4-26b-a4b-crypto-v2-lora",
    repo_restem_ds: str = "zlaabsi/crypto-frontier-restem-v2",
) -> None:
    res = upload_v2_artifacts_private.remote(
        merged_vol_path=merged_vol_path,
        lora_vol_path=lora_vol_path,
        repo_merged=repo_merged,
        repo_lora=repo_lora,
        repo_restem_ds=repo_restem_ds,
    )
    print(json.dumps(res, indent=2))
