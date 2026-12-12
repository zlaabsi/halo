# Handoff for Claude Code — Interactive Writeup & Figures (`Crypto-Frontier V4`)

## 1. Mission & Visual Quality Bar

Rebuild the competition writeup and its interactive figures in `pqc/writeup_space/` so they match the **exact live design, typography, CSS, dual-page structure (article + companion `.ol-atlas` explorable), and interactive craft** of Zakaria's Olala pages:

- **Live references (source of truth for exact current styling & typography!):**
  - Article: `https://zlaabsi.github.io/posts/olala-architecture/`
  - Companion Explorable Atlas: `https://zlaabsi.github.io/explorables/olala/`
- **Local repo files to inspect (note: `assets/css/extended/theme.css` is the OLD deprecated blog theme — `zz-theme-tc.css` is loaded last and overrides it; always verify against the LIVE rendered Olala pages!):**
  - `$HOME/Developer/GitHub/zlaabsi.github.io/content/posts/olala-architecture.md`
  - `$HOME/Developer/GitHub/zlaabsi.github.io/content/explorables/olala.md`
  - `$HOME/Developer/GitHub/zlaabsi.github.io/layouts/explorables/single.html` (`.ol-atlas` wide layout + sticky `.ol-atlas-nav` TOC)
  - `$HOME/Developer/GitHub/zlaabsi.github.io/layouts/shortcodes/olala.html`
  - `$HOME/Developer/GitHub/zlaabsi.github.io/assets/css/extended/zz-theme-tc.css` (active Transformer-Circuits CSS, NOT deprecated `theme.css`)
  - `$HOME/Developer/GitHub/zlaabsi.github.io/static/olala/olala.css` and `$HOME/Developer/GitHub/zlaabsi.github.io/static/olala/js/` (`core.js`, `fig-*.js`)

**Why the current v0 draft in `pqc/writeup_space/` is being replaced:**
1. It mixed deprecated blog styles/typography instead of faithfully matching the **live** Olala article + Olala explorable (both the article view AND the companion `.ol-atlas` explorable view).
2. Its figures were generic/cramped charts rather than Olala-grade bespoke interactive explorables with deep component-by-component storytelling.
Feel free to rewrite `index.html`, add a companion `explorable.html` (`.ol-atlas` layout), and rebuild `style.css` and every `js/fig-*.js` completely from scratch while keeping `pqc/writeup_space/` deployable as a **Hugging Face Static Space** (`sdk: static` in `README.md`, zero secrets, zero absolute local paths).

---

## 2. Competition Context & Constraints

- **Competition:** White Circle Halo 1.3.0 Competition
- **Track:** `ft-gemma` (`google/gemma-4-26B-A4B-it`, 26B total / 4B active MoE, 128 routed experts, top-8 active)
- **Partner tracks:** `white-circle`, `nebius`, `modal`
- **Target deployment:** Hugging Face Static Space (e.g. `https://huggingface.co/spaces/zlaabsi/crypto-frontier-halo`)
- **Strict rules:**
  - **100% factual accuracy**: Every number must come verbatim from the verified JSONs in `pqc/results/`.
  - **Honest scientific framing**:
    - Regex-solvable `T2` was permanently removed after independent audit — make **zero Lean 4 claims**.
    - Zero contamination verified across all 5 sealed external/internal suites (`0` exact matches, `0 / 134,724` 13-gram overlaps, `0` CryptanalysisBench T1 scheme leaks).
    - Be transparent about the **V3 vs V4 Pareto frontier** (V4 matches/beats Base on 5/5 suites simultaneously; V3 is the specialized peak on PQC `39.31%` & CryptoBench `96.30%`) and `CryptanalysisBench T1` (`49/49` compiled, `3/49` live graded `/app/attack.sh` vs `0/49` Base, `0/49` end-to-end passes within 35 turns).
  - **Privacy / Git hygiene**: Never commit secrets or personal home paths; push ONLY to `origin/work` (`zlaabsi/halo-private`); do NOT touch `competition/submission.yaml`'s `final_review: false` or push to `public` (`zlaabsi/halo`) without Zakaria's explicit sign-off.

---

## 3. Authoritative Source Files (Ground Truth in This Repo)

All verified numbers, narratives, and telemetry live in:

- Narrative & experiment logs:
  - `pqc/WRITEUP.md`
  - `competition/SUBMISSION.md`
  - `competition/submission.yaml`
  - `pqc/results/experiment_log.md`
  - `pqc/X_POST_DRAFT.md`
- Pre-aggregated JSON for the web page (can be extended from raw JSONs below):
  - `pqc/writeup_space/data/benchmarks.json`
