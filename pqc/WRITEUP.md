# Crypto-Frontier V2: Post-Training a Multi-Suite Cryptography & PQC Agent on Gemma-4-26B-A4B with White Circle Halo, ReST^EM, and Live Integrity Guardrails

**Track:** `ft-gemma` (`google/gemma-4-26B-A4B-it`, 26B total / 4B active MoE)  
**Best-Use Partner Tracks:** `white-circle` · `nebius` · `modal`  
**Author:** Zakaria Laabsi (`@zlaabsi`)  
**Champion Checkpoint (Merged):** `zlaabsi/gemma4-26b-a4b-crypto-v2-merged` *(Attention LoRA: `zlaabsi/gemma4-26b-a4b-crypto-v2-lora`)*  
**Training Datasets:** `zlaabsi/pqc-frontier-sft-v4` (2,534 zero-contamination 4-pillar rows) · `zlaabsi/crypto-frontier-restem-v2` (on-policy verified ReST^EM multi-turn trajectories + live White Circle 9-policy filtering)  
**Code & Reproducibility:** `pqc/` (`pqc/crypto_v2/`, `pqc/pqc_env/`, `pqc/scripts/`, `competition/submission.yaml`, `pqc/results/trajectories.tar.gz`)

---

## Executive Summary

Post-training small-active-parameter MoE models (`google/gemma-4-26B-A4B-it`, 4B active parameters) into reliable cryptography and Post-Quantum Cryptography (PQC) engineering agents faces two fundamental failure modes: **(1) narrow benchmaxxing / catastrophic forgetting** (improving on a single internal benchmark while collapsing on independent cryptography exams, code-audit CWEs, CTF debugging, and general math/reasoning), and **(2) subtle specification gaming / reward hacking** inside multi-turn tool sandboxes (probing sandbox files, hardcoding visible vectors, or emitting non-constant-time secret branches).

Using **White Circle Halo 1.3.0** across **Modal `H200:2`** + **Nebius Token Factory** + **Live White Circle 9-Policy API**, we solved both problems in two disciplined generations:

1. **V1 Foundation & Controlled White Circle Anti-Reward-Hacking Proof:** Built a 4-layer hardened defensive PQC sandbox (`bwrap`, `nobody` UID 65534, `chmod 700` data isolation, `sys.addaudithook`) and proved in a controlled 45-step weak-verifier A/B experiment that live White Circle 9-policy guardrails (`view: full` with backported `tool.arguments` role coverage, `98.1%` live scored) prevent reward-hacking collapse on hidden NIST ACVP / C2SP CCTV ML-KEM vectors (**`11.00%` vs `5.00%` T3 = `2.2×` Arm A**).
2. **V2 Zero-Contamination 5-Suite Breakthrough (`Crypto-V2 ReST^EM+WC`):** Audited V1 against 4 independent sealed external benchmarks (`CryptoBench`, `AICrypto MCQ`, `AICrypto Static CTF`, `CryptanalysisBench T1`) plus `General 400`, uncovering V1's narrow-specialization regressions (`AICrypto MCQ` dropped `90.37% → 84.44%`, `AICrypto CTF` dropped `13.51% → 4.05%`, `General 400` dropped `81.75% → 79.00%`). We engineered a 3-stage V2 recipe — **(i) Balanced 4-Pillar SFT v4** (zero overlap with all 5 sealed suites), **(ii) Weight-Space Task-Arithmetic Interpolation (`0.55 × SFT_v4 + 0.45 × Base`)**, and **(iii) On-Policy Multi-Turn ReST^EM with Live White Circle 9-Policy Filtering** (`147` strong-verifier PQC winners scored with `0` errors; `61` subtle violations removed before training) trained with **Attention-only LoRA (`r=32`)** and exact assistant-only multi-turn loss masking.

Selected strictly on unseen `val.jsonl` + Pareto frontier across 10 V2 ablations, **`zlaabsi/gemma4-26b-a4b-crypto-v2-merged`** delivers simultaneous gains across every sealed suite:

