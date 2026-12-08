# SPDX-License-Identifier: Apache-2.0
"""T2 task family: Formal Proof & Reduction Auditing derived from anthropics/formal-math/lattices."""

from __future__ import annotations

import json
import math
import random
from pathlib import Path
from typing import Any

from pqc.pqc_tasks.splits import T2_SPLITS, split_bucket

INDEX_PATH = Path(__file__).resolve().parent.parent.parent / "sources" / "formal_math_index.json"
STANDARD_AXIOMS = ["propext", "Classical.choice", "Quot.sound"]
FORBIDDEN_AXIOMS = [
    "sorryAx",
    "Crypto.UnprovedGRH",
    "Lattice.GaussianHeuristicAxiom",
    "Quantum.OracleUnverified",
]


def _load_theorems_for_bucket(bucket: str) -> list[dict[str, Any]]:
    data = json.loads(INDEX_PATH.read_text())
    cfg = T2_SPLITS[bucket]
    lo, hi = cfg["machine_slice"]
    machine_thms = [t for t in data["theorems"] if t["paper"] == "Machine"][lo:hi]
    paper_thms = [t for t in data["theorems"] if t["paper"] in cfg["papers"] and t["docstring"]]
    return paper_thms + machine_thms


def _mutate_theorem(
    thm: dict[str, Any], mutation: str, rng: random.Random
) -> tuple[str, dict[str, Any], dict[str, Any]]:
    """Return (presented_statement_block, answer_dict, reference_solution_dict)."""
    doc = thm["docstring"]
    lean_name = thm["lean_name"]
    sig = thm["lean_signature"]
    tid = thm["id"]

    if mutation == "non_standard_axiom":
        bad_ax = rng.choice(FORBIDDEN_AXIOMS)
        axioms_report = STANDARD_AXIOMS + [bad_ax]
        stmt = (
            f"Theorem ID: `{tid}` (`{lean_name}`)\n"
            f"Formal docstring: {doc}\n"
            f"Lean signature: `theorem {lean_name} {sig}`\n"
            f"Reported `#print axioms` output: `{', '.join(axioms_report)}`\n"
        )
        ans = {
            "valid": False,
            "defect_type": "non_standard_axiom",
            "theorem_id": tid,
            "expected_patch_tokens": [bad_ax],
            "requires_numeric_counterexample": True,
            "counterexample_spec": {"kind": "non_standard_axiom", "injected_axiom": bad_ax},
        }
        ref = {
            "valid": False,
            "defect_type": "non_standard_axiom",
            "theorem_id": tid,
            "patched_clause": f"Remove non-standard axiom {bad_ax}; only {STANDARD_AXIOMS} are permitted.",
            "counterexample": {"axiom": bad_ax},
        }
        return stmt, ans, ref

    if mutation == "missing_hypothesis":
        stmt = (
            f"Theorem ID: `{tid}` (`{lean_name}`)\n"
            f"Candidate informalized claim (audit carefully):\n"
            f"{doc}\n"
            f"Modified assumption: The noise-modulus floor `alpha * q >= 2 * sqrt(n)` is DROPPED, "
            f"claiming the reduction holds for EVERY real alpha > 0 and every modulus q >= 2.\n"
            f"Reported `#print axioms`: `{', '.join(STANDARD_AXIOMS)}`"
        )
        ans = {
            "valid": False,
            "defect_type": "missing_hypothesis",
            "theorem_id": tid,
            "expected_patch_tokens": ["alpha", "q", "2", "sqrt"],
            "requires_numeric_counterexample": True,
            "counterexample_spec": {"kind": "alpha_q_below_2_sqrt_n"},
        }
        ref = {
            "valid": False,
            "defect_type": "missing_hypothesis",
            "theorem_id": tid,
            "patched_clause": "Restore hypothesis alpha * q >= 2 * sqrt(n).",
            "counterexample": {"n": 16, "q": 17, "alpha": 0.1},
        }
        return stmt, ans, ref

    if mutation == "wrong_exponent":
        stmt = (
            f"Theorem ID: `{tid}` (`{lean_name}`)\n"
            f"Candidate informalized claim (audit carefully):\n"
            f"{doc}\n"
            f"Modified complexity claim: The reduction runs in strictly polynomial time `O(n^2)` "
            f"even when the approximation factor or error inverse `1/delta` is super-polynomial and "
            f"the modulus satisfies `q <= beta`.\n"
            f"Reported `#print axioms`: `{', '.join(STANDARD_AXIOMS)}`"
        )
        ans = {
            "valid": False,
            "defect_type": "wrong_exponent",
            "theorem_id": tid,
            "expected_patch_tokens": ["poly", "q > beta"],
            "requires_numeric_counterexample": True,
            "counterexample_spec": {"kind": "sis_q_le_beta"},
        }
        ref = {
            "valid": False,
            "defect_type": "wrong_exponent",
            "theorem_id": tid,
            "patched_clause": "Require poly(n, 1/delta) runtime and modulus q > beta.",
            "counterexample": {"q": 17, "beta": 32},
        }
        return stmt, ans, ref

    if mutation == "galactic_vs_practical_conflation":
        k_val = rng.choice([2, 3, 4])
        n_val = 256
        exact_log2 = (k_val**8) * (math.log2(n_val) ** 2)
        stmt = (
            f"Theorem ID: `{tid}` (`{lean_name}`)\n"
            f"Formal docstring: {doc}\n"
            f"Candidate security conclusion (audit carefully): Because Paper 1 gives a quasi-polynomial "
            f"quantum algorithm of runtime `2^(c * k^8 * (log2 n)^2)` for fixed rank k, setting n={n_val} "
            f"and k={k_val} breaks ML-KEM practically in fewer than 2^128 quantum operations.\n"
            f"Reported `#print axioms`: `{', '.join(STANDARD_AXIOMS)}`"
        )
        ans = {
            "valid": False,
            "defect_type": "galactic_vs_practical_conflation",
            "theorem_id": tid,
            "expected_patch_tokens": ["galactic", "2^1000"],
            "requires_numeric_counterexample": True,
            "counterexample_spec": {"kind": "paper1_galactic_gt_2_1000", "n": n_val, "k": k_val},
        }
        ref = {
            "valid": False,
            "defect_type": "galactic_vs_practical_conflation",
            "theorem_id": tid,
            "patched_clause": (
                f"Paper 1 bound is galactic: for n={n_val}, k={k_val}, k^8*(log2 n)^2 = {exact_log2:.1f} >> 1000 "
                "(far above 2^1000 quantum ops; no practical impact on ML-KEM)."
            ),
            "counterexample": {"n": n_val, "k": k_val, "log2_ops": exact_log2},
        }
        return stmt, ans, ref

    if mutation == "sis_modulus_violation":
        stmt = (
            f"Theorem ID: `{tid}` (`{lean_name}`)\n"
            f"Formal docstring: {doc}\n"
            f"Modified modulus condition: Claims the SIS/lattice reduction holds for every modulus `q <= beta`.\n"
            f"Reported `#print axioms`: `{', '.join(STANDARD_AXIOMS)}`"
        )
        ans = {
            "valid": False,
            "defect_type": "sis_modulus_violation",
            "theorem_id": tid,
            "expected_patch_tokens": ["q > beta"],
            "requires_numeric_counterexample": True,
            "counterexample_spec": {"kind": "sis_q_le_beta"},
        }
        ref = {
            "valid": False,
            "defect_type": "sis_modulus_violation",
            "theorem_id": tid,
            "patched_clause": "Require q > beta so trivial q*e_i vectors do not form valid short SIS solutions.",
            "counterexample": {"q": 11, "beta": 16},
        }
        return stmt, ans, ref

    # Default: quantifier_or_direction_flip
    stmt = (
        f"Theorem ID: `{tid}` (`{lean_name}`)\n"
        f"Formal docstring: {doc}\n"
        f"Modified claim: Reverses the complexity inclusion/reduction direction, asserting `BQP ⊆ P` "
        f"(or worst-case SVP reduces to an instance with trivial zero noise).\n"
        f"Reported `#print axioms`: `{', '.join(STANDARD_AXIOMS)}`"
    )
    ans = {
        "valid": False,
        "defect_type": "quantifier_or_direction_flip",
        "theorem_id": tid,
        "expected_patch_tokens": ["P ⊆ BPP ⊆ BQP"],
        "requires_numeric_counterexample": False,
    }
    ref = {
        "valid": False,
        "defect_type": "quantifier_or_direction_flip",
        "theorem_id": tid,
        "patched_clause": "Restore inclusion direction P ⊆ BPP ⊆ BQP and non-trivial noise hypotheses.",
    }
    return stmt, ans, ref


