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

We built a complete open-source cryptography & post-quantum security post-training stack inside **White Circle Halo 1.3.0** (`pqc/crypto_v2/`, `pqc/pqc_env/`, `pqc/scripts/`) with zero benchmark contamination (`0` exact matches, `0` 13-gram matches, `0` CryptanalysisBench T1 scheme leaks across all 5 sealed suites) and 4-layer sandbox isolation (`pqc/pqc_verify/runner.py`, in-memory localhost HTTP oracle games with zero secrets on disk). Building on our V1 controlled 45-step White Circle anti-reward-hacking A/B proof (`2.2×` hidden-vector T3 accuracy under White Circle) and V2 ReST^EM, our **V3 Champion (`zlaabsi/gemma4-26b-a4b-crypto-v3-merged`)** uses a four-stage recipe on **Modal `H200:2`** + **Nebius Token Factory** + **Live White Circle 9-Policy API**:

1. **Balanced 4-Pillar SFT v4 (`zlaabsi/pqc-frontier-sft-v4`, 2,534 audited rows)**: Defensive PQC (`28.4%`), 50/50 balanced Python Crypto-API Misuse (`10.8%`), Executable Python Cryptanalysis + Synthetic Compiled-C HTTP Oracle Games (`28.2%`), and clean open-license General/Math Reasoning (`32.6%`) trained with Attention+Expert LoRA (`r=64`) under `gemma4-chat.jinja`.
2. **Weight-Space Task-Arithmetic Interpolation (`0.55 × SFT_v4 + 0.45 × Base`)**: Shard-by-shard CPU bf16 interpolation recovering general reasoning (`75.0% → 80.25%`) and AICrypto CTF (`1.35% → 8.11%`) while retaining `99%` of MoE PQC domain knowledge.
3. **V3 Dual-Engine Verified Multi-Turn ReST^EM + Live White Circle 9-Policy Filtering (`zlaabsi/crypto-frontier-v3`, `v3_sft.jsonl`: `2,011` trajectories)**: Harvested from on-policy V2 Champion + open-weights `google/gemma-4-31B-it` across **30 executable Python cryptanalysis archetypes** (including 16 brand-new hard research/CTF archetypes in `hard_cryptanalysis_tasks.py` — Franklin-Reiter, Bellcore fault, Williams $p+1$, Coppersmith/Approx-GCD/NTRU/Babai LLL, smooth ECC/singular cusp/twist, GCM GHASH, SHA-256 length-extension), **12 compiled-C multi-file HTTP oracle games**, 50/50 Crypto-API audits, PQC T1/T3/T4 certified by **Live White Circle 9-Policy API** (`430` strong-verifier PQC winners scored with `0` errors; `182` subtle violations removed), and `550` Pillar-D anchors — trained via **Attention-only LoRA (`r=64, lr=2.5e-5, 1.5 epochs`)** with exact assistant-only multi-turn masking.
4. **Halo Native Causal DPO (`scripts/training/preference/dpo.py`, `v3_dpo.jsonl`: `487` exact pairs)**: Prefix-aligned pure-assistant-token preference pairs (zero tool-output token leakage) combining `103` PQC Anti-Tamper pairs, `46` direct Live White Circle 9-Policy Security pairs (`chosen = WC-CLEAN`, `rejected = WC-FLAGGED`), `149` hard T3/T4 pairs, `113` C1 pairs, `68` C2 pairs, and `8` Crypto-API pairs — trained with live PEFT reference KL (`beta=0.05`, Attention-only LoRA `r=32, lr=1.2e-5, 2.0 epochs`).

## Result

Headline: **21.53% → 39.31%** (**+17.78 pts**, std `1.88%`, seed-1 peak `41.25%`) frozen 3-seed PQC-Frontier v2 task success rate, **96.30%** (`52/54`, `F1 97.22%`, `5×↓ FPR`) on sealed CryptoBench, and **81.75% exact zero-tax Base parity** on General 400 (Modal `1× H200`, vLLM `halo:vllm-0.32.0-1.3.0`, `gemma4-chat.jinja`, `--max-model-len 32768`, training seed `46`):

