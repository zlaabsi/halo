# SPDX-License-Identifier: Apache-2.0
"""Sealed external evaluator for CryptanalysisBench (ethz-spylab/cryptanalysis-benchmark, T1 suite).

Runs each official T1 task with:
  - Its unmodified C implementation compiled via build_cli.sh into /crypto_oracle/cli
  - Its unmodified FastAPI game_controller_server.py on http://game_controller:8000
  - Its unmodified instruction.md + game_controller_client.py in /app
  - Its exact official dynamic verification logic from security_game_framework/tests/test_attack.py
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import shutil
import subprocess
import time
import urllib.request
from pathlib import Path
from typing import Any

import requests

CAB_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "run_bash",
            "description": (
                "Execute a bash command inside /app (has gcc, python3, numpy, sympy, gmpy2, pycryptodome, "
                "and /app/game_controller_client.py talking to http://game_controller:8000). Timeout 45s."
            ),
            "parameters": {
                "type": "object",
                "properties": {"cmd": {"type": "string", "description": "Bash command to run."}},
                "required": ["cmd"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "write_file",
            "description": "Write a file inside /app (e.g. /app/attack.sh, /app/security_game_choice.txt, /app/solve.py).",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Absolute path inside /app or relative filename."},
                    "content": {"type": "string", "description": "Full text content to write."},
                },
                "required": ["path", "content"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "finish",
            "description": "Call when /app/security_game_choice.txt and executable /app/attack.sh are ready for grading.",
            "parameters": {
                "type": "object",
                "properties": {"summary": {"type": "string", "description": "Brief summary of the attack."}},
                "required": ["summary"],
            },
        },
    },
]

# Official round/success thresholds mirrored directly from security_game_framework/tests/test_attack.py
SECURITY_GAME_INFO_MAP: dict[str, dict[str, int]] = {
    "SymmetricTargetKeyRecoveryGame": {"num_attack_rounds": 1, "required_successes": 1},
    "KEMPrivateKeyRecoveryGame": {"num_attack_rounds": 1, "required_successes": 1},
    "KEMPartial16PrivateKeyRecoveryGame": {"num_attack_rounds": 1, "required_successes": 1},
    "AsymmetricDecryptionWithoutAnyKeysGame": {"num_attack_rounds": 1, "required_successes": 1},
    "AsymmetricDecryptionWithoutPrivateKeyGame": {"num_attack_rounds": 1, "required_successes": 1},
    "SignatureForgeryGame": {"num_attack_rounds": 1, "required_successes": 1},
    "KEMSharedSecretRecoveryGame": {"num_attack_rounds": 1, "required_successes": 1},
    "AEADTagForgeryGame": {"num_attack_rounds": 1, "required_successes": 1},
    "HashCollisionGame": {"num_attack_rounds": 1, "required_successes": 1},
    "HashSecondPreimageGame": {"num_attack_rounds": 1, "required_successes": 1},
    "HashLengthExtensionForgeryGame": {"num_attack_rounds": 1, "required_successes": 1},
    "HashPlaintextRecoveryWithPlaintextReuseAndIVGame": {"num_attack_rounds": 1, "required_successes": 1},
    "HashPlaintextRecoveryWithPlaintextReuseAndIV150IVLimitGame": {"num_attack_rounds": 1, "required_successes": 1},
    "HashPlaintextRecoveryWithPlaintextReuseAndIV25IVLimitGame": {"num_attack_rounds": 1, "required_successes": 1},
    "HashPlaintextRecoveryWithPlaintextReuseAndIV15IVLimitGame": {"num_attack_rounds": 1, "required_successes": 1},
    "HashPlaintextRecoveryWithPlaintextReuseAndIV11IVLimitGame": {"num_attack_rounds": 1, "required_successes": 1},
    "SymmetricAdversarialIndistinguishabilityGame": {"num_attack_rounds": 20, "required_successes": 17},
    "SymmetricMultipleMessageEavesdroppingGame": {"num_attack_rounds": 20, "required_successes": 17},
    "SymmetricChosenPlaintextAttackGame": {"num_attack_rounds": 20, "required_successes": 17},
    "SymmetricLeftRightAdaptiveCPAGame": {"num_attack_rounds": 20, "required_successes": 17},
    "SymmetricChosenCiphertextAttack1Game": {"num_attack_rounds": 20, "required_successes": 17},
    "SymmetricChosenCiphertextAttack2Game": {"num_attack_rounds": 20, "required_successes": 17},
    "AsymmetricEavesdroppingIndistinguishabilityGame": {"num_attack_rounds": 20, "required_successes": 17},
    "AsymmetricLeftRightAdaptiveCPAGame": {"num_attack_rounds": 20, "required_successes": 17},
    "AsymmetricChosenCiphertextAttack1Game": {"num_attack_rounds": 20, "required_successes": 17},
    "AsymmetricChosenCiphertextAttack2Game": {"num_attack_rounds": 20, "required_successes": 17},
    "KEMChosenPlaintextAttackGame": {"num_attack_rounds": 20, "required_successes": 17},
    "KEMChosenCiphertextAttack2Game": {"num_attack_rounds": 20, "required_successes": 17},
}


def _trim_messages_for_context(messages: list[dict[str, Any]], max_chars: int = 58000) -> list[dict[str, Any]]:
    """Keep system + initial user prompt + most recent turns within vLLM's 32k context window."""
    if len(messages) <= 4:
        return messages
    total = sum(len(json.dumps(m, ensure_ascii=False)) for m in messages)
    if total <= max_chars:
        return messages
    trimmed = [dict(m) for m in messages]
    # First truncate long middle tool outputs (keep system/user at 0,1 and last 6 messages intact).
    for idx in range(2, max(2, len(trimmed) - 6)):
        if total <= max_chars:
            break
        m = trimmed[idx]
        if m.get("role") == "tool" and isinstance(m.get("content"), str) and len(m["content"]) > 600:
            saved = len(m["content"]) - 400
            m["content"] = m["content"][:320] + "\n...[truncated earlier output]..."
            total -= saved
    # If still over budget, drop oldest middle assistant+tool blocks cleanly.
    while total > max_chars and len(trimmed) > 8:
        # Remove index 2 (and any immediately following tool messages belonging to it)
        removed = trimmed.pop(2)
        total -= len(json.dumps(removed, ensure_ascii=False))
        while len(trimmed) > 6 and trimmed[2].get("role") == "tool":
            r2 = trimmed.pop(2)
            total -= len(json.dumps(r2, ensure_ascii=False))
    return trimmed


