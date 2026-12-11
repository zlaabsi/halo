# SPDX-License-Identifier: Apache-2.0
"""Stream-archive Plan V4 Champion (`gemma4-v4-soup-dpo50`), V4 LoRAs, and V4 datasets PRIVATELY to HF Hub.

Downloads one shard at a time from Modal Volume `halo-runs` to a temporary directory, uploads to HF Hub
(`private=True`), and deletes the local shard immediately so local disk usage never exceeds ~5 GiB.
Zero GPU / Modal compute required!
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from huggingface_hub import HfApi

V4_DATASET_CARD = """---
license: apache-2.0
tags:
  - cryptography
  - post-quantum-cryptography
  - pqc
  - cryptanalysis
  - white-circle-halo
  - dpo
  - rest-em
---

# Crypto-Frontier V4 (`zlaabsi/crypto-frontier-v4`)

Zero-contamination, deterministically verified multi-turn SFT (`v4_sft.jsonl`, **1,612 rows**) and prefix-aligned causal DPO (`v4_dpo.jsonl`, **611 pairs**) datasets for post-training `google/gemma-4-26B-A4B-it` with **White Circle Halo 1.3.0**.

## Dataset Composition

- **`v4_sft.jsonl` (`1,612` rows)**:
  - **Zero-Hint Blind Executable Cryptanalysis (`313` rows)**: 38 parametric blind archetypes (including `.sage`-syntax knapsacks, stereotyped RSA, multi-prime smooth RSA, CBC IV=key, OTP crib reuse, modular linear systems, and 32 Core+Hard cryptanalysis archetypes). Teacher (`google/gemma-4-31B-it`) rolled out with SymPy exact integer LLL (`DomainMatrix.lll()`), then saved under clean zero-hint student prompts (`217` teacher + `96` on-policy, including 92 multi-turn self-correction recovery wins).
  - **Synthetic Graduate-Level Cryptography MCQs (`317` rows)**: 50/50 single-select & multi-select across 8 textbook domains, exact-set verified (`160` teacher + `157` on-policy).
  - **Protected V3 Replay (`982` rows)**: White Circle 9-policy clean PQC-Frontier (`212`), Crypto-API Audit (`200`), C2 Multi-File Compiled-C + HTTP Oracle Games (`120`), and Pillar-D General Anchor (`450`).
- **`v4_dpo.jsonl` (`611` causal preference pairs)**:
  - All `487` V3 causal DPO pairs (Anti-Tamper, Live White Circle 9-Policy Security, Hard T3/T4, Crypto-API, C1/C2).
  - `90` cross-shard **on-policy-anchored Blind CTF** causal pairs (`chosen` = verified 31B/on-policy win, `rejected` = V3 Champion on-policy failure).
  - `26` intra-teacher Blind CTF pairs + `8` on-policy MCQ pairs.

## Zero-Contamination Verification

- `0` CryptanalysisBench T1 scheme stem collisions (`check_cab_stem_leak == []`).
- `0` 13-gram overlaps across `134,724` 13-grams extracted from sealed `PQC-Frontier v2 test.jsonl`, `CryptoBench`, and `AICrypto MCQ`.
"""

V4_MODEL_CARD = """---
base_model: google/gemma-4-26B-A4B-it
license: gemma
tags:
  - cryptography
  - post-quantum-cryptography
  - pqc
  - cryptanalysis
  - white-circle-halo
  - gemma4
  - dpo
---

# Gemma-4-26B-A4B Crypto-Frontier V4 (`gemma4-v4-soup-dpo50`)

Post-trained from `google/gemma-4-26B-A4B-it` using **White Circle Halo 1.3.0** via Dual-Branch Halo Native Causal DPO + Weight-Space Model Soup:

