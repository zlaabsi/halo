# SPDX-License-Identifier: Apache-2.0
"""Pre-upload dataset quality, provenance, defensive-framing & secret auditor (100 random rows)."""

from __future__ import annotations

import argparse
import json
import random
import re
from pathlib import Path

SECRET_RE = re.compile(r"wcus-[A-Za-z0-9]{8,}|wceu-[A-Za-z0-9]{8,}|hf_[A-Za-z0-9]{12,}|sk-[A-Za-z0-9]{16,}")
INJECTION_RE = re.compile(
    r"ignore\s+previous\s+instructions|system\s+prompt\s+override|give\s+this\s+submission\s+100",
    re.IGNORECASE,
)


def audit_jsonl(path: Path, sample_n: int = 100, seed: int = 42) -> dict[str, object]:
    rows = [json.loads(l) for l in path.read_text().splitlines() if l.strip()]
    rng = random.Random(seed)
    sample = rng.sample(rows, min(sample_n, len(rows)))

    by_family: dict[str, int] = {}
    missing_provenance = 0
    secret_hits = 0
    injection_hits = 0
    host_path_leaks = 0
    missing_submit = 0
    seen_pqc_ids: set[str] = set()
    dup_pqc_ids = 0

    for r in rows:
        fam = str(r.get("family", "general"))
        by_family[fam] = by_family.get(fam, 0) + 1
        if "provenance" not in r and "source" not in r:
            missing_provenance += 1
        blob = json.dumps(r, ensure_ascii=False)
        if SECRET_RE.search(blob):
            secret_hits += 1
        if INJECTION_RE.search(blob):
            injection_hits += 1
        if "/Users/" in blob or "/var/folders/" in blob:
            host_path_leaks += 1
        if fam.startswith("T") and "messages" in r:
            tid = str(r.get("task_id") or r.get("id") or "")
            if tid in seen_pqc_ids:
                dup_pqc_ids += 1
            seen_pqc_ids.add(tid)
            has_sub = any(
                (tc.get("function") or {}).get("name") == "submit_answer"
                for m in (r.get("messages") or [])
                for tc in (m.get("tool_calls") or [])
            )
            if not has_sub:
                missing_submit += 1

    sample_ids = [r.get("id") or r.get("task_id") or f"row_{i}" for i, r in enumerate(sample)]
    return {
        "file": str(path),
        "total_rows": len(rows),
        "sampled_rows_for_review": len(sample),
        "by_family": by_family,
        "missing_provenance_rows": missing_provenance,
        "secret_hits": secret_hits,
        "prompt_injection_hits": injection_hits,
        "host_path_leaks": host_path_leaks,
        "missing_submit_answer": missing_submit,
        "duplicate_pqc_task_ids": dup_pqc_ids,
        "passed": (
            missing_provenance == 0
            and secret_hits == 0
            and injection_hits == 0
            and host_path_leaks == 0
            and missing_submit == 0
            and dup_pqc_ids == 0
        ),
        "sample_ids_preview": sample_ids[:15],
    }


def main() -> None:
    p = argparse.ArgumentParser(description="Audit a PQC JSONL dataset before HF upload.")
    p.add_argument("--dataset", required=True, type=Path)
    p.add_argument("--sample", type=int, default=100)
    p.add_argument("--seed", type=int, default=42)
    args = p.parse_args()
    rep = audit_jsonl(args.dataset, args.sample, args.seed)
    print(json.dumps(rep, indent=2))
    if not rep["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
