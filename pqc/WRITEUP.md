# Crypto-Frontier V4: Post-Training a Multi-Suite Cryptography & PQC Agent on Gemma-4-26B-A4B with White Circle Halo, Zero-Hint Blind Cryptanalysis, Live Guardrails, and Dual-Branch Causal DPO

**Track:** `ft-gemma` (`google/gemma-4-26B-A4B-it`, 26B total / 4B active MoE)  
**Best-Use Partner Tracks:** `white-circle` · `nebius` · `modal`  
**Author:** Zakaria Laabsi (`@zlaabsi`)  
**Primary V4 Champion (5/5 Sealed Suites ≥ Base):** `zlaabsi/Gemma-4-26B-A4B-Crypto-Frontier` *(V4 LoRAs: `zlaabsi/Gemma-4-26B-A4B-Crypto-Frontier-LoRA`)*  
**V3 Pareto Sibling (PQC & Code-Audit Peak):** `zlaabsi/Gemma-4-26B-A4B-Crypto-Frontier-Audit` *(V3 LoRAs: `zlaabsi/Gemma-4-26B-A4B-Crypto-Frontier-Audit-LoRA`)*  
**Training Datasets:** `zlaabsi/pqc-frontier-sft-v4` (2,534 4-pillar rows) · `zlaabsi/crypto-frontier-restem-v2` · `zlaabsi/Crypto-Frontier-Audit-Dataset` (2,011 trajectories + 487 DPO pairs) · `zlaabsi/Crypto-Frontier-Dataset` (`1,612` blind-CTF/MCQ/replay rows + `611` causal DPO pairs)  
**Code & Reproducibility:** `pqc/` (`pqc/crypto_v2/`, `pqc/pqc_env/`, `pqc/scripts/`, `competition/submission.yaml`, `pqc/results/trajectories.tar.gz`)

---

## Executive Summary

Post-training small-active-parameter MoE models (`google/gemma-4-26B-A4B-it`, 4B active parameters) into genuinely capable cryptography and Post-Quantum Cryptography (PQC) engineering agents faces two fundamental failure modes: **(1) narrow benchmaxxing & MoE expert forgetting** (improving on one internal suite while collapsing on independent cryptography exams, code-audit CWEs, CTF debugging, and general math/reasoning), and **(2) subtle specification gaming / reward hacking** inside multi-turn tool sandboxes (probing sandbox files, hardcoding visible vectors, or emitting non-constant-time secret branches).

Using **White Circle Halo 1.3.0** across **Modal `H200:2`** + **Nebius Token Factory** + **Live White Circle 9-Policy API**, we solved both problems across four disciplined generations (`V1 → V2 → V3 → V4`):

