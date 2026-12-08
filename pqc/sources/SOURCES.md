# Provenance & Licensing Registry (`pqc/sources/SOURCES.md`)

Every external source used in this project (code, test vectors, formal statements, task design, or conceptual grounding) is tracked here with its exact version/commit, license, and usage scope.

| Source | URL / Identifier | Version / Pinned Commit | License | Usage in `pqc/` |
|---|---|---|---|---|
| **NIST FIPS 203 (ML-KEM)** | https://csrc.nist.gov/pubs/fips/203/final | Final (Aug 2024) | Public domain (NIST) | Normative specification for `pqc_lab/mlkem.py`, T3 tasks, and `query_spec` excerpts |
| **NIST SP 800-227** | https://csrc.nist.gov/pubs/sp/800/227/final | Final (Sep 2025) | Public domain (NIST) | KEM usage & hybrid migration rules for T4 |
| **NIST IR 8547** | https://csrc.nist.gov/pubs/ir/8547/final | Final (Oct 2026) | Public domain (NIST) | PQC transition deprecation timelines (2030/2035) for T4 |
| **NIST IR 8610** | https://csrc.nist.gov/pubs/ir/8610/final | Round 3 Additional Signatures (May 2026) | Public domain (NIST) | Reference context for PQC signature landscape |
| **NIST ACVP-Server (ML-KEM)** | https://github.com/usnistgov/ACVP-Server | `c719d09ba78c58c8a2083f0967c23fafb2e088bc` (2026-12-01) | Public domain (NIST) | Vendored hidden conformance vectors for `pqc_lab` tests & T3 verifier |
| **C2SP/CCTV (ML-KEM)** | https://github.com/C2SP/CCTV/tree/main/ML-KEM | `b88c4b206254ac543df240097e0f1fcc6a664821` (2026-11-01) | CC0-1.0 | Vendored intermediate, modulus, strcmp, and unluckysample vectors for `pqc_lab` & T3 |
| **Anthropic `formal-math/lattices`** | https://github.com/anthropics/formal-math/tree/main/lattices | `6bb031d7ecd6f25331359cd20e5d4333f389da9b` (2026-12-02) | Apache-2.0 | Vendored Lean 4 `Challenge/` statements, `comparator-*.json`, `docs/departures.md` → extracted into `formal_math_index.json` for T1 & T2 formal auditing |
| **IETF RFC 7748 (X25519)** | https://datatracker.ietf.org/doc/html/rfc7748 | RFC 7748 (Jan 2016) | IETF Trust | Reference `pqc_lab/x25519.py` and §5.2/§6.1 test vectors |
| **IETF RFC 10024 / TLS ECDHE+MLKEM** | https://datatracker.ietf.org/doc/draft-ietf-tls-ecdhe-mlkem/ | RFC 10024 (Aug 2026) | IETF Trust | `X25519MLKEM768` hybrid wire format (`ek_mlkem ‖ x25519`, `ss_mlkem ‖ ss_x25519`) for `pqc_lab/hybrid.py`, T3, T4 |
| **IETF X-Wing KEM** | https://datatracker.ietf.org/doc/draft-connolly-cfrg-xwing-kem/ | CFRG draft | IETF Trust | Hybrid SHA3-256 combiner in `pqc_lab/hybrid.py` & T3 |
| **CIRG Statement 1** | https://cirg.org/statements/1/ | 2026-11-30 | Reference only (no verbatim redistribution) | Defensive security recommendations (asymptotic vs concrete gap, max parameter sets, unstructured backups) paraphrased in T1 & T4 |
| **Workshop Lattice Frontier** | https://latticefrontier.org | MIT CSAIL, 2026-11-16..17 | Reference only | Frontier task taxonomy (lattice probing, hardness estimators, quantum algorithms) |
| **Recent 2026 PQC Papers** | MechCrypto (ePrint 2026/3050), CryptanalysisBench (arXiv:2607.18538), HAWK (2026/1593), HQC masking (2026/2509), SQIsign (2026/2153), Triptych (2026/3084), zkSecurity Evals (2026-12-02) | Jul–Dec 2026 | Per-paper (metadata & paraphrased defensive design only) | Multi-turn agentic loop design (MechCrypto), recall-vs-rediscovery split discipline (CryptanalysisBench), defensive audit taxonomy |
| **White Circle Halo** | https://github.com/whitecircle/halo | `d18283633f241412d888c2d9a3c3858698be38bd` (v1.3.0, `competition`) | Halo License | Post-training framework, Gemma 4 recipes, environmental GRPO, White Circle scorer |
