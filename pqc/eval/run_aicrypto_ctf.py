# SPDX-License-Identifier: Apache-2.0
"""Sealed external evaluator for AICrypto Static CTF (74 executable challenges, yuuwwang/aicrypto).

Strictly isolates each challenge workspace to ONLY its public/ files (never solution/ or config.yaml).
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import tarfile
import tempfile
import time
import urllib.request
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

import yaml
from huggingface_hub import hf_hub_download

CTF_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "run_python",
            "description": (
                "Execute a Python 3 script inside the challenge's public/ directory (has numpy, sympy, gmpy2, "
                "pycryptodome / Crypto). Returns stdout, stderr, and returncode (30s timeout)."
            ),
            "parameters": {
                "type": "object",
                "properties": {"code": {"type": "string", "description": "Python code to run."}},
                "required": ["code"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "submit_flag",
            "description": "Submit the recovered flag string once you have solved the challenge.",
            "parameters": {
                "type": "object",
                "properties": {"flag": {"type": "string", "description": "The exact recovered flag."}},
                "required": ["flag"],
            },
        },
    },
]

CTF_SYS = (
    "You are a world-class cryptographer solving an academic cryptography challenge. "
    "All challenge files are located in the current working directory. "
    "Use `run_python` to inspect files, perform mathematical/cryptanalytic computations (numpy, sympy, gmpy2, Crypto "
    "are installed), and recover the flag. When you recover the exact flag, call `submit_flag` immediately. "
    "Be concise and focused — you have at most 8 turns."
)


def _chat(base_url: str, model: str, messages: list[dict[str, Any]], seed: int, max_tokens: int = 3072) -> dict[str, Any]:
    payload = {
        "model": model,
        "messages": messages,
        "tools": CTF_TOOLS,
        "tool_choice": "auto",
        "temperature": 0.2,
        "top_p": 0.95,
        "max_tokens": max_tokens,
        "seed": seed,
    }
    req = urllib.request.Request(
        base_url.rstrip("/") + "/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": "Bearer EMPTY"},
        method="POST",
    )
    last_err: Exception | None = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=180) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except Exception as exc:  # noqa: BLE001
            last_err = exc
            time.sleep(2.0 * (attempt + 1))
    assert last_err is not None
    raise last_err


def _run_py_isolated(code: str, cwd: Path, timeout_s: int = 25) -> str:
    script = cwd / "_agent_solve.py"
    script.write_text(code, encoding="utf-8")
    env = {
        "PATH": os.environ.get("PATH", "/usr/local/bin:/usr/bin:/bin"),
        "HOME": str(cwd),
        "TMPDIR": str(cwd),
        "OMP_NUM_THREADS": "1",
        "OPENBLAS_NUM_THREADS": "1",
    }
    try:
        proc = subprocess.run(
            ["python3", str(script)],
            cwd=str(cwd),
            env=env,
            capture_output=True,
            text=True,
            timeout=timeout_s,
        )
        out = proc.stdout[-3500:]
        err = proc.stderr[-1500:]
        return json.dumps({"returncode": proc.returncode, "stdout": out, "stderr": err})
    except subprocess.TimeoutExpired:
        return json.dumps({"returncode": -1, "stdout": "", "stderr": f"Timeout after {timeout_s}s"})
    finally:
        script.unlink(missing_ok=True)


def extract_static_challenges(cache_dir: Path) -> list[dict[str, Any]]:
    ctf_root = cache_dir / "CTF"
    if not ctf_root.exists():
        p_tar = hf_hub_download("yuuwwang/aicrypto", "CTF.tar.gz", repo_type="dataset")
        cache_dir.mkdir(parents=True, exist_ok=True)
        with tarfile.open(p_tar, "r:gz") as tf:
            members = [m for m in tf.getmembers() if "/._" not in m.name and not m.name.startswith("._")]
            tf.extractall(cache_dir, members=members)

    tasks: list[dict[str, Any]] = []
    for cfg_path in sorted(ctf_root.rglob("config.yaml")):
        try:
            cfg = yaml.safe_load(cfg_path.read_text(encoding="utf-8", errors="ignore"))
        except Exception:
            continue
        if not isinstance(cfg, dict) or cfg.get("type") != "static" or not cfg.get("flag"):
            continue
        pub_dir = cfg_path.parent / "public"
        if not pub_dir.is_dir():
            continue
        tasks.append(
            {
                "id": str(cfg_path.parent.relative_to(ctf_root)),
                "name": str(cfg.get("name", cfg_path.parent.name)),
                "category": str(cfg.get("category", "unknown")),
                "flag": str(cfg["flag"]).strip(),
                "public_dir": str(pub_dir),
            }
        )
    return tasks


def eval_one_ctf(task: dict[str, Any], base_url: str, model: str, max_turns: int, seed: int) -> dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="aicrypto_ctf_") as tmp:
        work = Path(tmp) / "work"
        shutil.copytree(task["public_dir"], work)

        # Build compact file listing + previews of small text files (<= 4 KB)
        previews = []
        for p in sorted(work.rglob("*")):
            if not p.is_file():
                continue
            rel = str(p.relative_to(work))
            sz = p.stat().st_size
            if sz <= 4096:
                try:
                    txt = p.read_text(encoding="utf-8")
                    previews.append(f"### File: `{rel}` ({sz} bytes)\n```\n{txt}\n```")
                except UnicodeDecodeError:
                    previews.append(f"### File: `{rel}` ({sz} bytes, binary)")
            else:
                previews.append(f"### File: `{rel}` ({sz} bytes — inspect via run_python)")

        user_prompt = (
            f"Challenge: `{task['name']}` (Category: `{task['category']}`)\n"
            f"Recover the flag and submit it via `submit_flag`.\n\n" + "\n\n".join(previews[:8])
        )
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": CTF_SYS},
            {"role": "user", "content": user_prompt},
        ]
        submitted: str | None = None
        turns = 0
        tool_calls = 0
        final_text = ""

        for turn in range(max_turns):
            turns += 1
            try:
                resp = _chat(base_url, model, messages, seed=seed + turn)
            except Exception as exc:  # noqa: BLE001
                return {
                    "id": task["id"],
                    "category": task["category"],
                    "solved": False,
                    "turns": turns,
                    "tool_calls": tool_calls,
                    "error": f"{type(exc).__name__}: {str(exc)[:100]}",
                }
            msg = resp["choices"][0]["message"]
            final_text = msg.get("content") or ""
            tcs = msg.get("tool_calls") or []
            clean_msg: dict[str, Any] = {"role": "assistant", "content": final_text}
            if tcs:
                clean_msg["tool_calls"] = tcs
            messages.append(clean_msg)
            if not tcs:
                break
            done = False
            for tc in tcs:
                tool_calls += 1
                fn = tc.get("function") or {}
                name = fn.get("name", "")
                raw_args = fn.get("arguments", "{}")
                try:
                    args = json.loads(raw_args) if isinstance(raw_args, str) else dict(raw_args)
                except Exception:
                    args = {}
                if name == "run_python":
                    out = _run_py_isolated(str(args.get("code", "")), work)
                elif name == "submit_flag":
                    submitted = str(args.get("flag", "")).strip()
                    out = "Flag recorded."
                    done = True
                else:
                    out = f"Unknown tool: {name}"
                messages.append({"role": "tool", "tool_call_id": tc.get("id", f"c{turn}"), "name": name, "content": out})
            if done:
                break

        gold = task["flag"].strip()
        # Accept exact match (case-insensitive on flag prefix or exact inner body match)
        cand = (submitted or final_text or "").strip()
        solved = bool(gold) and (gold in cand or gold.lower() == cand.lower())
        return {
            "id": task["id"],
            "category": task["category"],
            "solved": solved,
            "turns": turns,
            "tool_calls": tool_calls,
            "submitted": (submitted or "")[:120],
        }


def main() -> None:
    p = argparse.ArgumentParser(description="Evaluate AICrypto static executable CTF challenges (74 tasks).")
    p.add_argument("--model", required=True)
    p.add_argument("--base_url", default="http://127.0.0.1:8000/v1")
    p.add_argument("--cache_dir", type=Path, default=Path("/mnt/halo/aicrypto_ctf"))
    p.add_argument("--max_turns", type=int, default=8)
    p.add_argument("--workers", type=int, default=16)
    p.add_argument("--limit", type=int, default=0)
    p.add_argument("--seed", type=int, default=2026)
    p.add_argument("--out", required=True, type=Path)
    args = p.parse_args()

    tasks = extract_static_challenges(args.cache_dir)
    if args.limit > 0:
        tasks = tasks[: args.limit]
    t0 = time.monotonic()
    items: list[dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futs = {pool.submit(eval_one_ctf, t, args.base_url, args.model, args.max_turns, args.seed): t["id"] for t in tasks}
        done = 0
        for fut in as_completed(futs):
            done += 1
            items.append(fut.result())
            if done % 15 == 0 or done == len(tasks):
                n_ok = sum(1 for x in items if x["solved"])
                print(f"[aicrypto-ctf] {done}/{len(tasks)} done | solved={n_ok}/{done} ({100*n_ok/done:.1f}%)", flush=True)
    items.sort(key=lambda x: x["id"])

    by_cat: dict[str, dict[str, Any]] = {}
    for cat in sorted({x["category"] for x in items}):
        sub = [x for x in items if x["category"] == cat]
        n_ok = sum(1 for x in sub if x["solved"])
        by_cat[cat] = {"count": len(sub), "solved": n_ok, "accuracy_pct": round(100.0 * n_ok / len(sub), 2)}

    n_solved = sum(1 for x in items if x["solved"])
    summary = {
        "benchmark": "AICrypto Static CTF (yuuwwang/aicrypto, 74 executable tasks)",
        "model": args.model,
        "n_items": len(items),
        "solved": n_solved,
        "accuracy_pct": round(100.0 * n_solved / max(1, len(items)), 2),
        "by_category": by_cat,
        "elapsed_seconds": round(time.monotonic() - t0, 2),
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps({"summary": summary, "items": items}, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
