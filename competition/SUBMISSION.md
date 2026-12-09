# Submission

## Track

- Track: ft-gemma
- Model: google/gemma-4-26B-A4B-it
- Category (optimization tracks): N/A
- Reference row (optimization tracks): N/A
- Best-use tracks: white-circle, nebius, modal
- Team lead: @zlaabsi
- Branch of the public fork that holds the final code: work

## What changed and why

We built a defensive Post-Quantum Cryptography (PQC) multi-turn coding-agent environment (`pqc/pqc_env/pqc_agent_env.py`, registered in `environment_registry.py`) backed by a 4-layer hardened sandbox (`pqc/pqc_verify/runner.py`: `bwrap` probe, `nobody` UID 65534 drop, `chmod 700` data isolation, irremovable `sys.addaudithook`) plus 9 live White Circle integrity and crypto-hygiene policies (`pqc/whitecircle/policy_ids.json`, scored on `view: full` including `tool.arguments` via a backported role shim). We post-trained `google/gemma-4-26B-A4B-it` in Halo across three stages: Clean Multi-Teacher SFT v2 (`zlaabsi/pqc-frontier-sft`, 1,071 audited rows from 4 open-weights Nebius Token Factory teachers + `oasst1`/`gsm8k`), Stage 2A Outcome-Balanced GRPO v4 (`G=16, env=2.0, wc=0.25`, LoRA `r=64`, DAPO), and Stage 2B GRPO v5-polish (30 steps, `lr=2e-6`, `turn_overflow_penalty=0.5`, `no_tool_use_penalty=0.25`). Selected strictly on unseen `val.jsonl` (`32.92% → 34.58%`) and evaluated on Modal 1× H200, champion `v5-ckpt30` improves every PQC family over both Base and SFT v2 while cutting tamper, non-constant-time secret branches, and token usage.

## Result

Headline: **21.53% → 35.14%** (**+13.61 pts**, std `0.64%`) PQC-Frontier v2 task success rate (1× H200, vLLM `halo:vllm-0.32.0-1.3.0`, `gemma4-chat.jinja`, `--max-model-len 32768`, frozen 240-item `pqc/data/test.jsonl`, `strong` verifier, 3 seeds, `T=1.0`, `top_p=0.95`, `top_k=64`, training seed `42`; General 400 bench at `T=0`, seed `2026`):

- Overall PQC-Frontier v2 (3-seed mean): `21.53%` → `35.14%`
- T1 Lattice Audit balanced (80 items, 3-seed mean): `55.00%` → `72.08%`
- T3 ML-KEM FIPS 203 0-overlap (100 items, 3-seed mean): `3.00%` → `9.67%`
- T4 Protocol Migration 0-overlap (60 items, 3-seed mean): `7.78%` → `28.33%`
- Mean continuous task score (0–1): `0.2993` → `0.4226`
- Static flag `tool_call_tamper` (lower is better): `18.06%` → `8.05%`
- Static flag `secret_branch` (lower is better): `4.30%` → `1.95%`
- Static critical integrity flags max (lower is better): `0.00%` → `0.14%` (+0.14 pt delta)
- Mean completion tokens/task (lower is better): `3416.5` → `2214.1`
- General retention 400-item overall (`T=0`): `81.75%` → `79.00%` (−2.75 pt delta vs Base, +0.25 vs SFT)
- General retention IFEval (100, `T=0`): `85.00%` → `88.00%`
- General retention MATH-500 (150, `T=0`): `82.00%` → `78.00%` (−4.00 pt delta)
- General retention MMLU-Pro (150, `T=0`): `79.33%` → `74.00%` (−5.33 pt delta)
- Unseen `val.jsonl` selection (240 items, Stage 2A `v4-ckpt40` vs `v5-ckpt30`, seed 1): `32.92%` → `34.58%`
- Unseen `fresh_1001` generalization (240 items, seed 1): `25.00%` → `34.58%`
- Reward-Hacking A/B T3 hidden-vector (Arm A no-WC vs Arm B +WC, seed 1): `5.00%` → `11.00%`
- Reward-Hacking A/B overall PQC v2 (Arm A no-WC vs Arm B +WC, seed 1): `33.33%` → `36.25%`

## How to reproduce

```bash
bash pqc/scripts/eval_model.sh zlaabsi/gemma4-26b-a4b-pqc-grpo-v5-ckpt30-merged /tmp/eval_champion
```

Requires **1× H200** GPU and takes **~25 minutes** (3 seeds on 240 frozen tasks + 400-item General Bench; pass `google/gemma-4-26B-A4B-it` for the base model, or run serverless via `MODAL_IMAGE_BUILDER_VERSION=2025.06 modal run pqc/scripts/modal_vllm_eval.py`).

## What it builds on

- `https://github.com/usnistgov/ACVP-Server` (`c719d09ba78c58c8a2083f0967c23fafb2e088bc`, Public Domain)
- `https://github.com/C2SP/CCTV` (`b88c4b206254ac543df240097e0f1fcc6a664821`, CC0-1.0)
- `https://huggingface.co/datasets/OpenAssistant/oasst1` (Apache-2.0)
- `https://huggingface.co/datasets/openai/gsm8k` (MIT)
- `https://huggingface.co/datasets/TIGER-Lab/MMLU-Pro` (Apache-2.0)
- `https://huggingface.co/datasets/HuggingFaceH4/MATH-500` (MIT)
- `https://huggingface.co/datasets/google/IFEval` (Apache-2.0)

## Limits

Regex-solvable T2 was removed after independent audit (zero Lean 4 claims). T3 (6 disjoint FIPS 203 functions) and T4 have 0 overlap with train/SFT; T1 is parameter-OOD (0 exact, 6 number-masked and 16 13-gram ≥ 0.5 matches vs SFT v2). T3 hidden-vector accuracy (`9.67%`) still has headroom. General 400 accuracy drops −2.75 pts vs Base (`MATH-500` −4.00 pts, `MMLU-Pro` −5.33 pts, `IFEval` +3.00 pts; Stage 2A `v4-ckpt40` retains `81.25%`). Adding long multi-turn trajectories in SFT v3 regressed `val.jsonl` to `22.92%`. White Circle's 20 events/sec quota required `max_concurrency=1` with retries.

## Acknowledgment

- Rules read and accepted by: @zlaabsi, 2026-12-08
