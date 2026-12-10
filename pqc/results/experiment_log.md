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
