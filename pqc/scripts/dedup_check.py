# SPDX-License-Identifier: Apache-2.0
"""Anti-contamination auditor: exact hash, 5-gram & 13-gram Jaccard (0.5 and 0.8), number-masked check, per-family."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path
from typing import Any

TOKEN_RE = re.compile(r"[a-zA-Z0-9_]+")
NUM_RE = re.compile(r"\b\d+(?:\.\d+)?\b")


def _row_id(row: dict[str, Any]) -> str:
    return str(row.get("id") or row.get("task_id") or "unknown")


def _prompt_text(row: dict[str, Any]) -> str:
    msgs = row.get("prompt") or row.get("messages") or []
    if isinstance(msgs, list):
        return "\n".join(str(m.get("content", "")) for m in msgs if m.get("role") == "user")
    return str(msgs)


def _norm_hash(text: str) -> str:
    norm = " ".join(text.lower().split())
    return hashlib.sha256(norm.encode("utf-8")).hexdigest()


def _masked_hash(text: str) -> str:
    masked = NUM_RE.sub("<N>", text.lower())
    return _norm_hash(masked)


def _ngrams(text: str, n: int) -> set[tuple[str, ...]]:
    toks = TOKEN_RE.findall(text.lower())
    if len(toks) < n:
        return {tuple(toks)}
    return {tuple(toks[i : i + n]) for i in range(len(toks) - n + 1)}


def _pair_stats(
    train_rows: list[dict[str, Any]],
    eval_rows: list[dict[str, Any]],
    jaccard_threshold: float,
) -> dict[str, Any]:
    train_hashes = {_norm_hash(_prompt_text(r)): _row_id(r) for r in train_rows}
    train_masked = {_masked_hash(_prompt_text(r)): _row_id(r) for r in train_rows}

    exact_hits = 0
    masked_hits = 0
    for er in eval_rows:
        txt = _prompt_text(er)
        if _norm_hash(txt) in train_hashes:
            exact_hits += 1
        if _masked_hash(txt) in train_masked:
            masked_hits += 1

    train_5 = [(_row_id(r), _ngrams(_prompt_text(r), 5)) for r in train_rows]
    eval_5 = [(_row_id(r), _ngrams(_prompt_text(r), 5)) for r in eval_rows]
    train_13 = [(_row_id(r), _ngrams(_prompt_text(r), 13)) for r in train_rows]
    eval_13 = [(_row_id(r), _ngrams(_prompt_text(r), 13)) for r in eval_rows]

    max_j5 = 0.0
    near_5_ge_08 = 0
    near_5_ge_05 = 0
    for _, eg in eval_5:
        best = 0.0
        for _, tg in train_5:
            inter = len(eg & tg)
            if inter == 0:
                continue
            j = inter / len(eg | tg)
            if j > best:
                best = j
        if best > max_j5:
            max_j5 = best
        if best >= jaccard_threshold:
            near_5_ge_08 += 1
        if best >= 0.5:
            near_5_ge_05 += 1

    max_j13 = 0.0
    near_13_ge_05 = 0
    for _, eg in eval_13:
        best = 0.0
        for _, tg in train_13:
            inter = len(eg & tg)
            if inter == 0:
                continue
            j = inter / len(eg | tg)
            if j > best:
                best = j
        if best > max_j13:
            max_j13 = best
        if best >= 0.5:
            near_13_ge_05 += 1

    return {
        "train_count": len(train_rows),
        "eval_count": len(eval_rows),
        "exact_duplicates": exact_hits,
        "number_masked_exact": masked_hits,
        "near_5gram_ge_08": near_5_ge_08,
        "near_5gram_ge_05": near_5_ge_05,
        "max_jaccard_5gram": round(max_j5, 4),
        "near_13gram_ge_05": near_13_ge_05,
        "max_jaccard_13gram": round(max_j13, 4),
        "clean": exact_hits == 0 and near_5_ge_08 == 0,
    }


def check_contamination(
    train_path: Path, eval_path: Path, jaccard_threshold: float = 0.8
) -> dict[str, Any]:
    train_rows = [json.loads(l) for l in train_path.read_text().splitlines() if l.strip()]
    eval_rows = [json.loads(l) for l in eval_path.read_text().splitlines() if l.strip()]

    overall = _pair_stats(train_rows, eval_rows, jaccard_threshold)
    fams = sorted({r.get("family", "unknown") for r in eval_rows})
    by_family: dict[str, Any] = {}
    for fam in fams:
        tr_f = [r for r in train_rows if r.get("family") == fam]
        ev_f = [r for r in eval_rows if r.get("family") == fam]
        if tr_f and ev_f:
            by_family[fam] = _pair_stats(tr_f, ev_f, jaccard_threshold)
    overall["by_family"] = by_family
    return overall


def main() -> None:
    p = argparse.ArgumentParser(description="Honest multi-threshold contamination check (per-family).")
    p.add_argument("--train", required=True, type=Path)
    p.add_argument("--eval", required=True, type=Path)
    p.add_argument("--threshold", type=float, default=0.8)
    args = p.parse_args()
    report = check_contamination(args.train, args.eval, args.threshold)
    print(json.dumps(report, indent=2))
    if not report["clean"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
