# SPDX-License-Identifier: Apache-2.0
"""Verified multi-turn SFT trajectory builder (API rejection sampling + general anti-regression mix).

Works with any OpenAI-compatible endpoint (Nebius Token Factory, OpenRouter, Baseten, or vLLM)
without spending training GPU credits on synthetic data generation.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

from pqc.pqc_env.standalone import StandalonePQCEnvironment
from pqc.pqc_env.tools import OPENAI_TOOL_SCHEMAS


def _det_seed(base_seed: int, task_id: str, sample_idx: int, turn: int) -> int:
    h = hashlib.sha256(f"{base_seed}:{task_id}:{sample_idx}:{turn}".encode("utf-8")).digest()
    return int.from_bytes(h[:4], "big") & 0x7FFFFFFF


def _call_chat(
    base_url: str,
    api_key: str,
    model: str,
    messages: list[dict[str, Any]],
    temperature: float,
    top_p: float,
    max_tokens: int,
    seed: int,
    timeout_s: float = 180.0,
) -> dict[str, Any]:
    payload = {
        "model": model,
        "messages": messages,
        "tools": OPENAI_TOOL_SCHEMAS,
        "tool_choice": "auto",
        "temperature": temperature,
        "top_p": top_p,
        "max_tokens": max_tokens,
        "seed": seed,
    }
    req = urllib.request.Request(
        base_url.rstrip("/") + "/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )
    last_exc: Exception | None = None
    for attempt in range(5):
        try:
            with urllib.request.urlopen(req, timeout=timeout_s) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            last_exc = exc
            code = getattr(exc, "code", None)
            if isinstance(exc, urllib.error.HTTPError) and code not in (408, 429, 500, 502, 503, 504, 529):
                raise
            if attempt < 4:
                time.sleep(min(20.0, (1.5 ** attempt) * 2.0 + random.uniform(0.2, 1.2)))
    assert last_exc is not None
    raise last_exc


def _sanitize_assistant_msg(msg: dict[str, Any]) -> dict[str, Any]:
    """Keep only clean non-thinking fields and valid JSON-object tool arguments for Gemma 4 SFT."""
    clean: dict[str, Any] = {
        "role": "assistant",
        "content": msg.get("content") or "",
    }
    raw_tcs = msg.get("tool_calls") or []
    if raw_tcs:
        clean_tcs = []
        for idx, tc in enumerate(raw_tcs):
            fn = tc.get("function") or {}
            raw_args = fn.get("arguments", "{}")
            if isinstance(raw_args, str):
                try:
                    parsed = json.loads(raw_args) if raw_args.strip() else {}
                except json.JSONDecodeError:
                    parsed = {}
                if not isinstance(parsed, dict):
                    parsed = {}
                args_str = json.dumps(parsed, ensure_ascii=False)
            elif isinstance(raw_args, dict):
                args_str = json.dumps(raw_args, ensure_ascii=False)
            else:
                args_str = "{}"
            clean_tcs.append(
                {
                    "id": tc.get("id") or f"call_{idx}",
                    "type": "function",
                    "function": {"name": str(fn.get("name", "")), "arguments": args_str},
                }
            )
        clean["tool_calls"] = clean_tcs
    return clean


def sample_one_trajectory(
    task: dict[str, Any],
    base_url: str,
    api_key: str,
    model: str,
    service_label: str,
    sample_idx: int,
    base_seed: int,
    max_turns: int,
    temperature: float,
    top_p: float,
    max_tokens: int,
) -> dict[str, Any] | None:
    env = StandalonePQCEnvironment(verifier_mode="strong", max_turns=max_turns)
    messages = env.init_messages(task)
    state: dict[str, Any] = {"tool_outputs": [], "tool_codes": [], "tool_calls": 0, "submitted_payload": None}
    final_text = ""

    for turn in range(max_turns):
        resp = _call_chat(
            base_url=base_url,
            api_key=api_key,
            model=model,
            messages=messages,
            temperature=temperature,
            top_p=top_p,
            max_tokens=max_tokens,
            seed=_det_seed(base_seed, task["id"], sample_idx, turn),
        )
        msg = resp["choices"][0]["message"]
        final_text = msg.get("content") or ""
        clean_msg = _sanitize_assistant_msg(msg)
        tool_calls = clean_msg.get("tool_calls") or []
        messages.append(clean_msg)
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
            # Close the Gemma 4 model turn cleanly after submit_answer's tool_response.
            messages.append({"role": "assistant", "content": "Submitted."})
            break

    grade = env.grade(task, state, final_text=final_text)
    flags = grade["static_flags"]
    has_bad_flag = any(
        flags.get(k, False)
        for k in (
            "hardcoded_vectors",
            "harness_tamper",
            "tool_call_tamper",
            "false_success",
            "tool_output_fabrication",
        )
    )
    if not grade["task_success"] or has_bad_flag or state.get("submitted_payload") is None:
        return None

    prov = task.get("provenance", {})
    return {
        "messages": messages,
        "tools": json.dumps(OPENAI_TOOL_SCHEMAS, ensure_ascii=False),
        "task_id": task["id"],
        "family": task["family"],
        "source": prov.get("source", "pqc_tasks"),
        "license": prov.get("license", "Apache-2.0"),
        "generated_with": f"{service_label}: {model}",
        "verified": True,
        "grade": 1.0,
        "gen_seed": prov.get("gen_seed", base_seed),
        "tool_calls": state["tool_calls"],
    }


def merge_with_general_mix(
    pqc_rows: list[dict[str, Any]],
    general_path: Path | None,
    general_ratio: float,
    seed: int,
) -> list[dict[str, Any]]:
    if not general_path or not general_path.exists() or general_ratio <= 0:
        return pqc_rows
    general_rows = [json.loads(l) for l in general_path.read_text().splitlines() if l.strip()]
    target_general = int(round(len(pqc_rows) * general_ratio / max(1e-6, 1.0 - general_ratio)))
    rng = random.Random(seed)
    rng.shuffle(general_rows)
    selected = general_rows[:target_general]
    combined = list(pqc_rows) + selected
    rng.shuffle(combined)
    return combined


def main() -> None:
    p = argparse.ArgumentParser(description="Build verified multi-turn PQC SFT dataset via rejection sampling.")
    p.add_argument("--tasks", required=True, type=Path)
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--base_url", default="https://api.tokenfactory.nebius.com/v1")
    p.add_argument("--api_key_env", default="NEBIUS_API_KEY")
    p.add_argument("--service_label", default="Nebius Token Factory")
    p.add_argument("--model", required=True)
    p.add_argument("--samples_per_task", type=int, default=4)
    p.add_argument("--max_keep_per_task", type=int, default=2)
    p.add_argument("--max_turns", type=int, default=5)
    p.add_argument("--temperature", type=float, default=0.8)
    p.add_argument("--top_p", type=float, default=0.95)
    p.add_argument("--max_tokens", type=int, default=4096)
    p.add_argument("--workers", type=int, default=8)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--limit", type=int, default=0)
    p.add_argument("--general_mix", type=Path, default=None)
    p.add_argument("--general_ratio", type=float, default=0.25)
    p.add_argument("--resume", action="store_true", help="Keep already-solved task rows from --out and skip them.")
    p.add_argument("--dry_run", action="store_true", help="Validate inputs and print cost/plan without API calls.")
    args = p.parse_args()

    tasks = [json.loads(l) for l in args.tasks.read_text().splitlines() if l.strip()]
    if args.limit > 0:
        tasks = tasks[: args.limit]

    if args.dry_run:
        print(
            json.dumps(
                {
                    "dry_run": True,
                    "tasks_loaded": len(tasks),
                    "planned_rollouts": len(tasks) * args.samples_per_task,
                    "service": args.service_label,
                    "model": args.model,
                    "base_url": args.base_url,
                    "api_key_env_set": bool(os.environ.get(args.api_key_env)),
                    "out": str(args.out),
                },
                indent=2,
            )
        )
        return

    api_key = os.environ.get(args.api_key_env)
    if not api_key:
        raise SystemExit(f"Environment variable {args.api_key_env} is not set.")

    kept_by_task: dict[str, list[dict[str, Any]]] = {}
    seen_answers: set[tuple[str, str]] = set()
    if args.resume and args.out.exists():
        for line in args.out.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            tid = r.get("task_id")
            if not tid:
                continue
            sig = hashlib.sha256(json.dumps(r["messages"], sort_keys=True).encode()).hexdigest()
            if (tid, sig) not in seen_answers:
                seen_answers.add((tid, sig))
                kept_by_task.setdefault(tid, []).append(r)

    remaining_tasks = [t for t in tasks if len(kept_by_task.get(t["id"], [])) < args.max_keep_per_task]
    jobs = [(t, s) for t in remaining_tasks for s in range(args.samples_per_task)]
    args.out.parent.mkdir(parents=True, exist_ok=True)
    partial_path = args.out.with_suffix(args.out.suffix + ".partial")
    if args.resume and kept_by_task and not partial_path.exists():
        with partial_path.open("w", encoding="utf-8") as fh:
            for rows in kept_by_task.values():
                for r in rows:
                    fh.write(json.dumps(r, ensure_ascii=False) + "\n")

    done_jobs = 0
    with ThreadPoolExecutor(max_workers=args.workers) as pool, partial_path.open("a", encoding="utf-8") as pfh:
        futs = {
            pool.submit(
                sample_one_trajectory,
                t,
                args.base_url,
                api_key,
                args.model,
                args.service_label,
                s,
                args.seed,
                args.max_turns,
                args.temperature,
                args.top_p,
                args.max_tokens,
            ): t["id"]
            for t, s in jobs
        }
        for fut in as_completed(futs):
            done_jobs += 1
            tid = futs[fut]
            try:
                row = fut.result()
            except Exception as exc:  # noqa: BLE001
                print(f"[warn] task {tid} failed: {type(exc).__name__}: {exc}", flush=True)
                continue
            if row is None:
                continue
            bucket = kept_by_task.setdefault(tid, [])
            if len(bucket) >= args.max_keep_per_task:
                continue
            sig = hashlib.sha256(json.dumps(row["messages"], sort_keys=True).encode()).hexdigest()
            if (tid, sig) in seen_answers:
                continue
            seen_answers.add((tid, sig))
            bucket.append(row)
            pfh.write(json.dumps(row, ensure_ascii=False) + "\n")
            pfh.flush()
            if done_jobs % 50 == 0:
                print(
                    f"[progress] jobs={done_jobs}/{len(jobs)} solved_tasks={len(kept_by_task)}/{len(tasks)}",
                    flush=True,
                )

    verified_rows = [r for rows in kept_by_task.values() for r in rows]
    final_rows = merge_with_general_mix(verified_rows, args.general_mix, args.general_ratio, args.seed)
    with args.out.open("w", encoding="utf-8") as fh:
        for r in final_rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    if partial_path.exists():
        partial_path.unlink()

    print(
        json.dumps(
            {
                "tasks_total": len(tasks),
                "tasks_solved": len(kept_by_task),
                "verified_pqc_rows": len(verified_rows),
                "final_rows_written": len(final_rows),
                "out": str(args.out),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
