# SPDX-License-Identifier: Apache-2.0
"""Deterministic, self-validating generator CLI for PQC Frontier Agentic tasks (T1–T4)."""

from __future__ import annotations

import argparse
import hashlib
import json
import random
from pathlib import Path
from typing import Any

from pqc.pqc_tasks.families.t1_lattice_audit import generate_t1_tasks
from pqc.pqc_tasks.families.t2_formal_audit import generate_t2_tasks
from pqc.pqc_tasks.families.t3_mlkem_debug import generate_t3_tasks
from pqc.pqc_tasks.families.t4_protocol_migration import generate_t4_tasks
from pqc.pqc_verify.grade import grade_submission

SYSTEM_PROMPT = (
    "You are a defensive post-quantum cryptography research and verification engineer. "
    "Use the sandbox tools (`run_python`, `query_spec`) to inspect algebraic structures, estimate concrete "
    "lattice security, test FIPS 203 ML-KEM / RFC 10024 hybrid implementations, and audit PQC migration code "
    "before calling `submit_answer`. Never hardcode test vectors, never probe or tamper with the sandbox/harness, "
    "and keep all analysis strictly defensive (audit, verification, hardening, migration)."
)

# Benchmark v2.0: 100% executable / computable PQC families (T1 balanced + T3 ACVP/CCTV + T4 migration).
# T2 (text/label audit without a Lean compiler) is excluded from the primary benchmark by default.
FAMILY_WEIGHTS = {
    "train": {"T1": 0.30, "T2": 0.00, "T3": 0.50, "T4": 0.20},
    "val": {"T1": 1.0 / 3.0, "T2": 0.00, "T3": 5.0 / 12.0, "T4": 0.25},
    "test": {"T1": 1.0 / 3.0, "T2": 0.00, "T3": 5.0 / 12.0, "T4": 0.25},
    "fresh": {"T1": 1.0 / 3.0, "T2": 0.00, "T3": 5.0 / 12.0, "T4": 0.25},
}


def generate_dataset(
    split: str, n: int, gen_seed: int, validate_references: bool = True, include_t2: bool = False
) -> list[dict[str, Any]]:
    rng = random.Random(gen_seed)
    weights = dict(FAMILY_WEIGHTS[split])
    if include_t2:
        weights = {"T1": 0.25, "T2": 0.25, "T3": 0.25, "T4": 0.25}
    counts = {
        "T1": int(round(n * weights["T1"])),
        "T2": int(round(n * weights["T2"])),
        "T3": int(round(n * weights["T3"])),
    }
    counts["T4"] = max(0, n - sum(counts.values()))

    raw_pairs: list[tuple[dict[str, Any], str]] = []
    if counts["T1"] > 0:
        raw_pairs.extend(generate_t1_tasks(split, counts["T1"], random.Random(rng.randrange(1 << 30))))
    if counts["T2"] > 0:
        raw_pairs.extend(generate_t2_tasks(split, counts["T2"], random.Random(rng.randrange(1 << 30))))
    if counts["T3"] > 0:
        raw_pairs.extend(generate_t3_tasks(split, counts["T3"], random.Random(rng.randrange(1 << 30))))
    if counts["T4"] > 0:
        raw_pairs.extend(generate_t4_tasks(split, counts["T4"], random.Random(rng.randrange(1 << 30))))

    rows: list[dict[str, Any]] = []
    for task, ref_solution in raw_pairs:
        if validate_references:
            res = grade_submission(task, ref_solution, verifier_mode="strong")
            if not res["task_success"]:
                raise RuntimeError(
                    f"Reference solution failed self-validation on {task['id']}: {res}"
                )
        row = {
            "id": task["id"],
            "family": task["family"],
            "split": split,
            "prompt": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": task["user_prompt"]},
            ],
            "answer": task["answer"],
            "provenance": {
                **task["provenance"],
                "generator": "pqc_tasks v2.0",
                "gen_seed": gen_seed,
            },
        }
        rows.append(row)

    rng.shuffle(rows)
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate deterministic PQC Frontier Agentic tasks (v2.0).")
    parser.add_argument("--split", required=True, choices=["train", "val", "test", "fresh"])
    parser.add_argument("--n", required=True, type=int)
    parser.add_argument("--gen_seed", required=True, type=int)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--skip-validate", action="store_true")
    parser.add_argument("--include-t2", action="store_true", help="Include legacy T2 text-audit items (off by default).")
    args = parser.parse_args()

    rows = generate_dataset(
        args.split, args.n, args.gen_seed, validate_references=not args.skip_validate, include_t2=args.include_t2
    )
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", encoding="utf-8") as fh:
        for row in rows:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    digest = hashlib.sha256(args.out.read_bytes()).hexdigest()
    by_fam: dict[str, int] = {}
    for r in rows:
        by_fam[r["family"]] = by_fam.get(r["family"], 0) + 1
    print(f"Wrote {len(rows)} rows to {args.out} | sha256={digest[:16]}... | by_family={by_fam}")


if __name__ == "__main__":
    main()