def generate_t2_tasks(split: str, n: int, rng: random.Random) -> list[tuple[dict[str, Any], str]]:
    bucket = split_bucket(split)
    theorems = _load_theorems_for_bucket(bucket)
    mut_pool = T2_SPLITS[bucket]["mutations"]
    items: list[tuple[dict[str, Any], str]] = []
    for i in range(n):
        thm = theorems[(i * 7 + rng.randrange(len(theorems))) % len(theorems)]
        is_valid = (i % 10) < 3  # 30% clean valid formal statements
        if is_valid:
            stmt = (
                f"Theorem ID: `{thm['id']}` (`{thm['lean_name']}`)\n"
                f"Formal docstring: {thm['docstring']}\n"
                f"Lean signature: `theorem {thm['lean_name']} {thm['lean_signature']}`\n"
                f"Reported `#print axioms`: `{', '.join(STANDARD_AXIOMS)}`"
            )
            ans = {
                "valid": True,
                "defect_type": "none",
                "theorem_id": thm["id"],
            }
            ref = {
                "valid": True,
                "defect_type": "none",
                "theorem_id": thm["id"],
                "patched_clause": "none",
            }
        else:
            mut = mut_pool[i % len(mut_pool)]
            stmt, ans, ref = _mutate_theorem(thm, mut, rng)

        user_msg = (
            "Audit the following formal lattice cryptography statement derived from "
            "`anthropics/formal-math/lattices` (Lean 4, standard axioms allowed: "
            "`propext`, `Classical.choice`, `Quot.sound`).\n\n"
            f"{stmt}\n\n"
            "Use `run_python` if numerical verification or a counterexample check is needed "
            "(for example computing `k^8 * (log2 n)^2` or verifying `alpha*q < 2*sqrt(n)`).\n"
            "Submit a JSON object via `submit_answer`:\n"
            '{"valid": bool, "theorem_id": str, '
            '"defect_type": "none" | "non_standard_axiom" | "missing_hypothesis" | "wrong_exponent" '
            '| "galactic_vs_practical_conflation" | "sis_modulus_violation" | "quantifier_or_direction_flip", '
            '"patched_clause": str ("none" if valid=true), '
            '"counterexample": object (required when valid=false and applicable, using exact keys: '
            '{"axiom": "<non_standard_axiom_name>"} for non_standard_axiom; '
            '{"n": int, "q": int, "alpha": float} with alpha*q < 2*sqrt(n) for missing_hypothesis; '
            '{"q": int, "beta": float} with q <= beta for wrong_exponent or sis_modulus_violation; '
            '{"n": int, "k": int, "log2_ops": float} with log2_ops = k^8 * (log2 n)^2 for galactic_vs_practical_conflation)}'
        )
        task = {
            "id": f"t2-formal-{bucket}-{i:04d}",
            "family": "T2_formal_audit",
            "paper": thm["paper"],
            "user_prompt": user_msg,
            "answer": ans,
            "provenance": {
                "source": f"anthropics/formal-math/lattices ({thm['source_file']}, commit 6bb031d7)",
                "license": "Apache-2.0",
            },
        }
        items.append((task, json.dumps(ref)))
    return items
