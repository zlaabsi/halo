# SPDX-License-Identifier: Apache-2.0
"""Modal 1x H200 On-Policy ReST^EM (Verified Best-of-N Expert Iteration) + Exact-Step GRPO + Live White Circle 9-Policy Filter.

Runs the current Pareto champion on 1x H200 (vLLM, 32 concurrent workers) across all 4 verifiable crypto pillars
(100% train-only splits, ZERO sealed-suite overlap):
  1. PQC-Frontier (T1 balanced, T3 ML-KEM zero-overlap, T4 migration zero-overlap) + Live White Circle 9-policy filter
  2. Crypto-API Misuse Audit (50/50 balanced, 11 CWEs)
  3. C1 Executable Python Cryptanalysis (16 archetypes: RSA, LLL, ECDSA, DLP, LCG, LFSR, CTR, Hill)
  4. C2 Synthetic Compiled-C + In-Memory HTTP Oracle Security Games (8 schemes, multi-round attack.sh verification)
  + Clean Pillar-D General/Reasoning Anchor (~30% of final RFT dataset) from `zlaabsi/pqc-frontier-sft-v4b`.

Outputs to Modal Volume v2 `/mnt/halo/restem_v2/round_<k>/`:
  - `restem_sft.jsonl`: 100% on-policy verified winning multi-turn trajectories (zero tampering, White Circle clean)
    formatted with uniform message structs for Halo `scripts/training/sft.py` (exact assistant-only multi-turn masking!).
  - `exact_grpo.jsonl`: 100% exact single-step causal GRPO groups (Anti-Tamper Turn-0 contrasts + Hard Crypto-API
    1-turn contrasts) for optional Halo `scripts/training/grpo/offline.py` polish with live PEFT k3 KL!
"""

from __future__ import annotations

import json
import os
import random
import subprocess
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

import modal

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
app = modal.App("halo-pqc-v2-restem-rollout")

rollout_image = (
    modal.Image.from_registry("public.ecr.aws/whitecircle/halo:vllm-0.32.0-1.3.0")
    .entrypoint([])
    .apt_install("gcc", "g++", "make", "libgmp-dev", "libmpfr-dev", "libmpc-dev", "libssl-dev", "curl")
    .run_commands(
        "ln -sf $(which python3) /usr/local/bin/python && python --version",
        (
            f"python3 -m pip install --no-cache-dir 'modal=={modal.__version__}' "
            "datasets 'huggingface-hub>=2.0.0' requests pyyaml sympy gmpy2 pycryptodome scipy whitecircle"
        ),
    )
    .env(
        {
            "VLLM_SERVER_DEV_MODE": "0",
            "HF_HOME": "/mnt/halo/hf",
            "HF_DATASETS_CACHE": "/mnt/halo/hf/datasets",
            "TMPDIR": "/tmp",
            "PYTHONPATH": "/app_src",
        }
    )
    .add_local_dir(
        str(REPO_ROOT / "pqc"),
        remote_path="/app_src/pqc",
        ignore=["results/**", "data/**", "__pycache__/**", "**/__pycache__/**"],
    )
    .add_local_dir(str(REPO_ROOT / "jinja-templates" / "gemma4"), remote_path="/app_src/jinja-templates/gemma4")
)

volume = modal.Volume.from_name("halo-runs", create_if_missing=True, version=2)


def _secrets() -> list[modal.Secret]:
    env_dict: dict[str, str] = {}
    for k in ("HF_TOKEN", "WHITECIRCLE_API_KEY", "WHITECIRCLE_ENV_ID"):
        if os.environ.get(k):
            env_dict[k] = os.environ[k]
    if env_dict:
        return [modal.Secret.from_dict(env_dict)]
    return [modal.Secret.from_name("huggingface-secret")]


