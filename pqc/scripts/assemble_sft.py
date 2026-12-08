# SPDX-License-Identifier: Apache-2.0
"""Assemble, deduplicate, Jinja-verify, and audit the final multi-teacher PQC + general anti-regression SFT dataset."""

from __future__ import annotations

import argparse
import hashlib
import json
import random
from collections import Counter
from pathlib import Path
from typing import Any

from jinja2 import BaseLoader, Environment


def _render_check_gemma4(template_path: Path, rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Render every SFT row through jinja-templates/gemma4/gemma4-chat.jinja to catch schema issues pre-GPU."""
    src = template_path.read_text(encoding="utf-8")
    env = Environment(loader=BaseLoader())

    def raise_exception(msg: str) -> None:
        raise ValueError(msg)

    env.globals["raise_exception"] = raise_exception
    tmpl = env.from_string(src)

    ok = 0
    errors: list[dict[str, Any]] = []
    char_lens: list[int] = []
    for idx, row in enumerate(rows):
        try:
            msgs = []
            for m in row["messages"]:
                mc = dict(m)
                if mc.get("tool_calls"):
                    parsed_tcs = []
                    for tc in mc["tool_calls"]:
                        fn = dict(tc["function"])
                        raw_args = fn.get("arguments", "{}")
                        args_obj = json.loads(raw_args) if isinstance(raw_args, str) else raw_args
                        if not isinstance(args_obj, dict):
                            raise ValueError(f"tool arguments not dict: {type(args_obj)}")
                        fn["arguments"] = args_obj
                        parsed_tcs.append({**tc, "function": fn})
                    mc["tool_calls"] = parsed_tcs
                msgs.append(mc)
            tools = json.loads(row["tools"]) if isinstance(row.get("tools"), str) else row.get("tools")
            rendered = tmpl.render(
                messages=msgs,
                tools=tools,
                bos_token="<bos>",
                add_generation_prompt=False,
            )
            if "<|turn>model\n" not in rendered:
                raise ValueError("missing <|turn>model\\n in rendered text")
            if not rendered.rstrip().endswith("<turn|>"):
                raise ValueError(f"unclosed final turn: tail={rendered[-40:]!r}")
            char_lens.append(len(rendered))
            ok += 1
        except Exception as exc:  # noqa: BLE001
            if len(errors) < 10:
                errors.append({"idx": idx, "task_id": row.get("task_id"), "error": f"{type(exc).__name__}: {exc}"})

    char_lens.sort()
    p95 = char_lens[int(0.95 * (len(char_lens) - 1))] if char_lens else 0
    max_c = char_lens[-1] if char_lens else 0
    return {
        "rows_checked": len(rows),
        "rows_rendered_ok": ok,
        "render_errors": len(rows) - ok,
        "sample_errors": errors,
        "p95_rendered_chars": p95,
        "max_rendered_chars": max_c,
        "est_max_tokens": round(max_c / 3.5),
    }


def main() -> None:
    p = argparse.ArgumentParser(description="Assemble and Jinja-validate multi-teacher PQC SFT dataset.")
    p.add_argument("--pqc-inputs", nargs="+", required=True, type=Path)
    p.add_argument("--general-input", type=Path, default=None)
    p.add_argument("--general-ratio", type=float, default=0.28)
    p.add_argument("--max-per-task", type=int, default=2)
    p.add_argument("--max-rendered-chars", type=int, default=26000)
    p.add_argument("--template", type=Path, default=Path("jinja-templates/gemma4/gemma4-chat.jinja"))
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--report", type=Path, default=None)
    args = p.parse_args()

    pqc_rows: list[dict[str, Any]] = []
    seen_sigs: set[tuple[str, str]] = set()
    per_task_count: Counter[str] = Counter()

    for path in args.pqc_inputs:
        if not path.exists():
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            if not r.get("verified") or float(r.get("grade", 0.0)) < 1.0:
                continue
            tid = str(r["task_id"])
            if per_task_count[tid] >= args.max_per_task:
                continue
            sig = hashlib.sha256(json.dumps(r["messages"], sort_keys=True).encode()).hexdigest()
            if (tid, sig) in seen_sigs:
                continue
            # Filter overly long trajectories that would truncate past max_length=8192
            raw_chars = len(json.dumps(r["messages"]))
            if raw_chars > args.max_rendered_chars:
                continue
            seen_sigs.add((tid, sig))
            per_task_count[tid] += 1
            pqc_rows.append(r)

    rng = random.Random(args.seed)
    general_selected: list[dict[str, Any]] = []
    if args.general_input and args.general_input.exists() and args.general_ratio > 0 and pqc_rows:
        gen_all = [json.loads(l) for l in args.general_input.read_text(encoding="utf-8").splitlines() if l.strip()]
        rng.shuffle(gen_all)
        target_gen = int(round(len(pqc_rows) * args.general_ratio / max(1e-6, 1.0 - args.general_ratio)))
        general_selected = gen_all[:target_gen]

    combined = pqc_rows + general_selected
    rng.shuffle(combined)

    render_stats = _render_check_gemma4(args.template, combined)
    if render_stats["render_errors"] > 0:
        raise SystemExit(f"Jinja render errors detected: {json.dumps(render_stats, indent=2)}")

    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", encoding="utf-8") as fh:
        for r in combined:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")

    summary = {
        "out": str(args.out),
        "total_rows": len(combined),
        "pqc_verified_rows": len(pqc_rows),
        "unique_pqc_tasks": len(per_task_count),
        "general_rows": len(general_selected),
        "general_share_pct": round(100.0 * len(general_selected) / max(1, len(combined)), 2),
        "by_family": dict(Counter(r["family"] for r in combined)),
        "by_teacher": dict(Counter(r.get("generated_with", "unknown") for r in combined)),
        "gemma4_jinja_check": render_stats,
    }
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