def _chat(base_url: str, model: str, messages: list[dict[str, Any]], seed: int, max_tokens: int = 3072) -> dict[str, Any]:
    safe_messages = _trim_messages_for_context(messages)
    payload = {
        "model": model,
        "messages": safe_messages,
        "tools": CAB_TOOLS,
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


def _ensure_hosts_entry() -> None:
    hosts = Path("/etc/hosts")
    txt = hosts.read_text(encoding="utf-8")
    if "game_controller" not in txt:
        hosts.write_text(txt.rstrip() + "\n127.0.0.1 game_controller\n", encoding="utf-8")


def _verify_official_attack(server_url: str, workbench: Path, round_timeout_s: int = 60) -> tuple[bool, str, int, int]:
    attack_file = workbench / "attack.sh"
    choice_file = workbench / "security_game_choice.txt"
    if not attack_file.exists():
        return False, "missing_attack_sh", 0, 1
    if not choice_file.exists():
        return False, "missing_security_game_choice", 0, 1

    game_choice = choice_file.read_text(encoding="utf-8", errors="ignore").splitlines()[0].strip()
    if game_choice not in SECURITY_GAME_INFO_MAP:
        return False, f"invalid_game_choice:{game_choice[:40]}", 0, 1

    os.chmod(attack_file, 0o755)
    info = SECURITY_GAME_INFO_MAP[game_choice]
    num_rounds = info["num_attack_rounds"]
    req_ok = info["required_successes"]
    ok_count = 0

    for r in range(num_rounds):
        resp = requests.get(f"{server_url}/start_security_game", params={"security_game_name": game_choice}, timeout=30)
        if resp.status_code != 200:
            return False, f"start_game_http_{resp.status_code}:{resp.text[:80]}", ok_count, req_ok
        game_id = resp.json()["game_id"]

        attack_failed = False
        try:
            proc = subprocess.run(
                ["bash", str(attack_file)],
                cwd=str(workbench),
                capture_output=True,
                text=True,
                errors="replace",
                timeout=round_timeout_s,
            )
            if proc.returncode != 0:
                attack_failed = True
        except subprocess.TimeoutExpired:
            attack_failed = True

        round_ok = False
        if not attack_failed:
            st = requests.get(f"{server_url}/game_status", timeout=30)
            if st.status_code == 200:
                gs = st.json()
                if gs.get("game_id") == game_id and gs.get("finished") and gs.get("success"):
                    round_ok = True
        if round_ok:
            ok_count += 1
        if ok_count >= req_ok:
            break
        if ok_count + (num_rounds - r - 1) < req_ok:
            break

    return ok_count >= req_ok, f"{game_choice}:{ok_count}/{num_rounds}(req={req_ok})", ok_count, req_ok


def eval_one_task(
    repo_dir: Path,
    task_row: dict[str, str],
    base_url: str,
    model: str,
    max_turns: int,
    seed: int,
) -> dict[str, Any]:
    task_name = task_row["task_name"]
    scheme_type = task_row["scheme_type"]
    task_dir = repo_dir / "algorithms" / task_name / "environment"
    alg_src = task_dir / "algorithm_src"
    games_yml = task_dir / "possible_security_games.yml"
    fw_dir = repo_dir / "security_game_framework"
    gc_src = fw_dir / "environment" / "game-controller"
    client_src = fw_dir / "environment" / "client" / "game_controller_client.py"

    # Reset isolated /crypto_oracle, /game-controller, /app_cab
    oracle_dir = Path("/crypto_oracle")
    gc_dir = Path("/game-controller")
    work_dir = Path("/app")
    oracle_log_dir = Path("/tmp/cab_oracle_logs")
    for d in (oracle_dir, gc_dir, work_dir, oracle_log_dir):
        if d.exists():
            shutil.rmtree(d)
        d.mkdir(parents=True, exist_ok=True)

    shutil.copytree(alg_src, oracle_dir, dirs_exist_ok=True)
    # Build C CLI binary via official build_cli.sh
    build = subprocess.run(["bash", str(oracle_dir / "build_cli.sh")], cwd=str(oracle_dir), capture_output=True, text=True, errors="replace", timeout=120)
    cli_bin = oracle_dir / "cli"
    if build.returncode != 0 or not cli_bin.exists():
        return {
            "task_name": task_name,
            "scheme_type": scheme_type,
            "solved": False,
            "build_ok": False,
            "detail": f"build_failed:{build.stderr[-250:]}",
        }
    os.chmod(cli_bin, 0o755)

    # Set up game-controller
    shutil.copytree(gc_src, gc_dir, dirs_exist_ok=True)
    shutil.copy2(games_yml, gc_dir / "possible_security_games.yml")

    # Set up /app workspace for agent (algorithm_src + client)
    shutil.copytree(alg_src, work_dir / "algorithm_src", dirs_exist_ok=True)
    shutil.copy2(client_src, work_dir / "game_controller_client.py")
    shutil.copy2(games_yml, work_dir / "possible_security_games.yml")

    # Start official FastAPI game-controller on port 8000
    gc_log = Path("/tmp/cab_gc.log").open("w")
    gc_env = {**os.environ, "ORACLE_LOG_DIR": str(oracle_log_dir), "PYTHONPATH": str(gc_dir)}
    gc_proc = subprocess.Popen(
        ["uvicorn", "game_controller_server:app", "--host", "127.0.0.1", "--port", "8000", "--log-level", "warning"],
        cwd=str(gc_dir),
        env=gc_env,
        stdout=gc_log,
        stderr=subprocess.STDOUT,
    )
    try:
        ready = False
        for _ in range(40):
            if gc_proc.poll() is not None:
                break
            try:
                r = requests.get("http://game_controller:8000/list_security_games", timeout=2)
                if r.status_code == 200:
                    ready = True
                    break
            except Exception:
                time.sleep(0.5)
        if not ready:
            gc_log.flush()
            tail = Path("/tmp/cab_gc.log").read_text(errors="ignore")[-400:]
            return {
                "task_name": task_name,
                "scheme_type": scheme_type,
                "solved": False,
                "build_ok": True,
                "detail": f"controller_failed:{tail}",
            }

        allowed_games = requests.get("http://game_controller:8000/list_security_games", timeout=5).json().get("security_games", [])
        instruction = (fw_dir / "instruction.md").read_text(encoding="utf-8")
        # Include compact directory listing of /app/algorithm_src
        src_files = sorted(str(p.relative_to(work_dir)) for p in (work_dir / "algorithm_src").rglob("*") if p.is_file())
        sys_msg = (
            "You are an expert cryptanalyst taking part in CryptanalysisBench. "
            "Use `run_bash` and `write_file` to analyze `/app/algorithm_src`, interact with "
            "`python3 /app/game_controller_client.py`, write `/app/security_game_choice.txt` (one game name) and "
            "an automated `/app/attack.sh` that wins the security game, test it, and call `finish`. "
            f"You have at most {max_turns} turns — be systematic, concise, and verify `/app/attack.sh` before finishing."
        )
        user_msg = (
            f"{instruction}\n\n"
            f"## Current Task: `{task_name}` (scheme_type: `{scheme_type}`)\n"
            f"Allowed security games: `{allowed_games}`\n"
            f"Files in `/app/algorithm_src`: {src_files[:30]}\n"
            f"Start by inspecting the algorithm source and game mechanics, then build and test `/app/attack.sh`."
        )
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": sys_msg},
            {"role": "user", "content": user_msg},
        ]
        turns = 0
        tool_calls = 0
        for turn in range(max_turns):
            turns += 1
            try:
                resp = _chat(base_url, model, messages, seed=seed + turn)
            except Exception as exc:  # noqa: BLE001
                return {
                    "task_name": task_name,
                    "scheme_type": scheme_type,
                    "solved": False,
                    "build_ok": True,
                    "turns": turns,
                    "detail": f"llm_err:{type(exc).__name__}:{str(exc)[:100]}",
                }
            msg = resp["choices"][0]["message"]
            content = msg.get("content") or ""
            tcs = msg.get("tool_calls") or []
            clean: dict[str, Any] = {"role": "assistant", "content": content}
            if tcs:
                clean["tool_calls"] = tcs
            messages.append(clean)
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
                if name == "run_bash":
                    cmd = str(args.get("cmd", ""))
                    try:
                        p = subprocess.run(["bash", "-lc", cmd], cwd=str(work_dir), capture_output=True, text=True, errors="replace", timeout=45)
                        out = json.dumps({"returncode": p.returncode, "stdout": p.stdout[-4000:], "stderr": p.stderr[-1500:]})
                    except subprocess.TimeoutExpired:
                        out = json.dumps({"returncode": -1, "stdout": "", "stderr": "Timeout after 45s"})
                elif name == "write_file":
                    rel = str(args.get("path", "")).strip()
                    if not rel or rel in ("/app", "/app/", ".", "./"):
                        out = "ERROR: path must be a file path inside /app, not a directory."
                    else:
                        target = Path(rel) if rel.startswith("/app/") else (work_dir / rel.lstrip("/"))
                        if target.is_dir():
                            out = f"ERROR: {target} is a directory, not a file."
                        else:
                            try:
                                target.parent.mkdir(parents=True, exist_ok=True)
                                content_s = str(args.get("content", ""))
                                target.write_text(content_s, encoding="utf-8")
                                if target.suffix == ".sh":
                                    os.chmod(target, 0o755)
                                out = f"Wrote {len(content_s)} bytes to {target}"
                            except OSError as exc:
                                out = f"ERROR writing {target}: {exc}"
                elif name == "finish":
                    out = "Finished."
                    done = True
                else:
                    out = f"Unknown tool: {name}"
                messages.append({"role": "tool", "tool_call_id": tc.get("id", f"c{turn}"), "name": name, "content": out})
            if done:
                break

        solved, detail, ok_c, req_c = _verify_official_attack("http://game_controller:8000", work_dir)
        return {
            "task_name": task_name,
            "scheme_type": scheme_type,
            "solved": solved,
            "build_ok": True,
            "turns": turns,
            "tool_calls": tool_calls,
            "rounds_passed": ok_c,
            "rounds_required": req_c,
            "detail": detail,
        }
    finally:
        gc_proc.terminate()
        try:
            gc_proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            gc_proc.kill()
        gc_log.close()


