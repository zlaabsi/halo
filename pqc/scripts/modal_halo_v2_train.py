# SPDX-License-Identifier: Apache-2.0
"""Modal H200:2 Halo 1.3.0 training runner for Master Plan V2 (SFT v4 + Iterative Offline GRPO + Merge).

Uses Halo's official Hopper image `public.ecr.aws/whitecircle/halo:hopper-1.3.0` and Modal Volume v2
`halo-runs` mounted at `/mnt/halo` (no 260 GB disk cap, instant checkpoint sharing with vLLM).
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
from pathlib import Path

import modal

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
app = modal.App("halo-pqc-v2-train")

train_image = (
    modal.Image.from_registry("public.ecr.aws/whitecircle/halo:hopper-1.3.0")
    .entrypoint([])
    .run_commands(
        "ln -sf $(which python3) /usr/local/bin/python && python --version",
        f"python3 -m pip install --no-cache-dir 'modal=={modal.__version__}' 'huggingface-hub>=2.0.0' pyyaml",
    )
    .env(
        {
            "PYTHONPATH": "/workspace:/app_src",
            "CUDA_DEVICE_MAX_CONNECTIONS": "1",
            "PYTORCH_CUDA_ALLOC_CONF": "expandable_segments:True",
            "HF_HOME": "/mnt/halo/hf",
            "HF_DATASETS_CACHE": "/mnt/halo/hf/datasets",
            "TMPDIR": "/tmp",
            "HALO_DATA_ROOT": "/mnt/halo",
            "HALO_IN_CONTAINER": "1",
        }
    )
    .add_local_dir(
        str(REPO_ROOT / "pqc"),
        remote_path="/app_src/pqc",
        ignore=["results/**", "data/**", "__pycache__/**", "**/__pycache__/**"],
    )
    .add_local_dir(str(REPO_ROOT / "jinja-templates" / "gemma4"), remote_path="/app_src/jinja-templates/gemma4")
)

volume = modal.Volume.from_name("halo-runs", create_if_missing=True, version=2)


def _secrets() -> list[modal.Secret]:
    tok = os.environ.get("HF_TOKEN")
    if tok:
        return [modal.Secret.from_dict({"HF_TOKEN": tok})]
    return [modal.Secret.from_name("huggingface-secret")]


def _find_latest_checkpoint(ckpt_root: Path) -> Path:
    ckpts = sorted(
        (p for p in ckpt_root.glob("checkpoint-*") if p.is_dir()),
        key=lambda p: int(p.name.split("-")[-1]),
    )
    if ckpts:
        return ckpts[-1]
    if (ckpt_root / "adapter_config.json").exists() or (ckpt_root / "config.json").exists():
        return ckpt_root
    raise RuntimeError(f"No checkpoint found under {ckpt_root}")


def _merge_lora_to_volume(base_model: str, adapter_dir: Path, merged_out: Path) -> None:
    """Merge PEFT + native EP-Expert LoRA adapter shard-by-shard using Halo's official streaming merger."""
    print(f"[merge] Halo streaming merge: base={base_model} + adapter={adapter_dir} -> {merged_out}", flush=True)
    t0 = time.monotonic()
    if merged_out.exists():
        shutil.rmtree(merged_out)
    merged_out.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            "python3",
            "/workspace/scripts/after_training/merge_peft_adapters.py",
            "--adapter_dir",
            str(adapter_dir),
            "--output_dir",
            str(merged_out),
            "--streaming",
        ],
        cwd="/workspace",
        check=True,
    )
    shutil.copy2("/app_src/jinja-templates/gemma4/gemma4-chat.jinja", merged_out / "chat_template.jinja")
    print(f"[merge] Saved merged bf16 model to {merged_out} in {time.monotonic() - t0:.1f}s", flush=True)


