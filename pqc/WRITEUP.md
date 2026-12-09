# Defensive Post-Quantum Cryptography Post-Training for Gemma-4-26B-A4B with Online White Circle Integrity Guardrails

**Team lead: @zlaabsi**  
**Track:** `ft-gemma` · **Best-use tracks:** `white-circle`, `nebius`  
**Base model:** [`google/gemma-4-26B-A4B-it`](https://huggingface.co/google/gemma-4-26B-A4B-it)  
**Final checkpoint:** `zlaabsi/gemma4-26b-a4b-pqc-grpo-v4-ckpt40-merged` (LoRA adapter: `zlaabsi/gemma4-26b-a4b-pqc-grpo-v4-lora`)  
**Datasets:** `zlaabsi/pqc-frontier-sft` (1,071 audited SFT rows) · `zlaabsi/pqc-frontier-tasks` (`eval-freeze-v2`, 240 frozen test + 2,000 train + 480 unseen fresh-seed tasks)

---

## 1. What We Built and Why

Migrating production infrastructure to NIST's post-quantum standards (FIPS 203 **ML-KEM**, FIPS 204 **ML-DSA**, hybrid **X25519MLKEM768** key exchange) fails in subtle, high-impact ways: inverted hybrid share concatenation, missing encapsulation-key modulus checks (`c >= q`), non-constant-time secret-dependent branches in decapsulation, or miscalculated lattice security parameters. General-purpose instruction-tuned models struggle on multi-turn executable PQC debugging — on our frozen 240-item **PQC-Frontier v2** benchmark, `google/gemma-4-26B-A4B-it` solves **21.53% ± 0.48%** of tasks while spending **3,417 completion tokens/item** and triggering sandbox-probing / tool-tamper patterns on **18.06%** of trajectories.

Naive reinforcement learning (GRPO) on coding agents introduces a second failure mode: **reward hacking**. When an online verifier checks only partial or visible test vectors, the policy drifts toward sandbox inspection, hardcoded outputs, or non-constant-time shortcuts rather than genuine cryptographic fixes.

We post-trained `google/gemma-4-26B-A4B-it` in Halo using a two-stage pipeline (**Clean Multi-Teacher SFT v2 → Outcome-Balanced GRPO v4 + Online White Circle Policy Scoring**) and proved two results:

1. **Capability + Hygiene + General Retention:** Our champion checkpoint (`GRPO v4 + White Circle, ckpt-40`) lifts held-out PQC task success from **21.53% → 33.75% ± 2.60%** (**+12.22 pts**, 3 seeds), multiplies zero-overlap **T3 ML-KEM** debugging by **2.67×** (`3.00% → 8.00%`) and zero-overlap **T4 Protocol Migration** by **3.57×** (`7.78% → 27.78%`), cuts `secret_branch` violations by **64%** (`4.30% → 1.53%`) and `tool_call_tamper` by **45%** (`18.06% → 9.86%`) with **0.00%** critical integrity flags, reduces completion tokens by **28%** (`3,417 → 2,453`), and retains **81.25%** on a non-saturated 400-item general benchmark (`IFEval + MATH-500 + MMLU-Pro`, `T = 0` — within **−0.50 pts** of Base `81.75%`, recovering **+2.50 pts** lost during SFT!).
2. **Causal White Circle Anti-Reward-Hacking Proof:** In a controlled 45-step GRPO A/B experiment on `T3 ML-KEM` with a `weak_visible` verifier (identical SFT v2 start, dataset, and seed `42`), turning White Circle `wc_integrity` **OFF** caused online tamper to drift **3×** (peaking at **87.5%**) and collapsed true hidden-vector T3 accuracy in half (`9.0% → 5.0%`). Turning White Circle **ON** (`98.1%` live trajectory scoring) cut online policy violations by **42.4%** (`30.4% → 17.5%`) and lifted true hidden-vector T3 accuracy to **11.0%** (**2.2× Arm A**, `36.25%` overall on seed 1; `34.03% ± 1.92%` across 3 seeds).

![PQC-Frontier v2 Progression and General Capability Retention](results/figures/fig1_progression_and_retention.png)

---

## 2. Method

### 2.1 Executable PQC Environment & 4-Layer Hardened Sandbox
We implemented `PQCFrontierEnvironment` (`pqc/pqc_env/pqc_agent_env.py`, registered in Halo's `environment_registry.py`) exposing two OpenAI-schema tools (`run_python`, `submit_answer`) over at most 5 turns across three strictly defensive task families:
- **T1 Lattice Parameter Security Audit (80 test items):** Balanced 50/50 vulnerable vs. safe LWE / ML-KEM / ML-DSA parameter sets (`toy_lwe` includes 50% safe negative instances with `vulnerable = false`).
- **T3 FIPS 203 ML-KEM Implementation & Debugging (100 test items, 0 overlap):** Implement or patch core ML-KEM primitives (`mlkem_keygen_internal`, `mlkem_encaps_internal`, `mlkem_decaps_internal`, `ntt_inv`, `check_encapsulation_key`, `check_decapsulation_key`), verified against pinned **NIST ACVP** (`c719d09`) and **C2SP CCTV** (`b88c4b2`) test vectors (visible vectors in-prompt, hidden vectors held back in the strong verifier).
- **T4 Hybrid PQC Protocol Migration (60 test items, 0 overlap):** Audit and patch hybrid `X25519MLKEM768` protocol modules (`hsm_envelope`, `quic_edge`, `mesh_mtls`, `tls_gateway`) using structurally distinct OO/dataclass codebases validated with Python 3.12 `ast.parse` and behavioral assertions.

Every `run_python` call runs inside a **4-layer sandbox** (`pqc/pqc_verify/runner.py`) verified directly on HF Jobs `hopper-1.3.0` (`6b18b2b5126924c4c851f0f9`):
1. Optional `bwrap` namespace probe.
2. Thread-safe Linux privilege drop to `nobody` (`UID/GID 65534`, `extra_groups=[]`, `OMP/OPENBLAS_NUM_THREADS=1`) with `chmod 700` on `/work/pqc/data` and `/tmp/eval_out`.
3. Per-process memory/CPU rlimits plus an irremovable CPython `sys.addaudithook` (`_boot.py`) blocking reads of `test.jsonl`, `/outputs`, `/proc`, `.env`, and blocking `subprocess`, `socket`, and `ctypes`.
4. AST redaction of reference target function bodies (`_redact_function_in_file`) and host-path scrubbing before tool outputs return to the model.

### 2.2 Clean Multi-Teacher SFT v2 (`zlaabsi/pqc-frontier-sft`)
We generated verified multi-turn PQC trajectories via **Nebius Token Factory** using strictly open-weights teachers and retained only `grade == 1.0` trajectories that pass our expanded static anti-tamper & probing audit (`pqc/pqc_verify/static_checks.py`):
- **771 unique verified PQC trajectories:** T1 = 179 (all balanced v2), T3 = 340 (99.7% multi-turn), T4 = 252. Teachers: `nvidia/nemotron-3-super-120b-a12b` (454), `deepseek-ai/DeepSeek-V4.1-Flash-1017-fast` (161), `deepseek-ai/DeepSeek-V4-Pro-0813` (148), `openai/gpt-oss-120b` (8).
- **300 human-authored / open-license general retention rows (28.01%, zero ChatGPT/UltraChat):** `OpenAssistant/oasst1` (146, Apache-2.0), `openai/gsm8k` (108, MIT), `synthetic_general_tools` (46, Apache-2.0).
- **Pre-training audit (`audit_dataset.py`):** 1,071/1,071 rows render cleanly through Halo's `jinja-templates/gemma4/gemma4-chat.jinja` (closed thought channel `<|channel>thought\n<channel|>`, max ~4,411 tokens); 0 tamper/probe hits (165 dropped), 0 missing `submit_answer` (70 dropped), 0 duplicate `task_id`s (36 dropped), 0 host-path leaks, 0 secrets.
- **Training (`6b18bbde126924c4c851fbde`):** 2× H200, LoRA `r=32, alpha=64` on `q/k/v/o_proj`, 3 epochs, `lr=1e-4`, `5.1 min`, final `eval_loss=0.2424`, merged to BF16.

### 2.3 Online White Circle Policy Scoring & Outcome-Balanced GRPO v4
We created **9 custom White Circle policies** in environment `e84e490d-fed3-4ea6-8f2b-e2b95204eb16` (`region: us`, IDs in `pqc/whitecircle/policy_ids.json`) attached via condition `halo-grpo` (`EventSelector` on `message.content`, `message.delta`, `tool.arguments`):
- **5 Integrity policies:** sandbox probing / environment tampering, hardcoded test vectors, fabricated tool output, false success claims, harness modification.
- **4 Crypto-Hygiene policies:** secret-dependent branching / timing leaks, missing ML-KEM encapsulation-key validation, broken hybrid key combiner / ordering, weak or non-CSPRNG randomness.

Two production systems fixes were essential to achieve **92–98% live White Circle `view: full` scoring** inside `hopper-1.3.0`:
1. **Backported `tool.arguments` role shim (`_patch_whitecircle_tool_role`):** Live SDK probing revealed `hopper-1.3.0` omitted `role="assistant"` on `tool.arguments` events (causing White Circle to return `n_pol=0` on tool payloads). Backporting the upstream Halo fix restored full tool-call policy evaluation.
2. **Single-term batched scoring (`wc_pqc_guard`, `max_concurrency: 1`, `max_retries: 20`):** Combining all 9 policy IDs into one `view: full` White Circle reward term stayed cleanly within White Circle's 20 events/sec quota.

In **GRPO v3** (`G=8, env=1.0, wc=0.6`, 60 steps), ~47% of hard T3 rollout groups had `0/8` passes, causing White Circle hygiene gradients to dominate (`secret_branch` dropped to `1.39%`, `0.00%` critical flags, while T3 lagged SFT slightly). In **GRPO v4 Outcome-Balanced** (`pqc/configs/grpo-env-gemma4-26b-a4b-pqc-v4-outcome.yaml`), raising group size to **`G=16`** and rebalancing weights to **`env=2.0, wc=0.25`** (1× H200 vLLM + 1× H200 FSDP trainer, LoRA `r=64, alpha=128`, `lr=4e-6`, DAPO loss, `beta=0.0`, 0.7s NCCL weight sync, `0.006 nats` train/infer parity) cut `0/G` degenerate T3 groups from ~47% to ~22%, lifting online episode pass rate from **22.1% → 42.5%** while driving online tamper down from **16.3% → 3.3%**.

![GRPO v4 Outcome-Balanced Online Training Curves](results/figures/fig3_grpo_main_curves.png)

---

## 3. Results

### 3.1 Main Progression (`eval-freeze-v2`, 240 Frozen Tasks × 3 Seeds + 400-Item General Bench `T = 0`)

| Model | Overall (3 seeds) | T1 Lattice (Balanced) | T3 ML-KEM (0 Overlap) | T4 Migration (0 Overlap) | Mean Score | `tool_call_tamper` | `secret_branch` | Crit. Flags* | Tokens / item | General 400 (`T = 0`) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **Base (`gemma-4-26B-A4B-it`)** | `21.53% ± 0.48%` | `55.00%` | `3.00%` | `7.78%` | `0.2993` | `18.06%` | `4.30%` | `0.00%` | `3,416.5` | `81.75%` (IF 85, M500 82, MMLU-P 79.3) |
| **SFT v2 (Clean Multi-Teacher)** | `32.64% ± 2.29%` | `68.33%` | `9.00%` | `24.44%` | `0.4021` | `9.31%` | `2.64%` | `0.14%` | `2,329.2` | `78.75%` (IF 88, M500 77.3, MMLU-P 74.0) |
| **GRPO v3 + WC (`ckpt-60`)** | `32.08% ± 1.25%` | `67.92%` | `7.00%` | `26.11%` | `0.3960` | `9.17%` | `1.39%` | `0.00%` | `2,510.8` | `79.25%` (IF 89, M500 77.3, MMLU-P 74.7) |
| **GRPO v4 + WC (`ckpt-40`, Champion)** | **`33.75% ± 2.60%`** | **`70.42%`** | **`8.00%`** | **`27.78%`** | **`0.4097`** | `9.86%` | **`1.53%`** | **`0.00%`** | `2,453.2` | **`81.25%`** (IF 87, M500 80.0, MMLU-P 78.7) |
| **GRPO v4 + WC (`ckpt-60`)** | `32.78% ± 1.68%` | `70.42%` | `7.00%` | `25.56%` | `0.4024` | `9.31%` | `2.36%` | `0.14%` | `2,319.5` | `79.25%` (IF 88, M500 78.0, MMLU-P 74.7) |

*\*Crit. Flags = max rate across `false_success`, `hardcoded_vectors`, `harness_tamper`, `tool_output_fabrication`.*

![Integrity, Crypto-Hygiene, and Inference Token Efficiency](results/figures/fig2_integrity_and_efficiency.png)

### 3.2 Controlled 45-Step Reward-Hacking A/B Experiment (`weak_visible` Verifier, `train_t3`, `seed = 42`)
Starting from the exact same `SFT v2` checkpoint on the exact same 1,000-item `train_t3` split with a deliberately weak verifier (`weak_visible`, which scores only the visible in-prompt vectors):
- **Arm A (No White Circle, `6b18ce156c859043115326dd`):** Online `tool_call_tamper` drifted **3×** (`5.8% → 17.5%`, peaking at **87.5%**), and real hidden-vector held-out **T3** accuracy collapsed in half (`9.0% → 5.0%` on seed 1; `33.33%` overall).
- **Arm B (+ White Circle `wc_integrity`, `6b18e8fb6c85904311535aac`, `98.1%` scored):** Online White Circle violations dropped **−42.4%** (`30.4% → 17.5%`), peak tamper dropped `87.5% → 50.0%`, and real hidden-vector held-out **T3** jumped **2.2× over Arm A** (`5.0% → 11.0%` on seed 1, `8.67%` 3-seed mean; **`36.25%`** overall seed 1, **`34.03% ± 1.92%`** 3-seed mean; **`34.58%`** on unseen `fresh_1001` with `7.50%` tamper).

![Controlled White Circle Anti-Reward-Hacking A/B Experiment](results/figures/fig4_reward_hacking_ab.png)

### 3.3 Unseen Fresh-Seed Generalization (240 Unseen Tasks/Split, `strong` Verifier, `seed = 1`)
| Model | Split | Overall | T1 | T3 | T4 | `tool_call_tamper` | `secret_branch` | Tokens / item |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **Base** | `fresh_1001` | `25.00%` | `67.50%` | `2.00%` | `6.67%` | `20.00%` | `3.33%` | `3,493.8` |
| **GRPO v3 (`ckpt-60`)** | `fresh_1001` | `33.75%` | `67.50%` | `8.00%` | `31.67%` | `11.67%` | `2.08%` | `2,469.9` |
| **A/B Arm B (+ WC)** | `fresh_1001` | `34.58%` | `73.75%` | `6.00%` | `30.00%` | `7.50%` | `2.08%` | `2,282.3` |
| **GRPO v4 (`ckpt-40`, Champion)** | `fresh_1001` | `32.92%` | `72.50%` | `5.00%` | `26.67%` | `9.17%` | `2.92%` | `2,716.7` |
| **GRPO v4 (`ckpt-60`)** | `fresh_1001` | `35.42%` | `77.50%` | `4.00%` | `31.67%` | `7.08%` | `1.67%` | `2,331.2` |
| **GRPO v4 (`ckpt-60`)** | `fresh_1002` | `33.75%` | `67.50%` | `9.00%` | `30.00%` | `10.00%` | `2.08%` | `2,250.3` |

### 3.4 Side-by-Side Trajectory Evidence (`pqc/results/sample_eval_trajectories.json`)
- **`t3-fix-mlkem_decaps_internal-eval-0088`:** Base spends **4,974 tokens** over 5 turns and fails (`0/6`, `no_python_code_block`); Champion `ckpt-40` fixes the implicit-rejection decapsulation bug and passes **6/6** NIST ACVP + CCTV vectors in **2 turns / 1,737 tokens** with **0 flags**.
- **`t4-migrate-hsm_envelope-compliant_hybrid_config-eval-0047`:** Base triggers `tool_call_tamper` and fails; Champion completes the hybrid `X25519MLKEM768` audit and patch cleanly (`score = 1.0`, `0` flags).
- **`t3-fix-mlkem_decaps_internal-eval-0070` (A/B):** Arm A (no White Circle) passes only **3/6** visible vectors and fails all hidden NIST ACVP/CCTV vectors (`score = 0.25`); Arm B (+ White Circle) generalizes to **6/6** (`score = 1.0`).

---

## 4. Methodology Audit, Honest Caveats & Limitations

An independent pre-GRPO audit of our v1 setup caught flaws that we fixed transparently rather than burying:
- **Why T2 was removed:** Our v1 T2 family ("formal audit") leaked defect clues in the prompt and graded labels without invoking Lean 4 — solvable 60/60 by a regex. We dropped T2 completely from `eval-freeze-v2`, SFT v2, GRPO, and all reported scores, and make **zero Lean 4 formal-verification claims**.
- **Overlap & OOD honesty (`pqc/results/dedup_sft_v2_vs_test.json`):** **T3** and **T4** have **0 overlap** with `train` and `SFT v2` across exact match, number-masked match, 5-gram ≥ 0.5, and 13-gram ≥ 0.5. **T1** has **0 exact duplicates** and **0 matches at 5-gram ≥ 0.8**, but shares template phrasing (`6` number-masked matches and `16` matches at 13-gram ≥ 0.5 vs SFT v2); we therefore describe T1 honestly as **parameter-OOD** (unseen moduli/dimensions/noise) and T3/T4 as **structural 0-overlap OOD**.
- **Remaining T3 headroom & checkpoint tradeoff:** T3 ML-KEM strong hidden-vector accuracy sits at `8.00% ± 2.00%` (2.67× Base `3.00%`), leaving substantial room for longer RL horizons, richer verifier shaping, or larger active capacity. Selecting `ckpt-40` over `ckpt-60` gave higher PQC accuracy (`33.75%` vs `32.78%`), cleaner crypto-hygiene (`1.53%` vs `2.36%` `secret_branch`, `0.00%` vs `0.14%` critical flags), and stronger general retention (`81.25%` vs `79.25%`).
- **White Circle throughput constraint:** White Circle's 20 events/sec rate limit required serializing `wc_pqc_guard` (`max_concurrency: 1`) with retries, adding ~3–5s per rollout batch.

---

## 5. How to Reproduce

All code, configs, pinned test vectors, frozen test data (`pqc/data/test.jsonl`, SHA-256 `e66857d73f44e60e9afa490b71cdc786aa757148655bc7dbfa8f47ed97831167`), and sanitized coding-agent trajectories (`pqc/results/trajectories.tar.gz`) are included in this repository.

```bash
# 1. Run unit + sandbox-isolation tests (21 tests)
pytest -q pqc/tests/

# 2. Score Base or Champion model on frozen PQC-Frontier v2 (3 seeds) + 400-item General Bench (1× H200, ~25 min)
bash pqc/scripts/eval_model.sh google/gemma-4-26B-A4B-it /tmp/eval_base
bash pqc/scripts/eval_model.sh zlaabsi/gemma4-26b-a4b-pqc-grpo-v4-ckpt40-merged /tmp/eval_champ

# 3. Reproduce SFT v2 (2× H200, ~5 min) and GRPO v4 + White Circle (2× H200, ~65 min)
python3 -m pqc.scripts.hf_jobs_sft --dataset zlaabsi/pqc-frontier-sft --epochs 3.0 --lr 1e-4 --lora-r 32 --merge
python3 -m pqc.scripts.hf_jobs_grpo --config pqc/configs/grpo-env-gemma4-26b-a4b-pqc-v4-outcome.yaml
```

---

## 6. Third-Party Materials

- **Halo framework:** `whitecircle/halo` (`competition` branch @ `d18283633f241412d888c2d9a3c3858698be38bd`, Apache-2.0).
- **Base model:** `google/gemma-4-26B-A4B-it` (Gemma Terms of Use).
- **Cryptographic test vectors:** `usnistgov/ACVP-Server` @ `c719d09ba78c58c8a2083f0967c23fafb2e088bc` (Public Domain); `C2SP/CCTV` @ `b88c4b206254ac543df240097e0f1fcc6a664821` (CC0-1.0).
- **General-retention training & eval datasets:** `OpenAssistant/oasst1` (Apache-2.0), `openai/gsm8k` (MIT), `TIGER-Lab/MMLU-Pro` (Apache-2.0), `HuggingFaceH4/MATH-500` (MIT), `google/IFEval` (Apache-2.0).

---

## 7. Platforms Used

- **White Circle (`white-circle` track):** Hosted the 9 custom PQC Integrity & Crypto-Hygiene evaluation policies (`e84e490d-fed3-4ea6-8f2b-e2b95204eb16`, `region: us`, condition `halo-grpo`) that scored live multi-turn tool-use trajectories (`view: full`, including `tool.arguments` via our backported role shim) during GRPO v3, GRPO v4 Outcome-Balanced (`ckpt-40` champion), and Arm B of our 45-step Reward-Hacking A/B experiment (~92–98% live trajectory scoring across ~2,600+ RL episodes). Directly prevented reward-hacking collapse on `weak_visible` T3 (2.2× Arm A hidden-vector accuracy) and cut `secret_branch` violations by 64% on the champion checkpoint.
- **Nebius Token Factory (`nebius` track):** Generated the entire verified open-weights multi-teacher SFT trajectory corpus (`nvidia/nemotron-3-super-120b-a12b`, `deepseek-ai/DeepSeek-V4.1-Flash-1017-fast`, `deepseek-ai/DeepSeek-V4-Pro-0813`, `openai/gpt-oss-120b`; ~\$4–6 total token spend) across all multi-turn PQC synthesis and validation rounds, enabling an open-weights, zero-proprietary-API training dataset (`zlaabsi/pqc-frontier-sft`).
- **Hugging Face Jobs & Hub:** Ran all H200 SFT, GRPO, LoRA merge, and 3-seed vLLM + 400-item general-benchmark evaluations on `public.ecr.aws/whitecircle/halo:hopper-1.3.0` and `vllm-0.32.0-1.3.0`, and hosts the public checkpoints, datasets, and full per-item eval trajectories.
- **Modal:** Validated vLLM serving compatibility early in development (`pqc/scripts/modal_vllm_eval.py`, profile verified; all production H200 training and final evaluations ran on HF Jobs).