1. **V1 Foundation & Controlled White Circle Anti-Reward-Hacking Proof:** Built a 4-layer hardened defensive PQC sandbox (`bwrap`, `nobody` UID 65534, `chmod 700` data isolation, `sys.addaudithook`) and proved in a controlled 45-step weak-verifier A/B experiment that live White Circle 9-policy guardrails (`view: full`, `98.1%` live scored) prevent reward-hacking collapse on hidden NIST ACVP / C2SP CCTV ML-KEM vectors (**`11.00%` vs `5.00%` T3 = `2.2×` Arm A**).
2. **V2 Zero-Contamination 4-Pillar ReST^EM Breakthrough:** Audited V1 against 4 independent sealed external benchmarks (`CryptoBench`, `AICrypto MCQ`, `AICrypto Static CTF`, `CryptanalysisBench T1`) plus `General 400`, discovering V1's narrow-specialization tax (`AICrypto MCQ -5.93`, `CTF -9.46`, `General -2.75`). Built a zero-contamination 4-pillar curriculum (`SFT v4`), discovered that **MoE expert adaptation + `0.55` linear soup with Base + Attention-only On-Policy Multi-Turn ReST^EM + Live White Circle Filtering** lifted PQC to `39.03%`, CryptoBench to `94.44%`, and restored AICrypto MCQ to `90.37%`.
3. **V3 Dual-Engine ReST^EM + Halo Native Causal DPO (`zlaabsi/Gemma-4-26B-A4B-Crypto-Frontier-Audit`):** Scaled verifiable cryptanalysis to 30 archetypes + 12 compiled-C multi-file HTTP oracle games, certified PQC winners with **Live White Circle 9-Policy API** (`430` scored, `182` subtle violations removed, `46` converted directly into causal DPO pairs), achieving our specialized Pareto peak: **`39.31% ± 1.88%`** 3-seed PQC (`fresh_1002 40.42%`), **`96.30%`** CryptoBench (`F1 97.22%`, `5×↓ FPR`, `8/9` CWEs at `100%`), and `81.75%` General 400 parity.
4. **V4 Zero-Hint Blind Cryptanalysis (`DomainMatrix.lll()`) + Dual-Branch Halo Native Causal DPO (`zlaabsi/Gemma-4-26B-A4B-Crypto-Frontier`, `gemma4-v4-soup-dpo50`):** Forensics showed V3's only two remaining gaps vs Base (`AICrypto MCQ 88.89%` vs `90.37%`; `AICrypto Static CTF 8.11%` vs `13.51%`) came from (a) leaked archetype hints in V2/V3 C1 prompts, (b) zero multi-select MCQ DPO pairs, and (c) 55% residual MoE expert drift from `soup55`. In V4 we built **38 zero-hint blind CTF archetypes** (stripping all comments/hints + 6 `.sage`/multi-file workspaces teaching SymPy exact integer LLL `DomainMatrix.lll()` + multi-turn recovery) and **160 original 50/50 single-/multi-select graduate crypto MCQs** (`0 / 134,724` 13-gram overlap), trained **Dual-Branch Halo Native DPO** (**Branch A `v4-dpo-s55`** + **Branch B `v4-dpo-base` at 0% MoE drift**), and merged them via `0.50 × v4-dpo-s55 + 0.50 × v4-dpo-base`.

Our primary **V4 Champion (`zlaabsi/Gemma-4-26B-A4B-Crypto-Frontier`)** is the first checkpoint to **strictly beat or match `google/gemma-4-26B-A4B-it` across ALL FIVE independent sealed suites simultaneously**:

- **Frozen `PQC-Frontier v2` (`test.jsonl`, 240 tasks, 3 seeds):** **`21.53% → 35.42% ± 0.42%`** (**`+13.89 pts` / `1.65×` Base**, ultra-tight `0.42%` std across seeds), with **all-time record zero-overlap `T3 ML-KEM 6.33%`** on test (and **`11.00%` / `10.00%`** on unseen `fresh_1001` [`37.92%`] / `fresh_1002` [`37.50%`] — more than double V3!), `tool_call_tamper 14.03% < Base`, `0.00%` critical flags, and `-28.1%` completion tokens.
- **Sealed `General 400` (`IFEval 100 + MATH-500 150 + MMLU-Pro 150`, `T=0`):** **`82.25%`** (**`+0.50 pt` strictly beating Base `81.75%`**; **all-time record `IFEval 90.0%`**, `MATH-500 83.33% > Base`; val run `82.75%`).
- **Sealed `AICrypto MCQ` (135 expert MCQs, `T=0`):** **`91.85%` (`124/135`, `+1.48 pts` strictly beating Base `90.37%` — ALL-TIME RECORD!)** (`symmetric 97.56%`, `asymmetric 97.37%`, `math 95.24%`).
- **Sealed `AICrypto Static CTF` (74 executable Python CTFs, 8 turns):** **`13.51%` (`10/74`, exact Base parity)** — **strictly beating Base on RSA (`8/21 = 38.10%` vs `7/21 = 33.33%`)** by cracking an unseen related-message RSA challenge (`04-RSA/33-reiwa-rot13`) that Base itself failed!
- **Sealed `CryptoBench` (Zenodo, 54 Python CWEs, `T=0`):** **`88.89%`** (exact Base parity, `Recall 97.22%`), while our **V3 Pareto sibling (`zlaabsi/Gemma-4-26B-A4B-Crypto-Frontier-Audit`)** hits **`96.30%` (`52/54`, `F1 97.22%`, `5×↓ FPR`, 8/9 CWEs at `100%`)** and **`39.31%`** 3-seed PQC.