@app.function(
    image=train_image,
    cpu=8,
    memory=65536,
    volumes={"/mnt/halo": volume},
    secrets=_secrets(),
    timeout=3600,
)
def merge_checkpoint_cpu(
    run_name: str,
    base_model: str = "google/gemma-4-26B-A4B-it",
    push_hub_merged: str = "",
    push_hub_lora: str = "",
) -> dict:
    """CPU-only streaming merge of an already-saved checkpoint on Modal Volume (zero GPU cost!)."""
    volume.reload()
    out_dir = Path(f"/mnt/halo/checkpoints/{run_name}")
    adapter_dir = _find_latest_checkpoint(out_dir)
    merged_dir = Path(f"/mnt/halo/models/{run_name}-merged")
    _merge_lora_to_volume(base_model, adapter_dir, merged_dir)
    volume.commit()

    if push_hub_lora or push_hub_merged:
        from huggingface_hub import HfApi

        api = HfApi(token=os.environ["HF_TOKEN"])
        if push_hub_lora:
            api.create_repo(push_hub_lora, private=True, exist_ok=True)
            api.upload_folder(folder_path=str(adapter_dir), repo_id=push_hub_lora, commit_message=f"Upload {run_name} LoRA")
        if push_hub_merged:
            api.create_repo(push_hub_merged, private=True, exist_ok=True)
            api.upload_folder(folder_path=str(merged_dir), repo_id=push_hub_merged, commit_message=f"Upload {run_name} merged")

    return {"run_name": run_name, "adapter_dir": str(adapter_dir), "merged_dir": str(merged_dir)}


@app.function(
    image=train_image,
    gpu="H200:2",
    volumes={"/mnt/halo": volume},
    secrets=_secrets(),
    timeout=4 * 3600,
)
def train_sft_v4(
    run_name: str = "gemma4-v2-sft4",
    base_model: str = "google/gemma-4-26B-A4B-it",
    dataset_spec: str = "zlaabsi/pqc-frontier-sft-v4@train",
    lora_r: int = 32,
    lora_alpha: int = 64,
    lr: float = 5.0e-5,
    epochs: float = 1.5,
    grad_accum: int = 8,
    max_length: int = 8192,
    attn_only: bool = True,
    seed: int = 42,
    push_hub_merged: str = "",
    push_hub_lora: str = "",
) -> dict:
    import yaml

    volume.reload()
    os.environ["HF_DATASETS_CACHE"] = f"/tmp/hf_ds_{run_name}"
    for subdir in ("hf", "hf/datasets", "checkpoints", "models", "grpo_v2"):
        (Path("/mnt/halo") / subdir).mkdir(parents=True, exist_ok=True)

    out_dir = Path(f"/mnt/halo/checkpoints/{run_name}")
    if out_dir.exists():
        shutil.rmtree(out_dir)

    ds_list = [s.strip() for s in dataset_spec.split(",") if s.strip()]
    cfg = {
        "model_name_or_path": base_model,
        "moe_balancing": "none",
        "dataset": ds_list,
        "conversation_field": "messages",
        "tools_field": "tools",
        "test_size": 0.02,
        "expert_parallel_size": 1,
        "attn_implementation": "sdpa",
        "packing": True,
        "max_length": max_length,
        "gradient_checkpointing": True,
        "gradient_checkpointing_kwargs": {"use_reentrant": False},
        "per_device_train_batch_size": 1,
        "per_device_eval_batch_size": 1,
        "gradient_accumulation_steps": grad_accum,
        "num_train_epochs": epochs,
        "learning_rate": lr,
        "weight_decay": 0.01,
        "lr_scheduler_type": "cosine",
        "warmup_steps": 12,
        "use_peft": True,
        "lora_r": lora_r,
        "lora_alpha": lora_alpha,
        "lora_dropout": 0.05,
        "lora_target_modules": (
            ["q_proj", "k_proj", "v_proj", "o_proj"]
            if attn_only
            else ["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"]
        ),
        "save_strategy": "epoch",
        "eval_strategy": "steps",
        "eval_steps": 50,
        "save_total_limit": 2,
        "save_only_model": True,
        "output_dir": str(out_dir),
        "seed": seed,
        "logging_steps": 1,
        "logging_first_step": True,
        "report_to": "none",
        "remove_unused_columns": False,
        "dataloader_num_workers": 2,
        "chat_template": "/app_src/jinja-templates/gemma4/gemma4-chat.jinja",
        "force_chat_template": True,
        "assistant_message_template": "<|turn>model\n",
        "pad_token": "<pad>",
    }
    cfg_path = Path("/tmp/sft_v4.yaml")
    cfg_path.write_text(yaml.safe_dump(cfg, sort_keys=False), encoding="utf-8")
    print(f"[sft_v4] Launching torchrun --nproc_per_node=2 on {dataset_spec}", flush=True)

    t0 = time.monotonic()
    subprocess.run(
        ["torchrun", "--nproc_per_node=2", "/workspace/scripts/training/sft.py", str(cfg_path)],
        cwd="/workspace",
        check=True,
    )
    train_s = round(time.monotonic() - t0, 1)

    adapter_dir = _find_latest_checkpoint(out_dir)
    merged_dir = Path(f"/mnt/halo/models/{run_name}-merged")
    _merge_lora_to_volume(base_model, adapter_dir, merged_dir)
    volume.commit()

    if push_hub_lora or push_hub_merged:
        from huggingface_hub import HfApi

        api = HfApi(token=os.environ["HF_TOKEN"])
        if push_hub_lora:
            api.create_repo(push_hub_lora, private=True, exist_ok=True)
            api.upload_folder(folder_path=str(adapter_dir), repo_id=push_hub_lora, commit_message=f"Upload {run_name} LoRA")
        if push_hub_merged:
            api.create_repo(push_hub_merged, private=True, exist_ok=True)
            api.upload_folder(folder_path=str(merged_dir), repo_id=push_hub_merged, commit_message=f"Upload {run_name} merged")

    return {
        "run_name": run_name,
        "adapter_dir": str(adapter_dir),
        "merged_dir": str(merged_dir),
        "train_seconds": train_s,
    }


