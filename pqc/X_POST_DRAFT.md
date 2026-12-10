We post-trained Gemma-4-26B-A4B (4B active MoE) into a multi-suite cryptography & post-quantum security agent using @WhiteCircle_AI Halo 1.3.0 on @modal_labs H200s + @nebiusai open-weights teachers — verified with 0 contamination across 5 sealed benchmark suites.

Headline results (Base -> V1 GRPO -> V2 ReST^EM -> Crypto-V3 ReST^EM + Halo DPO):
• PQC-Frontier v2 (3-seed frozen test): 21.5% -> 35.1% -> 39.0% -> 39.3% (+17.8 pts, seed-1 peak 41.3%, T1 82.5%, T4 4.86x Base, -52.7% tokens, 0% critical flags)
• Unseen PQC fresh_1001 / fresh_1002: 38.8% / 40.4% (3-split mean 39.5%)
• Sealed CryptoBench (54 Python CWEs, T=0): 88.9% -> 96.3% (52/54, F1 97.2%, 5x lower FPR: 27.8% -> 5.6%, 8/9 CWEs at 100%!)
• Sealed General 400 (IFEval + MATH-500 + MMLU-Pro, T=0): 81.75% — EXACT ZERO-TAX Base parity! (MATH-500 82.7% > Base)
• Sealed AICrypto MCQ / Static CTF: 88.9% (+4.5 vs V1) / 8.1% (2.0x V1)

Three findings from 19 Halo ablations on Gemma-4-26B-A4B:
1. Sparse MoE knowledge split: Attention-only LoRA from Base keeps 81.8% General / 9.5% CTF but caps PQC T4 at 10-18%; tempered MoE soup (0.55) -> Dual-Engine ReST^EM (on-policy + open-weights Gemma-4-31B-it) -> Halo Native DPO breaks the tradeoff completely.
2. Live White Circle 9-policy API scored 833+ V2/V3 PQC winners with 0 errors, removed 362 subtle violations, and directly powered 46 causal security DPO pairs (cutting tool_call_tamper -3.3 pts vs V2) — on top of our 2.2x hidden-vector reward-hacking A/B proof.
3. Exact prefix-aligned pure-assistant DPO (beta=0.05) outperformed Turn-0 Offline GRPO across every suite simultaneously.

Full open-source writeup, code, datasets, trajectories & weights: [LINK_TO_HF_SPACE_WRITEUP]
#HaloCompetition #PostTraining #Cryptography #PQC #OpenSourceAI
