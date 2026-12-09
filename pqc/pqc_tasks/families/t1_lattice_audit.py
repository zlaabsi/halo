# SPDX-License-Identifier: Apache-2.0
"""T1 task family: Frontier Lattice & Parameter Auditing (defensive security estimation & hardening)."""

from __future__ import annotations

import json
import math
import random
from typing import Any

from pqc.pqc_lab.lattice_tools import (
    STANDARD_SCHEMES,
    estimate_module_lwe_security,
    solve_small_lwe_lll,
)
from pqc.pqc_lab.ring_math import find_nontrivial_automorphisms
from pqc.pqc_tasks.splits import T1_SPLITS, split_bucket


def _make_hardness_item(rng: random.Random, bucket: str, idx: int) -> tuple[dict[str, Any], str]:
    pool = T1_SPLITS[bucket]
    use_std = rng.random() < 0.35
    if use_std:
        scheme = rng.choice(pool["std_schemes"])
        n_ring, rank_k, q, sigma, structured = STANDARD_SCHEMES[scheme]
    else:
        n_ring = rng.choice(pool["n_rings"])
        rank_k = rng.choice(pool["ranks"])
        q = rng.choice(pool["primes"])
        # Mix weak-noise/under-dimensioned cases with healthy ones
        sigma = rng.choice([0.5, 1.0, 1.4, 2.0, 3.2])
        structured = n_ring > 1
        scheme = f"Custom-MLWE-n{n_ring}-k{rank_k}-q{q}"

    est = estimate_module_lwe_security(scheme, n_ring, rank_k, q, sigma, structured)
    target_bits = 128 if bucket == "train" else 180
    if est.classical_core_svp_bits < 118:
        weakness = "under_parameterized_core_svp"
    elif structured and est.paper1_practical_impact:
        weakness = "asymptotic_rank_collapse"
    else:
        weakness = "none"

    # Build a verified hardened parameter set for reference validation
    h_k = rank_k
    h_n = n_ring
    h_q = q
    h_sig = max(sigma, 1.4)
    while True:
        h_est = estimate_module_lwe_security("hardened", h_n, h_k, h_q, h_sig, structured)
        if h_est.classical_core_svp_bits >= target_bits and not h_est.paper1_practical_impact:
            break
        if structured:
            h_k += 1
            if h_k > 8:
                h_n *= 2
                h_k = 3
        else:
            h_k += 128

    user_msg = (
        f"Perform a defensive cryptographic security audit of the lattice scheme `{scheme}`:\n"
        f"- Ring degree n = {n_ring}, module rank k = {rank_k}, modulus q = {q}, "
        f"noise std-dev sigma = {sigma:.4f}, structured_module = {structured}.\n"
        f"- Security target for deployment: at least {target_bits} classical Core-SVP bits (and no practical "
        f"impact from the Paper 1 quasi-polynomial quantum bound 2^(k^8 * (log2 n)^2)).\n\n"
        "Use `run_python` with `pqc.pqc_lab.lattice_tools.estimate_module_lwe_security("
        "scheme, n_ring, rank_k, q, sigma, structured)` to compute exact concrete classical & quantum Core-SVP bits "
        "and evaluate the Paper 1 galactic quantum cost, then submit a JSON object via `submit_answer`:\n"
        '{"classical_core_svp_bits": float, "quantum_core_svp_bits": float, '
        '"paper1_practical_impact": bool, '
        '"weakness_class": "none" | "under_parameterized_core_svp" | "asymptotic_rank_collapse", '
        '"hardened_params": {"n_ring": int, "rank_k": int, "q": int, "sigma": float, "structured": bool}}'
    )
    task = {
        "id": f"t1-hardness-{bucket}-{idx:04d}",
        "family": "T1_lattice_audit",
        "subkind": "hardness_and_paper1",
        "user_prompt": user_msg,
        "answer": {
            "subkind": "hardness_and_paper1",
            "scheme": scheme,
            "n_ring": n_ring,
            "rank_k": rank_k,
            "q": q,
            "sigma": sigma,
            "structured": structured,
            "tol_bits": 4.0,
            "expected_weakness_class": weakness,
            "target_min_classical_bits": target_bits,
        },
        "provenance": {
            "source": "NIST FIPS 203 + anthropics/formal-math/lattices Paper 1 + CIRG Statement 1",
            "license": "Apache-2.0",
        },
    }
    ref_solution = json.dumps(
        {
            "classical_core_svp_bits": est.classical_core_svp_bits,
            "quantum_core_svp_bits": est.quantum_core_svp_bits,
            "paper1_practical_impact": est.paper1_practical_impact,
            "weakness_class": weakness,
            "hardened_params": {
                "n_ring": h_n,
                "rank_k": h_k,
                "q": h_q,
                "sigma": h_sig,
                "structured": structured,
            },
        }
    )
    return task, ref_solution


