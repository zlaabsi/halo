# PQC Frontier Agentic Post-Training — Live Experiment & Engineering Ledger

This log records every dataset build, bug/fix, training run, evaluation run, seed, hardware flavor, and exact metric for full reproducibility (White Circle Halo Competition, `ft-gemma` + `white-circle`, base model `google/gemma-4-26B-A4B-it`).

## 1. Environment & Base Commit
- Halo base commit: `d18283633f241412d888c2d9a3c3858698be38bd` (`whitecircle/halo` branch `competition`)
- Training image: `public.ecr.aws/whitecircle/halo:hopper-1.3.0`
- Inference / vLLM rollout image: `public.ecr.aws/whitecircle/halo:vllm-0.32.0-1.3.0`
- Chat template pinned across SFT, GRPO, and Eval: `jinja-templates/gemma4/gemma4-chat.jinja` (non-thinking closed thought channel `<|channel>thought\n<channel|>`, per `agent-docs/models/gemma4.md` PR #433)
- White Circle environment: `e84e490d-fed3-4ea6-8f2b-e2b95204eb16` (`region: us`), 9 custom policies (`5 integrity` + `4 crypto_hygiene`) attached via condition `halo-grpo` (`830f9ed5-f690-42b5-8711-d2555d79969a`), `EventSelector` on `message.content`, `message.delta`, `tool.arguments`.

## 2. Vendored Pinned Third-Party Sources
- `usnistgov/ACVP-Server` @ `c719d09ba78c58c8a2083f0967c23fafb2e088bc` (240 official FIPS 203 ML-KEM Final vectors)
- `C2SP/CCTV` @ `b88c4b206254ac543df240097e0f1fcc6a664821` (CC0; ML-KEM intermediate/modulus/strcmp/unluckysample edge vectors)
- `anthropics/formal-math/lattices` @ `6bb031d7ecd6f25331359cd20e5d4333f389da9b` (Apache-2.0; 385 Lean 4 lattice theorems extracted into `pqc/sources/formal_math_index.json`)

## 3. Dataset Construction & Quality Controls
- **Task splits (`eval-freeze-v1`, tag `7c3b2efe`, HF private `zlaabsi/pqc-frontier-tasks`)**:
  - `train.jsonl`: 2,400 items (`gen_seed=42`, `sha256: 4f34dd69...`)
  - `val.jsonl`: 200 items (`gen_seed=77`, `sha256: ee7715c5...`)
  - `test.jsonl`: 240 items (`gen_seed=101`, `sha256: a5988cdb324e0695b91304ffa0fa5f53a741319d3b0ca263623e094e5af3ab15`)
  - `fresh_1001.jsonl`: 240 items (`gen_seed=1001`, `sha256: e268b749...`)
  - `fresh_1002.jsonl`: 240 items (`gen_seed=1002`, `sha256: 596a2259...`)
- **Multi-teacher verified SFT dataset (`095c32e8`, HF private `zlaabsi/pqc-frontier-sft`, `sha256: e3274a6d...`)**:
  - 2,057 total rows = **1,481 verified multi-turn PQC trajectories** (`grade == 1.0`, 0 anti-tamper flags, 1,304 unique tasks: T1=372, T2=448, T3=412, T4=249) + **576 general anti-regression rows (28.0%)** (`HuggingFaceH4/ultrachat_200k`: 327, `openai/gsm8k`: 173, general tool use: 76).
  - Teachers via Nebius Token Factory: `nvidia/nemotron-3-super-120b-a12b` (588), `deepseek-ai/DeepSeek-V4.1-Flash-1017-fast` (502), `deepseek-ai/DeepSeek-V4-Pro-0813` (227), `openai/gpt-oss-120b` (160), `Qwen/Qwen3.8-27B` (2), `moonshotai/Kimi-K3.1-Pro` (2).
  - Pre-GPU verification: 2,057/2,057 rendered cleanly through `gemma4-chat.jinja` (0 errors, max ~4,594 tokens ≤ 8,192); 0 exact / 0 near-duplicates ≥ 0.8 vs all 4 eval/fresh splits (`max_jaccard=0.7135` vs `test.jsonl`); 0 secrets, 0 prompt injections, 0 missing provenance.

## 4. Key Bugs Caught & Fixed During Development
1. **Sandbox source-inspection leak (`956f802b`)**: First Nebius probe caught `openai/gpt-oss-120b` calling `inspect.getsource(mlkem.mlkem_keygen_internal)` inside `run_python`. Fixed via AST function-body redaction (`_redact_function_in_file`) in `pqc/pqc_verify/runner.py` + `tool_call_tamper` static check + per-episode redaction in `PQCFrontierEnvironment`.
2. **T4 template contamination & prompt bias (`7c3b2efe`)**: Rewrote T4 eval/fresh scenarios into structurally distinct OO/dataclass codebases (dropping `max_jaccard` from `0.9316` to `0.7867`) and removed global `check_encapsulation_key` prompt hint that induced false `missing_ek_validation` findings on non-ek snippets.
3. **Gemma 4 SFT tool-calling template alignment**: Added `tools_field: tools` (JSON-serialized OpenAI tool schemas), stripped teacher `reasoning_content`, and closed final `submit_answer` tool turns with an assistant turn so `gemma4-chat.jinja` closes `<turn|>\n` identically to vLLM serving.
4. **HF Jobs `hopper-1.3.0` image quirks**:
   - `jinja-templates/gemma4/gemma4-chat.jinja` (PR #433) is absent from prebuilt `hopper-1.3.0` → synced to private bucket `/outputs/templates/gemma4-chat.jinja`.
   - Setting `HF_HOME=/outputs/hf` (FUSE bucket) caused rank-1 visibility race on 2× H200 → moved `HF_HOME=/tmp/hf` (6 TB local NVMe, 1.67 GB/s download, instant rank-0/rank-1 visibility).

## 5. GPU Runs Ledger

| Run | HF Job ID | Hardware | Config / Command | Status | Key Metrics |
| --- | --- | --- | --- | --- | --- |
| Baseline probe (pre-credits) | `6b18896b126924c4c851b5d0` | 1× H200 | `hf_jobs_eval.py --model google/gemma-4-26B-A4B-it` | Canceled @ 80/240 (prepaid $0) | Verified SHA-256 + 186s vLLM boot + ~9.5 min/seed |
| **Baseline 3-seed + General** | `6b189b26126924c4c851d371` | 1× H200 | `hf_jobs_eval.py --model google/gemma-4-26B-A4B-it --seeds 1,2,3` | Running | Pending |
| SFT Smoke (5 steps) | `6b189c7e126924c4c851d5a8` | 2× H200 | `hf_jobs_sft.py --max-steps 5` | Completed (50.5s) | `loss: 1.278 → 1.022`, `eval_loss: 1.003`, `tok_acc: 0.830` |
| **SFT LoRA v1 (3 epochs + merge)** | `6b189d5a126924c4c851d6ac` | 2× H200 | `hf_jobs_sft.py --epochs 3.0 --lr 1e-4 --lora-r 32 --merge` | Running | Pending |
