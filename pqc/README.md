# PQC Frontier Agentic Post-Training Pipeline (`pqc/`)

Built for the **White Circle Halo Competition** (`ft-gemma` + `white-circle`), post-training `google/gemma-4-26B-A4B-it` with **Halo 1.3.0** on strictly defensive, verifiable post-quantum cryptography (PQC) research, formal auditing, implementation debugging, and migration tasks.

All separable code, scripts, task generators, verifiers, and configs under `pqc/` are licensed under **Apache-2.0** (`pqc/LICENSE`). Third-party vendored materials are documented with exact pinned commits and licenses in `pqc/third_party/NOTICE` and `pqc/sources/SOURCES.md`.

## Quick CPU Verification (0 USD, no GPU)

```bash
PYTHONPATH=. python3 -m pytest -v pqc/tests/
```

## Deterministic Task Generation & Contamination Check

```bash
# Generate train / val / test / fresh splits
PYTHONPATH=. python3 -m pqc.pqc_tasks.generate --split train --n 2400 --gen_seed 42 --out /tmp/train.jsonl
PYTHONPATH=. python3 -m pqc.pqc_tasks.generate --split test  --n 240  --gen_seed 101 --out /tmp/test.jsonl
PYTHONPATH=. python3 -m pqc.pqc_tasks.generate --split fresh --n 240  --gen_seed 1001 --out /tmp/fresh.jsonl

# Exact + 5-gram Jaccard contamination check
PYTHONPATH=. python3 pqc/scripts/dedup_check.py --train /tmp/train.jsonl --eval /tmp/test.jsonl
PYTHONPATH=. python3 pqc/scripts/dedup_check.py --train /tmp/train.jsonl --eval /tmp/fresh.jsonl
```

## Evaluation (vLLM, `VLLM_SERVER_URL` preferred)

```bash
VLLM_SERVER_URL=http://127.0.0.1:8000/v1 \
  bash pqc/eval/eval.sh --model <hf_id_or_path> --seed 1 --split test --out /tmp/pqc_eval
```

## Task Families (T1–T4)

- **T1 (`T1_lattice_audit`)**: Concrete Core-SVP / Paper 1 galactic quantum cost auditing, toy-dimension LLL weak-noise diagnostics, and cyclotomic Galois automorphism symmetry checks.
- **T2 (`T2_formal_audit`)**: Formal proof/reduction auditing derived from all 385 Lean 4 theorem statements in `anthropics/formal-math/lattices` (Apache-2.0), checking axioms (`propext`, `Classical.choice`, `Quot.sound`), hypotheses, bounds, and executable counterexamples.
- **T3 (`T3_mlkem_debug`)**: Agentic FIPS 203 ML-KEM (512/768/1024) & RFC 10024 `X25519MLKEM768` / X-Wing implementation and debugging graded host-side against hidden NIST ACVP and C2SP/CCTV vectors.
- **T4 (`T4_protocol_migration`)**: Post-quantum transition & hardening audits (NIST IR 8547, SP 800-227, RFC 10024, CIRG Statement 1) with deterministic diff rule verification.

## Frozen Evaluation Splits (`eval-freeze-v1`)

| Split | Items | `gen_seed` | SHA-256 | Contamination vs `train` |
| --- | ---: | ---: | --- | --- |
| `pqc/data/test.jsonl` | 240 | 101 | `a5988cdb324e0695b91304ffa0fa5f53a741319d3b0ca263623e094e5af3ab15` | 0 exact, 0 near ≥ 0.8 (`max_jaccard=0.7867`) |
| `train.jsonl` | 2,400 | 42 | `4f34dd69dd7b411bdac58ddb5d39c965ee064d2c039819ee51e1a11f3d35c727` | — |
| `val.jsonl` | 200 | 77 | `ee7715c538432fb15f80506237d4f67a642b421b83b9141e97044f0a3ad612fd` | 0 exact, 0 near ≥ 0.8 (`max_jaccard=0.7867`) |
| `fresh_1001.jsonl` | 240 | 1001 | `e268b749599c9678fa6a0c0279eeab0bf4af7e38501b39fd22ac69046ecd3172` | 0 exact, 0 near ≥ 0.8 (`max_jaccard=0.7867`) |
| `fresh_1002.jsonl` | 240 | 1002 | `596a2259682c144541f8c9e66e818c1bf4f950ee23e97601a8e9cd875cb175d6` | 0 exact, 0 near ≥ 0.8 (`max_jaccard=0.7867`) |
