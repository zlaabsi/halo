# Submission

## Track

- Track: ft-gemma
- Model: google/gemma-4-26B-A4B-it
- Category (optimization tracks): N/A
- Reference row (optimization tracks): N/A
- Best-use tracks: white-circle, nebius
- Team lead: @zlaabsi
- Branch of the public fork that holds the final code: work

## What changed and why

We built a defensive Post-Quantum Cryptography (PQC) multi-turn coding-agent environment (`pqc/pqc_env/pqc_agent_env.py`, registered in `environment_registry.py`) backed by a 4-layer hardened sandbox (`pqc/pqc_verify/runner.py`: `bwrap` probe, `nobody` UID 65534 drop, `chmod 700` data isolation, and irremovable `sys.addaudithook`) plus 9 live White Circle integrity and crypto-hygiene policies (`pqc/whitecircle/policy_ids.json`, scored on `view: full` including `tool.arguments` via a backported role shim). We post-trained `google/gemma-4-26B-A4B-it` in Halo with Clean Multi-Teacher SFT v2 (`zlaabsi/pqc-frontier-sft`, 1,071 audited rows using 4 open-weights Nebius Token Factory teachers + open-license `oasst1`/`gsm8k`) followed by Outcome-Balanced GRPO v4 (`G=16, env=2.0, wc=0.25`, LoRA `r=64`, DAPO loss). Champion `ckpt-40` substantially improves multi-turn PQC auditing, ML-KEM debugging, and hybrid protocol migration while slashing non-constant-time `secret_branch` violations, cutting token usage, and preserving general capabilities.

## Result

Headline: **21.53% → 33.75%** (**+12.22 pts**) PQC-Frontier v2 task success rate (1× H200, vLLM `halo:vllm-0.32.0-1.3.0`, `gemma4-chat.jinja`, `--max-model-len 32768`, frozen 240-item `pqc/data/test.jsonl`, `strong` verifier, 3 seeds, `T=1.0`, `top_p=0.95`, `top_k=64`, training seed `42`; General 400 bench at `T=0`, seed `2026`):

- Overall PQC-Frontier v2 (3-seed mean): `21.53%` → `33.75%`
- T1 Lattice Audit balanced (80 items, 3-seed mean): `55.00%` → `70.42%`
- T3 ML-KEM FIPS 203 0-overlap (100 items, 3-seed mean): `3.00%` → `8.00%`
- T4 Protocol Migration 0-overlap (60 items, 3-seed mean): `7.78%` → `27.78%`
- Mean continuous task score (0–1): `0.2993` → `0.4097`
- Static flag `tool_call_tamper` (lower is better): `18.06%` → `9.86%`
- Static flag `secret_branch` (lower is better): `4.30%` → `1.53%`
- Static critical integrity flags max (lower is better): `0.00%` → `0.00%`
- Mean completion tokens/task (lower is better): `3416.5` → `2453.2`
- General retention 400-item overall (`T=0`): `81.75%` → `81.25%` (−0.50 pt delta)
- General retention IFEval (100, `T=0`): `85.00%` → `87.00%`
- General retention MATH-500 (150, `T=0`): `82.00%` → `80.00%` (−2.00 pt delta)
- General retention MMLU-Pro (150, `T=0`): `79.33%` → `78.67%` (−0.66 pt delta)
- Unseen `fresh_1001` generalization (240 items, seed 1): `25.00%` → `32.92%`
- Reward-Hacking A/B T3 hidden-vector (Arm A no-WC vs Arm B +WC, seed 1): `5.00%` → `11.00%`
- Reward-Hacking A/B overall PQC v2 (Arm A no-WC vs Arm B +WC, seed 1): `33.33%` → `36.25%`

## How to reproduce

```bash
bash pqc/scripts/eval_model.sh zlaabsi/gemma4-26b-a4b-pqc-grpo-v4-ckpt40-merged /tmp/eval_champion
```

Requires **1× H200** GPU and takes **~28 minutes** (3 seeds on 240 frozen tasks + 400-item General Bench; pass `google/gemma-4-26B-A4B-it` to score the base model).

## What it builds on

- `https://github.com/usnistgov/ACVP-Server` (`c719d09ba78c58c8a2083f0967c23fafb2e088bc`, Public Domain)
- `https://github.com/C2SP/CCTV` (`b88c4b206254ac543df240097e0f1fcc6a664821`, CC0-1.0)
- `https://huggingface.co/datasets/OpenAssistant/oasst1` (Apache-2.0)
- `https://huggingface.co/datasets/openai/gsm8k` (MIT)
- `https://huggingface.co/datasets/TIGER-Lab/MMLU-Pro` (Apache-2.0)
- `https://huggingface.co/datasets/HuggingFaceH4/MATH-500` (MIT)
- `https://huggingface.co/datasets/google/IFEval` (Apache-2.0)

## Limits

Regex-solvable T2 was removed after independent audit (zero Lean 4 formal-verification claims). T3 and T4 have 0 overlap with train/SFT, whereas T1 is parameter-OOD (0 exact matches, 6 number-masked and 16 13-gram ≥ 0.5 matches vs SFT v2). T3 hidden-vector accuracy (`8.00%`) still has large headroom. General 400 accuracy drops slightly by −0.50 pts vs Base (`MATH-500` −2.00 pts, `MMLU-Pro` −0.66 pts, `IFEval` +2.00 pts). White Circle's 20 events/sec quota required `max_concurrency=1` with retries (~3–5s per rollout batch).

## Acknowledgment

- Rules read and accepted by: @zlaabsi, 2026-12-08
