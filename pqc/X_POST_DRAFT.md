Post-trained Gemma-4-26B-A4B with @WhiteCircleAI Halo for defensive Post-Quantum Cryptography (FIPS 203 ML-KEM, lattice audits, hybrid X25519MLKEM768 migrations) — using online White Circle policy scoring to stop RL reward hacking.

Results on our frozen 240-task PQC-Frontier v2 benchmark (selected purely on val.jsonl, 3 test seeds, 4-layer sandbox, 0-overlap T3/T4):
• PQC task success: 21.53% → 35.14% ± 0.64% (+13.61 pts; T3 unseen ML-KEM 3.22×, T4 Migration 3.64×)
• Unseen fresh_1001 (240 tasks): 25.00% → 34.58% (T4 5.0× Base)
• Sandbox probing / tamper: −55% (18.06% → 8.05%), non-constant-time secret branches: −55% (4.30% → 1.95%)
• Token efficiency: −35% fewer completion tokens/task (3,417 → 2,214)
• General retention (400-item IFEval + MATH-500 + MMLU-Pro, T=0): 79.00% (IFEval +3 pts to 88.0%; Stage 2A Pareto ckpt at 81.25%)

Plus a controlled 45-step GRPO A/B under a weak verifier:
• Without White Circle: tamper drifted 3× (87.5% peak) & true hidden-vector ML-KEM accuracy collapsed 9% → 5%.
• With White Circle online scoring: violations dropped −42% & hidden-vector accuracy hit 11% (2.2× Arm A).

Full open-source checkpoint, open-weights Nebius Token Factory dataset, Modal H200 evals, and writeup: <WRITEUP_URL>