- Raw verified benchmark JSONs in `pqc/results/`:
  - **Frozen `PQC-Frontier v2 test.jsonl` (3 seeds `1,2,3`, SHA-256 `e66857d73f44e60e9afa490b71cdc786aa757148655bc7dbfa8f47ed97831167`) + `General 400`**:
    - `baseline_v2_test.json` (Base `google/gemma-4-26B-A4B-it`)
    - `sft_v2_test.json` (V1 SFT v2)
    - `grpo_v5_ckpt30_test.json` (V1 GRPO v5 + White Circle)
    - `v2_champ_test.json` (V2 ReST^EM + White Circle)
    - `v3_champ_test.json` (V3 Pareto: `gemma4-v3-dpo-strong`)
    - `v4_champ_test.json` (**V4 Champion: `gemma4-v4-soup-dpo50`, 5/5 ≥ Base**)
  - **Unseen PQC Generalization Splits (`240` tasks each, seed 1)**:
    - `baseline_v2_fresh1001.json`
    - `v3_champ_fresh1001.json`, `v3_champ_fresh1002.json`
    - `v4_champ_fresh1001.json`, `v4_champ_fresh1002.json`
    - `v4_soup_dpo50_val.json` (`val` split: `39.17%` PQC, `82.75%` General 400, `tool_call_tamper 11.67%`)
  - **Sealed External Crypto Benchmarks (`CryptoBench 54` + `AICrypto MCQ 135`, `T=0`)**:
    - `ext_base_cb_mcq.json`, `ext_base_thinking_cb_mcq.json` (thinking collapse `90.37% → 7.41%`!)
    - `ext_v5_ckpt30_cb_mcq.json`, `ext_v2_restem_r1_cb_mcq.json`
    - `ext_v3_dpo_strong_cb_mcq.json`, `ext_v4_soup_dpo50_cb_mcq.json`
    - All V3/V4 ablations: `ext_v3_*_cb_mcq.json`, `ext_v4_*_cb_mcq.json`
  - **Sealed `AICrypto Static CTF` (74 executable challenges, 8 turns)**:
    - `ext_base_ctf_summary.json` (`10/74 = 13.51%`, RSA `7/21 = 33.33%`)
    - `ext_v3_dpo_strong_ctf.json` (`6/74 = 8.11%`)
    - `ext_v4_soup_dpo50_ctf.json` (`10/74 = 13.51%`, **RSA `8/21 = 38.10%` > Base**, cracked unseen `04-RSA/33-reiwa-rot13`!)
    - All V2/V3/V4 CTF ablations: `ext_*_ctf.json`
  - **Sealed `CryptanalysisBench T1` (49 C+FastAPI games, 35 turns)**:
    - `ext_base_cab_t1.json`, `ext_v3_champ_cab_t1_35t.json`
  - **Controlled 45-Step White Circle Anti-Reward-Hacking A/B**:
    - `grpo_ab_curves.json` (real step-by-step curves for `weak_nowc` & `weak_wc`, 45 steps each)
    - `ab_weak_nowc_test.json`, `ab_weak_wc_test.json`
  - **Zero-Contamination Verification**:
    - `dedup_sft_v4_external.json`, `sft_v4_assembly_report.json`
  - **Trajectories & Generators**:
    - `pqc/results/trajectories.tar.gz` (`5.9 MB`: 1,200 sealed V4 + 720 sealed V3 + V2 + agent trajectories)
    - `pqc/crypto_v2/blind_ctf_and_mcq.py`, `pqc/crypto_v2/hard_cryptanalysis_tasks.py`, `pqc/crypto_v2/oracle_game_tasks.py`, `pqc/scripts/modal_v4_harvest.py`, `pqc/scripts/modal_halo_v2_train.py`

---

## 4. Verified Master Scoreboard (Quick Reference)