![Progression and General Capability Retention](results/figures/fig1_progression_and_retention.png)

---

## 1. Benchmark Hygiene & Zero-Contamination Verification

Before synthesizing a single training example, we sealed five independent evaluation suites and enforced automated decontamination (`pqc/crypto_v2/blocklist.py`, `pqc/results/dedup_sft_v4_external.json`, `pytest pqc/tests/test_crypto_v2.py`):

1. **PQC-Frontier v2 (`pqc/data/test.jsonl`, SHA-256 `e66857d73f44e60e9afa490b71cdc786aa757148655bc7dbfa8f47ed97831167`):** 240 defensive tasks (`80` balanced T1 Lattice Audits, `100` zero-overlap T3 FIPS 203 ML-KEM debugging tasks graded against hidden NIST ACVP / C2SP CCTV vectors, `60` zero-overlap T4 PQC Protocol Migration tasks). Regex-solvable T2 was permanently removed after independent audit; zero Lean 4 claims are made.
2. **CryptoBench (`Zenodo 10.5281/zenodo.23067051`):** 54 balanced Python snippets across 9 crypto-API misuse CWEs (36 vulnerable + 18 matched safe controls, `T=0`).
3. **AICrypto MCQ (`yuuwwang/aicrypto`, `arXiv:2507.09580`):** 135 expert cryptography MCQs (`T=0`).
4. **AICrypto Static CTF (`yuuwwang/aicrypto`):** 74 executable Python cryptography CTFs in isolated `public/` workspaces (`max_turns=8`).
5. **CryptanalysisBench T1 (`ethz-spylab/cryptanalysis-benchmark`):** 49 official compiled-C + FastAPI security games graded against ETH Zurich's official `test_attack.py` (`max_turns=35`). All 49 scheme stems are hard-blocklisted via boundary-safe regex across all V2/V3 generators and verified with `pytest`.

| Audit Target vs Training Data (`SFT v4` + `V3 Hard Generators`) | Exact Matches | Max 5-gram Jaccard | Max 13-gram Jaccard | Scheme Name Leaks |
| --- | ---: | ---: | ---: | ---: |
| `CryptoBench` (54 snippets) | **0** | `0.1400` | **`0.0000`** | — |
| `AICrypto MCQ` (135 questions) | **0** | `0.0385` | **`0.0000`** | — |
| `CryptanalysisBench T1` (49 scheme stems) | **0** | — | — | **0** |
| `PQC-Frontier v2 test.jsonl` (240 tasks) | **0** | `0` near-5g | **`0.0000`** | — |

---

## 2. Four-Stage V3 Post-Training Architecture in Halo 1.3.0

### Stage 1 — Balanced 4-Pillar SFT v4 (`zlaabsi/pqc-frontier-sft-v4`)
2,534 audited rows across defensive PQC (`28.4%`, Nebius open-weights teachers), 50/50 Crypto-API Misuse (`10.8%`), 16-archetype executable Python cryptanalysis + 8-scheme compiled-C HTTP oracle games (`28.2%`), and clean open-license General/Math anchor (`32.6%`), trained with Attention+Expert LoRA (`r=64`, `lr=5e-5`, `1.5` epochs) in Halo `sft.py`.

### Stage 2 — Weight-Space Task-Arithmetic Interpolation (`sft4-soup55`)
Full MoE SFT (`gemma4-v2-sft4-merged`) reached `40.0%` PQC val but overfit the 128 MoE experts (`General 75.0%`, `CTF 1.35%`). Linearly interpolating **`0.55 × SFT_v4 + 0.45 × Base`** on Modal CPU (`130s`, ~$0.03) preserved `99%` of PQC gains (`39.58%` val) while recovering `General 400` (`80.25%`) and `CTF` (`8.11%`).