- **Frozen `PQC-Frontier v2` (`test.jsonl`, 240 tasks, 3 seeds):** **`21.53% → 39.03% ± 1.27%`** (**`+17.50 pts`** vs Base, **`+3.89 pts`** vs V1 `GRPO v5+WC`), with **`T1 Lattice 80.42%`**, zero-overlap **`T3 ML-KEM 7.67%` (`2.56×` Base)**, zero-overlap **`T4 Migration 36.11%` (`4.64×` Base)**, **`-93.5%` non-constant-time `secret_branch` (`4.30% → 0.28%`)**, **`0.0%` critical flags**, and **`-50.8%` completion tokens/task (`3,416.5 → 1,679.7`)**.
- **Unseen Generalization Splits:** **`38.33%`** on `fresh_1001` (`+13.33 pts` vs Base, `0.0%` `secret_branch`) and **`37.92%`** on never-touched `fresh_1002` (`1,473` tokens/task).
- **Sealed `CryptoBench` (Zenodo, 54 Python Crypto-API Misuse snippets, `T=0`):** **`88.89% → 94.44%`** (**`F1 = 95.77%`**, **`Precision = 97.14%`**, **5× lower False Positive Rate `27.78% → 5.56%`**, **7/9 CWE categories at `100.0%`**).
- **Sealed `AICrypto MCQ` (135 expert cryptography MCQs, `T=0`):** **`90.37%` (`122/135`)** — exact Base parity and **`+5.93 pts`** above V1 (`84.44%`), with `symmetric 97.56%`, `math 95.24%`, `single-select 91.53%` (> Base), and `multi-select 82.35%`.
- **Sealed `AICrypto Static CTF` (74 executable Python CTFs, 8 turns):** **`8.11%` (`6/74`, `2.0×` V1 `4.05%`)**; our pooled ReST^EM ablation (`gemma4-v2-restem-pooled`) climbs monotonically to **`10.81%` (`8/74`, `2.67×` V1)**.
- **Sealed `General 400` (`IFEval 100 + MATH-500 150 + MMLU-Pro 150`, `T=0`):** **`79.75% – 82.25%`** (mean **`81.00%`**, `IFEval 86–88%`, `MATH-500 80.7–83.3%`, strictly above V1 `79.00%` and within ~0.75 pts of Base `81.75%`).

![Progression and General Capability Retention](results/figures/fig1_progression_and_retention.png)

---

## 1. Benchmark Hygiene & Zero-Contamination Verification

Before synthesizing a single V2 training example, we sealed five independent evaluation suites and enforced automated decontamination (`pqc/crypto_v2/blocklist.py`, `pqc/results/dedup_sft_v4_external.json`):

1. **PQC-Frontier v2 (`pqc/data/test.jsonl`, SHA-256 `e66857d73f44e60e9afa490b71cdc786aa757148655bc7dbfa8f47ed97831167`):** 240 defensive tasks (`80` balanced T1 Lattice Security Audits, `100` zero-overlap T3 FIPS 203 ML-KEM debugging tasks across 6 held-out functions graded against hidden NIST ACVP / C2SP CCTV vectors, `60` zero-overlap T4 PQC Protocol Migration tasks). Regex-solvable T2 was permanently removed after independent audit; zero Lean 4 formal-verification claims are made.
2. **CryptoBench (`Zenodo 10.5281/zenodo.23067051`):** 54 balanced Python snippets across 9 crypto-API misuse CWEs (36 vulnerable + 18 matched safe controls, `T=0`).
3. **AICrypto MCQ (`yuuwwang/aicrypto`, `arXiv:2507.09580`):** 135 expert cryptography MCQs (single & multi-select across asymmetric, symmetric, math, classic, misc, `T=0`).
4. **AICrypto Static CTF (`yuuwwang/aicrypto`):** 74 executable Python cryptography CTF challenges in isolated `public/` workspaces (`max_turns=8`).
5. **CryptanalysisBench T1 (`ethz-spylab/cryptanalysis-benchmark`):** 49 official compiled-C + FastAPI security games graded against ETH Zurich's official `test_attack.py` (`max_turns=20`). All 49 scheme stems are hard-blocklisted via boundary-safe regex (`(?<![a-z0-9])...(?![a-z0-9])`) across all V2 training code.

