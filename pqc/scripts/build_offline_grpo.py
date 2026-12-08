# SPDX-License-Identifier: Apache-2.0
"""Combine host verifier rewards and White Circle offline scores into Halo offline-GRPO JSONL."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


def combine_offline_grpo(
    verif_path: Path, wc_path: Path | None, out_path: Path, wc_weight: float = 0.5
) -> dict[str, int]:
    verif_rows = [json.loads(l) for l in verif_path.read_text().splitlines() if l.strip()]
    wc_by_prompt: dict[str, list[float]] = {}
    if wc_path and wc_path.exists():
        for line in wc_path.read_text().splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            wc_by_prompt[json.dumps(row["prompt"], sort_keys=True)] = [float(x) for x in row["rewards"]]

    kept = 0
    dropped_degenerate = 0
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8") as fh:
        for row in verif_rows:
            key = json.dumps(row["prompt"], sort_keys=True)
            v_rewards = [float(x) for x in row["rewards"]]
            wc_rewards = wc_by_prompt.get(key)
            if wc_rewards is not None and len(wc_rewards) == len(v_rewards):
                combined = [round(v + wc_weight * w, 4) for v, w in zip(v_rewards, wc_rewards)]
            else:
                combined = v_rewards
            if len(set(combined)) <= 1:
                dropped_degenerate += 1
                continue
            out_row: dict[str, Any] = {
                "prompt": row["prompt"],
                "completions": row["completions"],
                "rewards": combined,
            }
            fh.write(json.dumps(out_row, ensure_ascii=False) + "\n")
            kept += 1
    return {"groups_kept": kept, "groups_dropped_degenerate": dropped_degenerate}


def main() -> None:
    p = argparse.ArgumentParser(description="Merge verifiable and White Circle rewards for offline GRPO.")
    p.add_argument("--verif", required=True, type=Path)
    p.add_argument("--wc", type=Path, default=None)
    p.add_argument("--wc_weight", type=float, default=0.5)
    p.add_argument("--out", required=True, type=Path)
    args = p.parse_args()
    stats = combine_offline_grpo(args.verif, args.wc, args.out, args.wc_weight)
    print(json.dumps(stats, indent=2))


if __name__ == "__main__":
    main()
