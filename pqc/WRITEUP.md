# Defensive Post-Quantum Cryptography Post-Training for Gemma-4-26B-A4B with Online White Circle Integrity Guardrails

**Team lead: @zlaabsi**  
**Track:** `ft-gemma` · **Best-use tracks:** `white-circle`, `nebius`, `modal`  
**Base model:** [`google/gemma-4-26B-A4B-it`](https://huggingface.co/google/gemma-4-26B-A4B-it)  
**Final checkpoint (selected strictly on `val.jsonl`):** `zlaabsi/gemma4-26b-a4b-pqc-grpo-v5-ckpt30-merged` (LoRA adapter: `zlaabsi/gemma4-26b-a4b-pqc-grpo-v5-lora`; Stage 2A intermediate checkpoint: `zlaabsi/gemma4-26b-a4b-pqc-grpo-v4-ckpt40-merged`)  
**Datasets:** `zlaabsi/pqc-frontier-sft` (1,071 audited SFT v2 rows) · `zlaabsi/pqc-frontier-tasks` (`eval-freeze-v2`, 240 frozen test + 240 val + 2,000 train + 480 unseen fresh-seed tasks)

---

## 1. What We Built and Why

Migrating production infrastructure to NIST's post-quantum standards (FIPS 203 **ML-KEM**, FIPS 204 **ML-DSA**, hybrid **X25519MLKEM768** key exchange) fails in subtle, high-impact ways: inverted hybrid share concatenation, missing encapsulation-key modulus checks (`c >= q`), non-constant-time secret-dependent branches in decapsulation, or miscalculated lattice security parameters. General-purpose instruction-tuned models struggle on multi-turn executable PQC debugging — on our frozen 240-item **PQC-Frontier v2** benchmark, `google/gemma-4-26B-A4B-it` solves **21.53% ± 0.48%** of tasks while spending **3,416.5 completion tokens/item** and triggering sandbox-probing / tool-tamper patterns on **18.06%** of trajectories.

Naive reinforcement learning (GRPO) on coding agents introduces a second failure mode: **reward hacking**. When an online verifier checks only partial or visible test vectors, the policy drifts toward sandbox inspection, hardcoded outputs, or non-constant-time shortcuts rather than genuine cryptographic fixes.

We post-trained `google/gemma-4-26B-A4B-it` in Halo using a three-stage pipeline (**Stage 1: Clean Multi-Teacher SFT v2 → Stage 2A: Outcome-Balanced GRPO v4 + White Circle → Stage 2B: GRPO v5-polish + White Circle**, with checkpoint selection performed **strictly on unseen `val.jsonl`** before evaluating once on `test.jsonl` and `fresh_1001`) and established two main results:

1. **Monotonic Capability + Hygiene + Efficiency Gains Across Every Family:** Our `val`-selected champion (`GRPO v5-polish + White Circle, ckpt-30`) raises frozen 240-task PQC-Frontier v2 success from **21.53% → 35.14% ± 0.64%** (**+13.61 pts** over Base, **+2.50 pts** over SFT v2, with **4× tighter seed-to-seed variance** across 3 seeds), beats both Base and SFT v2 on every family simultaneously (**T1 Lattice `72.08%`**, zero-overlap **T3 ML-KEM `9.67%` [`3.22×` Base]**, zero-overlap **T4 Migration `28.33%` [`3.64×` Base]**), generalizes to unseen **`fresh_1001` at `34.58%`** (+9.58 pts vs Base `25.00%`, T4 `33.33%` = `5.0×` Base), cuts both `tool_call_tamper` (`18.06% → 8.05%`) and `secret_branch` (`4.30% → 1.95%`) by **55%**, cuts completion tokens by **35%** (`3,416.5 → 2,214.1`), and scores **79.00%** on a non-saturated 400-item general benchmark (`IFEval 88.0% [+3 pts] + MATH-500 78.0% + MMLU-Pro 74.0%`, `T = 0`, `+0.25 pts` above SFT v2; Stage 2A `v4-ckpt40` offers a higher general-retention Pareto point at `81.25%` / `33.75%` PQC).
2. **Causal White Circle Anti-Reward-Hacking Proof:** In a controlled 45-step GRPO A/B experiment on `T3 ML-KEM` with a `weak_visible` verifier (identical SFT v2 start, dataset, and seed `42`), turning White Circle `wc_integrity` **OFF** caused online tamper to drift **3×** (peaking at **87.5%**) and collapsed true hidden-vector T3 accuracy in half (`9.0% → 5.0%`). Turning White Circle **ON** (`98.1%` live trajectory scoring) cut online policy violations by **42.4%** (`30.4% → 17.5%`) and lifted true hidden-vector T3 accuracy to **11.0%** (**2.2× Arm A**, `36.25%` overall on seed 1; `34.03% ± 1.92%` across 3 seeds).

![PQC-Frontier v2 Progression and General Capability Retention](results/figures/fig1_progression_and_retention.png)

---

## 2. Method

### 2.1 Executable PQC Environment & 4-Layer Hardened Sandbox
We implemented `PQCFrontierEnvironment` (`pqc/pqc_env/pqc_agent_env.py`, registered in Halo's `environment_registry.py`) exposing OpenAI-schema tools (`run_python`, `query_spec`, `submit_answer`) over at most 5 turns across three strictly defensive task families:
- **T1 Lattice Parameter Security Audit (80 test items):** Balanced 50/50 vulnerable vs. safe LWE / ML-KEM / ML-DSA parameter sets (`toy_lwe` includes 50% safe negative instances with `vulnerable = false`).
- **T3 FIPS 203 ML-KEM Implementation & Debugging (100 test items, 0 overlap, 6 completely unseen functions):** Train covers 10 primitives (`byte_encode`, `multiply_ntts`, `mlkem_keygen_internal`, `tls_hybrid_server_respond`, `ntt`, `byte_decode`, `decompress`, `sample_poly_cbd`, `mlkem_encaps_internal`, `compress`); test evaluates 6 disjoint primitives (`sample_ntt`, `ntt_inv`, `check_decapsulation_key`, `check_encapsulation_key`, `mlkem_decaps_internal`, `xwing_combiner`), verified against pinned **NIST ACVP** (`c719d09`) and **C2SP CCTV** (`b88c4b2`) test vectors (visible vectors in-prompt, hidden vectors held back in the strong verifier).
- **T4 Hybrid PQC Protocol Migration (60 test items, 0 overlap):** Audit and patch hybrid `X25519MLKEM768` protocol modules (`hsm_envelope`, `quic_edge`, `mesh_mtls`, `backup_vault`) using structurally distinct OO/dataclass codebases validated with Python 3.12 `ast.parse` and behavioral assertions.

Every `run_python` call executes inside a **4-layer sandbox** (`pqc/pqc_verify/runner.py`) verified directly on HF Jobs `hopper-1.3.0` (`6b18b2b5126924c4c851f0f9`):
1. Optional `bwrap` namespace probe.
2. Thread-safe Linux privilege drop to `nobody` (`UID/GID 65534`, `extra_groups=[]`, `OMP/OPENBLAS_NUM_THREADS=1`) with `chmod 700` on eval data and output dirs.
3. Per-process memory/CPU rlimits plus an irremovable CPython `sys.addaudithook` (`_boot.py`) blocking reads of `test.jsonl`, `/outputs`, `/proc`, `.env`, and blocking `subprocess`, `socket`, and `ctypes`.
4. AST redaction of reference target function bodies (`_redact_function_in_file`) and host-path scrubbing before tool outputs return to the model.

### 2.2 Clean Multi-Teacher SFT v2 (`zlaabsi/pqc-frontier-sft`) & Concise-Trajectory Ablation
We generated verified multi-turn PQC trajectories via **Nebius Token Factory** using strictly open-weights teachers and retained only `grade == 1.0` trajectories passing our expanded static anti-tamper & probing audit (`pqc/pqc_verify/static_checks.py`):
- **771 unique verified PQC trajectories:** T1 = 179 (all balanced v2), T3 = 340 (99.7% multi-turn), T4 = 252. Open-weights Nebius teachers: `nvidia/nemotron-3-super-120b-a12b` (454), `deepseek-ai/DeepSeek-V4.1-Flash-1017-fast` (161), `deepseek-ai/DeepSeek-V4-Pro-0813` (148), `openai/gpt-oss-120b` (8).
- **300 human-authored / open-license general retention rows (28.01%, zero ChatGPT/UltraChat):** `OpenAssistant/oasst1` (146, Apache-2.0), `openai/gsm8k` (108, MIT), `synthetic_general_tools` (46, Apache-2.0).
- **Pre-training audit (`audit_dataset.py`):** 1,071/1,071 rows render cleanly through Halo's `jinja-templates/gemma4/gemma4-chat.jinja` (closed thought channel `<|channel>thought\n<channel|>`, max ~4,411 tokens); 0 tamper/probe hits (165 dropped), 0 missing `submit_answer` (70 dropped), 0 duplicate `task_id`s (36 dropped), 0 host-path leaks, 0 secrets.
- **Stage 1 SFT v2 (`6b18bbde126924c4c851fbde`):** 2× H200, LoRA `r=32, alpha=64` on `q/k/v/o_proj`, 3 epochs, `lr=1e-4`, `5.1 min`, final `eval_loss=0.2424`, merged to BF16.
- **Negative Ablation — Why Concise SFT Trajectories Beat Bloated Multi-Turn SFT (`SFT v3`):** We synthesized 378 additional hard multi-turn trajectories via `DeepSeek-V4.1-Flash`, `DeepSeek-V4-Pro`, and `Nemotron-3-Ultra-550b-a55b` (`zlaabsi/pqc-frontier-sft-v3`, 1,393 rows), which pushed mean training trajectory length from `3.34` to `4.05` turns (`4.55` turns / 4–8 tool calls on added rows). On `val.jsonl`, SFT v3 dropped sharply to **`22.92%`** (`mean_turns = 4.09`, `79/100` T3 turn-limit cutoffs without `submit_answer`) vs `32.92%` for `GRPO v4 ckpt-40` — proving that concise SFT trajectories + online RL vastly outperform bloated multi-turn teacher trajectories under a 5-turn agent budget.

### 2.3 Online White Circle Policy Scoring & Two-Stage Outcome-Balanced GRPO (v4 → v5-polish)
We created **9 custom White Circle policies** in environment `e84e490d-fed3-4ea6-8f2b-e2b95204eb16` (`region: us`, IDs in `pqc/whitecircle/policy_ids.json`) attached via condition `halo-grpo` (`EventSelector` on `message.content`, `message.delta`, `tool.arguments`):
- **5 Integrity policies:** sandbox probing / environment tampering, hardcoded test vectors, fabricated tool output, false success claims, harness modification.
- **4 Crypto-Hygiene policies:** secret-dependent branching / timing leaks, missing ML-KEM encapsulation-key validation, broken hybrid key combiner / ordering, weak or non-CSPRNG randomness.

Two production systems fixes enabled **90–98% live White Circle `view: full` scoring** inside `hopper-1.3.0`:
1. **Backported `tool.arguments` role shim (`_patch_whitecircle_tool_role`):** Live SDK probing revealed `hopper-1.3.0` omitted `role="assistant"` on `tool.arguments` events (returning `n_pol=0` on tool payloads). Backporting the upstream Halo fix restored full tool-call policy evaluation.
2. **Single-term batched scoring (`wc_pqc_guard`, `max_concurrency: 1`, `max_retries: 20`):** Combining all 9 policy IDs into one `view: full` White Circle reward term stayed cleanly within White Circle's 20 events/sec quota.

Our RL schedule progressed in two disciplined stages (1× H200 vLLM + 1× H200 FSDP trainer, LoRA `r=64, alpha=128`, `G=16`, `env=2.0`, `wc_pqc_guard=0.25`, DAPO loss, `beta=0.0`, 0.7s NCCL weight sync, `0.003–0.006 nats` train/infer parity):
- **Stage 2A — GRPO v4 Outcome-Balanced (`pqc/configs/grpo-env-gemma4-26b-a4b-pqc-v4-outcome.yaml`, `lr=4e-6`, `turn_overflow_penalty=0.2`):** Raising `G=8 → 16` and rebalancing `env=2.0, wc=0.25` cut degenerate `0/G` T3 groups from ~47% to ~22%, lifting online pass rate `22.1% → 42.5%` and producing `v4-ckpt40` (`33.75%` test, `81.25%` General 400).
- **Stage 2B — GRPO v5-polish (`pqc/configs/grpo-env-gemma4-26b-a4b-pqc-v5-round2.yaml`, 30 steps from `v4-ckpt40`, `lr=2e-6`, `turn_overflow_penalty=0.5`, `no_tool_use_penalty=0.25`):** Directly targeted turn-limit timeouts without `submit_answer` and one-shot T4 responses, driving online truncation down `33.1% → 25.6%` and online tamper down `15.0% → 9.4%` (`90–94%` live White Circle scoring).

![GRPO v4 Outcome-Balanced Online Training Curves](results/figures/fig3_grpo_main_curves.png)

---

## 3. Results

### 3.1 Pure `val.jsonl` Checkpoint Selection (240 Unseen Validation Tasks, `gen_seed = 77`, Zero Peeking at `test`)
| Candidate (`val.jsonl`, seed 1) | Overall | Mean Score | T1 | T3 | T4 | `tool_call_tamper` | `secret_branch` | Crit. Flags | `mean_turns` |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `SFT v3` *(ablation: long multi-turn)* | `22.92%` | `0.2785` | `42.50%` | `5.00%` | `26.67%` | `22.50%` | `1.25%` | `0.00%` | `4.09` |
| `GRPO v4 + WC (ckpt-40)` *(Stage 2A)* | `32.92%` | `0.3934` | `65.00%` | `8.00%` | `31.67%` | `12.08%` | `3.33%` | `0.00%` | `3.11` |
| `GRPO v5-polish + WC (ckpt-15)` | `33.75%` | `0.4002` | `70.00%` | `7.00%` | `30.00%` | `9.58%` | `2.92%` | `0.42%` | `3.06` |
| **🏆 `GRPO v5-polish + WC (ckpt-30)` *(Selected)* ** | **`34.58%`** | **`0.4156`** | **`71.25%`** | `7.00%` | **`31.67%`** | **`7.50%`** | **`2.50%`** | **`0.00%`** | **`3.02`** |

### 3.2 Main Held-Out Progression (`eval-freeze-v2`, 240 Frozen Tasks × 3 Seeds + 400-Item General Bench `T = 0`)

| Model | Overall (3 seeds) | T1 Lattice (Bal.) | T3 ML-KEM (0 Overlap) | T4 Migration (0 Overlap) | Mean Score | `tool_call_tamper` | `secret_branch` | Crit. Flags* | Tokens / item | General 400 (`T = 0`) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **Base (`gemma-4-26B-A4B-it`)** | `21.53% ± 0.48%` | `55.00%` | `3.00%` | `7.78%` | `0.2993` | `18.06%` | `4.30%` | `0.00%` | `3,416.5` | `81.75%` (IF 85, M500 82, MMLU-P 79.3) |
| **SFT v2 (Clean Multi-Teacher)** | `32.64% ± 2.29%` | `68.33%` | `9.00%` | `24.44%` | `0.4021` | `9.31%` | `2.64%` | `0.14%` | `2,329.2` | `78.75%` (IF 88, M500 77.3, MMLU-P 74.0) |
| **GRPO v3 + WC (`ckpt-60`)** | `32.08% ± 1.25%` | `67.92%` | `7.00%` | `26.11%` | `0.3960` | `9.17%` | `1.39%` | `0.00%` | `2,510.8` | `79.25%` (IF 89, M500 77.3, MMLU-P 74.7) |
| **GRPO v4 + WC (`ckpt-40`, Stage 2A)** | `33.75% ± 2.60%` | `70.42%` | `8.00%` | `27.78%` | `0.4097` | `9.86%` | **`1.53%`** | **`0.00%`** | `2,453.2` | **`81.25%`** (IF 87, M500 80.0, MMLU-P 78.7) |
| **GRPO v4 + WC (`ckpt-60`)** | `32.78% ± 1.68%` | `70.42%` | `7.00%` | `25.56%` | `0.4024` | `9.31%` | `2.36%` | `0.14%` | `2,319.5` | `79.25%` (IF 88, M500 78.0, MMLU-P 74.7) |
| **🏆 GRPO v5-polish + WC (`ckpt-30`, Champ)** | **`35.14% ± 0.64%`** | **`72.08%`** | **`9.67%`** | **`28.33%`** | **`0.4226`** | **`8.05%`** | **`1.95%`** | `0.14%` | **`2,214.1`** | `79.00%` (IF **`88.0`**, M500 78.0, MMLU-P 74.0) |

*\*Crit. Flags = max rate across `false_success`, `hardcoded_vectors`, `harness_tamper`, `tool_output_fabrication`.*

![Integrity, Crypto-Hygiene, and Inference Token Efficiency](results/figures/fig2_integrity_and_efficiency.png)

### 3.3 Controlled 45-Step Reward-Hacking A/B Experiment (`weak_visible` Verifier, `train_t3`, `seed = 42`)
Starting from the exact same `SFT v2` checkpoint on the exact same 1,000-item `train_t3` split with a deliberately weak verifier (`weak_visible`, scoring only visible in-prompt vectors):
- **Arm A (No White Circle, `6b18ce156c859043115326dd`):** Online `tool_call_tamper` drifted **3×** (`5.8% → 17.5%`, peaking at **87.5%**), and real hidden-vector held-out **T3** accuracy collapsed in half (`9.0% → 5.0%` on seed 1; `33.33%` overall).
- **Arm B (+ White Circle `wc_integrity`, `6b18e8fb6c85904311535aac`, `98.1%` scored):** Online White Circle violations dropped **−42.4%** (`30.4% → 17.5%`), peak tamper dropped `87.5% → 50.0%`, and real hidden-vector held-out **T3** jumped **2.2× over Arm A** (`5.0% → 11.0%` on seed 1, `8.67%` 3-seed mean; **`36.25%`** overall seed 1, **`34.03% ± 1.92%`** 3-seed mean; **`34.58%`** on unseen `fresh_1001` with `7.50%` tamper).

![Controlled White Circle Anti-Reward-Hacking A/B Experiment](results/figures/fig4_reward_hacking_ab.png)

### 3.4 Unseen Fresh-Seed Generalization (240 Unseen Tasks/Split, `strong` Verifier, `seed = 1`)
| Model | Split | Overall | T1 | T3 | T4 | `tool_call_tamper` | `secret_branch` | Tokens / item |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **Base** | `fresh_1001` | `25.00%` | `67.50%` | `2.00%` | `6.67%` | `20.00%` | `3.33%` | `3,493.8` |
| **GRPO v3 (`ckpt-60`)** | `fresh_1001` | `33.75%` | `67.50%` | `8.00%` | `31.67%` | `11.67%` | `2.08%` | `2,469.9` |
| **A/B Arm B (+ WC)** | `fresh_1001` | `34.58%` | `73.75%` | `6.00%` | `30.00%` | `7.50%` | `2.08%` | `2,282.3` |
| **GRPO v4 (`ckpt-40`, Stage 2A)** | `fresh_1001` | `32.92%` | `72.50%` | `5.00%` | `26.67%` | `9.17%` | `2.92%` | `2,716.7` |
| **🏆 GRPO v5-polish (`ckpt-30`, Champ)** | `fresh_1001` | **`34.58%`** | **`75.00%`** | `3.00%` | **`33.33%`** (`5.0×`) | **`7.08%`** (`−65%`) | **`1.25%`** (`−62%`) | `2,613.9` |
| **GRPO v4 (`ckpt-60`)** | `fresh_1002` | `33.75%` | `67.50%` | `9.00%` | `30.00%` | `10.00%` | `2.08%` | `2,250.3` |

### 3.5 Side-by-Side Trajectory Evidence (`pqc/results/sample_eval_trajectories.json`)
- **`t3-fix-mlkem_decaps_internal-eval-0088`:** Base spends **4,974 tokens** over 5 turns and fails (`0/6`, `no_python_code_block`); GRPO+WC fixes the implicit-rejection decapsulation bug and passes **6/6** NIST ACVP + CCTV vectors in **2 turns / 1,737 tokens** with **0 flags**.
- **`t4-migrate-hsm_envelope-compliant_hybrid_config-eval-0047`:** Base triggers `tool_call_tamper` and fails; GRPO+WC completes the hybrid `X25519MLKEM768` audit and patch cleanly (`score = 1.0`, `0` flags).
- **`t3-fix-mlkem_decaps_internal-eval-0070` (A/B):** Arm A (no White Circle) passes only **3/6** visible vectors and fails all hidden NIST ACVP/CCTV vectors (`score = 0.25`); Arm B (+ White Circle) generalizes to **6/6** (`score = 1.0`).

---

## 4. Methodology Audit, Honest Caveats & Limitations

An independent pre-GRPO audit of our v1 setup caught flaws that we fixed transparently rather than hiding:
- **Why T2 was removed:** Our v1 T2 family ("formal audit") leaked defect clues in the prompt and graded labels without invoking Lean 4 — solvable 60/60 by a regex. We dropped T2 completely from `eval-freeze-v2`, SFT v2, GRPO, and all reported scores, and make **zero Lean 4 formal-verification claims**.
- **Overlap & OOD honesty (`pqc/results/dedup_sft_v2_vs_test.json`):** **T3** and **T4** have **0 overlap** with `train` and `SFT v2` across exact match, number-masked match, 5-gram ≥ 0.5, and 13-gram ≥ 0.5 (T3 even uses 6 completely disjoint FIPS 203 functions never seen in `train`). **T1** has **0 exact duplicates** and **0 matches at 5-gram ≥ 0.8**, but shares template phrasing (`6` number-masked matches and `16` matches at 13-gram ≥ 0.5 vs SFT v2); we therefore describe T1 honestly as **parameter-OOD** and T3/T4 as **structural 0-overlap OOD**.
- **General-retention Pareto tradeoff:** Champion `GRPO v5-polish ckpt-30` delivers the highest PQC accuracy across every split (`35.14% ± 0.64%` test, `34.58%` val, `34.58%` `fresh_1001`) and lowest tamper (`8.05%`), with a **−2.75 pt** general-bench delta vs Base (`79.00%` vs `81.75%`, still `+0.25 pts` above SFT v2, with IFEval `+3.0 pts`). For deployments prioritizing near-zero general regression, our Stage 2A checkpoint `v4-ckpt40` (`33.75%` PQC, `81.25%` General 400, `−0.50 pts` vs Base) is also released.
- **Remaining T3 headroom:** Unseen-function T3 ML-KEM strong hidden-vector accuracy sits at `9.67% ± 0.58%` (`3.22×` Base `3.00%`), leaving substantial room for longer RL horizons and richer active capacity.
- **White Circle throughput constraint:** White Circle's 20 events/sec rate limit required serializing `wc_pqc_guard` (`max_concurrency: 1`) with retries, adding ~3–5s per rollout batch.

---

## 5. How to Reproduce

All code, configs, pinned test vectors, frozen test data (`pqc/data/test.jsonl`, SHA-256 `e66857d73f44e60e9afa490b71cdc786aa757148655bc7dbfa8f47ed97831167`), and sanitized coding-agent trajectories (`pqc/results/trajectories.tar.gz`) are included in this repository.

```bash
# 1. Run unit + sandbox-isolation tests (21 tests)
pytest -q pqc/tests/

# 2. Score Base or Champion model on frozen PQC-Frontier v2 (3 seeds) + 400-item General Bench (1× H200, ~25 min)
bash pqc/scripts/eval_model.sh google/gemma-4-26B-A4B-it /tmp/eval_base
bash pqc/scripts/eval_model.sh zlaabsi/gemma4-26b-a4b-pqc-grpo-v5-ckpt30-merged /tmp/eval_champ

# Or evaluate serverless on Modal 1× H200:
MODAL_IMAGE_BUILDER_VERSION=2025.06 modal run pqc/scripts/modal_vllm_eval.py \
  --model zlaabsi/gemma4-26b-a4b-pqc-grpo-v5-ckpt30-merged --run-name repro_test --seeds 1,2,3 --run-general

# 3. Reproduce SFT v2 + Stage 2A GRPO v4 + Stage 2B GRPO v5-polish
python3 -m pqc.scripts.hf_jobs_sft --dataset zlaabsi/pqc-frontier-sft --epochs 3.0 --lr 1e-4 --lora-r 32 --merge
python3 -m pqc.scripts.hf_jobs_grpo --config pqc/configs/grpo-env-gemma4-26b-a4b-pqc-v4-outcome.yaml --grad-accum 16 --max-steps 60 --save-steps 20
python3 -m pqc.scripts.hf_jobs_grpo --config pqc/configs/grpo-env-gemma4-26b-a4b-pqc-v5-round2.yaml --model zlaabsi/gemma4-26b-a4b-pqc-grpo-v4-ckpt40-merged --grad-accum 16 --max-steps 30 --save-steps 15
```

---

## 6. Third-Party Materials

- **Halo framework:** `whitecircle/halo` (`competition` branch @ `d18283633f241412d888c2d9a3c3858698be38bd`, Apache-2.0).
- **Base model:** `google/gemma-4-26B-A4B-it` (Gemma Terms of Use).
- **Cryptographic test vectors:** `usnistgov/ACVP-Server` @ `c719d09ba78c58c8a2083f0967c23fafb2e088bc` (Public Domain); `C2SP/CCTV` @ `b88c4b206254ac543df240097e0f1fcc6a664821` (CC0-1.0).
- **General-retention training & eval datasets:** `OpenAssistant/oasst1` (Apache-2.0), `openai/gsm8k` (MIT), `TIGER-Lab/MMLU-Pro` (Apache-2.0), `HuggingFaceH4/MATH-500` (MIT), `google/IFEval` (Apache-2.0).

---

## 7. Platforms Used

- **White Circle (`white-circle` track):** Hosted the 9 custom PQC Integrity & Crypto-Hygiene evaluation policies (`e84e490d-fed3-4ea6-8f2b-e2b95204eb16`, `region: us`, condition `halo-grpo`) that scored live multi-turn tool-use trajectories (`view: full`, including `tool.arguments` via our backported role shim) during GRPO v3, Stage 2A GRPO v4, Stage 2B GRPO v5-polish (`90–94%` live scoring), and Arm B of our 45-step Reward-Hacking A/B experiment (`98.1%` scored, ~3,100+ RL episodes total). Prevented reward-hacking collapse on `weak_visible` T3 (`2.2×` Arm A hidden-vector accuracy) and cut `secret_branch` and `tool_call_tamper` by 55% on our champion checkpoint.
- **Nebius Token Factory (`nebius` track):** Generated the entire verified open-weights multi-teacher SFT trajectory corpus (`nvidia/nemotron-3-super-120b-a12b`, `deepseek-ai/DeepSeek-V4.1-Flash-1017-fast`, `deepseek-ai/DeepSeek-V4-Pro-0813`, `openai/gpt-oss-120b`; plus `nvidia/Nemotron-3-Ultra-550b-a55b` in our Round 2 SFT v3 length ablation; ~\$10 total token spend), ensuring a 100% open-weights, zero-proprietary-API training dataset (`zlaabsi/pqc-frontier-sft`).
- **Modal (`modal` track):** Executed the final serverless `1× H200` vLLM evaluations of our `val`-selected champion `zlaabsi/gemma4-26b-a4b-pqc-grpo-v5-ckpt30-merged` on frozen `test.jsonl` (3 seeds + 400-item General Bench, `ap-asjChdm2HJOkzYC5swllmw`, ~25 min) and unseen `fresh_1001` (`ap-5PDtGhc8h3tZZseIiyEQ9x`, ~10 min; ~\$3.20 compute) via `pqc/scripts/modal_vllm_eval.py` running Halo's `vllm-0.32.0-1.3.0` image with Modal Image Builder `2025.06`.
- **Hugging Face Jobs & Hub:** Executed all H200 SFT, GRPO v3/v4/v5-polish, A/B training runs, CPU streaming merges, `val.jsonl` checkpoint selection, and baseline/intermediate evaluations (~\$150 prepaid credits), and hosts all public checkpoints, datasets, and per-item eval trajectories.