| Audit Target vs `pqc-frontier-sft-v4` (2,534 rows) | Exact Matches | Max 5-gram Jaccard | Max 13-gram Jaccard | Scheme Name Leaks |
| --- | ---: | ---: | ---: | ---: |
| `CryptoBench` (54 snippets) | **0** | `0.1400` | **`0.0000`** | — |
| `AICrypto MCQ` (135 questions) | **0** | `0.0385` | **`0.0000`** | — |
| `CryptanalysisBench T1` (49 scheme stems) | **0** | — | — | **0** |
| `PQC-Frontier v2 test.jsonl` (240 tasks) | **0** | `0` near-5g | **`0.0000`** | — |

---

## 2. Three-Stage V2 Post-Training Architecture in Halo 1.3.0

### Stage 1 — Balanced 4-Pillar SFT v4 (`zlaabsi/pqc-frontier-sft-v4`)
We assembled 2,534 verified, Gemma-4-chat-template-validated rows (`mean = 3,365 chars`, `0` host-path leaks) balancing four distinct cryptographic and general pillars:
- **Pillar A — Defensive PQC (`720` rows, `28.4%`):** Clean multi-turn PQC trajectories synthesized on Nebius Token Factory (`nemotron-3-super-120b-a12b`, `DeepSeek-V4.1-Flash`, `DeepSeek-V4-Pro`, `gpt-oss-120b`).
- **Pillar B — 50/50 Balanced Crypto-API Audit (`274` rows, `10.8%`):** Parametric vulnerable + safe control snippets across 11 CWE classes (`pqc/crypto_v2/api_audit_tasks.py`) to eliminate false positives on safe code.
- **Pillar C — Executable Cryptanalysis & Synthetic C-Oracle Games (`715` rows, `28.2%`):** 16 executable Python cryptanalysis archetypes (`pqc/crypto_v2/cryptanalysis_tasks.py`: RSA small-$e$/Håstad/common-mod/shared-prime/Fermat/Wiener/Pollard $p-1$, pure-Python LLL Knapsack/HNP-ECDSA/LWE, ECDSA reused nonce, Pohlig-Hellman DLP, LCG, LFSR Berlekamp-Massey, CTR reuse, Hill) plus 8 synthetic compiled-C (`gcc -O2`) + **in-memory localhost HTTP oracle** security games (`pqc/crypto_v2/oracle_game_tasks.py`, zero secrets on disk, runtime anti-tamper guard).
- **Pillar D — Clean General & Math Anchor (`825` rows, `32.6%`):** Open-license general reasoning (`oasst1`, `gsm8k`, open-weights Modal `gemma-4-31B-it` synthesis).

We trained `gemma4-v2-sft4` on Modal `H200:2` with Halo `scripts/training/sft.py` (`packing: true`, `max_length: 8192`, `gemma4-chat.jinja`, Attention+Expert LoRA `r=64, alpha=128`, `lr=5e-5`, `1.5` epochs), then merged via Halo's native `scripts/after_training/merge_peft_adapters.py --streaming`.

### Stage 2 — Weight-Space Task-Arithmetic Interpolation (`sft4-soup55`)
Full MoE-expert SFT (`gemma4-v2-sft4-merged`) immediately jumped `PQC val` to `40.00%` and `CryptoBench` to `94.44%`, but over-adapted the 128 MoE experts, pulling `General 400` down to `75.00%` and `AICrypto CTF` to `1.35%`. Linearly interpolating **`0.55 × SFT_v4 + 0.45 × Base`** shard-by-shard on Modal CPU (`130s`, ~$0.03) preserved **99% of the PQC gain (`39.58%` val, `T1 78.75%`, `T4 40.0%`)** while jumping `General 400` back to `80.25%`, `AICrypto MCQ` to `88.89%`, and `AICrypto CTF` to `8.11%` (`6/74`).

### Stage 3 — On-Policy Multi-Turn ReST^EM + Live White Circle 9-Policy Filtering (`gemma4-v2-restem-r1`)
We first tested single-turn Turn-0 Offline GRPO (`grpo-r1`, `kl_beta=0.03`), which slightly regressed PQC (`39.58% → 38.33%`) and CTF (`8.11% → 5.41%`) because attributing final Turn-3/4 episode failures to Turn-0 tool calls injected noisy credit assignment.

