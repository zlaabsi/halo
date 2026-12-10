We post-trained Gemma-4-26B-A4B (4B active MoE) into a multi-suite cryptography & post-quantum security agent using @WhiteCircle_AI Halo 1.3.0 on @modal_labs H200s + @nebiusai open-weights teachers — verified with 0 contamination across 5 sealed benchmark suites.

Headline results (Base -> V1 GRPO -> Crypto-V2 ReST^EM+WC):
• PQC-Frontier v2 (3-seed frozen test): 21.5% -> 35.1% -> 39.0% (+17.5 pts, T1 80.4%, T4 Migration 4.6x Base, -93.5% secret-branch leaks, -51% tokens)
• Sealed CryptoBench (54 Python CWEs, T=0): 88.9% -> 94.4% (F1 95.8%, 5x lower FPR: 27.8% -> 5.6%, 7/9 CWEs at 100%)
• Sealed AICrypto MCQ (135 expert MCQs, T=0): 90.4% (exact Base parity, +5.9 pts over V1)
• Sealed AICrypto Static CTF (74 exec CTFs): 2.0x V1 (8.1% Champ, 10.8% Pooled ReST^EM)
• General 400 (IFEval + MATH-500 + MMLU-Pro, T=0): ~81.0% mean (IFEval 86-88%, near-zero forgetting)

Three lessons that actually moved the Pareto frontier:
1. Adapting all 128 MoE experts in SFT hurts CTF & general reasoning — a 0.55 weight-space soup with Base + Attention-only multi-turn ReST^EM recovers both while pushing PQC & CryptoBench to new highs.
2. Live White Circle 9-policy filtering caught subtle integrity/hygiene violations in 41.5% of strong-verifier-passing PQC rollouts (0 API errors) — and prevented 2.2x hidden-vector collapse in our 45-step reward-hacking A/B.
3. On Gemma-4-26B-A4B, `--no-thinking` (`gemma4-chat.jinja`) crushed `--thinking` on expert crypto MCQ (90.4% vs 7.4%).

Full open-source writeup, code, datasets, trajectories & weights: [LINK_TO_HF_SPACE_WRITEUP]
#HaloCompetition #PostTraining #Cryptography #PQC #OpenSourceAI