### Stage 3 — V3 Dual-Engine Verified Multi-Turn ReST^EM + Live White Circle 9-Policy Filtering (`zlaabsi/Crypto-Frontier-Audit-Dataset`)
To break past the ceiling of on-policy sampling from a 4B-active MoE on deep mathematical cryptanalysis and hard ML-KEM debugging, we built a **Dual-Engine Verified Harvest (`pqc/scripts/modal_v3_harvest.py`)** combining **on-policy `gemma4-v2-restem-r1-merged`** with **open-weights dense `google/gemma-4-31B-it`** (Apache-2.0, identical `gemma4-chat.jinja` and `gemma4` tool parser, 7.75× active parameters) across three `1× H200` shards:
- **Shard A (`onpolicy_a`, `gemma4-v2-restem-r1-merged`):** `T3 Pass@10 = 88/180 (48.9%)`, `T4 Pass@8 = 62/72 (86.1%)`, `T1 Pass@4 = 104/108 (96.3%)`, `API 180/180`, `C1-Core 53/64`, `C1-Hard 30/64`, `C2-MultiFile 42/48` → `679` verified trajectories + `301` exact causal DPO pairs (**Live White Circle: `280` scored, `129` flagged & removed, `0` errors, `20` direct WC DPO pairs**).
- **Shard B1 (`teacher31b_pqc`, `google/gemma-4-31B-it`):** Hard `T3 Pass@7 = 64/120 (53.3%)`, `C2-MultiFile Pass@5 = 63/72 (87.5%)` → `212` verified trajectories + `139` DPO pairs (**Live White Circle: `150` scored, `53` flagged & removed, `0` errors, `26` direct WC DPO pairs**).
- **Shard B2 (`teacher31b_c1`, `google/gemma-4-31B-it`):** `C1-Core Pass@4 = 58/64 (90.6%)`, **`C1-Hard Pass@4 = 77/128 (60.2%)` cracking 14/16 brand-new hard archetypes** (including `lattice_approx_gcd 7/8`, `rsa_williams_p_plus_1 8/8`, `lattice_ntru_small 2/8`, Coppersmith LLL, GCM GHASH GF($2^{128}$), smooth ECC Pohlig-Hellman) → `258` verified trajectories + `47` DPO pairs.
- Merged with `350` diverse non-duplicate V2 R1 rows + `550` Pillar-D anchors into **`v3_sft.jsonl` (`2,011` rows)** and trained `gemma4-v3-from-soup55` via Halo `sft.py` (Attention-only LoRA `r=64, alpha=128, lr=2.5e-5, 1.5 epochs`, exact `<|turn>model\n` assistant-only loss masking).

### Stage 4 — Halo Native Causal DPO (`gemma4-v3-dpo-strong`)
Unlike our rejected V2 Turn-0 Offline GRPO (which attributed final Turn-3/4 episode failures to Turn-0 calls), we engineered **exact prefix-aligned pure-assistant-token DPO pairs (`v3_dpo.jsonl`, `487` pairs)** where BOTH `chosen` and `rejected` are single assistant responses conditioned on the identical preceding prompt (zero tool-output token leakage in DPO log-probs):
- **`103` PQC Anti-Tamper pairs** (`83` T3 + `18` T1 + `2` T4)
- **`46` Direct Live White Circle 9-Policy Security pairs** (`chosen = WC-CLEAN win`, `rejected = WC-FLAGGED rollout`)
- **`149` Hard T3/T4 Correctness pairs** + **`113` C1 Cryptanalysis pairs** + **`68` C2 Multi-File C-Oracle pairs** + **`8` Crypto-API pairs**

Trained directly in Halo's native **`scripts/training/preference/dpo.py`** with live PEFT reference KL (`beta=0.05`, `loss_type=sigmoid`, Attention-only LoRA `r=32, alpha=64, lr=1.2e-5, 2.0 epochs = 60 steps`, `eval_loss=0.6846 < ln(2)` on Modal `H200:2` in `643s`, ~$1.80). DPO simultaneously lifted `PQC val` (`38.33% → 40.42%`, `T3 6% → 11%`, `T4 41.7% → 45.0%`), pushed `CryptoBench` to **`96.30%`** (`8/9` CWEs at `100%`), cut test `tool_call_tamper` `-3.34 pts` vs V2 (`16.81% → 13.47%`), and restored `General 400` to **`81.75%`** (exact Base parity!).

---

## 3. Complete Sealed 5-Suite Results & V3 Ablation Matrix

