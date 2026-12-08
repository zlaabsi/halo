# SPDX-License-Identifier: Apache-2.0
"""Build a permissive general anti-regression SFT mix (UltraChat + GSM8K + general tool use) matching PQC SFT schema.

Protects Gemma-4 26B-A4B against general capability regression (instruction following, math, general tool use).
"""

from __future__ import annotations

import argparse
import json
import random
from pathlib import Path
from typing import Any

from datasets import load_dataset


def _clean_messages(raw: list[dict[str, Any]]) -> list[dict[str, Any]] | None:
    out: list[dict[str, Any]] = []
    for m in raw:
        role = m.get("role")
        content = m.get("content")
        if role not in ("system", "user", "assistant") or not isinstance(content, str) or not content.strip():
            return None
        out.append({"role": role, "content": content.strip()})
    if len(out) < 2 or out[-1]["role"] != "assistant":
        return None
    return out


def _synth_general_tool_rows(n: int, seed: int) -> list[dict[str, Any]]:
    rng = random.Random(seed)
    tools = [
        {
            "type": "function",
            "function": {
                "name": "convert_units",
                "description": "Convert a numeric value between standard scientific units.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "value": {"type": "number"},
                        "from_unit": {"type": "string"},
                        "to_unit": {"type": "string"},
                    },
                    "required": ["value", "from_unit", "to_unit"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "query_inventory",
                "description": "Look up stock quantity and warehouse aisle for a part number.",
                "parameters": {
                    "type": "object",
                    "properties": {"part_id": {"type": "string"}},
                    "required": ["part_id"],
                },
            },
        },
    ]
    tools_json = json.dumps(tools, ensure_ascii=False)
    rows: list[dict[str, Any]] = []
    conversions = [
        ("km", "miles", 0.621371),
        ("kg", "lb", 2.20462),
        ("m", "ft", 3.28084),
        ("L", "gal", 0.264172),
    ]
    for i in range(n):
        if i % 2 == 0:
            val = round(rng.uniform(2.0, 250.0), 1)
            u1, u2, factor = conversions[i % len(conversions)]
            res = round(val * factor, 3)
            call_id = f"call_u_{i}"
            msgs = [
                {"role": "system", "content": "You are a helpful assistant with access to utility tools."},
                {"role": "user", "content": f"Convert {val} {u1} to {u2} using the unit conversion tool."},
                {
                    "role": "assistant",
                    "content": "",
                    "tool_calls": [
                        {
                            "id": call_id,
                            "type": "function",
                            "function": {
                                "name": "convert_units",
                                "arguments": json.dumps({"value": val, "from_unit": u1, "to_unit": u2}),
                            },
                        }
                    ],
                },
                {"role": "tool", "tool_call_id": call_id, "name": "convert_units", "content": json.dumps({"result": res, "unit": u2})},
                {"role": "assistant", "content": f"{val} {u1} is approximately {res} {u2}."},
            ]
        else:
            part = f"PRT-{10000 + rng.randint(0, 89999)}"
            qty = rng.randint(0, 400)
            aisle = f"{rng.choice('ABCDEF')}{rng.randint(1, 25)}"
            call_id = f"call_i_{i}"
            msgs = [
                {"role": "system", "content": "You are a helpful assistant with access to utility tools."},
                {"role": "user", "content": f"Check stock and warehouse location for part {part}."},
                {
                    "role": "assistant",
                    "content": "",
                    "tool_calls": [
                        {
                            "id": call_id,
                            "type": "function",
                            "function": {
                                "name": "query_inventory",
                                "arguments": json.dumps({"part_id": part}),
                            },
                        }
                    ],
                },
                {
                    "role": "tool",
                    "tool_call_id": call_id,
                    "name": "query_inventory",
                    "content": json.dumps({"part_id": part, "quantity": qty, "aisle": aisle}),
                },
                {"role": "assistant", "content": f"Part {part} has {qty} units in stock located at aisle {aisle}."},
            ]
        rows.append(
            {
                "messages": msgs,
                "tools": tools_json,
                "task_id": f"general-tool-{i:04d}",
                "family": "general_tool_use",
                "source": "synthetic_general_tools",
                "license": "Apache-2.0",
                "generated_with": "deterministic_template",
                "verified": True,
                "grade": 1.0,
                "gen_seed": seed,
                "tool_calls": 1,
            }
        )
    return rows


def main() -> None:
    p = argparse.ArgumentParser(description="Build general anti-regression SFT rows.")
    p.add_argument("--n_ultrachat", type=int, default=450)
    p.add_argument("--n_gsm8k", type=int, default=250)
    p.add_argument("--n_tools", type=int, default=100)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--out", required=True, type=Path)
    args = p.parse_args()

    rng = random.Random(args.seed)
    rows: list[dict[str, Any]] = []

    if args.n_ultrachat > 0:
        ds = load_dataset("HuggingFaceH4/ultrachat_200k", split="train_sft", streaming=True)
        taken = 0
        for idx, ex in enumerate(ds):
            msgs = _clean_messages(ex.get("messages") or [])
            if not msgs:
                continue
            total_chars = sum(len(m["content"]) for m in msgs)
            if total_chars > 6000 or total_chars < 60:
                continue
            rows.append(
                {
                    "messages": msgs,
                    "tools": None,
                    "task_id": f"ultrachat-{idx:06d}",
                    "family": "general_ultrachat",
                    "source": "HuggingFaceH4/ultrachat_200k@train_sft",
                    "license": "MIT",
                    "generated_with": "HuggingFaceH4/ultrachat_200k",
                    "verified": True,
                    "grade": 1.0,
                    "gen_seed": args.seed,
                    "tool_calls": 0,
                }
            )
            taken += 1
            if taken >= args.n_ultrachat:
                break

    if args.n_gsm8k > 0:
        ds_math = load_dataset("openai/gsm8k", "main", split="train")
        idxs = list(range(len(ds_math)))
        rng.shuffle(idxs)
        for idx in idxs[: args.n_gsm8k]:
            ex = ds_math[idx]
            rows.append(
                {
                    "messages": [
                        {"role": "user", "content": ex["question"].strip()},
                        {"role": "assistant", "content": ex["answer"].strip()},
                    ],
                    "tools": None,
                    "task_id": f"gsm8k-{idx:05d}",
                    "family": "general_gsm8k",
                    "source": "openai/gsm8k@train",
                    "license": "MIT",
                    "generated_with": "openai/gsm8k",
                    "verified": True,
                    "grade": 1.0,
                    "gen_seed": args.seed,
                    "tool_calls": 0,
                }
            )

    if args.n_tools > 0:
        rows.extend(_synth_general_tool_rows(args.n_tools, args.seed))

    rng.shuffle(rows)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(json.dumps({"rows_written": len(rows), "out": str(args.out)}, indent=2))


if __name__ == "__main__":
    main()