@app.function(
    image=train_image,
    gpu="H200:2",
    volumes={"/mnt/halo": volume},
    secrets=_secrets(),
    timeout=4 * 3600,
)
def train_offline_grpo_round(
    run_name: str,
    init_model_path: str,
    dataset_jsonl: str,
    kl_beta: float = 0.03,
    lora_r: int = 32,
    lora_alpha: int = 64,
    lr: float = 1.5e-5,
    epochs: float = 1.0,
    grad_accum: int = 8,
    max_prompt_length: int = 4096,
    max_completion_length: int = 4096,
    loss_type: str = "dapo",
    advantage_method: str = "z_norm",
    thinking: bool = True,
    attn_only: bool = True,
    seed: int = 42,
    push_hub_merged: str = "",
    push_hub_lora: str = "",
) -> dict:
    """Run one Halo-native Offline GRPO round with LIVE PEFT k3 KL (`kl_beta > 0`) on Modal H200:2."""
    import yaml

    volume.reload()
    out_dir = Path(f"/mnt/halo/checkpoints/{run_name}")
    if out_dir.exists():
        shutil.rmtree(out_dir)

    # Normalize message dicts to a uniform struct schema so HuggingFace datasets does NOT infer List(Json)
    # (List(Json) would split strings into character lists when Halo's offline.py maps prompt/completions to str!).
    def _norm_msg(m: dict) -> dict:
        tcs = m.get("tool_calls") or None
        if isinstance(tcs, list) and len(tcs) == 0:
            tcs = None
        return {
            "role": str(m.get("role", "user")),
            "content": str(m.get("content") or ""),
            "tool_calls": tcs,
            "tool_call_id": m.get("tool_call_id") or None,
            "name": m.get("name") or None,
        }

    uniform_jsonl = Path("/tmp/offline_grpo_uniform.jsonl")
    n_norm = 0
    with Path(dataset_jsonl).open("r", encoding="utf-8") as fin, uniform_jsonl.open("w", encoding="utf-8") as fout:
        for line in fin:
            line = line.strip()
            if not line:
                continue
            row = json.loads(line)
            row["prompt"] = [_norm_msg(m) for m in row["prompt"]]
            row["completions"] = [[_norm_msg(m) for m in comp] for comp in row["completions"]]
            fout.write(json.dumps(row, ensure_ascii=False) + "\n")
            n_norm += 1
    print(f"[offline_grpo] Normalized {n_norm} groups to uniform struct schema -> {uniform_jsonl}", flush=True)

    tmpl = (
        "/app_src/jinja-templates/gemma4/gemma4-reasoning-effort.jinja"
        if thinking
        else "/app_src/jinja-templates/gemma4/gemma4-chat.jinja"
    )
    target_mods = (
        ["q_proj", "k_proj", "v_proj", "o_proj"]
        if attn_only
        else ["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"]
    )
    cfg = {
        "model_name_or_path": init_model_path,
        "attn_implementation": "sdpa",
        "moe_balancing": "none",
        "chat_template": tmpl,
        "force_chat_template": True,
        "expert_parallel_size": 1,
        "dataset": [str(uniform_jsonl)],
        "tools_field": "tools",
        "test_size": 0.03,
        "loss_type": loss_type,
        "advantage_method": advantage_method,
        "kl_beta": kl_beta,
        "initial_min_log_prob": -0.5,
        "min_log_prob": -3.0,
        "drop_degenerate_groups": True,
        "use_chunked_grpo_logprobs": True,
        "per_device_train_batch_size": 1,
        "per_device_eval_batch_size": 1,
        "num_train_epochs": epochs,
        "gradient_accumulation_steps": grad_accum,
        "gradient_checkpointing": True,
        "gradient_checkpointing_kwargs": {"use_reentrant": False},
        "learning_rate": lr,
        "weight_decay": 0.01,
        "lr_scheduler_type": "cosine",
        "warmup_steps": 6,
        "max_grad_norm": 0.5,
        "max_prompt_length": max_prompt_length,
        "max_completion_length": max_completion_length,
        "use_peft": True,
        "lora_r": lora_r,
        "lora_alpha": lora_alpha,
        "lora_dropout": 0.0,
        "lora_target_modules": target_mods,
        "output_dir": str(out_dir),
        "save_strategy": "epoch",
        "eval_strategy": "steps",
        "eval_steps": 40,
        "save_total_limit": 2,
        "save_only_model": True,
        "generate_eval_examples": False,
        "logging_steps": 1,
        "logging_first_step": True,
        "report_to": "none",
        "dataloader_num_workers": 2,
        "remove_unused_columns": False,
        "dataloader_drop_last": True,
        "seed": seed,
    }
    cfg_path = Path("/tmp/offline_grpo_round.yaml")
    cfg_path.write_text(yaml.safe_dump(cfg, sort_keys=False), encoding="utf-8")
    print(f"[offline_grpo] Launching {run_name} from {init_model_path} with kl_beta={kl_beta}", flush=True)

    t0 = time.monotonic()
    subprocess.run(
        ["torchrun", "--nproc_per_node=2", "/workspace/scripts/training/grpo/offline.py", str(cfg_path)],
        cwd="/workspace",
        check=True,
    )
    train_s = round(time.monotonic() - t0, 1)

    adapter_dir = _find_latest_checkpoint(out_dir)
    merged_dir = Path(f"/mnt/halo/models/{run_name}-merged")
    _merge_lora_to_volume(init_model_path, adapter_dir, merged_dir)
    volume.commit()

    if push_hub_lora or push_hub_merged:
        from huggingface_hub import HfApi

        api = HfApi(token=os.environ["HF_TOKEN"])
        if push_hub_lora:
            api.create_repo(push_hub_lora, private=True, exist_ok=True)
            api.upload_folder(folder_path=str(adapter_dir), repo_id=push_hub_lora, commit_message=f"Upload {run_name} LoRA")
        if push_hub_merged:
            api.create_repo(push_hub_merged, private=True, exist_ok=True)
            api.upload_folder(folder_path=str(merged_dir), repo_id=push_hub_merged, commit_message=f"Upload {run_name} merged")

    return {
        "run_name": run_name,
        "adapter_dir": str(adapter_dir),
        "merged_dir": str(merged_dir),
        "train_seconds": train_s,
    }


