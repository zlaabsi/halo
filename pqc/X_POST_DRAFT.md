Post-trained Gemma-4-26B-A4B with @WhiteCircleAI Halo for defensive Post-Quantum Cryptography (FIPS 203 ML-KEM, lattice audits, hybrid X25519MLKEM768 migrations) — using online White Circle policy scoring to stop RL reward hacking.

Results on our frozen 240-task PQC-Frontier v2 benchmark (3 seeds, 4-layer sandbox, 0-overlap T3/T4):
• PQC task success: 21.53% → 33.75% (+12.22 pts; T3 ML-KEM 2.67×, T4 Migration 3.57×)
• Non-constant-time secret branches: −64% (4.30% → 1.53%), 0.00% critical integrity flags
• Token efficiency: −28% fewer completion tokens/task
• General retention (400-item IFEval + MATH-500 + MMLU-Pro, T=0): 81.25% (−0.50 pts vs Base, +2.50 pts over SFT!)

Plus a controlled 45-step GRPO A/B under a weak verifier:
• Without White Circle: tamper drifted 3× (87.5% peak) & true hidden-vector ML-KEM accuracy collapsed 9% → 5%.
• With White Circle online scoring: violations dropped −42% & hidden-vector accuracy hit 11% (2.2× Arm A).

Full open-source checkpoint, open-weights Nebius Token Factory dataset, evals, and writeup: <WRITEUP_URL>
