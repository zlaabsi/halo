# SPDX-License-Identifier: Apache-2.0
"""Anti-contamination checker: exact normalized hash + 5-gram token Jaccard (train vs eval/fresh)."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path

TOKEN_RE = re.compile(r"[a-zA-Z0-9_]+")


def _row_id(row: dict) -> str:
    return str(row.get("id") or row.get("task_id") or "unknown")


def _prompt_text(row: dict) -> str:
    msgs = row.get("prompt") or row.get("messages") or []
    if isinstance(msgs, list):
        return "\n".join(str(m.get("content", "")) for m in msgs if m.get("role") == "user")
    return str(msgs)


def _norm_hash(text: str) -> str:
    norm = " ".join(text.lower().split())
    return hashlib.sha256(norm.encode("utf-8")).hexdigest()


def _five_grams(text: str) -> set[tuple[str, ...]]:
    toks = TOKEN_RE.findall(text.lower())
    if len(toks) < 5:
        return {tuple(toks)}
    return {tuple(toks[i : i + 5]) for i in range(len(toks) - 4)}


def check_contamination(
    train_path: Path, eval_path: Path, jaccard_threshold: float = 0.8
) -> dict[str, object]:
    train_rows = [json.loads(l) for l in train_path.read_text().splitlines() if l.strip()]
    eval_rows = [json.loads(l) for l in eval_path.read_text().splitlines() if l.strip()]

    train_hashes = {_norm_hash(_prompt_text(r)): _row_id(r) for r in train_rows}
    exact_hits: list[tuple[str, str]] = []
    for er in eval_rows:
        h = _norm_hash(_prompt_text(er))
        if h in train_hashes:
            exact_hits.append((train_hashes[h], _row_id(er)))

    train_ngrams = [(_row_id(r), _five_grams(_prompt_text(r))) for r in train_rows]
    eval_ngrams = [(_row_id(r), _five_grams(_prompt_text(r))) for r in eval_rows]

    max_jaccard = 0.0
    near_hits: list[tuple[str, str, float]] = []
    for eid, eg in eval_ngrams:
        for tid, tg in train_ngrams:
            inter = len(eg & tg)
            if inter == 0:
                continue
            jacc = inter / len(eg | tg)
            if jacc > max_jaccard:
                max_jaccard = jacc
            if jacc >= jaccard_threshold:
                near_hits.append((tid, eid, round(jacc, 4)))

    return {
        "train_count": len(train_rows),
        "eval_count": len(eval_rows),
        "exact_duplicates": len(exact_hits),
        "near_duplicates_ge_threshold": len(near_hits),
        "jaccard_threshold": jaccard_threshold,
        "max_jaccard": round(max_jaccard, 4),
        "clean": len(exact_hits) == 0 and len(near_hits) == 0,
        "sample_near_hits": near_hits[:10],
    }


def main() -> None:
    p = argparse.ArgumentParser(description="Check exact and 5-gram Jaccard overlap between train and eval.")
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