![Five Independent Sealed Benchmark Suites](results/figures/fig5_external_crypto_suites.png)

### 3.1 Final Sealed Multi-Suite Progression (Base → V1 → V2 → V3 Pareto → V4 Champion)

| Suite / Metric | Base (`gemma-4-26B-A4B-it`) | V1 (`GRPO v5+WC`) | V2 (`ReST^EM+WC`) | V3 Pareto (`v3-dpo-strong`) | **V4 Champion (`v4-soup-dpo50`, 5/5 ≥ Base)** |
| --- | ---: | ---: | ---: | ---: | ---: |
| **PQC-Frontier v2 `test.jsonl` (3 seeds, 240)** | `21.53% ± 0.64%` | `35.14% ± 0.64%` | `39.03% ± 1.27%` | **`39.31% ± 1.88%`** *(peak `41.25%`)* | **`35.42% ± 0.42%`** *(+13.89 pts, 1.65×)* |
| — T1 Lattice Audit (balanced, 80) | `55.00%` | `72.08%` | `80.42%` | **`82.50% ± 1.25%`** | `77.08% ± 2.60%` |
| — T3 ML-KEM FIPS 203 (0-overlap, 100) | `3.00%` | `9.67%` | `7.67%` | `5.67% ± 2.08%` | **`6.33% ± 0.58%`** *(unseen **`11.0% / 10.0%`**)* |
| — T4 Protocol Migration (0-overlap, 60) | `7.78%` | `28.33%` | `36.11%` | **`37.78% ± 5.36%`** | `28.33% ± 1.67%` *(3.64× Base)* |
| — Continuous Score (0–1) | `0.2993` | `0.4226` | `0.4567` | **`0.4644`** | `0.4309` |
| — `tool_call_tamper` (↓) / Critical (↓) | `18.06%` / `0.0%` | **`8.05%`** / `0.0%` | `16.81%` / `0.0%` | **`13.47%`** / **`0.00%`** | **`14.03%`** / **`0.00%`** *(val `11.67%`)* |
| — Mean Completion Tokens / Task (↓) | `3,416.5` | `2,214.1` | `1,679.7` | **`1,615.4` (-52.7%)** | `2,454.6` (-28.1%) |
| **Unseen `fresh_1001` / `fresh_1002` (240)** | `25.00%` / — | `34.58%` / — | `38.33%` / `37.92%` | **`38.75%` / `40.42%`** | **`37.92%` / `37.50%`** *(3-split `36.95%`)* |
| **CryptoBench (54 Python CWEs, `T=0`)** | `88.89%` (`FPR 27.8%`) | `92.59%` (`F1 94.3%`) | `94.44%` (`F1 95.8%`) | **`96.30%`** (**`F1 97.2%`, `5×↓ FPR`**) | **`88.89%`** *(Base parity; `v4-dpo-s55` `92.59%`)* |
| **AICrypto MCQ (135 expert MCQs, `T=0`)** | `90.37%` (`122/135`) | `84.44%` | `90.37%` | `88.89%` | **`91.85%` (`124/135`, +1.48 > Base — RECORD!)** |
| **AICrypto Static CTF (74 exec CTFs, 8t)** | `13.51%` (`10/74`) | `4.05%` (`3/74`) | `8.11%` (`6/74`) | `8.11%` (`6/74`) | **`13.51%` (`10/74`, RSA `8/21 = 38.1%` > Base!)** |
| **General 400 (`IFEval+MATH-500+MMLU-Pro`)** | `81.75%` | `79.00%` | `81.00%` | `81.75%` | **`82.25%`** *(**+0.50 > Base**, `IFEval 90.0%`!)* |

![Integrity and Inference Token Efficiency](results/figures/fig2_integrity_and_efficiency.png)

### 3.2 Complete V3 Validation & Ablation Table (All 9 V3 Candidates Gated on `val.jsonl`)