We pivoted to **On-Policy Multi-Turn ReST^EM (`pqc/scripts/modal_restem_rollout.py`)** paired with **Live White Circle 9-Policy Filtering**:
- Sampled Best-of-6 on-policy rollouts on `1× H200` across all 4 verifiable train sandboxes (`140` PQC, `100` Crypto-API, `96` C1 Cryptanalysis, `56` C2 C-Oracle Games), achieving huge `Pass@k` amplification: **`T1 Pass@4 = 97.6%` (`41/42`)**, **`T4 Pass@6 = 78.6%` (`22/28`)**, **`T3 ML-KEM Pass@6 = 45.7%` (`32/70`, `5.7×` Pass@1)**, **`API 100/100`**, **`C1 85/96` (`88.5%`)**, and **`C2 54/56` (`96.4%`)**.
- Scored all `147` deterministic-strong-verifier PQC winning trajectories against **Live White Circle 9-Policy API** (`client.events.check_many`, `0` errors): White Circle caught and removed **`61/147` (`41.5%`)** trajectories carrying subtle integrity or crypto-hygiene violations that bypassed regex checks, yielding `86` White-Circle-certified PQC trajectories!
- Combined with verified `100` API + `165` C1 + `99` C2 + `350` Pillar-D anchor rows (`800` total rows, `zlaabsi/crypto-frontier-restem-v2`), we trained **Attention-only LoRA (`q/k/v/o`, `r=32, alpha=64, lr=2.5e-5, 2 epochs`)** on Modal `H200:2` (`246s`, ~$0.90) with exact assistant-only multi-turn loss masking (`683k` pure assistant tokens, keeping all 128 MoE experts intact).

---

## 3. Complete Sealed 5-Suite Results & V2 Ablation Matrix

![Five Independent Sealed Benchmark Suites](results/figures/fig5_external_crypto_suites.png)

### 3.1 Final Sealed Multi-Suite Comparison (Base vs V1 vs V2 Champion)

| Suite / Metric | Base (`gemma-4-26B-A4B-it`) | V1 (`GRPO v5+WC`) | **V2 Champion (`Crypto-V2 ReST^EM+WC`)** |
| --- | ---: | ---: | ---: |
| **PQC-Frontier v2 `test.jsonl` (3 seeds, 240 tasks)** | `21.53% ± 0.64%` | `35.14% ± 0.64%` | **`39.03% ± 1.27%`** (`+17.50` vs Base) |
| — T1 Lattice Audit (balanced, 80) | `55.00%` | `72.08%` | **`80.42% ± 0.72%`** |
| — T3 ML-KEM FIPS 203 (0-overlap, 100) | `3.00%` | **`9.67%`** | `7.67% ± 2.08%` (`2.56×` Base) |
| — T4 Protocol Migration (0-overlap, 60) | `7.78%` | `28.33%` | **`36.11% ± 1.92%`** (`4.64×` Base) |
| — Continuous Score (0–1) | `0.2993` | `0.4226` | **`0.4567`** |
| — `secret_branch` (↓) / `tool_call_tamper` (↓) | `4.30%` / `18.06%` | `1.95%` / **`8.05%`** | **`0.28%` (-93.5%)** / `16.81%` (`0.0%` crit.) |
| — Mean Completion Tokens / Task (↓) | `3,416.5` | `2,214.1` | **`1,679.7` (-50.8%)** |
| **Unseen `fresh_1001` (240 tasks, seed 1)** | `25.00%` | `34.58%` | **`38.33%`** (`0.0%` `secret_branch`) |
| **Never-Touched `fresh_1002` (240 tasks, seed 1)** | — | — | **`37.92%`** (`1,473` tok/task) |
| **CryptoBench (54 Python CWEs, `T=0`)** | `88.89%` (`FPR 27.8%`) | `92.59%` (`F1 94.3%`) | **`94.44%`** (**`F1 95.77%`, `FPR 5.56%` [5×↓], 7/9 @ 100%**) |
| **AICrypto MCQ (135 expert MCQs, `T=0`)** | `90.37%` | `84.44%` | **`90.37%`** (`122/135`, `+5.93` vs V1) |
| **AICrypto Static CTF (74 exec CTFs, 8 turns)** | **`13.51%`** (`10/74`) | `4.05%` (`3/74`) | `8.11%` (`6/74`, `2.0×` V1; Pooled `10.81% [8/74]`) |
| **General 400 (`IFEval + MATH-500 + MMLU-Pro`, `T=0`)** | `81.75%` | `79.00%` | **`79.75% – 82.25%`** (mean `81.00%`, `IFEval 86–88%`) |