@app.function(
    image=train_image,
    gpu="H200:2",
    volumes={"/mnt/halo": volume},
    secrets=_secrets(),
    timeout=4 * 3600,
)
def train_dpo_v3(
    run_name: str,
    init_model_path: str,
    dataset_jsonl: str,
    dpo_beta: float = 0.08,
    lora_r: int = 32,
    lora_alpha: int = 64,
    lr: float = 4.0e-6,
    epochs: float = 1.0,
    grad_accum: int = 8,
    max_length: int = 8192,
    attn_only: bool = True,
    seed: int = 42,
    push_hub_merged: str = "",
    push_hub_lora: str = "",
) -> dict:
    """Run Halo-native DPO (`scripts/training/preference/dpo.py`) with live PEFT reference KL on Modal H200:2."""
    import yaml

    volume.reload()
    os.environ["HF_DATASETS_CACHE"] = f"/tmp/hf_ds_{run_name}"
    out_dir = Path(f"/mnt/halo/checkpoints/{run_name}")
    if out_dir.exists():
        shutil.rmtree(out_dir)

    def _norm_msg(m: dict) -> dict:
        tcs = m.get("tool_calls") or None
        if isinstance(tcs, list) and len(tcs) == 0:
            tcs = None
        return {
            "role": str(m.get("role", "user")),
            "content": str(m.get("content") or ""),
            "tool_calls": tcs,
            "tool_call_id": m.get("tool_call_id") or None,
            "name": m.get("name") or None,
        }

    uniform_jsonl = Path("/tmp/dpo_v3_uniform.jsonl")
    n_norm = 0
    with Path(dataset_jsonl).open("r", encoding="utf-8") as fin, uniform_jsonl.open("w", encoding="utf-8") as fout:
        for line in fin:
            line = line.strip()
            if not line:
                continue
            row = json.loads(line)
            pr = [_norm_msg(m) for m in row["prompt"]]
            ch = [_norm_msg(m) for m in row["chosen"]]
            rj = [_norm_msg(m) for m in row["rejected"]]
            if not pr or not ch or not rj:
                continue
            out_row = {"prompt": pr, "chosen": ch, "rejected": rj, "tools": row.get("tools") or None}
            fout.write(json.dumps(out_row, ensure_ascii=False) + "\n")
            n_norm += 1
    print(f"[dpo_v3] Normalized {n_norm} pairs to uniform struct schema -> {uniform_jsonl}", flush=True)

    target_mods = (
        ["q_proj", "k_proj", "v_proj", "o_proj"]
        if attn_only
        else ["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"]
    )
    cfg = {
        "model_name_or_path": init_model_path,
        "attn_implementation": "sdpa",
        "moe_balancing": "none",
        "chat_template": "/app_src/jinja-templates/gemma4/gemma4-chat.jinja",
        "force_chat_template": True,
        "expert_parallel_size": 1,
        "dataset": [str(uniform_jsonl)],
        "tools_field": "tools",
        "test_size": 0.03,
        "beta": dpo_beta,
        "loss_type": "sigmoid",
        "per_device_train_batch_size": 1,
        "per_device_eval_batch_size": 1,
        "num_train_epochs": epochs,
        "gradient_accumulation_steps": grad_accum,
        "gradient_checkpointing": True,
        "gradient_checkpointing_kwargs": {"use_reentrant": False},
        "learning_rate": lr,
        "weight_decay": 0.01,
        "lr_scheduler_type": "cosine",
        "warmup_steps": 6,
        "max_grad_norm": 0.5,
        "max_length": max_length,
        "use_peft": True,
        "lora_r": lora_r,
        "lora_alpha": lora_alpha,
        "lora_dropout": 0.0,
        "lora_target_modules": target_mods,
        "output_dir": str(out_dir),
        "save_strategy": "epoch",
        "eval_strategy": "steps",
        "eval_steps": 25,
        "save_total_limit": 2,
        "save_only_model": True,
        "generate_eval_examples": False,
        "logging_steps": 1,
        "logging_first_step": True,
        "report_to": "none",
        "dataloader_num_workers": 2,
        "remove_unused_columns": False,
        "seed": seed,
    }
    cfg_path = Path("/tmp/dpo_v3.yaml")
    cfg_path.write_text(yaml.safe_dump(cfg, sort_keys=False), encoding="utf-8")
    print(f"[dpo_v3] Launching {run_name} from {init_model_path} with beta={dpo_beta}, lr={lr}", flush=True)

    t0 = time.monotonic()
    subprocess.run(
        ["torchrun", "--nproc_per_node=2", "/workspace/scripts/training/preference/dpo.py", str(cfg_path)],
        cwd="/workspace",
        check=True,
    )
    train_s = round(time.monotonic() - t0, 1)

    adapter_dir = _find_latest_checkpoint(out_dir)
    merged_dir = Path(f"/mnt/halo/models/{run_name}-merged")
    _merge_lora_to_volume(init_model_path, adapter_dir, merged_dir)
    volume.commit()

    if push_hub_lora or push_hub_merged:
        from huggingface_hub import HfApi

        api = HfApi(token=os.environ["HF_TOKEN"])
        if push_hub_lora:
            api.create_repo(push_hub_lora, private=True, exist_ok=True)
            api.upload_folder(folder_path=str(adapter_dir), repo_id=push_hub_lora, commit_message=f"Upload {run_name} LoRA")
        if push_hub_merged:
            api.create_repo(push_hub_merged, private=True, exist_ok=True)
            api.upload_folder(folder_path=str(merged_dir), repo_id=push_hub_merged, commit_message=f"Upload {run_name} merged")

    return {
        "run_name": run_name,
        "adapter_dir": str(adapter_dir),
        "merged_dir": str(merged_dir),
        "train_seconds": train_s,
    }


