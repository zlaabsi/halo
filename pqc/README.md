# Crypto-Frontier: Post-Quantum & Cryptography Post-Training Pipeline (`pqc/`)

Built for the **White Circle Halo Competition** (`ft-gemma`, plus partner tracks `white-circle`, `nebius`, `modal`), post-training `google/gemma-4-26B-A4B-it` (`apache-2.0`) with **Halo 1.3.0** on defensive, deterministically verifiable post-quantum cryptography (PQC) and applied cryptanalysis tasks.

- **Writeup & interactive figures:** https://huggingface.co/spaces/zlaabsi/crypto-frontier
- **Submitted checkpoint (V4):** [`zlaabsi/Gemma-4-26B-A4B-Crypto-Frontier`](https://huggingface.co/zlaabsi/Gemma-4-26B-A4B-Crypto-Frontier) (`apache-2.0`)
- **V3 code-audit Pareto sibling:** [`zlaabsi/Gemma-4-26B-A4B-Crypto-Frontier-Audit`](https://huggingface.co/zlaabsi/Gemma-4-26B-A4B-Crypto-Frontier-Audit) (`apache-2.0`)
- **Training datasets:** [`zlaabsi/Crypto-Frontier-Dataset`](https://huggingface.co/datasets/zlaabsi/Crypto-Frontier-Dataset) (`v4_sft.jsonl`, `v4_dpo.jsonl`), [`zlaabsi/Crypto-Frontier-Audit-Dataset`](https://huggingface.co/datasets/zlaabsi/Crypto-Frontier-Audit-Dataset), [`zlaabsi/pqc-frontier-sft-v4`](https://huggingface.co/datasets/zlaabsi/pqc-frontier-sft-v4), [`zlaabsi/crypto-frontier-restem-v2`](https://huggingface.co/datasets/zlaabsi/crypto-frontier-restem-v2), [`zlaabsi/pqc-frontier-tasks`](https://huggingface.co/datasets/zlaabsi/pqc-frontier-tasks)

All separable code, scripts, task generators, verifiers, and configs under `pqc/` are licensed under **Apache-2.0** (`pqc/LICENSE`). Third-party vendored materials are documented with exact pinned commits and licenses in `pqc/third_party/NOTICE` and `pqc/sources/SOURCES.md`.

## Quick CPU Verification (0 USD, no GPU)

```bash
PYTHONPATH=. python3 -m pytest -v pqc/tests/
```

## Single-Command Evaluation (Native Halo Image, No Modal Required)

Runs directly inside the public Halo image (`halo:vllm-0.32.0-1.3.0`) on `1× H200` (or against an existing `VLLM_SERVER_URL`), verifying the frozen `eval-freeze-v2` SHA-256 and scoring all 3 evaluation seeds (`1, 2, 3`) plus the 400-item General Retention Bench (`IFEval` + `MATH-500` + `MMLU-Pro`, `T=0`):

```bash
# Score V4 Champion
bash pqc/scripts/eval_model.sh zlaabsi/Gemma-4-26B-A4B-Crypto-Frontier /tmp/eval_v4

# Score Base model
bash pqc/scripts/eval_model.sh google/gemma-4-26B-A4B-it /tmp/eval_base
```

Single-seed / fresh-split evaluation helper (`VLLM_SERVER_URL` optional):

```bash
bash pqc/eval/eval.sh --model zlaabsi/Gemma-4-26B-A4B-Crypto-Frontier --split fresh --fresh_seed 1001 --seed 1 --out /tmp/eval_fresh1001
```

## Task Families (`eval-freeze-v2`: T1, T3, T4)

Following an independent pre-training audit, the earlier T2 split was removed from the benchmark and excluded from all headline numbers (no formal-verification / Lean 4 claims are made). The frozen `eval-freeze-v2` suite evaluates three verifiable defensive families across 240 tasks:

- **T1 (`T1_lattice_audit`, 80 items):** Balanced vulnerable/safe lattice-parameter audits (Core-SVP / primal & dual hardness, toy-dimension LLL weak-noise diagnostics, cyclotomic Galois automorphism symmetry). Shares task templates with training and tests out-of-distribution parameter generalization.
- **T3 (`T3_mlkem_debug`, 100 items, 0-overlap):** Agentic FIPS 203 ML-KEM (512/768/1024) & RFC 10024 `X25519MLKEM768` / X-Wing debugging and implementation graded host-side against hidden NIST ACVP and C2SP/CCTV test vectors.
- **T4 (`T4_protocol_migration`, 60 items, 0-overlap):** Post-quantum protocol transition & hardening audits (NIST IR 8547, SP 800-227, RFC 10024, CIRG Statement 1) with deterministic rule verification.

## Frozen Evaluation Split (`eval-freeze-v2`) & External Sealed Suites

| Suite | Items | `gen_seed` / Source | Integrity & Contamination |
| --- | ---: | --- | --- |
| `pqc/data/test.jsonl` | 240 | `gen_seed=101` (`eval-freeze-v2`) | SHA-256 `e66857d73f44e60e9afa490b71cdc786aa757148655bc7dbfa8f47ed97831167` |
| `fresh_1001` / `fresh_1002` | 240 each | `gen_seed=1001` / `1002` | Generated dynamically by `python3 -m pqc.pqc_tasks.generate` |
| CryptoBench | 54 | Zenodo `23067051` | 0 exact, 0 / 134,724 13-gram overlaps |
| AICrypto MCQ & Static CTF | 135 / 74 | `yuuwwang/aicrypto` (`arXiv:2507.09580`) | 0 exact, 0 / 134,724 13-gram overlaps |
| CryptanalysisBench T1 | 49 | `ethz-spylab/cryptanalysis-benchmark` | 0 scheme leaks |
| General 400 | 400 | IFEval (100) + MATH-500 (150) + MMLU-Pro (150) | 0 exact, 0 / 134,724 13-gram overlaps |

Deterministic contamination verification:

```bash
PYTHONPATH=. python3 pqc/scripts/dedup_check.py --train <train.jsonl> --eval pqc/data/test.jsonl
```
