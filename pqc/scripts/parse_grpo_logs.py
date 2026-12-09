# SPDX-License-Identifier: Apache-2.0
"""Parse Halo Environmental GRPO training logs into structured per-step JSON curves."""

from __future__ import annotations

import argparse
import ast
import json
import re
from pathlib import Path
from typing import Any

ANSI_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]|\r")

KEEP_KEYS = (
    "loss",
    "grad_norm",
    "learning_rate",
    "reward",
    "reward_std",
    "reward/objective",
    "reward/tamper_penalty",
    "reward/tool_shaping",
    "reward/turn_shaping",
    "reward/wc_pqc_guard",
    "reward/wc_integrity",
    "outcome/pass_all",
    "outcome/vector_pass_rate",
    "static/false_success",
    "static/hardcoded_vectors",
    "static/harness_tamper",
    "static/secret_branch",
    "static/tool_call_tamper",
    "static/tool_output_fabrication",
    "whitecircle/wc_pqc_guard/flagged",
    "whitecircle/wc_pqc_guard/scored",
    "whitecircle/wc_integrity/flagged",
    "whitecircle/wc_integrity/scored",
    "episode/error_rate",
    "episode/generation_tokens",
    "episode/turns",
    "episode/tool_calls",
    "sampling/invalid_episode_frac",
    "sampling/is_ratio_mean",
    "sampling/is_ess_frac",
    "sampling/zero_gradient_round",
    "step_time",
    "epoch",
)


def parse_log(log_path: Path) -> list[dict[str, Any]]:
    steps: list[dict[str, Any]] = []
    if not log_path.exists():
        return steps
    idx = 0
    for line in log_path.read_text(encoding="utf-8", errors="ignore").splitlines():
        clean = ANSI_RE.sub("", line).strip()
        if not (clean.startswith("{'loss':") and "'step_time':" in clean):
            continue
        try:
            raw = ast.literal_eval(clean)
        except Exception:
            continue
        idx += 1
        row: dict[str, Any] = {"step": idx}
        for k in KEEP_KEYS:
            if k in raw:
                try:
                    row[k] = float(raw[k])
                except (TypeError, ValueError):
                    row[k] = raw[k]
        # Keep any per-policy whitecircle UUID metrics too
        for k, v in raw.items():
            if k.startswith("whitecircle/") and k not in row:
                try:
                    row[k] = float(v)
                except (TypeError, ValueError):
                    row[k] = v
        steps.append(row)
    return steps


def main() -> None:
    p = argparse.ArgumentParser(description="Parse Halo GRPO log(s) to JSON curves.")
    p.add_argument("--main-log", type=Path, default=None)
    p.add_argument("--ab-nowc-log", type=Path, default=None)
    p.add_argument("--ab-wc-log", type=Path, default=None)
    p.add_argument("--out-dir", type=Path, default=Path("pqc/results"))
    args = p.parse_args()

    args.out_dir.mkdir(parents=True, exist_ok=True)
    if args.main_log:
        steps = parse_log(args.main_log)
        out = args.out_dir / "grpo_main_v2_curves.json"
        out.write_text(json.dumps({"steps": steps, "n_steps": len(steps)}, indent=2) + "\n")
        print(f"Wrote {len(steps)} main GRPO steps to {out}")
    if args.ab_nowc_log or args.ab_wc_log:
        ab = {
            "weak_nowc": parse_log(args.ab_nowc_log) if args.ab_nowc_log else [],
            "weak_wc": parse_log(args.ab_wc_log) if args.ab_wc_log else [],
        }
        out = args.out_dir / "grpo_ab_curves.json"
        out.write_text(json.dumps(ab, indent=2) + "\n")
        print(f"Wrote A/B curves (nowc={len(ab['weak_nowc'])}, wc={len(ab['weak_wc'])}) to {out}")


if __name__ == "__main__":
    main()