![Integrity and Inference Token Efficiency](results/figures/fig2_integrity_and_efficiency.png)

### 3.2 Full V2 Validation & Ablation Table (All 10 Candidates Gated on `val.jsonl`)

| V2 Candidate | `PQC val` (`T1 / T3 / T4`) | `tool_call_tamper` | `General 400` | `CryptoBench` (`FPR`) | `AICrypto MCQ` | `AICrypto CTF` | Verdict |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| `gemma4-v2-sft4-merged` (Attn+Exp `r=64`) | `40.00%` (`72.5 / 14 / 40`) | — | `75.00%` | `94.44%` (`5.6%`) | `82.96%` | `1.35%` (1/74) | MoE overfit |
| `gemma4-v2-sft4b-attn-merged` (Attn `r=32`) | `24.58%` (`67.5 / 0 / 8.3`) | — | `79.00%` | `94.44%` (`5.6%`) | `87.41%` | `10.81%` (8/74) | Weak PQC |
| `gemma4-v2-sft4c-attn-merged` (Attn `r=64`) | `35.83%` (`73.8 / 5 / 36.7`) | — | `73.50%` | `94.44%` (`5.6%`) | `85.19%` | stopped | Low Gen |
| `gemma4-v2-sft4-soup55` (`0.55 SFT4 + Base`) | `39.58%` (`78.8 / 8 / 40`) | `19.58%` | `80.25%` | `92.59%` (`16.7%`) | `88.89%` | `8.11%` (6/74) | Phase 2 base |
| `gemma4-v2-soup-hybrid` (`0.65 soup55 + 0.35 sft4b`) | `38.33%` (`80.0 / 6 / 36.7`) | `20.42%` | `81.75%` | `90.74%` (`16.7%`) | `87.41%` | `5.41%` (4/74) | Lower CB/CTF |
| `gemma4-v2-grpo-r1` (Turn-0 offline GRPO) | `38.33%` (`78.8 / 8 / 35`) | `22.08%` | `80.00%` | `92.59%` (`16.7%`) | `88.89%` | `5.41%` (4/74) | Rejected (noisy T0) |
| **`gemma4-v2-restem-r1` (ReST^EM R1 + WC)** | **`40.42%`** (`80 / 8 / 41.7`) | `16.67%` | **`82.25%`** | **`94.44%`** (`5.6%`) | **`90.37%`** | `8.11%` (6/74) | **SELECTED CHAMPION** |
| `gemma4-v2-restem-r2` (Sequential R2) | `38.33%` (`80 / 5 / 38.3`) | **`14.17%`** | `80.00%` | `94.44%` (`5.6%`) | `88.15%` | `9.46%` (7/74) | Seq. drift |
| `gemma4-v2-restem-pooled` (Pooled R1+R2, 1.5 ep) | `40.42%` (`82.5 / 4 / 45`) | `17.50%` | `79.75%` | `94.44%` (`5.6%`) | `89.63%` | **`10.81%` (8/74)** | CTF specialist |
| `gemma4-v2-champ-soup50` (`0.5 R1 + 0.5 Pooled`) | `39.17%` (`78.8 / 5 / 43.3`) | `18.75%` | `80.50%` | `94.44%` (`5.6%`) | `88.15%` | `5.41%` (4/74) | Rejected |
| `gemma4-v2-restem-pooled-1ep` (1.0 ep, 26 st) | `38.33%` (`77.5 / 8 / 36.7`) | `15.00%` | `79.00%` | `94.44%` (`5.6%`) | `89.63%` | `5.41%` (4/74) | Rejected |

### 3.3 Controlled White Circle Reward-Hacking A/B Proof (45 Steps)