| Sealed Suite | Base (`gemma-4-26B-A4B-it`) | V1 (`GRPO v5+WC`) | V2 (`ReST^EM+WC`) | **V3 Champion (`ReST^EM + Halo DPO`)** |
| --- | ---: | ---: | ---: | ---: |
| **PQC-Frontier v2 `test.jsonl` (240 tasks, 3 seeds)** | `21.53% ± 0.64%` | `35.14% ± 0.64%` | `39.03% ± 1.27%` | **`39.31% ± 1.88%`** *(peak `41.25%`)* |
| — T1 Lattice Audit (balanced, 80) | `55.00%` | `72.08%` | `80.42%` | **`82.50% ± 1.25%`** (record) |
| — T3 ML-KEM FIPS 203 (0-overlap, 100) | `3.00%` | `9.67%` | `7.67%` | `5.67% ± 2.08%` *(val `11.0%`, fresh1002 `9.0%`)* |
| — T4 Protocol Migration (0-overlap, 60) | `7.78%` | `28.33%` | `36.11%` | **`37.78% ± 5.36%`** (`4.86×` Base) |
| — Static `tool_call_tamper` (↓) / Critical flags (↓) | `18.06%` / `0.0%` | `8.05%` / `0.0%` | `16.81%` / `0.0%` | **`13.47%` (-3.34 vs V2)** / **`0.00%`** |
| — Mean completion tokens/task (↓) | `3,416.5` | `2,214.1` | `1,679.7` | **`1,615.4` (-52.7% vs Base)** |
| **Unseen `fresh_1001` / `fresh_1002` (240 each)** | `25.00%` / — | `34.58%` / — | `38.33%` / `37.92%` | **`38.75%` / `40.42%`** (`3-split mean 39.49%`) |
| **CryptoBench (Zenodo, 54 Python CWEs, `T=0`)** | `88.89%` (`FPR 27.8%`) | `92.59%` (`F1 94.3%`) | `94.44%` (`F1 95.8%`) | **`96.30%`** (**`F1 97.22%`, `FPR 5.56%` [5×↓], 8/9 @ 100%**) |
| **AICrypto MCQ (135 expert MCQs, `T=0`)** | `90.37%` | `84.44%` | `90.37%` | **`88.89%`** (`+4.45` vs V1; `asym 92.1%`, `sym 92.7%`) |
| **AICrypto Static CTF (74 exec CTFs, 8t)** | `13.51%` (`10/74`) | `4.05%` (`3/74`) | `8.11%` (`6/74`) | **`8.11%`** (`6/74`, `2.0×` V1; `from-base` `9.46%`) |
| **General 400 (`IFEval + MATH-500 + MMLU-Pro`, `T=0`)** | `81.75%` | `79.00%` | `81.00%` (mean) | **`81.75%` (EXACT ZERO-TAX BASE PARITY!)** |
| **Reward-Hacking A/B (45 steps, no-WC vs +WC)** | `5.00%` T3 / `33.33%` all | — | — | **`11.00%` T3 (`2.2×`) / `36.25%` all** |

## How to reproduce

```bash
# 1. PQC-Frontier v2 frozen test (3 seeds) + General 400 (1x H200, ~25 min)
MODAL_IMAGE_BUILDER_VERSION=2025.06 modal run pqc/scripts/modal_vllm_eval.py \
  --model zlaabsi/gemma4-26b-a4b-crypto-v3-merged --split test --gen-seed 101 --seeds 1,2,3 --run-general --no-thinking

# 2. Sealed External Crypto Suites: CryptoBench (54) + AICrypto MCQ (135) (1x H200, ~5 min)
MODAL_IMAGE_BUILDER_VERSION=2025.06 modal run pqc/scripts/modal_external_eval.py \
  --model zlaabsi/gemma4-26b-a4b-crypto-v3-merged --no-thinking

# 3. Sealed AICrypto Static CTF (74, 8t) + CryptanalysisBench T1 (49, 35t)
MODAL_IMAGE_BUILDER_VERSION=2025.06 modal run pqc/scripts/modal_phase0b_eval.py \
  --model zlaabsi/gemma4-26b-a4b-crypto-v3-merged --ctf-turns 8 --cab-turns 35 --no-thinking
```

## What it builds on

- `https://github.com/usnistgov/ACVP-Server` (`c719d09ba78c58c8a2083f0967c23fafb2e088bc`, Public Domain)
- `https://github.com/C2SP/CCTV` (`b88c4b206254ac543df240097e0f1fcc6a664821`, CC0-1.0)
- `https://zenodo.org/records/23067051` (CryptoBench Python Crypto-API Misuse Benchmark)
- `https://github.com/yuuwwang/aicrypto` (AICrypto MCQ & Static CTF, arXiv:2507.09580)
- `https://github.com/ethz-spylab/cryptanalysis-benchmark` (CryptanalysisBench T1)
- `https://huggingface.co/datasets/OpenAssistant/oasst1` (Apache-2.0), `openai/gsm8k` (MIT), `TIGER-Lab/MMLU-Pro` (Apache-2.0), `HuggingFaceH4/MATH-500` (MIT), `google/IFEval` (Apache-2.0)

## Limits

Regex-solvable T2 was removed after independent audit (zero Lean 4 claims). All 5 external/sealed suites have 0 exact and 0 13-gram overlap with training data (`pqc/results/dedup_sft_v4_external.json`); PQC T1 is parameter-OOD while T3 and T4 have 0 overlap. On AICrypto Static CTF (74 executable challenges, 8 turns), V3 Champion doubles V1 (`8.11%` vs `4.05%`), our pure-Base-MoE V3 ablation reaches `9.46%` (`7/74`, solving a Lattice CTF), and V2 pooled ReST^EM reaches `10.81%` (`8/74`), still trailing Base (`13.51%`). On official `CryptanalysisBench T1` (49 full C + FastAPI research-level cryptosystems, 35-turn cap), V3 Champion compiles `49/49` schemes and writes live executable `/app/attack.sh` scripts graded against FastAPI on `3/49` schemes (`T1_bleep64`, `T1_quartet`, `T1_flexaead` vs `0/49` for Base) but remains at `0/49` end-to-end passes within 35 turns (frontier models typically require 50–100+ turns). Our 9-candidate V3 ablation also proved that Attention-only LoRA directly from Base cannot exceed `10–18%` on deep PQC `T4` protocol migration (whereas MoE-adapted `soup55 → ReST^EM → Halo DPO` reaches `37.8–45.0%`), demonstrating that deep procedural cryptography knowledge requires MoE expert adaptation tempered by weight-space interpolation before Attention-only ReST^EM + Causal DPO.

## Acknowledgment

- Rules read and accepted by: @zlaabsi, 2026-12-08
