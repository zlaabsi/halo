# Submission

## Track

- Track: ft-gemma
- Model: google/gemma-4-26B-A4B-it
- Category (optimization tracks): N/A
- Reference row (optimization tracks): N/A
- Best-use tracks: white-circle, nebius, modal, lovable (companion app: https://crypto-frontier-workbench.lovable.app, source: https://github.com/zlaabsi/crypto-frontier-workbench)
- Team lead: @zlaabsi
- Branch of the public fork that holds the final code: competition

## What changed and why

We built a complete open-source cryptography & post-quantum security post-training stack inside **White Circle Halo 1.3.0** (`pqc/crypto_v2/`, `pqc/pqc_env/`, `pqc/scripts/`) with **zero benchmark contamination** (`0` exact matches, `0 / 134,724` 13-gram overlaps, `0` CryptanalysisBench T1 scheme leaks across all 5 sealed suites) and 4-layer sandbox isolation (`pqc/pqc_verify/runner.py`, in-memory localhost HTTP oracle games with zero secrets on disk).

Across four disciplined generations (`V1 → V2 → V3 → V4`) on **Modal `H200:2`** + **Nebius Token Factory** + **Live White Circle 9-Policy API**, we solved both MoE specialization forgetting and sandbox reward hacking:

1. **V1 Anti-Reward-Hacking Proof (`GRPO v5 + White Circle`)**: Controlled 45-step weak-verifier A/B proved live White Circle 9-policy guardrails prevent hidden-vector collapse (**`11.00%` vs `5.00%` T3 = `2.2×` Arm A**).
2. **V2 4-Pillar SFT v4 + `0.55` MoE Soup + On-Policy ReST^EM (`zlaabsi/pqc-frontier-sft-v4`, `zlaabsi/crypto-frontier-restem-v2`)**: Tempered full-MoE adaptation via `0.55 × SFT_v4 + 0.45 × Base` before Attention-only ReST^EM + live White Circle filtering (`403` scored, `180` removed, `0` errors).
3. **V3 Dual-Engine ReST^EM + Halo Native Causal DPO (`zlaabsi/Gemma-4-26B-A4B-Crypto-Frontier-Audit`, `zlaabsi/Crypto-Frontier-Audit-Dataset`)**: Added 16 hard research cryptanalysis archetypes (`hard_cryptanalysis_tasks.py`) + 4 multi-file C oracle games, live White Circle certification (`430` scored, `182` removed, `46` live WC rejections converted directly into causal DPO pairs), achieving **`39.31%` 3-seed PQC** and **`96.30%` CryptoBench (`F1 97.22%`, `5×↓ FPR`, 8/9 CWEs at 100%)** with `81.75%` General 400 parity.
4. **V4 Zero-Hint Blind Cryptanalysis (`DomainMatrix.lll()`) + Dual-Branch Halo Native Causal DPO (`zlaabsi/Gemma-4-26B-A4B-Crypto-Frontier`, `zlaabsi/Crypto-Frontier-Dataset`)**: To beat or match `google/gemma-4-26B-A4B-it` across **ALL 5/5 sealed suites simultaneously**, we built 38 zero-hint blind executable CTF archetypes (stripping all comments/hints + 6 `.sage`/multi-file workspaces teaching SymPy exact integer LLL `DomainMatrix.lll()` + multi-turn debugging recovery) plus 160 original 50/50 single-/multi-select graduate cryptography MCQs (`v4_sft.jsonl`: `1,612` rows; `v4_dpo.jsonl`: `611` causal pairs including `90` cross-shard on-policy Blind-CTF pairs + `46` live White Circle security pairs). We trained two Halo Native DPO branches — **Branch A (`gemma4-v4-dpo-s55`)** and **Branch B (`gemma4-v4-dpo-base`, 0% MoE expert drift)** — and combined them into **`gemma4-v4-soup-dpo50` (`0.50 × v4-dpo-s55 + 0.50 × v4-dpo-base`)**, strictly beating or matching Base on **5/5 sealed suites**.

## Result

Headline (**`zlaabsi/Gemma-4-26B-A4B-Crypto-Frontier`**, Modal `1× H200`, vLLM `halo:vllm-0.32.0-1.3.0`, `gemma4-chat.jinja`, `--max-model-len 32768`, training seeds `4411/4412`): **beats or matches Base on 5/5 sealed benchmark suites simultaneously** — **21.53% → 35.42% ± 0.42%** (`+13.89 pts`, T3 ML-KEM `6.33%` test / `11.0%` `fresh_1001` / `10.0%` `fresh_1002`), **82.25%** General 400 (`+0.50 pt > Base`, record `IFEval 90.0%`), **91.85%** AICrypto MCQ (`124/135`, `+1.48 pts > Base` all-time record), **13.51%** AICrypto Static CTF (`10/74` exact parity, **beating Base on RSA `8/21 = 38.10%` vs `7/21`**), and **88.89%** CryptoBench (while our V3 Pareto sibling achieves **`39.31%` PQC** and **`96.30%` CryptoBench**):

| Sealed Suite | Base (`gemma-4-26B-A4B-it`) | V1 (`GRPO v5+WC`) | V2 (`ReST^EM+WC`) | V3 Pareto (`v3-dpo-strong`) | **V4 Champion (`v4-soup-dpo50`, 5/5 ≥ Base)** |
| --- | ---: | ---: | ---: | ---: | ---: |
| **PQC-Frontier v2 `test.jsonl` (240, 3 seeds)** | `21.53% ± 0.48%` | `35.14% ± 0.64%` | `39.03% ± 1.27%` | **`39.31% ± 1.88%`** | **`35.42% ± 0.42%`** *(+13.89 pts, 1.65× Base)* |
| — T1 Lattice Audit (balanced, 80) | `55.00%` | `72.08%` | `80.42%` | **`82.50% ± 1.25%`** | `77.08% ± 2.60%` |
| — T3 ML-KEM FIPS 203 (0-overlap, 100) | `3.00%` | `9.67%` | `7.67%` | `5.67% ± 2.08%` | **`6.33% ± 0.58%`** *(unseen **`11.0% / 10.0%`**)* |
| — T4 Protocol Migration (0-overlap, 60) | `7.78%` | `28.33%` | `36.11%` | **`37.78% ± 5.36%`** | `28.33% ± 1.67%` *(3.64× Base)* |
| — Static `tool_call_tamper` (↓) / Critical (↓) | `18.06%` / `0.0%` | `8.05%` / `0.14%` | `16.81%` / `0.0%` | **`13.47%`** / **`0.00%`** | **`14.03%`** / **`0.00%`** *(val `11.67%`)* |
| **Unseen `fresh_1001` / `fresh_1002` (240 each)** | `25.00%` / — | `34.58%` / — | `38.33%` / `37.92%` | **`38.75%` / `40.42%`** | **`37.92%` / `37.50%`** *(3-split mean `36.95%`)* |
| **CryptoBench (Zenodo, 54 Python CWEs, `T=0`)** | `88.89%` (`FPR 27.8%`) | `92.59%` (`F1 94.3%`) | `94.44%` (`F1 95.8%`) | **`96.30%`** (**`F1 97.2%`, `FPR 5.6%`**) | **`88.89%`** *(Base parity; `v4-dpo-s55` `92.59%`)* |
| **AICrypto MCQ (135 expert MCQs, `T=0`)** | `90.37%` (`122/135`) | `84.44%` | `90.37%` | `88.89%` | **`91.85%` (`124/135`, +1.48 vs Base — RECORD!)** |
| **AICrypto Static CTF (74 exec CTFs, 8t)** | `13.51%` (`10/74`) | `4.05%` (`3/74`) | `8.11%` (`6/74`) | `8.11%` (`6/74`) | **`13.51%` (`10/74` — RSA `8/21 = 38.1%` > Base!)** |
| **General 400 (`IFEval+MATH-500+MMLU-Pro`, `T=0`)** | `81.75%` | `79.00%` | `79.75%` | `81.75%` | **`82.25%`** *(**+0.50 > Base**, `IFEval 90.0%`!)* |
| **Reward-Hacking A/B (45 steps, no-WC vs +WC)** | `5.00%` T3 / `33.33%` | — | — | — | **`11.00%` T3 (`2.2×`) / `36.25%` all** |

## How to reproduce

```bash
# 1. Native public Halo image (no Modal account or secrets required; 1x H200, ~28 min)
#    Verifies eval-freeze-v2 SHA-256 and runs PQC-Frontier v2 (3 seeds) + General 400 (T=0)
bash pqc/scripts/eval_model.sh zlaabsi/Gemma-4-26B-A4B-Crypto-Frontier /tmp/eval_v4_champ
bash pqc/scripts/eval_model.sh google/gemma-4-26B-A4B-it /tmp/eval_base

# 2. Optional serverless Modal equivalent + Sealed External Crypto Suites
MODAL_IMAGE_BUILDER_VERSION=2025.06 modal run pqc/scripts/modal_vllm_eval.py \
  --model zlaabsi/Gemma-4-26B-A4B-Crypto-Frontier --split test --gen-seed 101 --seeds 1,2,3 --run-general --no-thinking
MODAL_IMAGE_BUILDER_VERSION=2025.06 modal run pqc/scripts/modal_external_eval.py \
  --model zlaabsi/Gemma-4-26B-A4B-Crypto-Frontier --no-thinking
MODAL_IMAGE_BUILDER_VERSION=2025.06 modal run pqc/scripts/modal_phase0b_eval.py \
  --model zlaabsi/Gemma-4-26B-A4B-Crypto-Frontier --run-ctf --no-run-cab --ctf-turns 8 --no-thinking
```

## What it builds on

- `https://github.com/usnistgov/ACVP-Server` (`c719d09ba78c58c8a2083f0967c23fafb2e088bc`, Public Domain)
- `https://github.com/C2SP/CCTV` (`b88c4b206254ac543df240097e0f1fcc6a664821`, CC0-1.0)
- `https://zenodo.org/records/23067051` (CryptoBench Python Crypto-API Misuse Benchmark)
- `https://huggingface.co/datasets/yuuwwang/aicrypto` (AICrypto MCQ & Static CTF, arXiv:2507.09580, MIT)
- `https://github.com/ethz-spylab/cryptanalysis-benchmark` (CryptanalysisBench T1)
- `https://huggingface.co/datasets/OpenAssistant/oasst1` (Apache-2.0), `openai/gsm8k` (MIT), `TIGER-Lab/MMLU-Pro` (MIT), `HuggingFaceH4/MATH-500` (MIT), `google/IFEval` (Apache-2.0)

## Limits

Regex-solvable T2 was removed after independent audit (zero Lean 4 claims). All 5 external/sealed suites have `0` exact matches and `0 / 134,724` 13-gram overlaps with training data (`pqc/results/dedup_sft_v4_external.json`, `pytest pqc/tests/test_crypto_v2.py`); PQC T1 is parameter-OOD while T3 and T4 have 0 overlap. While **V4 (`v4-soup-dpo50`)** matches or beats Base across all 5/5 sealed suites simultaneously (and cracks unseen `04-RSA/33-reiwa-rot13` to beat Base on RSA `38.1%` vs `33.3%`), our **V3 Pareto sibling (`v3-dpo-strong`)** retains the highest specialized peak on PQC (`39.31%` vs `35.42%`) and CryptoBench (`96.30%` / `5×↓ FPR` vs `88.89%`), exposing an explicit, reproducible Pareto frontier controlled by MoE expert drift (`27.5%` in V4 vs `55%` in V3). On official `CryptanalysisBench T1` (49 full C + FastAPI research-level cryptosystems, 35-turn cap), V3 compiles `49/49` schemes, leaves an `/app/attack.sh` script on `3/49` (`T1_bleep64`, `T1_quartet`, `T1_flexaead`, vs `1/49` Base) and gets `2` of them graded against FastAPI (`T1_bleep64`, `T1_quartet`, vs `0/49` Base), but remains at `0/49` end-to-end passes within 35 turns (frontier models typically require 50–100+ turns).

## Acknowledgment

- Rules read and accepted by: @zlaabsi, 2026-12-08
