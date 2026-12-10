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

We built a complete open-source cryptography & post-quantum security post-training stack inside **White Circle Halo 1.3.0** (`pqc/crypto_v2/`, `pqc/pqc_env/`, `pqc/scripts/`) with zero benchmark contamination (`0` exact matches, `0` 13-gram matches, `0` CryptanalysisBench T1 scheme leaks across all 5 sealed suites) and 4-layer sandbox isolation (`pqc/pqc_verify/runner.py`, in-memory localhost HTTP oracle games with zero secrets on disk). Building on our V1 controlled 45-step White Circle anti-reward-hacking A/B proof (`2.2×` hidden-vector T3 accuracy under White Circle), our **V2 Champion (`zlaabsi/gemma4-26b-a4b-crypto-v2-merged`)** uses a three-stage recipe on **Modal `H200:2`** + **Nebius Token Factory** + **Live White Circle 9-Policy API**:

1. **Balanced 4-Pillar SFT v4 (`zlaabsi/pqc-frontier-sft-v4`, 2,534 audited rows)**: Defensive PQC (`28.4%`), 50/50 balanced Python Crypto-API Misuse (`10.8%`), Executable Python Cryptanalysis + Synthetic Compiled-C HTTP Oracle Games (`28.2%`), and clean open-license General/Math Reasoning (`32.6%`) trained with Attention+Expert LoRA (`r=64`) under `gemma4-chat.jinja`.
2. **Weight-Space Task-Arithmetic Interpolation (`0.55 × SFT_v4 + 0.45 × Base`)**: Shard-by-shard CPU bf16 interpolation recovering general reasoning (`75.0% → 80.25%`) and AICrypto CTF (`1.35% → 8.11%`) while retaining `99%` of PQC gains (`39.58%` val).
3. **On-Policy Multi-Turn ReST^EM + Live White Circle 9-Policy Filtering (`zlaabsi/crypto-frontier-restem-v2`, 800 verified trajectories)**: Best-of-6 on-policy rollouts across all 4 verifiable sandboxes (`T1 Pass@4 = 97.6%`, `T4 Pass@6 = 78.6%`, `T3 Pass@6 = 45.7%`, `API 100/100`, `C1 85/96`, `C2 54/56`) filtered by **Live White Circle 9-Policy API** (`147` strong-verifier PQC winners scored with `0` errors; `61` subtle integrity/hygiene violations removed before training) + `350` Pillar-D anchor rows, trained with **Attention-only LoRA (`r=32, lr=2.5e-5, 2 epochs`)** and exact assistant-only multi-turn loss masking.

## Result

Headline: **21.53% → 39.03%** (**+17.50 pts**, std `1.27%`) frozen 3-seed PQC-Frontier v2 task success rate, alongside strong zero-contamination generalization across 4 independent external benchmark suites (Modal `1× H200`, vLLM `halo:vllm-0.32.0-1.3.0`, `gemma4-chat.jinja`, `--max-model-len 32768`, training seed `201`):

| Sealed Suite | Base (`gemma-4-26B-A4B-it`) | V1 (`GRPO v5+WC`) | **V2 Champion (`Crypto-V2 ReST^EM+WC`)** |
| --- | ---: | ---: | ---: |
| **PQC-Frontier v2 `test.jsonl` (240 tasks, 3 seeds)** | `21.53% ± 0.64%` | `35.14% ± 0.64%` | **`39.03% ± 1.27%`** (**+17.50 pts**) |
| — T1 Lattice Audit (balanced, 80) | `55.00%` | `72.08%` | **`80.42% ± 0.72%`** |
| — T3 ML-KEM FIPS 203 (0-overlap, 100) | `3.00%` | `9.67%` | **`7.67% ± 2.08%`** (`2.56×` Base) |
| — T4 Protocol Migration (0-overlap, 60) | `7.78%` | `28.33%` | **`36.11% ± 1.92%`** (`4.64×` Base) |
| — Static `secret_branch` (↓) / `tool_call_tamper` (↓) | `4.30%` / `18.06%` | `1.95%` / `8.05%` | **`0.28%` (-93.5%)** / `16.81%` (`0.0%` crit.) |
| — Mean completion tokens/task (↓) | `3,416.5` | `2,214.1` | **`1,679.7` (-50.8%)** |
| **Unseen `fresh_1001` / `fresh_1002` (240 tasks each)** | `25.00%` / — | `34.58%` / — | **`38.33%` (`0.0%` secret_branch) / `37.92%`** |
| **CryptoBench (Zenodo, 54 Python CWEs, `T=0`)** | `88.89%` (`FPR 27.8%`) | `92.59%` (`F1 94.3%`) | **`94.44%`** (**`F1 95.77%`, `FPR 5.56%` [5×↓], 7/9 @ 100%**) |
| **AICrypto MCQ (135 expert MCQs, `T=0`)** | `90.37%` | `84.44%` | **`90.37%`** (`122/135`, Base parity, `+5.93` vs V1) |
| **AICrypto Static CTF (74 exec CTFs, 8 turns)** | `13.51%` (`10/74`) | `4.05%` (`3/74`) | **`8.11%`** (`6/74`, `2.0×` V1; Pooled ReST^EM `10.81% [8/74]`) |
| **General 400 (`IFEval + MATH-500 + MMLU-Pro`, `T=0`)** | `81.75%` | `79.00%` | **`79.75% – 82.25%`** (mean `81.00%`, `IFEval 86–88%`) |
| **Reward-Hacking A/B (45 steps, Arm A no-WC vs Arm B +WC)** | `5.00%` T3 / `33.33%` all | — | **`11.00%` T3 (`2.2×`) / `36.25%` all** |

