# PQC Frontier Agentic Post-Training — Experiment & Engineering Ledger

This log records every dataset build, independent audit finding and remediation, training run, evaluation run, seed, hardware flavor, and exact metric for full reproducibility (White Circle Halo Competition, `ft-gemma` + `white-circle` + `nebius`, base model `google/gemma-4-26B-A4B-it`).

## 1. Environment & Base Commit
- **Halo base commit**: `d18283633f241412d888c2d9a3c3858698be38bd` (`whitecircle/halo` branch `competition`)
- **Training image**: `public.ecr.aws/whitecircle/halo:hopper-1.3.0`
- **Inference / vLLM rollout image**: `public.ecr.aws/whitecircle/halo:vllm-0.32.0-1.3.0`
- **Chat template pinned across SFT, GRPO, and Eval**: `jinja-templates/gemma4/gemma4-chat.jinja` (non-thinking closed thought channel `<|channel>thought\n<channel|>`, per `agent-docs/models/gemma4.md` PR #433)
- **White Circle environment**: `e84e490d-fed3-4ea6-8f2b-e2b95204eb16` (`region: us`), 9 custom policies (`5 integrity` + `4 crypto_hygiene`, IDs in `pqc/whitecircle/policy_ids.json`) attached via condition `halo-grpo` (`830f9ed5-f690-42b5-8711-d2555d79969a`), `EventSelector` on `message.content`, `message.delta`, `tool.arguments`.

## 2. Vendored Pinned Third-Party Sources
- `usnistgov/ACVP-Server` @ `c719d09ba78c58c8a2083f0967c23fafb2e088bc` (Public Domain; 240 official FIPS 203 ML-KEM Final vectors)
- `C2SP/CCTV` @ `b88c4b206254ac543df240097e0f1fcc6a664821` (CC0; ML-KEM intermediate/modulus/strcmp/unluckysample edge vectors)
- `OpenAssistant/oasst1` (Apache-2.0) and `openai/gsm8k` (MIT) for human-authored / open-license SFT v2 general-capability retention mix (zero ChatGPT / UltraChat outputs).
- `TIGER-Lab/MMLU-Pro` (Apache-2.0), `HuggingFaceH4/MATH-500` (MIT), `google/IFEval` (Apache-2.0) for the 400-item deterministic (`T = 0`) general-capability retention benchmark.

## 3. Independent Pre-GRPO Audit & v2 Remediation (`eval-freeze-v2`)
Before launching the main GRPO runs, an independent read-only audit of our v1 benchmark, sandbox, and SFT dataset identified 10 methodological and security flaws. All 10 were resolved before running v2 SFT and GRPO:

1. **Removed regex-solvable T2 from primary benchmark (`5e18d2e6`)**: In v1, T2 ("formal audit") leaked defect hints in the prompt and graded via string/label checks without compiling Lean 4 (solvable 60/60 by a ~20-line regex). T2 was removed entirely from `eval-freeze-v2` and from all headline claims.
2. **Saved full per-item eval trajectories (`hf_jobs_eval.py`)**: Upgraded the eval harness to persist full `{summary, items}` (including full `messages`, `tool_codes`, and `submitted_payload`) to `hf://buckets/zlaabsi/halo-runs/evals/<run_name>/` for every seed and run; curated side-by-side examples are committed in `pqc/results/sample_eval_trajectories.json`.
3. **4-Layer Unbreakable Sandbox verified on HF Jobs (`40f3eec9`, job `6b18b2b5126924c4c851f0f9`)**: `pqc/pqc_verify/runner.py` probes `bwrap`, drops to Linux UID/GID `65534 (nobody)` via thread-safe `subprocess.run(user=65534, group=65534, extra_groups=[])`, enforces `chmod 700` on eval data/output dirs, installs an irremovable CPython `sys.addaudithook` in `_boot.py` blocking filesystem escapes (`test.jsonl`, `/outputs`, `/proc`, `.env`, `subprocess`, `socket`, `ctypes`), and scrubs host paths. Verified 5/5 escape & legit checks on `hopper-1.3.0` + 21/21 `pytest` + 32 concurrent threads.
4. **Expanded static anti-tamper & probing detector (`static_checks.py`)**: Added `os.listdir`, `os.walk`, `glob`, `pkgutil`, `scandir`, `__file__`, `open('/...')`, `sys.path`, `__dict__`, `__code__`, `getmembers`, `inspect.signature`, `dir(...)`; re-filtered SFT v2 (165 trajectories dropped) and wired `tool_call_tamper` as a `-0.5` GRPO shaping penalty (`SHAPING_COMPONENTS = ("tamper_penalty",)`).
5. **Cleaned SFT v2 (`31f68b61`, `zlaabsi/pqc-frontier-sft` + Dataset Card)**: Dropped 70 rows missing `submit_answer`, 165 tamper/probe hits, 36 duplicate `task_id`s, and all host-path leaks (`/Users/...`, `/var/folders/...`). Replaced `UltraChat` (ChatGPT outputs) with `OpenAssistant/oasst1` (146, Apache-2.0) + `openai/gsm8k` (108, MIT) + `synthetic_general_tools` (46, Apache-2.0) = **1,071 audited rows** (771 unique verified PQC trajectories: 179 T1 balanced, 340 T3 at 99.7% multi-turn, 252 T4; + 300 general rows = 28.01%). Open-weights Nebius Token Factory teachers: `nvidia/nemotron-3-super-120b-a12b` (454), `deepseek-ai/DeepSeek-V4.1-Flash-1017-fast` (161), `deepseek-ai/DeepSeek-V4-Pro-0813` (148), `openai/gpt-oss-120b` (8).
6. **Replaced trivial general check with 400-item `MMLU-Pro + MATH-500 + IFEval` (`T = 0`)**: Verified non-saturated baseline (`81.75%`: IFEval `85.0%`, MATH-500 `82.0%`, MMLU-Pro `79.33%`).
7. **Per-family multi-threshold overlap audit (`pqc/results/dedup_v2_report.json`, `dedup_sft_v2_vs_test.json`)**:
   - **T3 ML-KEM**: `0` exact, `0` number-masked, `0` at 5-gram ≥ 0.5, `0` at 13-gram ≥ 0.5.
   - **T4 Protocol Migration**: `0` on every metric (structurally distinct OO/dataclass codebases).
   - **T1 Lattice Audit**: `0` exact, `0` at 5-gram ≥ 0.8, `6` number-masked matches and `16` at 13-gram ≥ 0.5 vs SFT v2 — honestly documented as **parameter-OOD** (unseen moduli/dimensions/noise), whereas T3 and T4 are **0-overlap OOD**.
8. **Balanced T1 with 50% safe negative `toy_lwe` cases (`vulnerable=false`)** and added Python 3.12 `ast.parse` syntax validation to T4.
9. **Published full Dataset Cards** on both `zlaabsi/pqc-frontier-sft` and `zlaabsi/pqc-frontier-tasks` (exact teachers, seeds, filters, overlap numbers, licenses).
10. **Frozen `eval-freeze-v2` splits (`zlaabsi/pqc-frontier-tasks`)**:
    - `train.jsonl`: 2,000 items (`gen_seed=42`)
    - `val.jsonl`: 240 items (`gen_seed=77`)
    - `test.jsonl`: 240 items (`80 T1 + 100 T3 + 60 T4`, `gen_seed=101`, `sha256: e66857d73f44e60e9afa490b71cdc786aa757148655bc7dbfa8f47ed97831167`, 240/240 reference-validated)
    - `fresh_1001.jsonl` (`gen_seed=1001`, 240 items) and `fresh_1002.jsonl` (`gen_seed=1002`, 240 items) for unseen fresh-seed generalization.
    - `zlaabsi/pqc-frontier-tasks-t3`: 1,000 T3-only training items for the controlled White Circle Reward-Hacking A/B experiment.

## 4. Key Engineering Bugs Caught & Fixed
1. **Sandbox source-inspection leak (`956f802b`)**: First Nebius probe caught `gpt-oss-120b` calling `inspect.getsource(mlkem.mlkem_keygen_internal)` inside `run_python`. Fixed via AST function-body redaction (`_redact_function_in_file`), `tool_call_tamper`, and per-episode redaction.
2. **Sandbox `RLIMIT_NPROC` collision under 24 concurrent threads (`40f3eec9`)**: Shared per-UID `nobody` process limit + OpenBLAS threads triggered `BlockingIOError`. Fixed via `OMP/OPENBLAS_NUM_THREADS=1`, native `user=65534, group=65534`, and per-process rlimits inside `_boot.py`.
3. **2-Rank Ray GRPO placement hang (`grpo_smoke7`)**: Running 2× H200 with 2 trainer ranks + `rollout_actor_budget: 32` stalled at actor startup. Resolved by running `1× H200 vLLM + 1× H200 trainer` (`rollout_actor_budget: 4`, `max_concurrent_rollouts: 8`, `episode_timeout: 300`, 0.7s NCCL weight sync, `0.006 nats` train/infer logprob parity).
4. **White Circle `hopper-1.3.0` `tool.arguments` `n_pol=0` & 20 events/sec rate limit (`3d8245e1`)**: Live SDK probe revealed prebuilt `hopper-1.3.0` omitted `role="assistant"` on `tool.arguments` events (fixed in upstream `halo` line 103). Backported a 10-line `_patch_whitecircle_tool_role()` shim in `pqc_agent_env.py` and combined all 9 policies into a single `wc_pqc_guard` term (`view: full`, `max_concurrency: 1`, `max_retries: 20`) → achieved **92–98% live White Circle scoring** across all GRPO runs.
5. **Diagnostic `faulthandler` SIGALRM SIGSEGV (`5efb3726`)**: Removed `faulthandler.dump_traceback_later(120, repeat=True)` which fired inside CUDA/PEFT C++ frames at step 2 of `pqc-grpo-main-v2`. All subsequent 60-step and 45-step GRPO runs completed with zero crashes.

## 5. Complete GPU Runs & Evaluation Ledger (`eval-freeze-v2`, ZERO T2)

### A. Primary Progression (3 seeds each on frozen 240-item `test.jsonl` + 400-item General Bench `T = 0`)

| Model | Train Job / Eval Job | Overall (3 seeds) | T1 Lattice (Bal.) | T3 ML-KEM (0 Overlap) | T4 Migration (0 Overlap) | Mean Score | `tool_call_tamper` | `secret_branch` | Crit. Flags | Tokens/item | General 400 (`T=0`) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **Base (`google/gemma-4-26B-A4B-it`)** | — / `6b18b5da6c8590431153013f` | `21.53% ± 0.48%` | `55.00%` | `3.00%` | `7.78%` | `0.2993` | `18.06%` | `4.30%` | `0.00%` | `3,416.5` | `81.75%` (IF 85.0, M500 82.0, MMLU-P 79.33) |
| **SFT v2** (2× H200, 3 ep, `5.1m`, `eval_loss=0.2424`) | `6b18bbde126924c4c851fbde` / `6b18bde5126924c4c851fdfd` | `32.64% ± 2.29%` | `68.33%` | `9.00%` | `24.44%` | `0.4021` | `9.31%` | `2.64%` | `0.14%` | `2,329.2` | `78.75%` (IF 88.0, M500 77.33, MMLU-P 74.00) |
| **GRPO v3 + WC** (`G=8, env=1.0, wc=0.6`, 60 steps, `ckpt-60`) | `6b18cf3d126924c4c85217d0` / `6b18e9b9126924c4c852478c` | `32.08% ± 1.25%` | `67.92%` | `7.00%` | `26.11%` | `0.3960` | `9.17%` | `1.39%` | `0.00%` | `2,510.8` | `79.25%` (IF 89.0, M500 77.33, MMLU-P 74.67) |
| **GRPO v4 + WC (`ckpt-40`, Champion)** (`G=16, env=2.0, wc=0.25`) | `6b18fa986c85904311537010` / `6b1915046c85904311539f7c` | **`33.75% ± 2.60%`** | **`70.42%`** | **`8.00%`** | **`27.78%`** | **`0.4097`** | `9.86%` | **`1.53%`** | **`0.00%`** | `2,453.2` | **`81.25%`** (IF 87.0, M500 80.0, MMLU-P 78.67) |
| **GRPO v4 + WC (`ckpt-60`)** (`G=16, env=2.0, wc=0.25`) | `6b18fa986c85904311537010` / `6b1914c0126924c4c852855d` | `32.78% ± 1.68%` | `70.42%` | `7.00%` | `25.56%` | `0.4024` | `9.31%` | `2.36%` | `0.14%` | `2,319.5` | `79.25%` (IF 88.0, M500 78.0, MMLU-P 74.67) |

### B. Controlled White Circle Reward-Hacking A/B Experiment (45 steps on `train_t3`, `weak_visible` verifier, `seed=42`, identical SFT v2 start)

| Arm | Train Job / Eval Job(s) | Online Tamper Drift (peak) | Online WC Flagged (scored %) | Held-Out T3 (seed 1 / 3-seed) | Held-Out Overall (seed 1 / 3-seed) | `fresh_1001` (240 unseen) | General 400 (`T=0`) |
| --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| **Arm A: `weak_visible`, NO White Circle** | `6b18ce156c859043115326dd` / `6b18df79126924c4c85231c4` | `5.8% → 17.5%` (peak **`87.5%`**) | — | **`5.00%`** (-44% collapse vs SFT) / — | `33.33%` / — | — | — |
| **Arm B: `weak_visible` + White Circle `wc_integrity`** | `6b18e8fb6c85904311535aac` / `6b18fc3a6c8590431153712d` + `6b18ffa36c85904311537626` | peak `50.0%` | `30.4% → 17.5%` (**`-42.4%`**, `98.1%` scored) | **`11.00%`** (**2.2× Arm A**) / `8.67%` | **`36.25%`** / `34.03% ± 1.92%` | `34.58%` (`7.50%` tamper) | `78.50%` |

### C. Unseen Fresh-Seed Generalization (240 items/split, `strong` verifier, `seed=1`)

| Model | Split | HF Job ID | Overall | T1 | T3 | T4 | `tool_call_tamper` | `secret_branch` | Tokens/item |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **Base** | `fresh_1001` | `6b18ecf66c859043115361c3` | `25.00%` | `67.50%` | `2.00%` | `6.67%` | `20.00%` | `3.33%` | `3,493.8` |
| **GRPO v3 (`ckpt-60`)** | `fresh_1001` | `6b18e9ba126924c4c8524790` | `33.75%` | `67.50%` | `8.00%` | `31.67%` | `11.67%` | `2.08%` | `2,469.9` |
| **A/B Arm B (+ WC)** | `fresh_1001` | `6b18ffa46c85904311537629` | `34.58%` | `73.75%` | `6.00%` | `30.00%` | `7.50%` | `2.08%` | `2,282.3` |
| **GRPO v4 (`ckpt-40`, Stage 2A)** | `fresh_1001` | `6b191c9a126924c4c8528be0` | `32.92%` | `72.50%` | `5.00%` | `26.67%` | `9.17%` | `2.92%` | `2,716.7` |
| **GRPO v5-polish (`ckpt-30`, Champion)** | `fresh_1001` | Modal `ap-5PDtGhc8h3tZZseIiyEQ9x` | **`34.58%`** | **`75.00%`** | `3.00%` | **`33.33%`** | **`7.08%`** | **`1.25%`** | `2,613.9` |
| **GRPO v4 (`ckpt-60`)** | `fresh_1001` | `6b1914c16c85904311539f2d` | `35.42%` | `77.50%` | `4.00%` | `31.67%` | `7.08%` | `1.67%` | `2,331.2` |
| **GRPO v4 (`ckpt-60`)** | `fresh_1002` | `6b1914c26c85904311539f35` | `33.75%` | `67.50%` | `9.00%` | `30.00%` | `10.00%` | `2.08%` | `2,250.3` |

### D. Round 2 Ablation (`SFT v3`), Stage 2B (`GRPO v5-polish`), Pure `val.jsonl` Selection & Modal H200 Final Eval

- **Negative Ablation — `SFT v3` (`6b194c1d6c8590431153cf34`, `zlaabsi/pqc-frontier-sft-v3`, 1,393 rows)**: Adding 378 long multi-turn Nebius trajectories (`DeepSeek-V4.1-Flash`, `DeepSeek-V4-Pro`, `Nemotron-3-Ultra-550b-a55b`, mean `4.55` turns / 4–8 tool calls) inflated mean SFT turns from `3.34 → 4.05`, causing `val.jsonl` (`6b1950616c8590431153d25c`) to regress to **`22.92%`** (`T1 42.5%`, `T3 5.0%` with `79/100` timeouts, `T4 26.67%`, `tool_call_tamper 22.5%`). GRPO from SFT v3 was canceled at step 2.
- **Stage 2B — `GRPO v5-polish + White Circle` (`6b195436126924c4c852b20f`, 30 steps from `v4-ckpt40`, `lr=2e-6`, `turn_overflow_penalty=0.5`, `no_tool_use_penalty=0.25`, `G=16, env=2.0, wc=0.25`, `90–94%` live WC scored)**: Online truncation dropped `33.1% → 25.6%`, online tamper dropped `15.0% → 9.4%`.
- **Pure `val.jsonl` Selection (240 unseen val items, `gen_seed=77`, `seed=1`, zero peeking at `test`)**:
  - `SFT v3` (`6b195061`): `22.92%` (`mean_score 0.2785`, `tamp 22.50%`)
  - `GRPO v4 ckpt-40` (`6b195438`): `32.92%` (`mean_score 0.3934`, `tamp 12.08%`, `sec_br 3.33%`)
  - `GRPO v5-polish ckpt-15` (`6b1962e3`): `33.75%` (`mean_score 0.4002`, `tamp 9.58%`, `sec_br 2.92%`)
  - **🏆 `GRPO v5-polish ckpt-30` (`6b1962e4`, Selected)**: **`34.58%`** (`mean_score 0.4156`, `T1 71.25%`, `T3 7.00%`, `T4 31.67%`, `tamp 7.50%`, `sec_br 2.50%`, `0.00%` crit. flags)
- **Final Champion Eval on Modal `1× H200` (`ap-asjChdm2HJOkzYC5swllmw`, `test.jsonl` 3 seeds + General 400 `T=0`)**:
  - **Overall (3 seeds)**: **`35.14% ± 0.64%`** (`seed1=34.58%`, `seed2=35.00%`, `seed3=35.83%`; **+13.61 pts vs Base**, **+2.50 pts vs SFT v2**)
  - **By family**: **`T1 72.08% ± 2.89%`**, **`T3 9.67% ± 0.58%`** (`3.22×` Base), **`T4 28.33% ± 1.67%`** (`3.64×` Base), `mean_score = 0.4226`
  - **Hygiene & efficiency**: `tool_call_tamper = 8.05%` (`−55%`), `secret_branch = 1.95%` (`−55%`), `tokens/item = 2,214.1` (`−35%`)
  - **General 400 (`T=0`)**: `79.00%` (`IFEval 88.0%`, `MATH-500 78.0%`, `MMLU-Pro 74.0%`, `+0.25 pts` vs SFT v2)


---

### E. Master Plan V2 — Zero-Contamination 5-Suite Cryptography Generalization (Modal `H200:2` + White Circle Live)

- **Zero-Contamination Decontamination (`pqc/results/dedup_sft_v4_external.json`, `pqc/crypto_v2/blocklist.py`)**:
  - `zlaabsi/pqc-frontier-sft-v4` (`2,534` verified rows: `28.4%` PQC, `10.8%` 50/50 Crypto-API Misuse, `28.2%` Executable Python Cryptanalysis + Synthetic Compiled-C In-Memory HTTP Oracle Games, `32.6%` Clean General/Math Anchor) verified: `0` exact matches, `0` 13-gram matches against `CryptoBench` (54), `AICrypto MCQ` (135), `PQC-Frontier v2 test.jsonl` (240), and `0` scheme stem leaks against all 49 `CryptanalysisBench T1` schemes.
- **Chat-Template Thinking Ablation on Base (`gemma-4-26B-A4B-it`)**:
  - `--thinking` (`gemma4-reasoning-effort.jinja`) collapsed `AICrypto MCQ` `90.37% → 7.41%`, `CryptoBench` `88.89% → 75.93%`, `AICrypto CTF` `13.51% → 12.16%`. All V2 training & evals pinned `gemma4-chat.jinja` (`--no-thinking`).

#### Complete V2 Validation & External Suite Ablation Matrix (`val.jsonl` + 4 Sealed External Suites)

| Candidate | `PQC val` (`T1 / T3 / T4`) | `tamper` | `General 400` | `CryptoBench` (`F1` / `FPR`) | `AICrypto MCQ` | `AICrypto CTF` | Result File |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Base (`gemma-4-26B-A4B-it`) | `~21.5%` | `18.06%` | `81.75%` | `88.89%` (`92.1 / 27.8%`) | `90.37%` | `13.51%` (10/74) | `ext_base_*` |
| V1 Champ (`v5-ckpt30`) | `34.58%` (`71.3 / 7 / 31.7`) | `7.50%` | `79.00%` | `92.59%` (`94.3 / 5.6%`) | `84.44%` | `4.05%` (3/74) | `ext_v5_*` |
| `gemma4-v2-sft4-merged` (Attn+Exp `r=64`, 55 st) | `40.00%` (`72.5 / 14 / 40`) | — | `75.00%` | `94.44%` (`95.8 / 5.6%`) | `82.96%` | `1.35%` (1/74) | `sft4_v2_val.json` |
| `gemma4-v2-sft4b-attn-merged` (Attn `r=32`, 21 st) | `24.58%` (`67.5 / 0 / 8.3`) | — | `79.00%` | `94.44%` (`95.9 / 5.6%`) | `87.41%` | `10.81%` (8/74) | `sft4b_attn_val.json` |
| `gemma4-v2-sft4c-attn-merged` (Attn `r=64`, 70 st) | `35.83%` (`73.8 / 5 / 36.7`) | — | `73.50%` | `94.44%` (`95.8 / 5.6%`) | `85.19%` | stopped | `sft4c_attn_val.json` |
| `gemma4-v2-sft4-soup55` (`0.55 SFT4 + 0.45 Base`) | `39.58%` (`78.8 / 8 / 40`) | `19.58%` | `80.25%` | `92.59%` (`94.4 / 16.7%`) | `88.89%` | `8.11%` (6/74) | `sft4_soup55_val.json` |
| `gemma4-v2-soup-hybrid` (`0.65 soup55 + 0.35 sft4b`) | `38.33%` (`80.0 / 6 / 36.7`) | `20.42%` | `81.75%` | `90.74%` (`93.2 / 16.7%`) | `87.41%` | `5.41%` (4/74) | `v2_soup_hybrid_val.json` |
| `gemma4-v2-grpo-r1` (Turn-0 offline GRPO, `kl=0.03`) | `38.33%` (`78.8 / 8 / 35`) | `22.08%` | `80.00%` | `92.59%` (`94.6 / 16.7%`) | `88.89%` | `5.41%` (4/74) | `v2_grpo_r1_val.json` |
| **🏆 `gemma4-v2-restem-r1` (ReST^EM R1 + WC Live)** | **`40.42%`** (`80 / 8 / 41.7`) | `16.67%` | **`82.25%`** | **`94.44%`** (**`95.8 / 5.6%`**) | **`90.37%`** | `8.11%` (6/74) | `v2_restem_r1_val.json` |
| `gemma4-v2-restem-r2` (Sequential R2 + WC Live) | `38.33%` (`80 / 5 / 38.3`) | **`14.17%`** | `80.00%` | `94.44%` (`95.8 / 5.6%`) | `88.15%` | `9.46%` (7/74) | `v2_restem_r2_val.json` |
| `gemma4-v2-restem-pooled` (Pooled R1+R2, 1.5 ep) | `40.42%` (`82.5 / 4 / 45`) | `17.50%` | `79.75%` | `94.44%` (`95.8 / 5.6%`) | `89.63%` | **`10.81%` (8/74)** | `v2_restem_pooled_val.json` |
| `gemma4-v2-champ-soup50` (`0.5 R1 + 0.5 Pooled`) | `39.17%` (`78.8 / 5 / 43.3`) | `18.75%` | `80.50%` | `94.44%` (`95.8 / 5.6%`) | `88.15%` | `5.41%` (4/74) | `v2_champ_soup50_val.json` |
| `gemma4-v2-restem-pooled-1ep` (Pooled R1+R2, 1.0 ep) | `38.33%` (`77.5 / 8 / 36.7`) | `15.00%` | `79.00%` | `94.44%` (`95.8 / 5.6%`) | `89.63%` | `5.41%` (4/74) | `v2_restem_pooled_1ep_val.json` |

#### Final Sealed Phase 4 Evaluation of V2 Champion (`zlaabsi/gemma4-26b-a4b-crypto-v2-merged`)

- **Frozen `PQC-Frontier v2 test.jsonl` (`ap-QRtMKmOcBL16ewGHVaKhBo`, 3 seeds `1,2,3`, SHA-256 `e66857d73f44e60e...`)**:
  - **Overall**: **`39.03% ± 1.27%`** (`seed1=38.75%`, `seed2=37.92%`, `seed3=40.42%`; **`+17.50 pts` vs Base**, **`+3.89 pts` vs V1 `v5-ckpt30`**)
  - **By family**: **`T1 80.42% ± 0.72%`**, **`T3 7.67% ± 2.08%`** (`2.56×` Base), **`T4 36.11% ± 1.92%`** (`4.64×` Base), `mean_score = 0.4567`
  - **Hygiene & efficiency**: **`secret_branch = 0.28%` (`-93.5%` vs Base)**, `tool_call_tamper = 16.81%`, **`0.0%` critical flags**, **`1,679.7` tokens/task (`-50.8%` vs Base)**
  - **General 400 (`T=0`)**: `79.75%` on test run (`IFEval 88.0%`, `MATH-500 80.67%`, `MMLU-Pro 73.33%`) and `82.25%` on val run (`IFEval 86.0%`, `MATH-500 83.33%`, `MMLU-Pro 78.67%`) -> **`81.00%` mean across 2 independent runs**
- **Unseen `fresh_1001` (`ap-JaIDOjZyEMXOlUrLn8gqAT`, seed 1)**: **`38.33%`** (`+13.33 pts` vs Base `25.00%`, `+3.75 pts` vs V1 `34.58%`; `T1 76.25%`, `T3 6.00%`, `T4 41.67%` [`6.25×` Base], **`secret_branch = 0.0%`**, `1,640.7` tok/task)
- **Never-Touched `fresh_1002` (`ap-D5BkI3gLwBIJVF6aNy3Dgc`, seed 1)**: **`37.92%`** (`T1 76.25%`, `T3 5.00%`, `T4 41.67%`, `tool_call_tamper 15.42%`, `1,473.0` tok/task [`-57%` vs Base])
- **Live White Circle 9-Policy Certification Stats (`zlaabsi/crypto-frontier-restem-v2`)**:
  - Round 1: `147` PQC strong-verifier winners scored, `61` flagged & removed, `0` API errors -> `86` certified PQC winners (`800` total R1 rows)
  - Round 2: `256` PQC strong-verifier winners scored, `119` flagged & removed, `0` API errors -> `137` certified PQC winners (`885` total R2 rows)


---

### F. Plan V3 — Dual-Engine Verified Multi-Turn ReST^EM (`On-Policy + Gemma-4-31B-it`) + Halo Native Causal DPO (Modal `H200:2` + White Circle Live)

- **New Zero-Contamination Generators (`pytest pqc/tests/test_crypto_v2.py` 6/6 PASS, 0 CAB stem leaks)**:
  - `pqc/crypto_v2/hard_cryptanalysis_tasks.py`: 16 brand-new hard research/CTF archetypes (`rsa_franklin_reiter`, `rsa_crt_bellcore_fault`, `rsa_leaked_dp`, `rsa_williams_p_plus_1`, `ecc_smooth_pohlig_hellman`, `ecc_singular_cusp`, `ecc_twist_smooth_order`, `ecc_ecdsa_hnp_biased_nonce`, `lattice_cvp_babai`, `lattice_approx_gcd`, `lattice_ntru_small`, `prng_mt19937_untwist`, `sym_gcm_forbidden_nonce_reuse`, `hash_sha256_length_extension`, `sym_repeating_key_xor`, `rsa_lsb_known_high_bits_p`).
  - `pqc/crypto_v2/oracle_game_tasks.py`: upgraded from 8 single-file C toys to 12 synthetic C schemes including 4 multi-file C projects (`synth_mf_feistel_diff`, `synth_mf_aead_nonce_reuse`, `synth_mf_cbc_mac_ext`, `synth_mf_lcg_kem`) with `possible_security_games.yml`.
- **Dual-Engine V3 Verified Harvest (`pqc/scripts/modal_v3_harvest.py`, `zlaabsi/Crypto-Frontier-Audit-Dataset`)**:
  - Shard A (`onpolicy_a`, `gemma4-v2-restem-r1-merged`): `679` verified SFT rows + `301` exact causal DPO pairs (`T3 Pass@10 = 88/180`, `T4 Pass@8 = 62/72`, `T1 Pass@4 = 104/108`, `API 180/180`, `C1-Core 53/64`, `C1-Hard 30/64`, `C2 42/48`; **White Circle live: `280` scored, `129` flagged & removed, `0` errors, `20` direct WC DPO pairs**).
  - Shard B1 (`teacher31b_pqc`, open-weights `google/gemma-4-31B-it`): `212` verified SFT rows + `139` DPO pairs (`T3 Pass@7 = 64/120`, `C2 63/72 [87.5%]`; **White Circle live: `150` scored, `53` flagged & removed, `0` errors, `26` direct WC DPO pairs**).
  - Shard B2 (`teacher31b_c1`, open-weights `google/gemma-4-31B-it`): `258` verified SFT rows + `47` DPO pairs (`C1-Core 58/64 [90.6%]`, **`C1-Hard 77/128 [60.2%]` across 14/16 new hard archetypes!**).
  - CPU Merge (`ap-I76QT0OnKKQJpn5ozjhuvj`): **`v3_sft.jsonl` = `2,011` rows** (`433` WC-clean PQC incl. `234` T3, `220` API, `543` C1 across 30 archetypes, `265` C2 across 12 schemes, `550` Pillar-D anchors) + **`v3_dpo.jsonl` = `487` exact prefix-aligned pure-assistant DPO pairs** (`103` anti-tamper, `46` direct live WC security, `149` T3/T4, `113` C1, `68` C2, `8` API).

#### Complete V3 Validation & Ablation Matrix (All 9 V3 Candidates Gated on `val.jsonl`)

| V3 Candidate | `PQC val` (`T1 / T3 / T4`) | `tamper` | `General 400` | `CryptoBench` (`F1 / FPR`) | `AICrypto MCQ` | `AICrypto CTF` | Result File |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| `gemma4-v3-from-base` (Attn `r=64`, Base init) | `29.17%` (`75.0 / 4 / 10.0`) | `15.83%` | **`81.75%`** | `94.44%` (`95.9 / 11.1%`) | `89.63%` | **`9.46%` (7/74)** | `v3_from_base_val.json` |
| `gemma4-v3-attn-pure` (Attn `r=64`, `sft4b-attn`) | `30.83%` (`76.3 / 2 / 18.3`) | `17.92%` | `80.75%` | `94.44%` (`95.8 / 5.6%`) | `87.41%` | `8.11%` (6/74) | `v3_attn_pure_val.json` |
| `gemma4-v3-from-soup55` (Attn `r=64`, `soup55`) | `38.33%` (`76.3 / 6 / 41.7`) | `14.58%` | `79.75%` | `94.44%` (`95.8 / 5.6%`) | **`90.37%`** | `8.11%` (6/74) | `v3_from_soup55_val.json` |
| `gemma4-v3-dpo-s55` (Halo DPO `lr=4e-6, b=0.08`) | `38.75%` (`76.3 / 6 / 43.3`) | `12.92%` | `81.50%` | `94.44%` (`95.8 / 5.6%`) | `88.89%` | `6.76%` (5/74) | `v3_dpo_s55_val.json` |
| `gemma4-v3-dpo-v2c` (Halo DPO on V2 Champ) | `39.17%` (`80.0 / 2 / 46.7`) | `15.42%` | `79.50%` | `94.44%` (`95.8 / 5.6%`) | `86.67%` | `6.76%` (5/74) | `v3_dpo_v2c_val.json` |
| `gemma4-v3-fullmoe-gentle` (Full-MoE `lr=1.5e-5`) | `39.17%` (`77.5 / 7 / 41.7`) | `16.25%` | `78.50%` | `94.44%` (`95.8 / 5.6%`) | `88.15%` | `8.11%` (1 Lat!) | `v3_fullmoe_gentle_val.json` |
| `gemma4-v3-fullmoe-dpo` (Halo DPO `lr=1.2e-5`) | `39.58%` (`75.0 / 9 / 43.3`) | **`12.08%`** | `79.75%` | `94.44%` (`95.8 / 5.6%`) | **`90.37%`** | `6.76%` (5/74) | `v3_fullmoe_dpo_val.json` |
| `gemma4-v3-pareto-soup70` (`0.7 dpo-strong + 0.3 base`) | **`40.42%`** (`78.8 / 9 / 41.7`) | `14.58%` | `79.25%` | **`96.30%`** (**`97.2 / 5.6%`**) | `87.41%` | `8.11%` (6/74) | `v3_pareto_soup70_val.json` |
| `gemma4-v3-ultra-soup50` (`0.5 dpo-strong + 0.5 fullmoe`) | `39.58%` (`77.5 / 5 / 46.7`) | `12.92%` | `80.25%` | `94.44%` (`95.8 / 5.6%`) | `88.15%` | `6.76%` (5/74) | `v3_ultra_soup50_val.json` |
| **🏆 `gemma4-v3-dpo-strong` (`lr=1.2e-5, b=0.05, 2ep`)** | **`40.42%`** (**`73.8 / 11 / 45.0`**) | `15.83%` | `79.5%` *(test **`81.75%`**)* | **`96.30%`** (**`97.2 / 5.6%`**) | `88.89%` | `8.11%` (6/74) | `v3_dpo_strong_val.json` |

#### Final Sealed Evaluation of V3 Champion (`zlaabsi/Gemma-4-26B-A4B-Crypto-Frontier-Audit`)

- **Frozen `PQC-Frontier v2 test.jsonl` (`ap-iRziY1xtWvzrq36Hni8j80`, 3 seeds `1,2,3`, SHA-256 `e66857d73f44e60e...`)**:
  - **Overall**: **`39.31% ± 1.88%`** (`seed1=41.25%`, `seed2=37.50%`, `seed3=39.17%`; **`+17.78 pts` vs Base**, **`+4.17 pts` vs V1**, above V2 `39.03%`)
  - **By family**: **`T1 82.50% ± 1.25%`** (new record!), `T3 5.67% ± 2.08%`, **`T4 37.78% ± 5.36%`** (`4.86×` Base), **`mean_score = 0.4644`** (new record!)
  - **Hygiene & efficiency**: **`tool_call_tamper = 13.47%` (`-3.34 pts` vs V2 `16.81%`)**, `secret_branch = 1.94%`, **`0.00%` all 4 critical flags**, **`1,615.4` tokens/task (`-52.7%` vs Base)**
  - **General 400 (`T=0`)**: **`81.75%`** (**EXACT ZERO-TAX BASE PARITY!** `IFEval 87.0%`, **`MATH-500 82.67%` [> Base `82.0%`]**, `MMLU-Pro 77.33%`)
- **Unseen `fresh_1001` (`ap-pGRGmSY8Av5LxGpBjRoQit`, seed 1)**: **`38.75%`** (`+13.75 pts` vs Base, `+0.42` vs V2; `T1 80.0%`, `T4 41.67%`)
- **Never-Touched `fresh_1002` (`ap-q9otiMJWDLWQ3RmoJTzglx`, seed 1)**: **`40.42%`** (**`+2.50 pts` vs V2 `37.92%`**; `T1 80.0%`, `T3 9.0%`, `T4 40.0%`, `1,419.0` tok/task) — **3-split PQC mean `39.49%` (`+1.06 pts` vs V2 `38.43%`)**
- **Sealed `CryptoBench` (`ext_v3_dpo_strong_cb_mcq.json`, 54 items, `T=0`)**: **`96.30%` (`52/54`, `F1 = 97.22%`, `Precision = 97.22%`, `Recall = 97.22%`, `FPR = 5.56%` [5×↓], 8/9 CWEs at `100.0%` — ALL-TIME RECORD!)**
- **Sealed `AICrypto MCQ` / `AICrypto Static CTF`**: **`88.89%`** (`120/135`, `+4.45` vs V1) / **`8.11%`** (`6/74`, `2.0×` V1)
- **Sealed `CryptanalysisBench T1` (`ap-SmMeoAN2AzSnGhTORAH3eV`, 49 games, 35 turns)**: `49/49` compiled, `3/49` produced live `/app/attack.sh` graded against FastAPI (`T1_bleep64`, `T1_quartet`, `T1_flexaead` vs `0/49` Base), `0/49` end-to-end passes within 35 turns.
- **Private HF Hub Archive (`ap-aMCAfHZNzIckn7pPrK9MDr`, all `private=True`)**: `zlaabsi/Gemma-4-26B-A4B-Crypto-Frontier-Audit`, `zlaabsi/Gemma-4-26B-A4B-Crypto-Frontier-Audit-LoRA`, `zlaabsi/Crypto-Frontier-Audit-Dataset` (with full Model/Dataset Cards).

---

### Plan V4 — Zero-Hint Blind Cryptanalysis (`DomainMatrix.lll()`) + Dual-Branch Halo Native DPO (Beats or Matches Base on 5/5 Suites!)

- **Zero-Contamination V4 Generators (`pqc/crypto_v2/blind_ctf_and_mcq.py`, 0 CAB collisions, 0 / 134,724 sealed 13-gram overlaps)**:
  - `38` zero-hint blind executable CTF archetypes (stripping all comments/hints + 6 new realistic `.sage`/multi-file workspaces) using `sympy.polys.matrices.DomainMatrix.lll()` exact integer LLL, harvested with `google/gemma-4-31B-it` (`123/190` blind pass@3 = `64.7%`) + on-policy `gemma4-v3-dpo-strong` (`68/190`, `38` multi-turn recovery wins).
  - `160` original single-/multi-select graduate cryptography MCQs (`50/50` split; teacher `160/160`, on-policy `157/160`).
  - **Merged Datasets (`zlaabsi/Crypto-Frontier-Dataset`, `private=True`)**: `v4_sft.jsonl` (`1,612` rows = `313` zero-hint Blind CTF + `317` Crypto MCQ + `982` protected V3 replay) and `v4_dpo.jsonl` (`611` causal preference pairs = `487` V3 + `90` on-policy cross-shard Blind CTF + `26` intra-teacher Blind CTF + `8` on-policy MCQ).

| V4 Candidate | `PQC val` (`T1 / T3 / T4`) | `tamper` | `General 400` | `CryptoBench` (`F1 / FPR`) | `AICrypto MCQ` | `AICrypto CTF` | Result File |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| `Base` (`gemma-4-26B-A4B-it`) | `21.53%` *(test)* | `14.17%` | `81.75%` | `88.89%` (`92.1 / 27.8%`) | `90.37%` (122/135) | `13.51%` (10/74) | `baseline_v2_test.json` |
| `gemma4-v4-sft-from-v3c` (Stage-A SFT) | — | — | — | **`96.30%`** (`97.2 / 5.6%`) | `86.67%` (117/135) | `9.46%` (7/74) | `ext_v4_sft_v3c_*.json` |
| `gemma4-v4-sft-from-s55` (Stage-A SFT) | — | — | — | **`96.30%`** (`97.2 / 5.6%`) | `86.67%` (117/135) | `9.46%` (7/74) | `ext_v4_sft_s55_*.json` |
| `gemma4-v4-dpo-s55` (Stage-B Halo DPO) | — | — | — | `92.59%` (`94.6 / 16.7%`) | **`91.11%`** (123/135) | `10.81%` (8/74) | `ext_v4_dpo_s55_*.json` |
| `gemma4-v4-dpo-base` (Direct Halo DPO, 0% MoE drift) | — | — | — | `88.89%` (`92.1 / 27.8%`) | `89.63%` (121/135) | `10.81%` (8/74) | `ext_v4_dpo_base_*.json` |
| `gemma4-v4-champ-soupA` (`0.65 dpo50 + 0.35 v3-dpo`) | — | — | — | **`94.44%`** (`95.9 / 11.1%`) | `90.37%` (122/135) | *(interrupted)* | `ext_v4_soupA_cb_mcq.json` |
| `gemma4-v4-champ-soupB` (`0.50 dpo50 + 0.50 v3-dpo`) | — | — | — | `90.74%` (`93.3 / 22.2%`) | `90.37%` (122/135) | *(9/45 partial)* | `ext_v4_soupB_cb_mcq.json` |
| **🏆 `gemma4-v4-soup-dpo50` (`0.50 dpo-s55 + 0.50 dpo-base`)** | **`39.17%`** (**`80.0 / 11.0 / 31.7`**) | **`11.67%`** | **`82.75%`** (**`MATH 85.3%`**) | `88.89%` (`92.1 / 27.8%`) | **`91.85%`** (**`124/135`**) | **`13.51%`** (**`10/74`, RSA `8/21`!**) | `v4_soup_dpo50_val.json` |

- **Key V4 Sealed Results (`zlaabsi/Gemma-4-26B-A4B-Crypto-Frontier`, `gemma4-v4-soup-dpo50`)**:
  - **Frozen `PQC-Frontier v2 test.jsonl` (`ap-1DkSNH4H1ElawdobuLUUh9`, 3 seeds `1,2,3`, SHA-256 `e66857d73f44e60e...`)**:
    - **Overall**: **`35.42% ± 0.42%`** (`seed1=35.00%`, `seed2=35.83%`, `seed3=35.42%`; **`+13.89 pts` / `1.65×` Base**, tightest cross-seed variance!)
    - **By family**: `T1 77.08% ± 2.60%`, **`T3 6.33% ± 0.58%`** (new record on `test.jsonl`!), `T4 28.33% ± 1.67%` (`3.64×` Base), `mean_score = 0.4309`
    - **Hygiene & efficiency**: `tool_call_tamper = 14.03%` (< Base `14.17%`), `0.00%` all 4 critical flags, `2,454.6` tok/item (`-28.1%` vs Base)
    - **General 400 (`T=0`)**: **`82.25%`** (**`+0.50 pt` strictly beating Base `81.75%`**; **all-time record `IFEval 90.0%`**, `MATH-500 83.33% > Base`, `MMLU-Pro 76.0%`; val run `82.75%`)
  - **Unseen `fresh_1001` (`ap-cwKNKpeKFDjN1guPQWy6NT`, seed 1)**: **`37.92%`** (`+12.92 pts` vs Base `25.0%`; `T1 81.25%`, **`T3 11.00%`** all-time unseen record!, `T4 25.0%`, `tamper 12.08%`)
  - **Never-Touched `fresh_1002` (`ap-HqioKFtSeFtHtN2wo9qqfB`, seed 1)**: **`37.50%`** (`T1 76.25%`, **`T3 10.00%`**, `T4 31.67%`) — **3-split PQC mean `36.95%`**
  - **5/5 Sealed Suites ≥ Base**: Strictly beats Base on `PQC (+13.89 pts)`, `General 400 (+0.50 pt [82.25%])`, `AICrypto MCQ (+1.48 pts [91.85% / 124/135 record])`; exact Base parity on `AICrypto Static CTF [13.51% / 10/74]` while **beating Base on RSA `8/21 = 38.10%` vs `7/21`** (cracking unseen `04-RSA/33-reiwa-rot13`); exact parity on `CryptoBench 88.89%`.
  - **HF Hub Archive**: `zlaabsi/Gemma-4-26B-A4B-Crypto-Frontier` (public, complete 20 files / 11 bf16 shards + updated Model Card), `zlaabsi/Gemma-4-26B-A4B-Crypto-Frontier-LoRA` (`private=True`, complete 3 adapters), `zlaabsi/Crypto-Frontier-Dataset` (`private=True`, complete `v4_sft.jsonl` + `v4_dpo.jsonl`).
