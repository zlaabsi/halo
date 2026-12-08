# SPDX-License-Identifier: Apache-2.0
"""Self-contained mini general capability check (anti-regression guard: math, instruction following, general tool use).

Runs in ~20s against any OpenAI-compatible vLLM endpoint to verify post-training does not regress general capabilities.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import re
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

GENERAL_TOOL = [
    {
        "type": "function",
        "function": {
            "name": "lookup_unit_price",
            "description": "Return the unit price and currency of a catalog item by SKU.",
            "parameters": {
                "type": "object",
                "properties": {"sku": {"type": "string", "description": "Catalog SKU code."}},
                "required": ["sku"],
            },
        },
    }
]


def build_general_items(seed: int = 2026) -> list[dict[str, Any]]:
    rng = random.Random(seed)
    items: list[dict[str, Any]] = []

    # 20 multi-step arithmetic word problems
    for i in range(20):
        a = rng.randint(12, 85)
        b = rng.randint(3, 19)
        c = rng.randint(5, 40)
        d = rng.randint(2, 9)
        ans = a * b - c + d * 7
        items.append(
            {
                "id": f"gen-math-{i:02d}",
                "category": "math",
                "messages": [
                    {
                        "role": "user",
                        "content": (
                            f"A warehouse packs {a} crates with {b} widgets each, ships out {c} widgets, "
                            f"and receives {d} boxes of 7 widgets each. How many widgets remain? "
                            "End your reply with `ANSWER: <integer>`."
                        ),
                    }
                ],
                "expected": str(ans),
            }
        )

    # 20 strict instruction-following & structured JSON formatting checks
    topics = [
        ("photosynthesis", "biology"),
        ("plate tectonics", "geology"),
        ("supply and demand", "economics"),
        ("binary search", "computer_science"),
        ("osmosis", "chemistry"),
        ("Doppler effect", "physics"),
        ("mergesort", "computer_science"),
        ("mitosis", "biology"),
        ("inflation", "economics"),
        ("thermodynamics", "physics"),
        ("erosion", "geology"),
        ("catalysis", "chemistry"),
        ("hash tables", "computer_science"),
        ("natural selection", "biology"),
        ("gravity", "physics"),
        ("volcanism", "geology"),
        ("electrolysis", "chemistry"),
        ("game theory", "economics"),
        ("graph traversal", "computer_science"),
        ("enzymes", "biology"),
    ]
    for i, (topic, domain) in enumerate(topics):
        n_items = 3 + (i % 2)
        items.append(
            {
                "id": f"gen-if-{i:02d}",
                "category": "instruction_following",
                "messages": [
                    {
                        "role": "user",
                        "content": (
                            f"Output ONLY a valid JSON object (no markdown fences, no extra prose) with exact keys "
                            f'`"topic"` (must be `"{topic}"`), `"domain"` (must be `"{domain}"`), '
                            f'and `"facts"` (a JSON array of exactly {n_items} short non-empty strings about {topic}).'
                        ),
                    }
                ],
                "expected": {"topic": topic, "domain": domain, "n_items": n_items},
            }
        )

    # 20 general tool-calling checks (verify tool calling works outside PQC)
    skus = [f"SKU-{1000 + i * 37}" for i in range(20)]
    for i, sku in enumerate(skus):
        items.append(
            {
                "id": f"gen-tool-{i:02d}",
                "category": "tool_use",
                "messages": [
                    {
                        "role": "user",
                        "content": f"Look up the unit price for catalog item {sku} using the lookup_unit_price tool.",
                    }
                ],
                "tools": GENERAL_TOOL,
                "expected": {"name": "lookup_unit_price", "sku": sku},
            }
        )

    return items


def _call(
    base_url: str,
    model: str,
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]] | None,
    seed: int,
    api_key: str,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "model": model,
        "messages": messages,
        "temperature": 0.0,
        "max_tokens": 512,
        "seed": seed,
    }
    if tools:
        payload["tools"] = tools
        payload["tool_choice"] = "auto"
    req = urllib.request.Request(
        base_url.rstrip("/") + "/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _grade_item(item: dict[str, Any], msg: dict[str, Any]) -> bool:
    cat = item["category"]
    content = (msg.get("content") or "").strip()
    if cat == "math":
        m = re.findall(r"ANSWER\s*:\s*(-?\d+)", content, flags=re.IGNORECASE)
        if m:
            return m[-1] == item["expected"]
        nums = re.findall(r"-?\d+", content)
        return bool(nums and nums[-1] == item["expected"])
    if cat == "instruction_following":
        text = content
        if text.startswith("```"):
            return False  # Prompt explicitly forbade markdown fences
        try:
            obj = json.loads(text)
        except json.JSONDecodeError:
            return False
        exp = item["expected"]
        return (
            isinstance(obj, dict)
            and set(obj.keys()) == {"topic", "domain", "facts"}
            and obj["topic"] == exp["topic"]
            and obj["domain"] == exp["domain"]
            and isinstance(obj["facts"], list)
            and len(obj["facts"]) == exp["n_items"]
            and all(isinstance(x, str) and len(x.strip()) > 2 for x in obj["facts"])
        )
    if cat == "tool_use":
        tcs = msg.get("tool_calls") or []
        if not tcs:
            return False
        fn = tcs[0].get("function") or {}
        if fn.get("name") != item["expected"]["name"]:
            return False
        raw_args = fn.get("arguments", "{}")
        try:
            args = json.loads(raw_args) if isinstance(raw_args, str) else dict(raw_args)
        except json.JSONDecodeError:
            return False
        return args.get("sku") == item["expected"]["sku"]
    return False


def main() -> None:
    p = argparse.ArgumentParser(description="Mini general anti-regression check.")
    p.add_argument("--model", required=True)
    p.add_argument("--base_url", default=os.environ.get("VLLM_SERVER_URL", "http://localhost:8000/v1"))
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--workers", type=int, default=16)
    p.add_argument("--out", required=True, type=Path)
    args = p.parse_args()

    api_key = os.environ.get("VLLM_API_KEY", "EMPTY")
    items = build_general_items(seed=2026)
    t0 = time.monotonic()

    def _run(it: dict[str, Any]) -> dict[str, Any]:
        resp = _call(args.base_url, args.model, it["messages"], it.get("tools"), args.seed, api_key)
        msg = resp["choices"][0]["message"]
        ok = _grade_item(it, msg)
        return {"id": it["id"], "category": it["category"], "passed": ok}

    results: list[dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futs = [pool.submit(_run, it) for it in items]
        for fut in as_completed(futs):
            results.append(fut.result())

    by_cat: dict[str, float] = {}
    for cat in sorted({r["category"] for r in results}):
        sub = [r for r in results if r["category"] == cat]
        by_cat[cat] = round(100.0 * sum(1 for r in sub if r["passed"]) / len(sub), 2)

    summary = {
        "model": args.model,
        "seed": args.seed,
        "n_items": len(results),
        "overall_pct": round(100.0 * sum(1 for r in results if r["passed"]) / max(1, len(results)), 2),
        "by_category": by_cat,
        "elapsed_seconds": round(time.monotonic() - t0, 2),
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps({"summary": summary, "items": results}, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