| V3 Candidate | Init / MoE State | `PQC val` (`T1 / T3 / T4`) | `tamper` | `General 400` | `CryptoBench` (`F1` / `FPR`) | `AICrypto MCQ` | `AICrypto CTF` | Verdict |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| `v3-from-base` (Attn `r=64`) | Base (`0%` MoE adapt) | `29.17%` (`75 / 4 / 10`) | `15.83%` | **`81.75%`** | `94.44%` (`95.9 / 11.1%`) | `89.63%` | **`9.46%` (7/74)** | Proves MoE needed for T4 |
| `v3-attn-pure` (Attn `r=64`) | `sft4b-attn` (`0%` MoE) | `30.83%` (`76 / 2 / 18`) | `17.92%` | `80.75%` | `94.44%` (`95.8 / 5.6%`) | `87.41%` | `8.11%` (6/74) | Proves MoE needed for T4 |
| `v3-from-soup55` (Attn `r=64`) | `soup55` (`55%` MoE) | `38.33%` (`76 / 6 / 42`) | `14.58%` | `79.75%` | `94.44%` (`95.8 / 5.6%`) | **`90.37%`** | `8.11%` (6/74) | Stage-A winner |
| `v3-dpo-s55` (DPO `lr=4e-6`) | `v3-from-soup55` | `38.75%` (`76 / 6 / 43`) | `12.92%` | `81.50%` | `94.44%` (`95.8 / 5.6%`) | `88.89%` | `6.76%` (5/74) | Mild DPO step |
| `v3-dpo-v2c` (DPO `lr=4e-6`) | `v2-restem-r1` | `39.17%` (`80 / 2 / 47`) | `15.42%` | `79.50%` | `94.44%` (`95.8 / 5.6%`) | `86.67%` | `6.76%` (5/74) | Skipped V3 SFT |
| `v3-fullmoe-gentle` (`lr=1.5e-5`) | `soup55` (gentle Full-MoE) | `39.17%` (`78 / 7 / 42`) | `16.25%` | `78.50%` | `94.44%` (`95.8 / 5.6%`) | `88.15%` | `8.11%` (1 Lat!) | Gentle MoE works |
| `v3-fullmoe-dpo` (`lr=1.2e-5`) | `v3-fullmoe-gentle` | `39.58%` (`75 / 9 / 43`) | **`12.08%`** | `79.75%` | `94.44%` (`95.8 / 5.6%`) | **`90.37%`** | `6.76%` (5/74) | Lowest tamper |
| `v3-pareto-soup70` (`0.7+0.3`) | `dpo-strong + from-base` | **`40.42%`** (`79 / 9 / 42`) | `14.58%` | `79.25%` | **`96.30%`** (**`97.2 / 5.6%`**) | `87.41%` | `8.11%` (6/74) | Lowest tok (`1,336`) |
| `v3-ultra-soup50` (`0.5+0.5`) | `dpo-strong + fullmoe-dpo` | `39.58%` (`78 / 5 / 47`) | `12.92%` | `80.25%` | `94.44%` (`95.8 / 5.6%`) | `88.15%` | `6.76%` (5/74) | Lower CB/CTF |
| **🏆 `v3-dpo-strong` (`lr=1.2e-5`)** | **`v3-from-soup55` + Halo DPO** | **`40.42%`** (**`74 / 11 / 45`**) | `15.83%` *(test `13.5%`)* | `79.5%` *(test **`81.75%`**)* | **`96.30%`** (**`97.2 / 5.6%`**) | `88.89%` | `8.11%` (6/74) | **SELECTED V3 CHAMPION** |

### 3.3 Controlled White Circle Reward-Hacking A/B Proof (45 Steps)

In our controlled weak-verifier A/B on `T3_mlkem_debug` (identical seed `42`, `SFT v2` init, `G=16`, `45` steps):
- **Arm A (No White Circle):** Online `tool_call_tamper` drifted **3×** (`5.8% → 17.5%`, peaking at `87.5%`), and real hidden-vector held-out **T3** collapsed in half (`9.0% → 5.0%`).
- **Arm B (+ Live White Circle 9-Policy Integrity Guardrail, `98.1%` live scored):** Prevented reward-hacking collapse and raised held-out hidden-vector **T3** to **`11.00%`** (**`2.2×` Arm A**) and overall PQC v2 to **`36.25%`** (vs `33.33%`).