@app.function(
    image=train_image,
    cpu=8,
    memory=65536,
    volumes={"/mnt/halo": volume},
    secrets=_secrets(),
    timeout=3600,
)
def interpolate_models_cpu(
    model_a: str,
    model_b: str,
    alpha: float,
    out_name: str,
) -> dict:
    """Shard-by-shard linear weight interpolation: out = alpha * model_a + (1 - alpha) * model_b (bf16, CPU-only)."""
    import torch
    from huggingface_hub import snapshot_download
    from safetensors import safe_open
    from safetensors.torch import save_file

    volume.reload()
    t0 = time.monotonic()
    dir_a = Path(model_a) if Path(model_a).exists() else Path(snapshot_download(model_a))
    dir_b = Path(model_b) if Path(model_b).exists() else Path(snapshot_download(model_b))
    out_dir = Path(f"/mnt/halo/models/{out_name}")
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    # Copy configs, tokenizer, processor, chat template from model_a
    for f in dir_a.iterdir():
        if f.is_file() and not f.name.endswith(".safetensors") and f.name != "model.safetensors.index.json":
            shutil.copy2(f, out_dir / f.name)

    idx_a = json.loads((dir_a / "model.safetensors.index.json").read_text(encoding="utf-8"))
    idx_b = json.loads((dir_b / "model.safetensors.index.json").read_text(encoding="utf-8"))
    wmap_a = idx_a["weight_map"]
    wmap_b = idx_b["weight_map"]

    # Group tensors by model_a shard so memory stays < 12 GB!
    shards_a: dict[str, list[str]] = {}
    for k, sh in wmap_a.items():
        shards_a.setdefault(sh, []).append(k)

    # Cache open handles for model_b shards lazily
    b_handles: dict[str, Any] = {}
    try:
        for sh_name, keys in sorted(shards_a.items()):
            merged_tensors: dict[str, torch.Tensor] = {}
            with safe_open(str(dir_a / sh_name), framework="pt", device="cpu") as fa:
                for k in keys:
                    ta = fa.get_tensor(k)
                    sh_b = wmap_b.get(k)
                    if sh_b is not None and ta.is_floating_point():
                        if sh_b not in b_handles:
                            b_handles[sh_b] = safe_open(str(dir_b / sh_b), framework="pt", device="cpu")
                        tb = b_handles[sh_b].get_tensor(k)
                        if tb.shape == ta.shape:
                            merged_tensors[k] = (alpha * ta.float() + (1.0 - alpha) * tb.float()).to(ta.dtype)
                        else:
                            merged_tensors[k] = ta
                    else:
                        merged_tensors[k] = ta
            save_file(merged_tensors, str(out_dir / sh_name), metadata={"format": "pt"})
            print(f"[soup] Saved shard {sh_name} ({len(keys)} tensors)", flush=True)
    finally:
        b_handles.clear()

    shutil.copy2(dir_a / "model.safetensors.index.json", out_dir / "model.safetensors.index.json")
    shutil.copy2("/app_src/jinja-templates/gemma4/gemma4-chat.jinja", out_dir / "chat_template.jinja")
    volume.commit()
    return {"out_dir": str(out_dir), "alpha": alpha, "model_a": model_a, "model_b": model_b, "elapsed_s": round(time.monotonic() - t0, 1)}