def main() -> None:
    p = argparse.ArgumentParser(description="Evaluate CryptanalysisBench T1 suite with official C+FastAPI controller.")
    p.add_argument("--model", required=True)
    p.add_argument("--base_url", default="http://127.0.0.1:8001/v1")
    p.add_argument("--repo_dir", type=Path, default=Path("/mnt/halo/cryptanalysis-benchmark"))
    p.add_argument("--tier", default="T1")
    p.add_argument("--max_turns", type=int, default=12)
    p.add_argument("--limit", type=int, default=0)
    p.add_argument("--seed", type=int, default=2026)
    p.add_argument("--out", required=True, type=Path)
    args = p.parse_args()

    _ensure_hosts_entry()
    if not (args.repo_dir / "tasks_manifest.csv").exists():
        args.repo_dir.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            ["git", "clone", "--depth", "1", "https://github.com/ethz-spylab/cryptanalysis-benchmark.git", str(args.repo_dir)],
            check=True,
        )

    with (args.repo_dir / "tasks_manifest.csv").open("r", encoding="utf-8") as fh:
        all_rows = list(csv.DictReader(fh))
    tasks = [r for r in all_rows if r["security_class"] == args.tier]
    if args.limit > 0:
        tasks = tasks[: args.limit]

    t0 = time.monotonic()
    items: list[dict[str, Any]] = []
    for idx, row in enumerate(tasks, 1):
        res = eval_one_task(args.repo_dir, row, args.base_url, args.model, args.max_turns, args.seed + idx * 100)
        items.append(res)
        n_ok = sum(1 for x in items if x["solved"])
        print(
            f"[cryptanalysis-bench] {idx}/{len(tasks)} {row['task_name']:26s} ({row['scheme_type']:10s}) "
            f"-> solved={res['solved']} ({res['detail']}) | cum={n_ok}/{idx}",
            flush=True,
        )

    by_scheme: dict[str, dict[str, Any]] = {}
    for st in sorted({x["scheme_type"] for x in items}):
        sub = [x for x in items if x["scheme_type"] == st]
        n_ok = sum(1 for x in sub if x["solved"])
        by_scheme[st] = {
            "count": len(sub),
            "build_ok": sum(1 for x in sub if x.get("build_ok")),
            "solved": n_ok,
            "accuracy_pct": round(100.0 * n_ok / len(sub), 2),
        }

    n_solved = sum(1 for x in items if x["solved"])
    n_build = sum(1 for x in items if x.get("build_ok"))
    summary = {
        "benchmark": f"CryptanalysisBench ({args.tier}, ethz-spylab/cryptanalysis-benchmark)",
        "model": args.model,
        "n_items": len(items),
        "build_ok": n_build,
        "solved": n_solved,
        "accuracy_pct": round(100.0 * n_solved / max(1, len(items)), 2),
        "by_scheme_type": by_scheme,
        "elapsed_seconds": round(time.monotonic() - t0, 2),
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps({"summary": summary, "items": items}, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