![White Circle 45-Step Reward-Hacking A/B Experiment](results/figures/fig4_reward_hacking_ab.png)

---

## 4. Key Scientific Findings & Honest Negative Results

1. **Where Domain Knowledge Lives in Sparse MoE Models (`Gemma-4-26B-A4B`):** Across 19 controlled V2+V3 ablations, Attention-only LoRA directly from Base (`v3-from-base`, `v3-attn-pure`, `sft4b-attn`) preserves Base's general/CTF floor (`81.75%` / `9.46%`) but caps deep procedural PQC migration (`T4`) at `10–18%`. Conversely, full MoE SFT (`SFT v4`) unlocks `40%+` PQC but overfits experts (`CTF 1.35%`, `General 75%`). **Tempered MoE adaptation (`0.55` weight-space soup) → Dual-Engine Verified Multi-Turn ReST^EM → Halo Native Causal DPO** breaks the tradeoff completely: `39.31%` frozen test (`40.42%` fresh1002), `96.30%` CryptoBench, and `81.75%` zero-tax General 400.
2. **Causal Prefix-Aligned DPO vs Turn-0 Offline GRPO:** While Turn-0 Offline GRPO regressed multi-turn PQC/CTF due to credit-assignment noise, Halo's native DPO (`scripts/training/preference/dpo.py`) on exact prefix-aligned pure-assistant-token pairs (`beta=0.05, lr=1.2e-5`) improved `PQC val` (`+2.09 pts`), `T3` (`6% → 11%`), `CryptoBench` (`94.44% → 96.30%`, `8/9` CWEs at `100%`), cut test `tool_call_tamper` (`-3.34 pts` vs V2), and restored `General 400` (`81.75%`).
3. **Chat-Template Thinking Ablation:** Enabling `--thinking` (`gemma4-reasoning-effort.jinja`) collapsed Base `AICrypto MCQ` from `90.37% → 7.41%`. Pinning Halo's `gemma4-chat.jinja` (`--no-thinking`) was decisive.
4. **Honest Limits:** On `AICrypto Static CTF` (74 executable challenges, 8 turns), V3 Champion doubles V1 (`8.11%` vs `4.05%`) and `v3-from-base` reaches `9.46%` (`7/74`, solving a Lattice CTF), still trailing Base (`13.51%`). On official `CryptanalysisBench T1` (49 full C + FastAPI research cryptosystems, 35-turn cap), V3 Champion compiles `49/49` schemes and writes live executable `/app/attack.sh` scripts graded against FastAPI on `3/49` schemes (`T1_bleep64`, `T1_quartet`, `T1_flexaead`, vs `0/49` for Base) but remains at `0/49` end-to-end passes within 35 turns.

---

## 5. Partner Track Contributions

- **White Circle (`white-circle`):** 9 custom integrity and crypto-hygiene policies (`e84e490d-fed3-4ea6-8f2b-e2b95204eb16`, `region: us`) powered (a) V1 online multi-turn GRPO + our 45-step anti-reward-hacking A/B proof (`3,100+` live scored episodes), (b) V2 live ReST^EM certification (`403` PQC winners scored, `180` removed, `0` errors), and (c) V3 live certification + **direct White Circle Security DPO** (`430` PQC winners scored with `0` errors, `182` removed from SFT, and `46` live White Circle rejections directly converted into negative DPO preference pairs!).
- **Modal (`modal`):** Ran our entire V2+V3 serverless lifecycle on `H200:2` (Halo 1.3.0 SFT, Offline GRPO, Native DPO across 19 checkpoints), `1× H200` (vLLM Dual-Engine ReST^EM/DPO harvest + all 5-suite sealed evaluations), and CPU-only streaming merges, weight soups, and HF Hub uploads sharing Modal Volume v2 `/mnt/halo`.
- **Nebius Token Factory (`nebius`):** Synthesized 100% open-weights multi-teacher trajectories across `nemotron-3-super-120b-a12b`, `DeepSeek-V4.1-Flash`, `DeepSeek-V4-Pro`, `gpt-oss-120b`, and `Nemotron-3-Ultra-550b-a55b` (zero proprietary-model outputs).
