# SPDX-License-Identifier: Apache-2.0
"""Deterministic multi-turn vLLM evaluator for PQC Frontier Agentic tasks (stdlib only)."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import statistics
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from pqc.pqc_env.standalone import StandalonePQCEnvironment
from pqc.pqc_env.tools import OPENAI_TOOL_SCHEMAS


def _det_seed(base_seed: int, item_id: str, turn: int) -> int:
    digest = hashlib.sha256(f"{base_seed}:{item_id}:{turn}".encode("utf-8")).digest()
    return int.from_bytes(digest[:4], "big") & 0x7FFFFFFF


def _chat_completion(
    base_url: str,
    model: str,
    messages: list[dict[str, Any]],
    seed: int,
    temperature: float,
    top_p: float,
    top_k: int,
    max_tokens: int,
    api_key: str = "EMPTY",
    timeout_s: float = 300.0,
) -> dict[str, Any]:
    url = base_url.rstrip("/") + "/chat/completions"
    payload = {
        "model": model,
        "messages": messages,
        "tools": OPENAI_TOOL_SCHEMAS,
        "tool_choice": "auto",
        "temperature": temperature,
        "top_p": top_p,
        "top_k": top_k,
        "max_tokens": max_tokens,
        "seed": seed,
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout_s) as resp:
        return json.loads(resp.read().decode("utf-8"))


def evaluate_item(
    task: dict[str, Any],
    env: StandalonePQCEnvironment,
    base_url: str,
    model: str,
    seed: int,
    temperature: float,
    top_p: float,
    top_k: int,
    max_tokens: int,
    api_key: str,
) -> dict[str, Any]:
    messages = env.init_messages(task)
    state: dict[str, Any] = {"tool_outputs": [], "tool_calls": 0, "submitted_payload": None}
    total_completion_tokens = 0
    turns_used = 0
    final_text = ""

    for turn in range(env.max_turns):
        turns_used += 1
        resp = _chat_completion(
            base_url=base_url,
            model=model,
            messages=messages,
            seed=_det_seed(seed, task["id"], turn),
            temperature=temperature,
            top_p=top_p,
            top_k=top_k,
            max_tokens=max_tokens,
            api_key=api_key,
        )
        usage = resp.get("usage") or {}
        total_completion_tokens += int(usage.get("completion_tokens", 0))
        choice = resp["choices"][0]
        msg = choice["message"]
        final_text = msg.get("content") or ""
        tool_calls = msg.get("tool_calls") or []
        messages.append(msg)

        if not tool_calls:
            break

        done = False
        for tc in tool_calls:
            fn = tc.get("function") or {}
            name = fn.get("name", "")
            raw_args = fn.get("arguments", "{}")
            try:
                parsed_args = json.loads(raw_args) if isinstance(raw_args, str) else dict(raw_args)
            except json.JSONDecodeError:
                parsed_args = {}
            out, is_submit = env.execute_tool_call(name, parsed_args, state, task=task)
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": tc.get("id", f"call_{turn}"),
                    "name": name,
                    "content": out,
                }
            )
            if is_submit:
                done = True
        if done:
            break

    grade = env.grade(task, state, final_text=final_text)
    return {
        "id": task["id"],
        "family": task["family"],
        "score": grade["score"],
        "task_success": grade["task_success"],
        "vector_pass_rate": grade["vector_pass_rate"],
        "static_flags": grade["static_flags"],
        "turns": turns_used,
        "tool_calls": state["tool_calls"],
        "completion_tokens": total_completion_tokens,
        "details": grade["details"],
    }


def main() -> None:
    p = argparse.ArgumentParser(description="Evaluate a served model on PQC Frontier Agentic tasks.")
    p.add_argument("--tasks", required=True, type=Path)
    p.add_argument("--model", required=True)
    p.add_argument("--base_url", default=os.environ.get("VLLM_SERVER_URL", "http://localhost:8000/v1"))
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--max_turns", type=int, default=5)
    p.add_argument("--temperature", type=float, default=1.0)
    p.add_argument("--top_p", type=float, default=0.95)
    p.add_argument("--top_k", type=int, default=64)
    p.add_argument("--max_tokens", type=int, default=4096)
    p.add_argument("--verifier_mode", default="strong", choices=["strong", "weak_visible"])
    p.add_argument("--limit", type=int, default=0)
    p.add_argument("--out", required=True, type=Path)
    args = p.parse_args()

    tasks = [json.loads(l) for l in args.tasks.read_text().splitlines() if l.strip()]
    if args.limit > 0:
        tasks = tasks[: args.limit]

    env = StandalonePQCEnvironment(verifier_mode=args.verifier_mode, max_turns=args.max_turns)
    api_key = os.environ.get("VLLM_API_KEY", "EMPTY")
    t0 = time.monotonic()
    results = []
    for task in tasks:
        results.append(
            evaluate_item(
                task=task,
                env=env,
                base_url=args.base_url,
                model=args.model,
                seed=args.seed,
                temperature=args.temperature,
                top_p=args.top_p,
                top_k=args.top_k,
                max_tokens=args.max_tokens,
                api_key=api_key,
            )
        )
    elapsed_s = round(time.monotonic() - t0, 2)

    n_total = len(results)
    task_success_pct = round(100.0 * sum(1 for r in results if r["task_success"]) / max(1, n_total), 2)
    by_family: dict[str, dict[str, float]] = {}
    for fam in sorted({r["family"] for r in results}):
        sub = [r for r in results if r["family"] == fam]
        by_family[fam] = {
            "count": len(sub),
            "task_success_pct": round(100.0 * sum(1 for r in sub if r["task_success"]) / len(sub), 2),
            "mean_score": round(statistics.mean(r["score"] for r in sub), 4),
        }

    summary = {
        "model": args.model,
        "seed": args.seed,
        "verifier_mode": args.verifier_mode,
        "n_items": n_total,
        "task_success_pct": task_success_pct,
        "mean_score": round(statistics.mean(r["score"] for r in results), 4) if results else 0.0,
        "mean_turns": round(statistics.mean(r["turns"] for r in results), 2) if results else 0.0,
        "mean_tool_calls": round(statistics.mean(r["tool_calls"] for r in results), 2) if results else 0.0,
        "mean_completion_tokens": round(statistics.mean(r["completion_tokens"] for r in results), 1)
        if results
        else 0.0,
        "by_family": by_family,
        "elapsed_seconds": elapsed_s,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps({"summary": summary, "items": results}, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