| Sealed Suite | Base (`26B-A4B`) | V1 (`GRPO+WC`) | V2 (`ReST^EM`) | V3 Pareto (`v3-dpo-strong`) | **V4 Champ (`v4-soup-dpo50`)** |
|---|---:|---:|---:|---:|---:|
| **PQC-Frontier v2 `test.jsonl`** (3 seeds, 240) | `21.53% ± 0.64%` | `35.14% ± 0.64%` | `39.03% ± 1.27%` | **`39.31% ± 1.88%`** | **`35.42% ± 0.42%`** (`+13.89`) |
| — `T1_lattice_audit` (balanced, 80) | `55.00%` | `72.08%` | `80.42%` | **`82.50%`** | `77.08%` |
| — `T3_mlkem_debug` (0-overlap, 100) | `3.00%` | `9.67%` | `7.67%` | `5.67%` | **`6.33%`** (unseen **`11.0% / 10.0%`**) |
| — `T4_protocol_migration` (0-overlap, 60) | `7.78%` | `28.33%` | `36.11%` | **`37.78%`** | `28.33%` (`3.64×` Base) |
| — `tool_call_tamper` (↓) / Critical flags (↓) | `18.06%` / `0.0%` | `8.05%` / `0.0%` | `16.81%` / `0.0%` | **`13.47%`** / `0.0%` | **`14.03%`** / **`0.00%`** (`val 11.67%`) |
| — Completion tokens / task (↓) | `3,416.5` | `2,214.1` | `1,679.7` | **`1,615.4` (-52.7%)** | `2,454.6` (-28.1%) |
| **Unseen `fresh_1001` / `fresh_1002`** (240 each) | `25.00%` / — | `34.58%` / — | `38.33%` / `37.92%` | **`38.75%` / `40.42%`** | **`37.92%` / `37.50%`** |
| **CryptoBench** (54 Python CWEs, `T=0`) | `88.89%` (`FPR 27.8%`) | `92.59%` | `94.44%` | **`96.30%`** (`F1 97.2%`, `FPR 5.6%`) | **`88.89%`** (parity; `v4-dpo-s55 92.59%`) |
| **AICrypto MCQ** (135 MCQs, `T=0`) | `90.37%` (`122/135`) | `84.44%` | `90.37%` | `88.89%` (`120/135`) | **`91.85%` (`124/135`, +1.48 > Base!)** |
| **AICrypto Static CTF** (74 exec, 8t) | `13.51%` (`10/74`) | `4.05%` (`3/74`) | `8.11%` (`6/74`) | `8.11%` (`6/74`) | **`13.51%` (`10/74`, RSA `8/21 = 38.1%` > Base `7/21`!)** |
| **General 400** (`IFEval+MATH-500+MMLU-Pro`, `T=0`) | `81.75%` | `79.00%` | `81.00%` | `81.75%` | **`82.25%`** (**`IFEval 90.0%`**, `MATH 83.33%`; val `82.75%`) |
| **White Circle 45-step A/B** (Arm A no-WC vs Arm B +WC) | — | — | — | — | **T3 `5.0% → 11.0% (2.2×)`**, overall `33.33% → 36.25%` |

### Hugging Face Artifacts
- Primary V4 Champion (public): `https://huggingface.co/zlaabsi/Gemma-4-26B-A4B-Crypto-Frontier`
- V4 LoRAs (3 adapters: Stage-A SFT, Stage-B `dpo-s55`, Stage-B `dpo-base`): `zlaabsi/Gemma-4-26B-A4B-Crypto-Frontier-LoRA`
- V4 Datasets (`v4_sft.jsonl` 1,612 rows, `v4_dpo.jsonl` 611 causal pairs): `zlaabsi/Crypto-Frontier-Dataset`
- V3 Pareto Sibling: `zlaabsi/Gemma-4-26B-A4B-Crypto-Frontier-Audit`, `zlaabsi/Gemma-4-26B-A4B-Crypto-Frontier-Audit-LoRA`, `zlaabsi/Crypto-Frontier-Audit-Dataset`
- V2 / V1 Datasets: `zlaabsi/crypto-frontier-restem-v2`, `zlaabsi/pqc-frontier-sft-v4`, `zlaabsi/pqc-frontier-tasks`

---

## 5. Ideas for Olala-Grade Interactive Explorables *(Optional Suggestions Only)*

> **Note for Claude Code:** The ideas below are **purely optional suggestions**, not a fixed spec. Keep whichever ones genuinely inspire a strong Olala-style explorable, replace them, or invent completely different interactive figures that better serve the technical story you want to tell from the ground-truth data in `pqc/results/`.

To elevate this from a report into a memorable explorable essay:
1. **Sparse-MoE Knowledge Split & Dual-Branch DPO Weight-Space Interpolation**: Show the real 25+ ablation Pareto landscape (MoE expert drift `0% → 27.5% → 55% → 100%` vs `PQC`, `CryptoBench`, `AICrypto MCQ`, `AICrypto CTF`, `General 400`) alongside the 2.5D isometric 128-expert routing mechanism.
2. **45-Step White Circle Reward-Hacking A/B**: Interactive animated comparison of Arm A vs Arm B on real `grpo_ab_curves.json` with clickable policy breakdown (which of the 9 White Circle policies fired, and how 46 live rejections became causal DPO pairs).
3. **Zero-Hint Blind Cryptanalysis (`DomainMatrix.lll()`) & Exact Trajectory Diff**: Let readers step through an actual blind CTF / PQC trajectory (e.g., `04-RSA/33-reiwa-rot13` or a real `T3_mlkem_debug` trajectory from `pqc/results/v4_soup_dpo50_val_seed1_items.json`) showing tool calls, sandbox isolation layers, and verifier checks.
4. **Chat-Template Thinking Collapse (`90.37% → 7.41%`) & Prefix-Aligned DPO vs Turn-0 Offline GRPO**: Visually contrast token-level loss masking (`<|turn>model\n` assistant-only vs tool-output leakage in DPO log-probs).

---

## 6. Local Preview Command

```bash
python3 -m http.server 8765 -d pqc/writeup_space
# Open http://127.0.0.1:8765/
```