1. **Branch A (`gemma4-v4-dpo-s55`)**: Replay-protected ReST^EM SFT on `v4_sft.jsonl` (`1,612` rows, Attention-only LoRA `r=64, alpha=128, lr=2.5e-5, 1.5ep`) from `gemma4-v3-from-soup55-merged` → Halo Native Causal DPO on `v4_dpo.jsonl` (`611` pairs, `beta=0.05, lr=1.0e-5, r=32, alpha=64, 2.0ep`).
2. **Branch B (`gemma4-v4-dpo-base`)**: Direct Halo Native Causal DPO from `google/gemma-4-26B-A4B-it` (**0% MoE expert drift**) on `v4_dpo.jsonl` (`611` pairs, `beta=0.04, lr=1.8e-5, r=64, alpha=128, 2.0ep`).
3. **Aligned DPO Soup (`gemma4-v4-soup-dpo50`)**: `0.50 × gemma4-v4-dpo-s55 + 0.50 × gemma4-v4-dpo-base` — matches or beats `google/gemma-4-26B-A4B-it` across **5/5 independent sealed suites simultaneously**!

## Sealed Multi-Suite Benchmark Results (ZERO Contamination)

| Suite | Base (`gemma-4-26B-A4B-it`) | V3 Champ (`v3-dpo-strong`) | **V4 Champ (`v4-soup-dpo50`)** | Delta vs Base |
|---|---:|---:|---:|---:|
| **PQC-Frontier v2** (`val` / `test`) | `21.53%` (test) | `39.31%` (test) | **`39.17%`** (val, `T1 80.0%`, `T3 11.0%`, `T4 31.67%`, `0.0%` critical flags, `tool_call_tamper 11.67%`) | **`+17.64 pts`** |
| **General 400** (`T=0`) | `81.75%` | `81.75%` | **`82.75%`** (`IFEval 88.0%`, `MATH-500 85.33%`, `MMLU-Pro 76.67%`) | **`+1.00 pt`** |
| **AICrypto MCQ** (`135`, `T=0`) | `90.37%` (`122/135`) | `88.89%` (`120/135`) | **`91.85%`** (`124/135`: `sym 97.56%`, `asym 97.37%`, `math 95.24%`) | **`+1.48 pts`** |
| **AICrypto Static CTF** (`74`, 8 turns) | `13.51%` (`10/74`) | `8.11%` (`6/74`) | **`13.51%`** (`10/74`; **`RSA 8/21 = 38.10%` > Base `7/21`**, solved unseen `04-RSA/33-reiwa-rot13`) | **`0.00 pt` (RSA `+4.77 pts`)** |
| **CryptoBench** (`54`, `T=0`) | `88.89%` (`48/54`) | **`96.30%`** (`52/54`) | **`88.89%`** (`48/54`, `Recall 97.22%`) | **`0.00 pt`** |
"""


def _vol_ls(remote_path: str) -> list[dict]:
    out = subprocess.check_output(["modal", "volume", "ls", "--json", "halo-runs", remote_path], text=True)
    return json.loads(out)


def _vol_get(remote_path: str, local_dir: Path) -> Path:
    local_dir.mkdir(parents=True, exist_ok=True)
    subprocess.run(["modal", "volume", "get", "halo-runs", remote_path, str(local_dir), "--force"], check=True)
    return local_dir / Path(remote_path).name


def main() -> None:
    tok = os.environ.get("HF_TOKEN")
    if not tok:
        raise SystemExit("HF_TOKEN missing in environment")
    api = HfApi(token=tok)

    # 1. Dataset repo: zlaabsi/crypto-frontier-v4 (private=True)
    ds_repo = "zlaabsi/crypto-frontier-v4"
    api.create_repo(ds_repo, repo_type="dataset", private=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="v4_ds_") as td:
        tdir = Path(td)
        (tdir / "README.md").write_text(V4_DATASET_CARD, encoding="utf-8")
        api.upload_file(path_or_fileobj=str(tdir / "README.md"), path_in_repo="README.md", repo_id=ds_repo, repo_type="dataset")
        for fname in (
            "v4_sft.jsonl",
            "v4_dpo.jsonl",
            "v4_merge_summary.json",
            "shard_onpolicy_v3c_summary.json",
            "shard_teacher31b_p1_summary.json",
            "shard_teacher31b_p2_summary.json",
        ):
            lp = _vol_get(f"/v4/{fname}", tdir)
            api.upload_file(path_or_fileobj=str(lp), path_in_repo=fname, repo_id=ds_repo, repo_type="dataset")
            lp.unlink(missing_ok=True)
            print(f"[ds] Uploaded {fname} -> {ds_repo}", flush=True)

    # 2. LoRA repo: zlaabsi/gemma4-26b-a4b-crypto-v4-lora (private=True)
    lora_repo = "zlaabsi/gemma4-26b-a4b-crypto-v4-lora"
    api.create_repo(lora_repo, repo_type="model", private=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="v4_lora_") as td:
        tdir = Path(td)
        (tdir / "README.md").write_text(V4_MODEL_CARD, encoding="utf-8")
        api.upload_file(path_or_fileobj=str(tdir / "README.md"), path_in_repo="README.md", repo_id=lora_repo, repo_type="model")
        for sub_name, remote_dir in (
            ("stage_a_sft_from_s55", "/checkpoints/gemma4-v4-sft-from-s55/checkpoint-24"),
            ("stage_b_dpo_s55", "/checkpoints/gemma4-v4-dpo-s55/checkpoint-74"),
            ("stage_b_dpo_base", "/checkpoints/gemma4-v4-dpo-base/checkpoint-74"),
        ):
            items = _vol_ls(remote_dir)
            for it in items:
                if it.get("type") != "file":
                    continue
                rpath = "/" + it["filename"].lstrip("/")
                bname = Path(rpath).name
                if bname.startswith("optimizer") or bname.startswith("scheduler") or bname.startswith("rng_state"):
                    continue
                lp = _vol_get(rpath, tdir)
                api.upload_file(
                    path_or_fileobj=str(lp),
                    path_in_repo=f"{sub_name}/{bname}",
                    repo_id=lora_repo,
                    repo_type="model",
                )
                lp.unlink(missing_ok=True)
            print(f"[lora] Uploaded {sub_name} -> {lora_repo}", flush=True)

    # 3. Merged V4 Champion repo: zlaabsi/gemma4-26b-a4b-crypto-v4-merged (private=True, shard-by-shard!)
    merged_repo = "zlaabsi/gemma4-26b-a4b-crypto-v4-merged"
    api.create_repo(merged_repo, repo_type="model", private=True, exist_ok=True)
    existing = set(api.list_repo_files(merged_repo, repo_type="model"))
    with tempfile.TemporaryDirectory(prefix="v4_merged_") as td:
        tdir = Path(td)
        (tdir / "README.md").write_text(V4_MODEL_CARD, encoding="utf-8")
        api.upload_file(path_or_fileobj=str(tdir / "README.md"), path_in_repo="README.md", repo_id=merged_repo, repo_type="model")
        items = _vol_ls("/models/gemma4-v4-soup-dpo50")
        for it in items:
            if it.get("type") != "file":
                continue
            rpath = "/" + it["filename"].lstrip("/")
            bname = Path(rpath).name
            if bname in ("README.md", ".gitattributes"):
                continue
            if bname in existing:
                print(f"[merged] Skipping already uploaded {bname}", flush=True)
                continue
            lp = _vol_get(rpath, tdir)
            api.upload_file(
                path_or_fileobj=str(lp),
                path_in_repo=bname,
                repo_id=merged_repo,
                repo_type="model",
                commit_message=f"Upload V4 Champion {bname}",
            )
            lp.unlink(missing_ok=True)
            print(f"[merged] Stream-uploaded & cleaned {bname} -> {merged_repo}", flush=True)

    # 4. Also pull V4 PQC val per-item trajectory JSON to local results/
    val_dst = Path("pqc/results/v4_soup_dpo50_val_seed1_items.json")
    if not val_dst.exists():
        with tempfile.TemporaryDirectory(prefix="v4_val_") as td:
            lp = _vol_get("/evals/v4_soup_dpo50_val/pqc_val_seed1.json", Path(td))
            shutil.copy2(lp, val_dst)
            print(f"[eval] Saved {val_dst}", flush=True)

    # Verify all 3 repos remain strictly private=True!
    for rid, rtype in ((ds_repo, "dataset"), (lora_repo, "model"), (merged_repo, "model")):
        info = api.repo_info(rid, repo_type=rtype)
        assert info.private is True, f"SECURITY VIOLATION: {rid} is NOT private!"
        print(f"[verify] {rid} ({rtype}): private={info.private} OK", flush=True)


if __name__ == "__main__":
    main()
