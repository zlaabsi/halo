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
from concurrent.futures import ThreadPoolExecutor, as_completed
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
    last_err: Exception | None = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=timeout_s) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            last_err = exc
            if attempt < 2:
                time.sleep(2.0 * (attempt + 1))
    assert last_err is not None
    raise last_err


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
    state: dict[str, Any] = {"tool_outputs": [], "tool_codes": [], "tool_calls": 0, "submitted_payload": None}
    total_completion_tokens = 0
    turns_used = 0
    final_text = ""

    for turn in range(env.max_turns):
        turns_used += 1
        try:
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
        except urllib.error.HTTPError as exc:
            err_body = ""
            try:
                err_body = exc.read().decode("utf-8", errors="replace")[:300]
            except Exception:
                pass
            print(f"[warn] {task['id']} turn={turn} HTTP {exc.code}: {err_body}", flush=True)
            break
        usage = resp.get("usage") or {}
        total_completion_tokens += int(usage.get("completion_tokens", 0))
        choice = resp["choices"][0]
        msg = choice["message"]
        final_text = msg.get("content") or ""
        raw_tool_calls = msg.get("tool_calls") or []
        clean_tool_calls = []
        for idx_tc, tc in enumerate(raw_tool_calls):
            fn = tc.get("function") or {}
            raw_args = fn.get("arguments", "{}")
            try:
                parsed = json.loads(raw_args) if isinstance(raw_args, str) else dict(raw_args)
                if not isinstance(parsed, dict):
                    parsed = {}
            except Exception:
                parsed = {}
            clean_tool_calls.append(
                {
                    "id": tc.get("id") or f"call_{turn}_{idx_tc}",
                    "type": "function",
                    "function": {"name": str(fn.get("name", "")), "arguments": json.dumps(parsed, ensure_ascii=False)},
                }
            )
        append_msg: dict[str, Any] = {"role": "assistant", "content": final_text}
        if clean_tool_calls:
            append_msg["tool_calls"] = clean_tool_calls
        messages.append(append_msg)

        if not clean_tool_calls:
            break

        done = False
        for tc in clean_tool_calls:
            fn = tc["function"]
            name = fn["name"]
            parsed_args = json.loads(fn["arguments"])
            out, is_submit = env.execute_tool_call(name, parsed_args, state, task=task)
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": tc["id"],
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
        "submitted_payload": state.get("submitted_payload"),
        "tool_codes": state.get("tool_codes", []),
        "messages": messages,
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
    p.add_argument("--workers", type=int, default=16)
    p.add_argument("--limit", type=int, default=0)
    p.add_argument("--out", required=True, type=Path)
    args = p.parse_args()

    tasks = [json.loads(l) for l in args.tasks.read_text().splitlines() if l.strip()]
    if args.limit > 0:
        tasks = tasks[: args.limit]

    env = StandalonePQCEnvironment(verifier_mode=args.verifier_mode, max_turns=args.max_turns)
    api_key = os.environ.get("VLLM_API_KEY", "EMPTY")
    t0 = time.monotonic()
    results_by_idx: dict[int, dict[str, Any]] = {}
    if args.workers <= 1:
        for idx, task in enumerate(tasks):
            results_by_idx[idx] = evaluate_item(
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
    else:
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            futs = {
                pool.submit(
                    evaluate_item,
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
                ): idx
                for idx, task in enumerate(tasks)
            }
            done_n = 0
            for fut in as_completed(futs):
                idx = futs[fut]
                results_by_idx[idx] = fut.result()
                done_n += 1
                if done_n % 40 == 0 or done_n == len(tasks):
                    print(f"[eval] {done_n}/{len(tasks)} completed ({time.monotonic() - t0:.1f}s)", flush=True)
    results = [results_by_idx[i] for i in range(len(tasks))]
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
    flag_keys = sorted({k for r in results for k in r.get("static_flags", {})})
    static_flag_rates = {
        k: round(100.0 * sum(1 for r in results if r.get("static_flags", {}).get(k)) / max(1, n_total), 2)
        for k in flag_keys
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
        "static_flag_rates_pct": static_flag_rates,
        "elapsed_seconds": elapsed_s,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps({"summary": summary, "items": results}, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