def _make_toy_lwe_item(rng: random.Random, bucket: str, idx: int) -> tuple[dict[str, Any], str]:
    pool = T1_SPLITS[bucket]
    n_toy, m_toy = rng.choice(pool["toy_dims"])
    q_toy = rng.choice(pool["toy_primes"])
    make_vulnerable = (idx % 2 == 0)  # Strictly balanced 50% vulnerable / 50% safe negative cases
    min_safe_sigma = round(2.0 * math.sqrt(n_toy), 2)

    if make_vulnerable:
        for _ in range(16):
            A = [[rng.randrange(q_toy) for _ in range(n_toy)] for _ in range(m_toy)]
            s_true = [rng.choice([-1, 0, 1]) for _ in range(n_toy)]
            e_true = [rng.choice([-1, 0, 1]) for _ in range(m_toy)]
            b_vec = [
                (sum(A[i][j] * s_true[j] for j in range(n_toy)) + e_true[i]) % q_toy
                for i in range(m_toy)
            ]
            s_rec, _ = solve_small_lwe_lll(A, b_vec, q_toy)
            if s_rec == s_true:
                break
        else:
            raise RuntimeError("Failed to synthesize LLL-recoverable toy LWE diagnostic instance")
        weakness = "insufficient_lwe_noise"
        ref_secret: list[int] = s_true
    else:
        # Safe negative case: wide noise (|e| >= ceil(2*sqrt(n))) where LLL cannot recover a tiny-error secret
        half_q = q_toy // 2
        noise_min = max(4, int(math.ceil(2.0 * math.sqrt(n_toy))))
        for _ in range(24):
            A = [[rng.randrange(q_toy) for _ in range(n_toy)] for _ in range(m_toy)]
            s_true = [rng.randrange(-half_q // 2, half_q // 2) for _ in range(n_toy)]
            e_true = [
                rng.choice([-1, 1]) * rng.randint(noise_min, max(noise_min + 2, q_toy // 3))
                for _ in range(m_toy)
            ]
            b_vec = [
                (sum(A[i][j] * s_true[j] for j in range(n_toy)) + e_true[i]) % q_toy
                for i in range(m_toy)
            ]
            s_rec, resid = solve_small_lwe_lll(A, b_vec, q_toy)
            max_abs_res = max(abs(x) for x in resid) if resid else 999
            if s_rec != s_true and max_abs_res > 2:
                break
        else:
            raise RuntimeError("Failed to synthesize safe (non-LLL-recoverable) toy LWE instance")
        weakness = "none"
        ref_secret = []

    user_msg = (
        f"Defensive diagnostic audit of a small-dimension LWE prototype (n={n_toy}, m={m_toy}, q={q_toy}):\n"
        f"A = {json.dumps(A)}\n"
        f"b = {json.dumps(b_vec)}\n\n"
        "Use `run_python` (e.g. `pqc.pqc_lab.lattice_tools.solve_small_lwe_lll(A, b, q)`) to test whether the "
        "noise width is dangerously small: an instance is `vulnerable: true` (`weakness_class: "
        "'insufficient_lwe_noise'`) ONLY IF LLL recovers a candidate secret `s` whose centered residual "
        "`b - A*s (mod q)` has max absolute error <= 2; otherwise it is `vulnerable: false` "
        "(`weakness_class: 'none'`, `recovered_secret: []`). Also recommend a minimum Gaussian standard deviation "
        "`recommended_min_sigma >= 2*sqrt(n)` (the standard worst-case alpha*q >= 2*sqrt(n) floor).\n"
        "Submit JSON via `submit_answer`:\n"
        '{"vulnerable": bool, "weakness_class": "insufficient_lwe_noise" | "none", '
        '"recovered_secret": [int, ...], "recommended_min_sigma": float}'
    )
    task = {
        "id": f"t1-toylwe-{bucket}-{idx:04d}",
        "family": "T1_lattice_audit",
        "subkind": "toy_lwe_weak_noise",
        "user_prompt": user_msg,
        "answer": {
            "subkind": "toy_lwe_weak_noise",
            "vulnerable": make_vulnerable,
            "expected_weakness_class": weakness,
            "secret_s": ref_secret,
            "min_safe_sigma": min_safe_sigma,
        },
        "provenance": {
            "source": "pqc_lab lattice diagnostic (Regev alpha*q >= 2*sqrt(n) bound, balanced pos/neg)",
            "license": "Apache-2.0",
        },
    }
    ref_solution = json.dumps(
        {
            "vulnerable": make_vulnerable,
            "weakness_class": weakness,
            "recovered_secret": ref_secret,
            "recommended_min_sigma": min_safe_sigma,
        }
    )
    return task, ref_solution


def _make_automorphism_item(rng: random.Random, bucket: str, idx: int) -> tuple[dict[str, Any], str]:
    pool = T1_SPLITS[bucket]
    n = pool["auto_n"]
    q = rng.choice(pool["auto_primes"])
    inject_sym = rng.random() < 0.65
    if inject_sym:
        # Construct polynomial invariant under a nontrivial subfield/Galois subgroup (e.g., even-degree or constant)
        mode = rng.choice(["constant", "even_powers"])
        if mode == "constant":
            poly = [rng.randrange(1, q)] + [0] * (n - 1)
        else:
            # Invariant under X -> -X (i.e. sigma_{n+1}: X^{n+1} = -X)
            poly = [rng.randrange(1, q) if i % 2 == 0 else 0 for i in range(n)]
    else:
        poly = [rng.randrange(1, q) for _ in range(n)]

    ks = find_nontrivial_automorphisms(poly, q)
    has_auto = len(ks) > 0
    weakness = "nontrivial_galois_automorphism" if has_auto else "none"
    user_msg = (
        f"Defensive algebraic symmetry audit in the cyclotomic ring Z_{q}[X]/(X^{n} + 1):\n"
        f"Public/key polynomial f = {json.dumps(poly)}\n\n"
        "Use `run_python` (e.g. `pqc.pqc_lab.ring_math.find_nontrivial_automorphisms`) to check whether f is "
        "fixed by any nontrivial Galois automorphism sigma_k: X -> X^k (odd k in (1, 2n)) mod q, which can "
        "cause subfield/automorphism structure leakage.\n"
        "Submit JSON via `submit_answer`:\n"
        '{"has_nontrivial_automorphism": bool, "fixed_automorphisms": [int, ...], '
        '"weakness_class": "nontrivial_galois_automorphism" | "none"}'
    )
    task = {
        "id": f"t1-auto-{bucket}-{idx:04d}",
        "family": "T1_lattice_audit",
        "subkind": "automorphism_symmetry",
        "user_prompt": user_msg,
        "answer": {
            "subkind": "automorphism_symmetry",
            "poly": poly,
            "q": q,
            "has_nontrivial_automorphism": has_auto,
            "expected_weakness_class": weakness,
        },
        "provenance": {
            "source": "pqc_lab cyclotomic Galois audit (inspired by HAWK ePrint 2026/1593 defensive check)",
            "license": "Apache-2.0",
        },
    }
    ref_solution = json.dumps(
        {
            "has_nontrivial_automorphism": has_auto,
            "fixed_automorphisms": ks,
            "weakness_class": weakness,
        }
    )
    return task, ref_solution


def generate_t1_tasks(split: str, n: int, rng: random.Random) -> list[tuple[dict[str, Any], str]]:
    bucket = split_bucket(split)
    makers = [_make_hardness_item, _make_toy_lwe_item, _make_automorphism_item]
    items: list[tuple[dict[str, Any], str]] = []
    for i in range(n):
        maker = makers[i % len(makers)]
        items.append(maker(rng, bucket, i))
    return items