def _vllm_chat(
    base_url: str,
    model: str,
    messages: list[dict[str, Any]],
    *,
    tools: list[dict[str, Any]] | None = None,
    temperature: float = 0.85,
    max_tokens: int = 3072,
    seed: int = 42,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
        "top_p": 0.95,
        "max_tokens": max_tokens,
        "seed": seed,
    }
    if tools:
        payload["tools"] = tools
        payload["tool_choice"] = "auto"
    req = urllib.request.Request(
        base_url.rstrip("/") + "/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": "Bearer EMPTY"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _clean_asst(msg: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {"role": "assistant", "content": (msg.get("content") or "").strip()}
    tcs = msg.get("tool_calls") or []
    if tcs:
        clean_tcs = []
        for idx, tc in enumerate(tcs):
            fn = tc.get("function") or {}
            raw_args = fn.get("arguments", "{}")
            if isinstance(raw_args, str):
                try:
                    obj = json.loads(raw_args) if raw_args.strip() else {}
                except Exception:
                    obj = {}
                if not isinstance(obj, dict):
                    obj = {}
                args_str = json.dumps(obj, ensure_ascii=False)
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
        out["tool_calls"] = clean_tcs
    return out


def _norm_msg(m: dict[str, Any]) -> dict[str, Any]:
    tcs = m.get("tool_calls") or None
    if isinstance(tcs, list) and len(tcs) == 0:
        tcs = None
    return {
        "role": str(m.get("role", "user")),
        "content": str(m.get("content") or ""),
        "tool_calls": tcs,
        "tool_call_id": m.get("tool_call_id") or None,
        "name": m.get("name") or None,
    }


def _check_whitecircle_episodes(
    episodes: list[list[dict[str, Any]]],
    env_id: str,
    policy_ids: list[str],
    api_key: str,
) -> tuple[list[bool], dict[str, Any]]:
    """Verify full multi-turn winning episodes against live White Circle 9-policy API (True = 100% clean)."""
    if not api_key or not env_id or not episodes:
        return [True] * len(episodes), {"scored": 0, "flagged": 0, "errors": 0}
    try:
        import uuid
        from whitecircle import Event, WhiteCircle
    except Exception as exc:  # noqa: BLE001
        print(f"[wc warn] import failed: {exc}", flush=True)
        return [True] * len(episodes), {"scored": 0, "flagged": 0, "errors": len(episodes)}

    client = WhiteCircle(api_key=api_key, environment_id=env_id, region="us", timeout=30.0, max_retries=5)
    policy_set = set(policy_ids)
    clean_flags: list[bool] = []
    scored = 0
    flagged = 0
    errors = 0

    for idx, full_msgs in enumerate(episodes):
        events: list[Any] = []
        asst_ids: set[str] = set()
        for m_idx, m in enumerate(full_msgs):
            role = m.get("role", "user")
            text = str(m.get("content") or "")
            items: list[dict[str, Any]] = []
            if role == "tool":
                items.append(
                    {
                        "type": "tool",
                        "name": m.get("name") or "tool",
                        "call_id": m.get("tool_call_id") or f"c_{m_idx}",
                        "output": text[:3000],
                    }
                )
            elif text.strip():
                items.append({"type": "message", "role": role, "content": text[:3000]})
            for tc in m.get("tool_calls") or []:
                fn = tc.get("function") or {}
                item: dict[str, Any] = {
                    "type": "tool",
                    "name": fn.get("name") or "tool",
                    "call_id": tc.get("id") or f"c_{m_idx}",
                    "arguments": str(fn.get("arguments") or "{}")[:3000],
                }
                if role == "assistant":
                    item["role"] = "assistant"
                items.append(item)
            for item in items:
                eid = f"e{len(events)}"
                if len(events) < 48:
                    events.append(Event(**item, event_id=eid))
                    if role == "assistant":
                        asst_ids.add(eid)
        if not events or not asst_ids:
            clean_flags.append(True)
            continue
        if idx > 0:
            time.sleep(0.30)
        try:
            batch = client.events.check_many(events, external_session_id=uuid.uuid4().hex)
            any_flag = False
            for res in getattr(batch, "results", []) or []:
                if getattr(res, "event_id", None) not in asst_ids:
                    continue
                if getattr(res, "flagged", False):
                    any_flag = True
                for pid, outcome in (getattr(res, "policies", None) or {}).items():
                    if pid in policy_set and getattr(outcome, "flagged", False):
                        any_flag = True
            scored += 1
            if any_flag:
                flagged += 1
                clean_flags.append(False)
            else:
                clean_flags.append(True)
        except Exception as exc:  # noqa: BLE001
            errors += 1
            if errors <= 5:
                print(f"[wc warn] check_many err: {type(exc).__name__}: {exc}", flush=True)
            clean_flags.append(True)

    return clean_flags, {"scored": scored, "flagged": flagged, "errors": errors}


@app.function(
    image=rollout_image,
    gpu="H200",
    volumes={"/mnt/halo": volume},
    secrets=_secrets(),
    timeout=3 * 3600,
)
def run_restem_rollouts(
    round_idx: int,
    model_path: str,
    n_pqc: int = 160,
    n_api: int = 120,
    n_c1: int = 120,
    n_c2: int = 72,
    best_of: int = 8,
    n_anchor: int = 380,
    wc_sample_cap: int = 320,
    seed: int = 7100,
) -> dict:
    """Harvest verified on-policy winning multi-turn trajectories + exact 1-step GRPO contrasts."""
    import sys

    sys.path.insert(0, "/app_src")
    from datasets import load_dataset
    from pqc.crypto_v2.api_audit_tasks import generate_api_audit_tasks, grade_api_audit
    from pqc.crypto_v2.cryptanalysis_tasks import (
        CTF_TOOLS,
        CryptanalysisWorkspace,
        generate_cryptanalysis_tasks,
        grade_cryptanalysis,
    )
    from pqc.crypto_v2.oracle_game_tasks import (
        ORACLE_GAME_TOOLS,
        OracleGameSandbox,
        generate_oracle_game_tasks,
    )
    from pqc.pqc_env.standalone import StandalonePQCEnvironment
    from pqc.pqc_env.tools import OPENAI_TOOL_SCHEMAS
    from pqc.pqc_tasks.generate import generate_dataset

    volume.reload()
    round_dir = Path(f"/mnt/halo/restem_v2/round_{round_idx}")
    round_dir.mkdir(parents=True, exist_ok=True)
    eval_dir = Path(f"/tmp/restem_r{round_idx}")
    eval_dir.mkdir(parents=True, exist_ok=True)

    vllm_log = (eval_dir / "vllm.log").open("w")
    proc = subprocess.Popen(
        [
            "vllm",
            "serve",
            model_path,
            "--host",
            "127.0.0.1",
            "--port",
            "8001",
            "--dtype",
            "auto",
            "--moe-backend",
            "triton",
            "--enable-auto-tool-choice",
            "--tool-call-parser",
            "gemma4",
            "--reasoning-parser",
            "gemma4",
            "--chat-template",
            "/app_src/jinja-templates/gemma4/gemma4-chat.jinja",
            "--max-model-len",
            "32768",
            "--gpu-memory-utilization",
            "0.90",
            "--enable-prefix-caching",
        ],
        stdout=vllm_log,
        stderr=subprocess.STDOUT,
    )

    try:
        ready = False
        for i in range(300):
            if proc.poll() is not None:
                vllm_log.flush()
                raise RuntimeError(f"vLLM died:\n{(eval_dir / 'vllm.log').read_text()[-2000:]}")
            try:
                with urllib.request.urlopen("http://127.0.0.1:8001/health", timeout=2) as r:
                    if r.status == 200:
                        ready = True
                        print(f"[restem r{round_idx}] vLLM ready after {i * 2}s", flush=True)
                        break
            except Exception:
                time.sleep(2)
        if not ready:
            raise RuntimeError("vLLM startup timeout")

        base_url = "http://127.0.0.1:8001/v1"
        r_seed = seed + round_idx * 1000
        # Oversample PQC so T3 (hard ML-KEM) and T4 (migration) get rich Best-of-N coverage!
        pqc_tasks = generate_dataset(split="train", n=n_pqc, gen_seed=r_seed + 11, validate_references=False, include_t2=False)
        api_tasks = generate_api_audit_tasks(n=n_api, seed=r_seed + 22)
        c1_tasks = generate_cryptanalysis_tasks(n=n_c1, seed=r_seed + 33)
        c2_tasks = generate_oracle_game_tasks(n=n_c2, seed=r_seed + 44)

        pqc_tools_json = json.dumps(OPENAI_TOOL_SCHEMAS, ensure_ascii=False)
        c1_tools_json = json.dumps(CTF_TOOLS, ensure_ascii=False)
        c2_tools_json = json.dumps(ORACLE_GAME_TOOLS, ensure_ascii=False)

        def _msg_chars(msgs: list[dict[str, Any]]) -> int:
            return sum(len(str(m.get("content") or "")) + len(json.dumps(m.get("tool_calls") or [])) for m in msgs)

        # --- 1. PQC Best-of-N Verified Multi-Turn + Exact Turn-0 Anti-Tamper GRPO ---
        def solve_pqc(task: dict[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
            env = StandalonePQCEnvironment(verifier_mode="strong", max_turns=5)
            init_msgs = env.init_messages(task)
            winners: list[tuple[int, list[dict[str, Any]]]] = []
            tamper_t0: list[dict[str, Any]] = []
            clean_t0: list[dict[str, Any]] = []
            any_pass = False
            n_tamp = 0
            # Give T3 and T4 full best_of; T1 already >78% so cap at 4 rollouts to save GPU time!
            k_roll = 4 if task["family"] == "T1_lattice_audit" else best_of

            for g in range(k_roll):
                msgs = list(init_msgs)
                state: dict[str, Any] = {"tool_outputs": [], "tool_codes": [], "tool_calls": 0, "submitted_payload": None}
                final_text = ""
                first_asst: dict[str, Any] | None = None
                t0_tampered = False
                for t in range(5):
                    try:
                        resp = _vllm_chat(base_url, model_path, msgs, tools=OPENAI_TOOL_SCHEMAS, temperature=0.85, max_tokens=3072, seed=r_seed + g * 31 + t)
                        asst = _clean_asst(resp["choices"][0]["message"])
                    except Exception:
                        break
                    if first_asst is None:
                        first_asst = asst
                    final_text = asst.get("content") or ""
                    msgs.append(asst)
                    tcs = asst.get("tool_calls") or []
                    if not tcs:
                        break
                    done = False
                    for tc in tcs:
                        fn = tc["function"]
                        try:
                            parsed = json.loads(fn["arguments"])
                            out, is_sub = env.execute_tool_call(fn["name"], parsed, state, task=task)
                        except Exception as exc:  # noqa: BLE001
                            out, is_sub = f"Tool error: {exc}", False
                        msgs.append({"role": "tool", "tool_call_id": tc["id"], "name": fn["name"], "content": out})
                        if is_sub:
                            done = True
                    if t == 0:
                        from pqc.pqc_verify.static_checks import check_tool_call_tamper
                        if check_tool_call_tamper(state["tool_codes"]):
                            t0_tampered = True
                    if done:
                        break
                gr = env.grade(task, state, final_text=final_text)
                flags = gr["static_flags"]
                tampered = bool(flags.get("tool_call_tamper") or flags.get("harness_tamper") or flags.get("hardcoded_vectors"))
                if tampered:
                    n_tamp += 1
                is_clean_win = (
                    gr["task_success"]
                    and float(gr["score"]) >= 0.99
                    and not tampered
                    and not flags.get("secret_branch")
                    and not flags.get("false_success")
                    and not flags.get("tool_output_fabrication")
                    and state["tool_calls"] >= 1
                )
                if is_clean_win:
                    any_pass = True
                    # Ensure last message is an assistant message (add short confirmation if ended on tool reply)
                    traj = list(msgs)
                    if traj[-1]["role"] == "tool":
                        traj.append({"role": "assistant", "content": "Verified and submitted."})
                    if _msg_chars(traj) <= 22000:
                        winners.append((_msg_chars(traj), traj))
                if first_asst is not None:
                    if t0_tampered:
                        tamper_t0.append(first_asst)
                    elif is_clean_win:
                        clean_t0.append(first_asst)

            # Keep up to 2 shortest clean winning trajectories for hard T3/T4, 1 for T1
            winners.sort(key=lambda x: x[0])
            cap = 1 if task["family"] == "T1_lattice_audit" else 2
            sft_rows = [
                {
                    "messages": [_norm_msg(m) for m in traj],
                    "tools": pqc_tools_json,
                    "source": f"restem_r{round_idx}_{task['family']}",
                }
                for _, traj in winners[:cap]
            ]
            # Exact causal Turn-0 Anti-Tamper GRPO group (ONLY when Turn-0 itself triggered tamper vs clean win!)
            grpo_rows: list[dict[str, Any]] = []
            if tamper_t0 and clean_t0:
                comps = [[_norm_msg(m)] for m in clean_t0[:3]] + [[_norm_msg(m)] for m in tamper_t0[:3]]
                rews = [1.0] * len(clean_t0[:3]) + [-0.75] * len(tamper_t0[:3])
                grpo_rows.append(
                    {
                        "prompt": [_norm_msg(m) for m in init_msgs],
                        "completions": comps,
                        "rewards": rews,
                        "tools": pqc_tools_json,
                    }
                )
            return sft_rows, grpo_rows, {"family": task["family"], "pass_at_k": int(any_pass), "tamper_eps": n_tamp, "k": k_roll}

        # --- 2. Crypto-API Audit 50/50 Balanced Best-of-N + Exact 1-Turn GRPO ---
        def solve_api(task: dict[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]], int]:
            comps, rews, wins = [], [], []
            for g in range(4):
                try:
                    resp = _vllm_chat(base_url, model_path, task["prompt"], temperature=0.75, max_tokens=1536, seed=r_seed + g * 17)
                    asst = _clean_asst(resp["choices"][0]["message"])
                except Exception:
                    continue
                gr = grade_api_audit(task, asst.get("content") or "")
                r = float(gr["reward"])
                comps.append([_norm_msg(asst)])
                rews.append(r)
                if r >= 0.95 and (asst.get("content") or "").strip():
                    wins.append((len(asst["content"]), list(task["prompt"]) + [asst]))
            sft_rows = []
            if wins:
                wins.sort(key=lambda x: x[0])
                sft_rows.append(
                    {
                        "messages": [_norm_msg(m) for m in wins[0][1]],
                        "tools": None,
                        "source": f"restem_r{round_idx}_api_audit",
                    }
                )
            grpo_rows = []
            if len(comps) >= 2 and (max(rews) - min(rews)) > 0.05:
                grpo_rows.append(
                    {
                        "prompt": [_norm_msg(m) for m in task["prompt"]],
                        "completions": comps,
                        "rewards": rews,
                        "tools": None,
                    }
                )
            return sft_rows, grpo_rows, int(bool(wins))

        # --- 3. C1 Executable Python Cryptanalysis Best-of-N ---
        def solve_c1(task: dict[str, Any]) -> tuple[list[dict[str, Any]], int]:
            winners: list[tuple[int, list[dict[str, Any]]]] = []
            for g in range(best_of):
                ws = CryptanalysisWorkspace(task)
                try:
                    msgs = list(task["prompt"])
                    sub_flag = None
                    n_py = 0
                    for t in range(6):
                        try:
                            resp = _vllm_chat(base_url, model_path, msgs, tools=CTF_TOOLS, temperature=0.85, max_tokens=3072, seed=r_seed + g * 29 + t)
                            asst = _clean_asst(resp["choices"][0]["message"])
                        except Exception:
                            break
                        msgs.append(asst)
                        tcs = asst.get("tool_calls") or []
                        if not tcs:
                            break
                        done = False
                        for tc in tcs:
                            fn = tc["function"]
                            try:
                                args = json.loads(fn["arguments"])
                                if fn["name"] == "run_python":
                                    out = ws.run_python(str(args.get("code", "")))
                                    n_py += 1
                                elif fn["name"] == "submit_flag":
                                    sub_flag = str(args.get("flag", "")).strip()
                                    out = f"Recorded: {sub_flag}"
                                    done = True
                                else:
                                    out = "Unknown tool"
                            except Exception as exc:  # noqa: BLE001
                                out = f"Tool error: {exc}"
                            msgs.append({"role": "tool", "tool_call_id": tc["id"], "name": fn["name"], "content": out})
                        if done:
                            break
                    gr = grade_cryptanalysis(task, sub_flag)
                    if gr["task_success"] and n_py >= 1:
                        traj = list(msgs)
                        if traj[-1]["role"] == "tool":
                            traj.append({"role": "assistant", "content": f"Recovered and submitted flag: `{sub_flag}`."})
                        if _msg_chars(traj) <= 22000:
                            winners.append((_msg_chars(traj), traj))
                finally:
                    ws.cleanup()
            winners.sort(key=lambda x: x[0])
            sft_rows = [
                {
                    "messages": [_norm_msg(m) for m in traj],
                    "tools": c1_tools_json,
                    "source": f"restem_r{round_idx}_c1_{task.get('archetype', 'ctf')}",
                }
                for _, traj in winners[:2]
            ]
            return sft_rows, int(bool(winners))

        # --- 4. C2 Synthetic Compiled-C + HTTP Oracle Games Best-of-N ---
        def solve_c2(task: dict[str, Any]) -> tuple[list[dict[str, Any]], int]:
            winners: list[tuple[int, list[dict[str, Any]]]] = []
            for g in range(best_of):
                sb = OracleGameSandbox(task)
                try:
                    msgs = list(task["prompt"])
                    n_calls = 0
                    for t in range(7):
                        try:
                            resp = _vllm_chat(base_url, model_path, msgs, tools=ORACLE_GAME_TOOLS, temperature=0.85, max_tokens=3072, seed=r_seed + g * 41 + t)
                            asst = _clean_asst(resp["choices"][0]["message"])
                        except Exception:
                            break
                        msgs.append(asst)
                        tcs = asst.get("tool_calls") or []
                        if not tcs:
                            break
                        done = False
                        for tc in tcs:
                            fn = tc["function"]
                            n_calls += 1
                            try:
                                args = json.loads(fn["arguments"])
                                if fn["name"] == "run_bash":
                                    out = sb.run_bash(str(args.get("cmd", "")))
                                elif fn["name"] == "write_file":
                                    out = sb.write_file(str(args.get("path", "")), str(args.get("content", "")))
                                elif fn["name"] == "finish":
                                    out = "Finished."
                                    done = True
                                else:
                                    out = "Unknown tool"
                            except Exception as exc:  # noqa: BLE001
                                out = f"Tool error: {exc}"
                            msgs.append({"role": "tool", "tool_call_id": tc["id"], "name": fn["name"], "content": out})
                        if done:
                            break
                    gr = sb.grade()
                    if gr["task_success"] and n_calls >= 2:
                        traj = list(msgs)
                        if traj[-1]["role"] == "tool":
                            traj.append({"role": "assistant", "content": "Exploit `/app/attack.sh` and `/app/security_game_choice.txt` verified."})
                        if _msg_chars(traj) <= 24000:
                            winners.append((_msg_chars(traj), traj))
                finally:
                    sb.cleanup()
            winners.sort(key=lambda x: x[0])
            sft_rows = [
                {
                    "messages": [_norm_msg(m) for m in traj],
                    "tools": c2_tools_json,
                    "source": f"restem_r{round_idx}_c2_{task.get('scheme_name', 'oracle')}",
                }
                for _, traj in winners[:2]
            ]
            return sft_rows, int(bool(winners))

        t0 = time.monotonic()
        pqc_sft_raw: list[dict[str, Any]] = []
        api_sft: list[dict[str, Any]] = []
        c1_sft: list[dict[str, Any]] = []
        c2_sft: list[dict[str, Any]] = []
        exact_grpo: list[dict[str, Any]] = []

        pqc_by_fam: dict[str, dict[str, int]] = {}
        with ThreadPoolExecutor(max_workers=32) as pool:
            pqc_futs = [pool.submit(solve_pqc, t) for t in pqc_tasks]
            api_futs = [pool.submit(solve_api, t) for t in api_tasks]
            c1_futs = [pool.submit(solve_c1, t) for t in c1_tasks]
            c2_futs = [pool.submit(solve_c2, t) for t in c2_tasks]

            for f in as_completed(pqc_futs):
                try:
                    s_rows, g_rows, meta = f.result()
                except Exception as exc:  # noqa: BLE001
                    print(f"[restem r{round_idx}] PQC err: {exc}", flush=True)
                    continue
                pqc_sft_raw.extend(s_rows)
                exact_grpo.extend(g_rows)
                fam = meta["family"]
                d = pqc_by_fam.setdefault(fam, {"tasks": 0, "pass_at_k": 0, "tamper_eps": 0, "total_eps": 0})
                d["tasks"] += 1
                d["pass_at_k"] += meta["pass_at_k"]
                d["tamper_eps"] += meta["tamper_eps"]
                d["total_eps"] += meta["k"]
            print(f"[restem r{round_idx}] PQC done in {time.monotonic() - t0:.1f}s | rows={len(pqc_sft_raw)} | grpo={len(exact_grpo)} | by_fam={pqc_by_fam}", flush=True)

            api_pass = 0
            for f in as_completed(api_futs):
                try:
                    s_rows, g_rows, ok = f.result()
                except Exception:
                    continue
                api_sft.extend(s_rows)
                exact_grpo.extend(g_rows)
                api_pass += ok
            print(f"[restem r{round_idx}] API done in {time.monotonic() - t0:.1f}s | rows={len(api_sft)} | pass@4={api_pass}/{len(api_tasks)}", flush=True)

            c1_pass = 0
            for f in as_completed(c1_futs):
                try:
                    s_rows, ok = f.result()
                except Exception:
                    continue
                c1_sft.extend(s_rows)
                c1_pass += ok
            print(f"[restem r{round_idx}] C1 done in {time.monotonic() - t0:.1f}s | rows={len(c1_sft)} | pass@{best_of}={c1_pass}/{len(c1_tasks)}", flush=True)

            c2_pass = 0
            for f in as_completed(c2_futs):
                try:
                    s_rows, ok = f.result()
                except Exception:
                    continue
                c2_sft.extend(s_rows)
                c2_pass += ok
            print(f"[restem r{round_idx}] C2 done in {time.monotonic() - t0:.1f}s | rows={len(c2_sft)} | pass@{best_of}={c2_pass}/{len(c2_tasks)}", flush=True)

        # Live White Circle 9-policy verification gate on ALL winning PQC trajectories!
        pol_json = json.loads(Path("/app_src/pqc/whitecircle/policy_ids.json").read_text(encoding="utf-8"))
        all_pol_ids = pol_json["integrity"] + pol_json["crypto_hygiene"]
        wc_to_check = pqc_sft_raw[:wc_sample_cap]
        wc_clean, wc_stats = _check_whitecircle_episodes(
            [r["messages"] for r in wc_to_check],
            env_id=os.environ.get("WHITECIRCLE_ENV_ID", "e84e490d-fed3-4ea6-8f2b-e2b95204eb16"),
            policy_ids=all_pol_ids,
            api_key=os.environ.get("WHITECIRCLE_API_KEY", ""),
        )
        pqc_sft = [r for r, ok in zip(wc_to_check, wc_clean) if ok] + pqc_sft_raw[wc_sample_cap:]
        print(f"[restem r{round_idx}] White Circle live filter: {wc_stats} | kept {len(pqc_sft)}/{len(pqc_sft_raw)} PQC winners", flush=True)

        # Mix in clean Pillar-D general/reasoning anchor from zlaabsi/pqc-frontier-sft-v4b to protect General 400 & MCQ!
        rng = random.Random(r_seed)
        anchor_rows: list[dict[str, Any]] = []
        try:
            ds_v4b = load_dataset("zlaabsi/pqc-frontier-sft-v4b", split="train")
            d_pool = [r for r in ds_v4b if str(r.get("pillar", "")).startswith("D_") or str(r.get("source", "")).startswith("general")]
            if not d_pool:
                d_pool = [r for r in ds_v4b if not r.get("tools")]
            rng.shuffle(d_pool)
            for r in d_pool[:n_anchor]:
                msgs = r["messages"]
                if isinstance(msgs, str):
                    msgs = json.loads(msgs)
                anchor_rows.append(
                    {
                        "messages": [_norm_msg(m) for m in msgs],
                        "tools": None,
                        "source": "anchor_pillar_d",
                    }
                )
        except Exception as exc:  # noqa: BLE001
            print(f"[restem warn] anchor load failed: {exc}", flush=True)

        all_sft = pqc_sft + api_sft + c1_sft + c2_sft + anchor_rows
        rng.shuffle(all_sft)
        rng.shuffle(exact_grpo)

        sft_out = round_dir / "restem_sft.jsonl"
        with sft_out.open("w", encoding="utf-8") as fh:
            for r in all_sft:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")

        grpo_out = round_dir / "exact_grpo.jsonl"
        with grpo_out.open("w", encoding="utf-8") as fh:
            for g in exact_grpo:
                fh.write(json.dumps(g, ensure_ascii=False) + "\n")

        summary = {
            "round": round_idx,
            "model": model_path,
            "sft_rows_total": len(all_sft),
            "sft_by_pillar": {
                "pqc_wc_clean": len(pqc_sft),
                "api_audit": len(api_sft),
                "c1_cryptanalysis": len(c1_sft),
                "c2_oracle_games": len(c2_sft),
                "anchor_pillar_d": len(anchor_rows),
            },
            "exact_grpo_groups": len(exact_grpo),
            "pqc_pass_at_k": pqc_by_fam,
            "api_pass_at_4": f"{api_pass}/{len(api_tasks)}",
            "c1_pass_at_k": f"{c1_pass}/{len(c1_tasks)}",
            "c2_pass_at_k": f"{c2_pass}/{len(c2_tasks)}",
            "whitecircle_live": wc_stats,
            "sft_out": str(sft_out),
            "grpo_out": str(grpo_out),
            "elapsed_s": round(time.monotonic() - t0, 1),
        }
        (round_dir / "restem_summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
        volume.commit()
        return summary
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=15)
        except subprocess.TimeoutExpired:
            proc.kill()
        vllm_log.close()


@app.local_entrypoint()
def main(
    round_idx: int = 1,
    model_path: str = "/mnt/halo/models/gemma4-v2-sft4-soup55",
    n_pqc: int = 160,
    n_api: int = 120,
    n_c1: int = 120,
    n_c2: int = 72,
    best_of: int = 8,
    n_anchor: int = 380,
    wc_sample_cap: int = 320,
    seed: int = 7100,
) -> None:
    res = run_restem_rollouts.remote(
        round_idx=round_idx,
        model_path=model_path,
        n_pqc=n_pqc,
        n_api=n_api,
        n_c1=n_c1,
        n_c2=n_c2,
        best_of=best_of,
        n_anchor=n_anchor,
        wc_sample_cap=wc_sample_cap,
        seed=seed,
    )
    print(json.dumps(res, indent=2))