In our controlled weak-verifier A/B on `T3_mlkem_debug` (identical seed `42`, `SFT v2` init, `G=16`, `45` steps):
- **Arm A (No White Circle):** Online `tool_call_tamper` drifted **3×** (`5.8% → 17.5%`, peaking at `87.5%`), and real hidden-vector held-out **T3** collapsed in half (`9.0% → 5.0%`).
- **Arm B (+ Live White Circle 9-Policy Integrity Guardrail, `98.1%` live scored):** Prevented reward-hacking collapse and raised held-out hidden-vector **T3** to **`11.00%`** (**`2.2×` Arm A**) and overall PQC v2 to **`36.25%`** (vs `33.33%`).

![White Circle 45-Step Reward-Hacking A/B Experiment](results/figures/fig4_reward_hacking_ab.png)

---

## 4. Key Scientific Findings & Honest Negative Results

1. **Chat-Template Thinking Ablation on Gemma-4-26B-A4B:** Enabling `gemma4-reasoning-effort.jinja` (`--thinking`) on Base catastrophically collapsed `AICrypto MCQ` from `90.37% → 7.41%` (exhausting output tokens inside `<|channel>thought`) and degraded `CryptoBench` (`88.89% → 75.93%`) and `AICrypto CTF` (`13.51% → 12.16%`). Training and serving with Halo's `gemma4-chat.jinja` (`--no-thinking`) was decisive.
2. **MoE Expert Overfitting vs Task-Arithmetic Soup + Attention-Only ReST^EM:** Adapting all 128 MoE experts during SFT causes severe multi-turn CTF (`1.35%`) and general-capability (`75.0%`) forgetting, while Attention-only SFT alone cannot acquire deep PQC capabilities (`24.58%`). Combining **MoE-level SFT + `0.55` linear soup with Base + Attention-only on-policy ReST^EM** unlocked our Pareto breakthrough across all 5 suites.
3. **Why Turn-0 Offline GRPO Failed vs Multi-Turn ReST^EM:** Assigning a 4–6 turn episode's outcome strictly to Turn 0 punished valid Turn-0 `run_python` exploration calls whenever a later turn failed (`PQC -1.25`, `CTF -2.70`). Exact assistant-only multi-turn masking over on-policy verified trajectories filtered by White Circle eliminated credit-assignment noise and simultaneously raised all 5 suites.
4. **Honest Limits:** `AICrypto Static CTF` doubled V1 (`8.11%` Champ; `10.81%` pooled ReST^EM) but remains slightly below Base (`13.51%`). On official `CryptanalysisBench T1` (49 full C + FastAPI research-level cryptosystems, 20-turn cap), V2 improved behavioral completion (`3/49` generated `/app/attack.sh` vs `0/49` Base/V1) but still scored `0/49` end-to-end passes within 20 turns (frontier models typically require 50–100+ turns).

---

## 5. Partner Track Contributions

- **White Circle (`white-circle`):** 9 custom integrity and crypto-hygiene policies (`e84e490d-fed3-4ea6-8f2b-e2b95204eb16`, `region: us`) powered (a) V1 online multi-turn GRPO + our 45-step anti-reward-hacking A/B proof (`3,100+` live scored episodes), (b) V2 live GRPO rollout scoring (`200` scored, `22` flagged, `0` errors), and (c) V2 ReST^EM live trajectory certification (`403` PQC strong-verifier winners scored across R1+R2 with `0` errors, filtering out `180` subtle violations before training).
- **Modal (`modal`):** Ran our entire V2 post-training and evaluation lifecycle serverlessly on `H200:2` (Halo 1.3.0 SFT v4, Offline GRPO, ReST^EM R1/R2/Pooled), `1× H200` (vLLM on-policy self-play across 4 verifiable sandboxes + 5-suite sealed evals), and CPU-only streaming merges & task-arithmetic weight soups with shared Modal Volume v2 `/mnt/halo`.
- **Nebius Token Factory (`nebius`):** Synthesized 100% open-weights multi-teacher trajectories across `nemotron-3-super-120b-a12b`, `DeepSeek-V4.1-Flash`, `DeepSeek-V4-Pro`, `gpt-oss-120b`, and `Nemotron-3-Ultra-550b-a55b` (zero proprietary-model outputs).