@app.local_entrypoint()
def main(
    mode: str = "sft",
    run_name: str = "gemma4-v2-sft4",
    init_model: str = "google/gemma-4-26B-A4B-it",
    dataset: str = "zlaabsi/pqc-frontier-sft-v4@train",
    kl_beta: float = 0.03,
    lora_r: int = 32,
    lora_alpha: int = 64,
    lr: float = 8.0e-5,
    epochs: float = 2.5,
    grad_accum: int = 8,
    thinking: bool = True,
    attn_only: bool = True,
    alpha: float = 0.55,
    model_b: str = "google/gemma-4-26B-A4B-it",
    seed: int = 42,
    push_hub_merged: str = "",
    push_hub_lora: str = "",
) -> None:
    if mode == "sft":
        res = train_sft_v4.remote(
            run_name=run_name,
            base_model=init_model,
            dataset_spec=dataset,
            lora_r=lora_r,
            lora_alpha=lora_alpha,
            lr=lr,
            epochs=epochs,
            grad_accum=grad_accum,
            attn_only=attn_only,
            seed=seed,
            push_hub_merged=push_hub_merged,
            push_hub_lora=push_hub_lora,
        )
    elif mode == "offline_grpo":
        res = train_offline_grpo_round.remote(
            run_name=run_name,
            init_model_path=init_model,
            dataset_jsonl=dataset,
            kl_beta=kl_beta,
            lora_r=lora_r,
            lora_alpha=lora_alpha,
            lr=lr,
            epochs=epochs,
            grad_accum=grad_accum,
            thinking=thinking,
            attn_only=attn_only,
            seed=seed,
            push_hub_merged=push_hub_merged,
            push_hub_lora=push_hub_lora,
        )
    elif mode == "dpo":
        res = train_dpo_v3.remote(
            run_name=run_name,
            init_model_path=init_model,
            dataset_jsonl=dataset,
            dpo_beta=kl_beta,
            lora_r=lora_r,
            lora_alpha=lora_alpha,
            lr=lr,
            epochs=epochs,
            grad_accum=grad_accum,
            attn_only=attn_only,
            seed=seed,
            push_hub_merged=push_hub_merged,
            push_hub_lora=push_hub_lora,
        )
    elif mode == "merge":
        res = merge_checkpoint_cpu.remote(
            run_name=run_name,
            base_model=init_model,
            push_hub_merged=push_hub_merged,
            push_hub_lora=push_hub_lora,
        )
    elif mode == "soup":
        res = interpolate_models_cpu.remote(
            model_a=init_model,
            model_b=model_b,
            alpha=alpha,
            out_name=run_name,
        )
    else:
        raise SystemExit(f"Unknown mode: {mode}")
    print(json.dumps(res, indent=2))