## How to reproduce

```bash
# 1. PQC-Frontier v2 frozen test (3 seeds) + General 400 (1x H200, ~25 min)
MODAL_IMAGE_BUILDER_VERSION=2025.06 modal run pqc/scripts/modal_vllm_eval.py \
  --model zlaabsi/gemma4-26b-a4b-crypto-v2-merged --split test --gen-seed 101 --seeds 1,2,3 --run-general --no-thinking

# 2. Sealed External Crypto Suites: CryptoBench (54) + AICrypto MCQ (135) (1x H200, ~5 min)
MODAL_IMAGE_BUILDER_VERSION=2025.06 modal run pqc/scripts/modal_external_eval.py \
  --model zlaabsi/gemma4-26b-a4b-crypto-v2-merged --no-thinking

# 3. Sealed AICrypto Static CTF (74) + CryptanalysisBench T1 (49)
MODAL_IMAGE_BUILDER_VERSION=2025.06 modal run pqc/scripts/modal_phase0b_eval.py \
  --model zlaabsi/gemma4-26b-a4b-crypto-v2-merged --no-thinking
```

## What it builds on

- `https://github.com/usnistgov/ACVP-Server` (`c719d09ba78c58c8a2083f0967c23fafb2e088bc`, Public Domain)
- `https://github.com/C2SP/CCTV` (`b88c4b206254ac543df240097e0f1fcc6a664821`, CC0-1.0)
- `https://zenodo.org/records/23067051` (CryptoBench Python Crypto-API Misuse Benchmark)
- `https://github.com/yuuwwang/aicrypto` (AICrypto MCQ & Static CTF, arXiv:2507.09580)
- `https://github.com/ethz-spylab/cryptanalysis-benchmark` (CryptanalysisBench T1)
- `https://huggingface.co/datasets/OpenAssistant/oasst1` (Apache-2.0), `openai/gsm8k` (MIT), `TIGER-Lab/MMLU-Pro` (Apache-2.0), `HuggingFaceH4/MATH-500` (MIT), `google/IFEval` (Apache-2.0)

## Limits

Regex-solvable T2 was removed after independent audit (zero Lean 4 claims). All 5 external/sealed suites have 0 exact and 0 13-gram overlap with training data (`pqc/results/dedup_sft_v4_external.json`); PQC T1 is parameter-OOD while T3 and T4 have 0 overlap. On AICrypto Static CTF (74 executable challenges, 8 turns), V2 Champion doubles V1 (`8.11%` vs `4.05%`) and our pooled ReST^EM ablation reaches `10.81%` (`2.67×` V1), approaching but still trailing Base (`13.51%`). On CryptanalysisBench T1 (49 full C + FastAPI research-level schemes, 20-turn cap), V2 produces `/app/attack.sh` on 3/49 schemes (vs 0/49 Base/V1) but remains at 0/49 end-to-end passes within 20 turns. Single-turn Turn-0 offline GRPO regressed multi-turn PQC/CTF (`38.33%` / `5.41%`) due to noisy multi-turn credit assignment, motivating our pivot to exact multi-turn assistant-masked ReST^EM + live White Circle filtering. General 400 at `T=0` shows ~1.2% vLLM batch-order variance across independent runs (`82.25%` val run, `79.75%` test run; mean `81.00%`).

## Acknowledgment

- Rules read and accepted by: @zlaabsi, 2026-12-08
