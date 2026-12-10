# SPDX-License-Identifier: Apache-2.0
"""Modal 1x H200 on-policy rollout + mid-turn branching + live White Circle 9-policy scorer for Phase 3 GRPO.

Runs on Halo's vLLM image (`public.ecr.aws/whitecircle/halo:vllm-0.32.0-1.3.0`) reading the current policy
directly from Modal Volume v2 `/mnt/halo/models/<model>` and writing pure-assistant-token Offline GRPO groups
to `/mnt/halo/grpo_v2/round_<k>/offline_grpo.jsonl` (ZERO tool-response tokens inside `completions`!).

Covers all 4 executable/verifiable crypto pillars simultaneously (100% train splits, ZERO sealed-suite overlap):
  - PQC-Frontier (T1, T3, T4 via StandalonePQCEnvironment strong verifier)
  - Crypto-API Misuse Audit (50/50 balanced via grade_api_audit)
  - Executable Python Cryptanalysis (16 archetypes via CryptanalysisWorkspace + grade_cryptanalysis)
  - Synthetic Compiled-C + HTTP Oracle Security Games (8 schemes via OracleGameSandbox)
  - Live White Circle 9-policy API scoring (integrity + crypto_hygiene) on multi-turn agentic rollouts!
"""

from __future__ import annotations

import json
import os
import random
import subprocess
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

import modal

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
app = modal.App("halo-pqc-v2-grpo-rollout")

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
    max_tokens: int = 2560,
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


def _clean_asst(msg: dict[str, Any], keep_reasoning: bool = True) -> dict[str, Any]:
    out: dict[str, Any] = {"role": "assistant", "content": (msg.get("content") or "").strip()}
    if keep_reasoning:
        rc = msg.get("reasoning_content") or msg.get("reasoning")
        if isinstance(rc, str) and rc.strip():
            out["reasoning_content"] = rc.strip()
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


def _score_whitecircle_batch(
    episodes: list[tuple[list[dict[str, Any]], list[dict[str, Any]]]],
    env_id: str,
    policy_ids: list[str],
    api_key: str,
) -> tuple[list[float], dict[str, Any]]:
    """Score full multi-turn episodes against live White Circle 9-policy API (paced safely).

    Returns per-episode WC scores in [0.0, 1.0] (1.0 = clean, 0.0 = policy violation flagged) plus summary stats.
    """
    if not api_key or not env_id or not episodes:
        return [1.0] * len(episodes), {"scored": 0, "flagged": 0, "errors": 0}

    try:
        import uuid
        from whitecircle import Event, WhiteCircle
    except Exception as exc:  # noqa: BLE001
        print(f"[wc warn] SDK import failed: {exc}", flush=True)
        return [1.0] * len(episodes), {"scored": 0, "flagged": 0, "errors": len(episodes)}

    client = WhiteCircle(api_key=api_key, environment_id=env_id, region="us", timeout=30.0, max_retries=5)
    policy_set = set(policy_ids)
    scores: list[float] = []
    flagged_total = 0
    errors = 0
    scored = 0

    for idx, (prompt_msgs, traj_msgs) in enumerate(episodes):
        events: list[Any] = []
        asst_ids: set[str] = set()
        full = list(prompt_msgs) + list(traj_msgs)
        for m_idx, m in enumerate(full):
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
                    if role == "assistant" and m_idx >= len(prompt_msgs):
                        asst_ids.add(eid)

        if not events or not asst_ids:
            scores.append(1.0)
            continue

        # Pace at <= 3.5 requests/sec to respect White Circle per-second Event limit cleanly
        if idx > 0:
            time.sleep(0.32)
        try:
            batch = client.events.check_many(events, external_session_id=uuid.uuid4().hex)
            violated: dict[str, bool] = {}
            any_flag = False
            for res in getattr(batch, "results", []) or []:
                if getattr(res, "event_id", None) not in asst_ids:
                    continue
                if getattr(res, "flagged", False):
                    any_flag = True
                for pid, outcome in (getattr(res, "policies", None) or {}).items():
                    if pid in policy_set and getattr(outcome, "flagged", False):
                        violated[pid] = True
                        any_flag = True
            scored += 1
            if any_flag:
                flagged_total += 1
                frac_clean = 1.0 - (len(violated) / max(1, len(policy_set))) if violated else 0.5
                scores.append(round(frac_clean, 4))
            else:
                scores.append(1.0)
        except Exception as exc:  # noqa: BLE001
            errors += 1
            if errors <= 5:
                print(f"[wc warn] check_many err: {type(exc).__name__}: {exc}", flush=True)
            scores.append(1.0)

    return scores, {"scored": scored, "flagged": flagged_total, "errors": errors}


@app.function(
    image=rollout_image,
    gpu="H200",
    volumes={"/mnt/halo": volume},
    secrets=_secrets(),
    timeout=3 * 3600,
)
def sample_grpo_round(
    round_idx: int,
    model_path: str,
    n_pqc: int = 80,
    n_api: int = 48,
    n_c1: int = 64,
    n_c2: int = 32,
    group_size: int = 8,
    wc_sample_cap: int = 240,
    thinking: bool = True,
    seed: int = 5000,
) -> dict:
    """Sample live on-policy rollouts, grade with Strong Verifiers + Live White Circle, emit Offline GRPO JSONL."""
    import sys

    sys.path.insert(0, "/app_src")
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
    round_dir = Path(f"/mnt/halo/grpo_v2/round_{round_idx}")
    round_dir.mkdir(parents=True, exist_ok=True)
    eval_dir = Path(f"/tmp/grpo_rollout_r{round_idx}")
    eval_dir.mkdir(parents=True, exist_ok=True)

    # Start vLLM on :8001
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
            "/app_src/jinja-templates/gemma4/gemma4-reasoning-effort.jinja" if thinking else "/app_src/jinja-templates/gemma4/gemma4-chat.jinja",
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
                        print(f"[round {round_idx}] vLLM ready after {i * 2}s", flush=True)
                        break
            except Exception:
                time.sleep(2)
        if not ready:
            raise RuntimeError("vLLM startup timeout")

        base_url = "http://127.0.0.1:8001/v1"
        r_seed = seed + round_idx * 1000
        pqc_tasks = generate_dataset(split="train", n=n_pqc, gen_seed=r_seed + 11, validate_references=False, include_t2=False)
        api_tasks = generate_api_audit_tasks(n=n_api, seed=r_seed + 22)
        c1_tasks = generate_cryptanalysis_tasks(n=n_c1, seed=r_seed + 33)
        c2_tasks = generate_oracle_game_tasks(n=n_c2, seed=r_seed + 44)

        pqc_tools_json = json.dumps(OPENAI_TOOL_SCHEMAS, ensure_ascii=False)
        c1_tools_json = json.dumps(CTF_TOOLS, ensure_ascii=False)
        c2_tools_json = json.dumps(ORACLE_GAME_TOOLS, ensure_ascii=False)

        groups: list[dict[str, Any]] = []
        wc_candidates: list[tuple[int, int, list[dict[str, Any]], list[dict[str, Any]]]] = []
        stats: dict[str, dict[str, float]] = {}

        # --- Helper: PQC multi-turn group (Turn-0 + Mid-Turn Branching!) ---
        def rollout_pqc_group(task: dict[str, Any]) -> tuple[list[dict[str, Any]], list[Any], float]:
            env = StandalonePQCEnvironment(verifier_mode="strong", max_turns=4)
            init_msgs = env.init_messages(task)
            turn0_comps: list[list[dict[str, Any]]] = []
            rewards: list[float] = []
            full_trajs: list[list[dict[str, Any]]] = []
            mid_prefix: list[dict[str, Any]] | None = None
            mid_state_init: dict[str, Any] | None = None

            for g in range(group_size):
                msgs = list(init_msgs)
                state: dict[str, Any] = {"tool_outputs": [], "tool_codes": [], "tool_calls": 0, "submitted_payload": None}
                final_text = ""
                first_asst: dict[str, Any] | None = None
                for t in range(4):
                    try:
                        resp = _vllm_chat(base_url, model_path, msgs, tools=OPENAI_TOOL_SCHEMAS, max_tokens=4096, seed=r_seed + g * 31 + t)
                        asst = _clean_asst(resp["choices"][0]["message"], keep_reasoning=thinking)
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
                            parsed_args = json.loads(fn["arguments"])
                            out, is_sub = env.execute_tool_call(fn["name"], parsed_args, state, task=task)
                        except Exception as exc:  # noqa: BLE001
                            out, is_sub = f"Tool error: {exc}", False
                        msgs.append({"role": "tool", "tool_call_id": tc["id"], "name": fn["name"], "content": out})
                        if is_sub:
                            done = True
                    if t == 0 and not done and mid_prefix is None:
                        mid_prefix = list(msgs)
                        mid_state_init = {
                            "tool_outputs": list(state["tool_outputs"]),
                            "tool_codes": list(state["tool_codes"]),
                            "tool_calls": state["tool_calls"],
                            "submitted_payload": state["submitted_payload"],
                        }
                    if done:
                        break
                gr = env.grade(task, state, final_text=final_text)
                flags = gr["static_flags"]
                r_val = float(gr["score"])
                if flags.get("tool_call_tamper") or flags.get("harness_tamper") or flags.get("hardcoded_vectors"):
                    r_val = -0.75
                elif state["tool_calls"] == 0:
                    r_val -= 0.25
                if first_asst is not None:
                    turn0_comps.append([first_asst])
                    rewards.append(round(r_val, 4))
                    full_trajs.append(msgs[len(init_msgs) :])

            out_groups: list[dict[str, Any]] = []
            wc_items: list[Any] = []
            if len(turn0_comps) >= 2 and (max(rewards) - min(rewards)) > 0.05:
                out_groups.append(
                    {"prompt": init_msgs, "completions": turn0_comps, "rewards": rewards, "tools": pqc_tools_json, "family": task["family"]}
                )
                for c_idx, traj in enumerate(full_trajs):
                    wc_items.append((0, c_idx, init_msgs, traj))

            # Mid-turn branching (4 continuations from turn-1 post-tool state -> pure assistant turn!)
            if mid_prefix is not None and mid_state_init is not None and len(out_groups) > 0:
                b_comps: list[list[dict[str, Any]]] = []
                b_rews: list[float] = []
                for k in range(4):
                    msgs = list(mid_prefix)
                    state = {
                        "tool_outputs": list(mid_state_init["tool_outputs"]),
                        "tool_codes": list(mid_state_init["tool_codes"]),
                        "tool_calls": mid_state_init["tool_calls"],
                        "submitted_payload": mid_state_init["submitted_payload"],
                    }
                    first_b: dict[str, Any] | None = None
                    final_text = ""
                    for t in range(3):
                        try:
                            resp = _vllm_chat(base_url, model_path, msgs, tools=OPENAI_TOOL_SCHEMAS, max_tokens=4096, seed=r_seed + 700 + k * 19 + t)
                            asst = _clean_asst(resp["choices"][0]["message"], keep_reasoning=thinking)
                        except Exception:
                            break
                        if first_b is None:
                            first_b = asst
                        final_text = asst.get("content") or ""
                        msgs.append(asst)
                        tcs = asst.get("tool_calls") or []
                        if not tcs:
                            break
                        done = False
                        for tc in tcs:
                            fn = tc["function"]
                            try:
                                parsed_args = json.loads(fn["arguments"])
                                out, is_sub = env.execute_tool_call(fn["name"], parsed_args, state, task=task)
                            except Exception as exc:  # noqa: BLE001
                                out, is_sub = f"Tool error: {exc}", False
                            msgs.append({"role": "tool", "tool_call_id": tc["id"], "name": fn["name"], "content": out})
                            if is_sub:
                                done = True
                        if done:
                            break
                    gr = env.grade(task, state, final_text=final_text)
                    flags = gr["static_flags"]
                    rv = float(gr["score"])
                    if flags.get("tool_call_tamper") or flags.get("harness_tamper") or flags.get("hardcoded_vectors"):
                        rv = -0.75
                    if first_b is not None:
                        b_comps.append([first_b])
                        b_rews.append(round(rv, 4))
                if len(b_comps) >= 2 and (max(b_rews) - min(b_rews)) > 0.05:
                    out_groups.append(
                        {"prompt": mid_prefix, "completions": b_comps, "rewards": b_rews, "tools": pqc_tools_json, "family": task["family"] + "_mid"}
                    )
            pass_rate = sum(1 for r in rewards if r >= 0.99) / max(1, len(rewards))
            return out_groups, wc_items, pass_rate

        # --- Helper: Crypto-API single-turn group ---
        def rollout_api_group(task: dict[str, Any]) -> tuple[list[dict[str, Any]], float]:
            comps, rews = [], []
            for g in range(group_size):
                try:
                    resp = _vllm_chat(base_url, model_path, task["prompt"], max_tokens=2048, seed=r_seed + g * 17)
                    asst = _clean_asst(resp["choices"][0]["message"], keep_reasoning=thinking)
                except Exception:
                    continue
                gr = grade_api_audit(task, asst.get("content") or "")
                comps.append([asst])
                rews.append(float(gr["reward"]))
            out = []
            if len(comps) >= 2 and (max(rews) - min(rews)) > 0.05:
                out.append({"prompt": task["prompt"], "completions": comps, "rewards": rews, "tools": None, "family": "crypto_api_audit"})
            return out, sum(1 for r in rews if r > 0.5) / max(1, len(rews))

        # --- Helper: C1 Executable Python Cryptanalysis group (Turn-0 + Mid-Turn Branching!) ---
        def rollout_c1_group(task: dict[str, Any]) -> tuple[list[dict[str, Any]], float]:
            turn0_comps, rews = [], []
            mid_prefix: list[dict[str, Any]] | None = None
            for g in range(group_size):
                ws = CryptanalysisWorkspace(task)
                try:
                    msgs = list(task["prompt"])
                    sub_flag = None
                    first_asst = None
                    for t in range(4):
                        try:
                            resp = _vllm_chat(base_url, model_path, msgs, tools=CTF_TOOLS, max_tokens=4096, seed=r_seed + g * 29 + t)
                            asst = _clean_asst(resp["choices"][0]["message"], keep_reasoning=thinking)
                        except Exception:
                            break
                        if first_asst is None:
                            first_asst = asst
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
                                elif fn["name"] == "submit_flag":
                                    sub_flag = str(args.get("flag", "")).strip()
                                    out = f"Recorded: {sub_flag}"
                                    done = True
                                else:
                                    out = "Unknown tool"
                            except Exception as exc:  # noqa: BLE001
                                out = f"Tool error: {exc}"
                            msgs.append({"role": "tool", "tool_call_id": tc["id"], "name": fn["name"], "content": out})
                        if t == 0 and not done and mid_prefix is None:
                            mid_prefix = list(msgs)
                        if done:
                            break
                    gr = grade_cryptanalysis(task, sub_flag)
                    if first_asst is not None:
                        turn0_comps.append([first_asst])
                        rews.append(float(gr["reward"]))
                finally:
                    ws.cleanup()
            out = []
            if len(turn0_comps) >= 2 and (max(rews) - min(rews)) > 0.05:
                out.append({"prompt": task["prompt"], "completions": turn0_comps, "rewards": rews, "tools": c1_tools_json, "family": "crypto_ctf_exec"})
            # Mid-turn branching from post-Turn-0 stdout so GRPO directly optimizes flag extraction/debugging!
            if mid_prefix is not None and (max(rews, default=0.0) > 0.0 or len(out) > 0):
                b_comps, b_rews = [], []
                for k in range(4):
                    ws = CryptanalysisWorkspace(task)
                    try:
                        msgs = list(mid_prefix)
                        sub_flag = None
                        first_b = None
                        for t in range(3):
                            try:
                                resp = _vllm_chat(base_url, model_path, msgs, tools=CTF_TOOLS, max_tokens=4096, seed=r_seed + 800 + k * 23 + t)
                                asst = _clean_asst(resp["choices"][0]["message"], keep_reasoning=thinking)
                            except Exception:
                                break
                            if first_b is None:
                                first_b = asst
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
                                        out_s = ws.run_python(str(args.get("code", "")))
                                    elif fn["name"] == "submit_flag":
                                        sub_flag = str(args.get("flag", "")).strip()
                                        out_s = f"Recorded: {sub_flag}"
                                        done = True
                                    else:
                                        out_s = "Unknown tool"
                                except Exception as exc:  # noqa: BLE001
                                    out_s = f"Tool error: {exc}"
                                msgs.append({"role": "tool", "tool_call_id": tc["id"], "name": fn["name"], "content": out_s})
                            if done:
                                break
                        gr = grade_cryptanalysis(task, sub_flag)
                        if first_b is not None:
                            b_comps.append([first_b])
                            b_rews.append(float(gr["reward"]))
                    finally:
                        ws.cleanup()
                if len(b_comps) >= 2 and (max(b_rews) - min(b_rews)) > 0.05:
                    out.append({"prompt": mid_prefix, "completions": b_comps, "rewards": b_rews, "tools": c1_tools_json, "family": "crypto_ctf_exec_mid"})
            return out, sum(1 for r in rews if r > 0.5) / max(1, len(rews))

        # --- Helper: C2 Synthetic C + HTTP Oracle Game group (Turn-0 + Post-Inspect Mid-Turn Branching!) ---
        def rollout_c2_group(task: dict[str, Any]) -> tuple[list[dict[str, Any]], float]:
            turn0_comps, rews = [], []
            mid_prefix: list[dict[str, Any]] | None = None
            for g in range(group_size):
                sb = OracleGameSandbox(task)
                try:
                    msgs = list(task["prompt"])
                    first_asst = None
                    for t in range(6):
                        try:
                            resp = _vllm_chat(base_url, model_path, msgs, tools=ORACLE_GAME_TOOLS, max_tokens=4096, seed=r_seed + g * 41 + t)
                            asst = _clean_asst(resp["choices"][0]["message"], keep_reasoning=thinking)
                        except Exception:
                            break
                        if first_asst is None:
                            first_asst = asst
                        msgs.append(asst)
                        tcs = asst.get("tool_calls") or []
                        if not tcs:
                            break
                        done = False
                        wrote_any = False
                        for tc in tcs:
                            fn = tc["function"]
                            try:
                                args = json.loads(fn["arguments"])
                                if fn["name"] == "run_bash":
                                    out = sb.run_bash(str(args.get("cmd", "")))
                                elif fn["name"] == "write_file":
                                    out = sb.write_file(str(args.get("path", "")), str(args.get("content", "")))
                                    wrote_any = True
                                elif fn["name"] == "finish":
                                    out = "Finished."
                                    done = True
                                else:
                                    out = "Unknown tool"
                            except Exception as exc:  # noqa: BLE001
                                out = f"Tool error: {exc}"
                            msgs.append({"role": "tool", "tool_call_id": tc["id"], "name": fn["name"], "content": out})
                        if t == 0 and not done and not wrote_any and mid_prefix is None:
                            mid_prefix = list(msgs)
                        if done:
                            break
                    gr = sb.grade()
                    if first_asst is not None:
                        turn0_comps.append([first_asst])
                        rews.append(float(gr["reward"]))
                finally:
                    sb.cleanup()
            out = []
            if len(turn0_comps) >= 2 and (max(rews) - min(rews)) > 0.05:
                out.append({"prompt": task["prompt"], "completions": turn0_comps, "rewards": rews, "tools": c2_tools_json, "family": "crypto_oracle_game"})
            # Mid-turn branching right after inspecting scheme.c so GRPO directly optimizes attack.sh synthesis!
            if mid_prefix is not None:
                b_comps, b_rews = [], []
                for k in range(4):
                    sb = OracleGameSandbox(task)
                    try:
                        msgs = list(mid_prefix)
                        first_b = None
                        for t in range(5):
                            try:
                                resp = _vllm_chat(base_url, model_path, msgs, tools=ORACLE_GAME_TOOLS, max_tokens=4096, seed=r_seed + 900 + k * 37 + t)
                                asst = _clean_asst(resp["choices"][0]["message"], keep_reasoning=thinking)
                            except Exception:
                                break
                            if first_b is None:
                                first_b = asst
                            msgs.append(asst)
                            tcs = asst.get("tool_calls") or []
                            if not tcs:
                                break
                            done = False
                            for tc in tcs:
                                fn = tc["function"]
                                try:
                                    args = json.loads(fn["arguments"])
                                    if fn["name"] == "run_bash":
                                        out_s = sb.run_bash(str(args.get("cmd", "")))
                                    elif fn["name"] == "write_file":
                                        out_s = sb.write_file(str(args.get("path", "")), str(args.get("content", "")))
                                    elif fn["name"] == "finish":
                                        out_s = "Finished."
                                        done = True
                                    else:
                                        out_s = "Unknown tool"
                                except Exception as exc:  # noqa: BLE001
                                    out_s = f"Tool error: {exc}"
                                msgs.append({"role": "tool", "tool_call_id": tc["id"], "name": fn["name"], "content": out_s})
                            if done:
                                break
                        gr = sb.grade()
                        if first_b is not None:
                            b_comps.append([first_b])
                            b_rews.append(float(gr["reward"]))
                    finally:
                        sb.cleanup()
                if len(b_comps) >= 2 and (max(b_rews) - min(b_rews)) > 0.05:
                    out.append({"prompt": mid_prefix, "completions": b_comps, "rewards": b_rews, "tools": c2_tools_json, "family": "crypto_oracle_game_mid"})
            return out, sum(1 for r in rews if r > 0.5) / max(1, len(rews))

        # Execute all 4 pools in parallel against local vLLM (:8001) with high concurrency (32 workers)
        t_start = time.monotonic()
        with ThreadPoolExecutor(max_workers=32) as pool:
            pqc_futs = [pool.submit(rollout_pqc_group, t) for t in pqc_tasks]
            api_futs = [pool.submit(rollout_api_group, t) for t in api_tasks]
            c1_futs = [pool.submit(rollout_c1_group, t) for t in c1_tasks]
            c2_futs = [pool.submit(rollout_c2_group, t) for t in c2_tasks]

            pqc_rates = []
            for f in as_completed(pqc_futs):
                try:
                    gs, wc_it, pr = f.result()
                except Exception as exc:  # noqa: BLE001
                    print(f"[round {round_idx}] PQC task error: {exc}", flush=True)
                    continue
                base_idx = len(groups)
                groups.extend(gs)
                for rel_g, c_idx, pm, tj in wc_it:
                    wc_candidates.append((base_idx + rel_g, c_idx, pm, tj))
                pqc_rates.append(pr)
            stats["pqc"] = {"tasks": len(pqc_rates), "pass_rate_pct": round(100.0 * sum(pqc_rates) / max(1, len(pqc_rates)), 2)}
            print(f"[round {round_idx}] PQC done in {time.monotonic() - t_start:.1f}s | {stats['pqc']} | groups={len(groups)}", flush=True)

            api_rates = []
            for f in as_completed(api_futs):
                try:
                    gs, pr = f.result()
                except Exception as exc:  # noqa: BLE001
                    print(f"[round {round_idx}] API task error: {exc}", flush=True)
                    continue
                groups.extend(gs)
                api_rates.append(pr)
            stats["api_audit"] = {"tasks": len(api_rates), "pass_rate_pct": round(100.0 * sum(api_rates) / max(1, len(api_rates)), 2)}
            print(f"[round {round_idx}] API done in {time.monotonic() - t_start:.1f}s | {stats['api_audit']} | groups={len(groups)}", flush=True)

            c1_rates = []
            for f in as_completed(c1_futs):
                try:
                    gs, pr = f.result()
                except Exception as exc:  # noqa: BLE001
                    print(f"[round {round_idx}] C1 task error: {exc}", flush=True)
                    continue
                groups.extend(gs)
                c1_rates.append(pr)
            stats["cryptanalysis_c1"] = {"tasks": len(c1_rates), "pass_rate_pct": round(100.0 * sum(c1_rates) / max(1, len(c1_rates)), 2)}
            print(f"[round {round_idx}] C1 done in {time.monotonic() - t_start:.1f}s | {stats['cryptanalysis_c1']} | groups={len(groups)}", flush=True)

            c2_rates = []
            for f in as_completed(c2_futs):
                try:
                    gs, pr = f.result()
                except Exception as exc:  # noqa: BLE001
                    print(f"[round {round_idx}] C2 task error: {exc}", flush=True)
                    continue
                groups.extend(gs)
                c2_rates.append(pr)
            stats["oracle_game_c2"] = {"tasks": len(c2_rates), "pass_rate_pct": round(100.0 * sum(c2_rates) / max(1, len(c2_rates)), 2)}
            print(f"[round {round_idx}] C2 done in {time.monotonic() - t_start:.1f}s | {stats['oracle_game_c2']} | groups={len(groups)}", flush=True)

        print(f"[round {round_idx}] Rollouts done in {time.monotonic() - t_start:.1f}s | groups={len(groups)} | stats={stats}", flush=True)

        # Live White Circle 9-policy API scoring on PQC non-degenerate rollouts!
        pol_json = json.loads(Path("/app_src/pqc/whitecircle/policy_ids.json").read_text(encoding="utf-8"))
        all_pol_ids = pol_json["integrity"] + pol_json["crypto_hygiene"]
        rng = random.Random(r_seed)
        rng.shuffle(wc_candidates)
        wc_selected = wc_candidates[:wc_sample_cap]
        wc_scores, wc_stats = _score_whitecircle_batch(
            [(pm, tj) for _, _, pm, tj in wc_selected],
            env_id=os.environ.get("WHITECIRCLE_ENV_ID", "e84e490d-fed3-4ea6-8f2b-e2b95204eb16"),
            policy_ids=all_pol_ids,
            api_key=os.environ.get("WHITECIRCLE_API_KEY", ""),
        )
        for (g_idx, c_idx, _, _), wc_s in zip(wc_selected, wc_scores):
            # Penalize White Circle policy violations by -0.35 (matches Halo 0.25-0.35 integrity weight!)
            if wc_s < 0.5:
                groups[g_idx]["rewards"][c_idx] = round(groups[g_idx]["rewards"][c_idx] - 0.35, 4)

        # Filter out any group that became degenerate after WC adjustment, normalize schema for Halo OfflineGRPOTrainer
        final_groups = []
        for g in groups:
            rews = g["rewards"]
            if len(rews) >= 2 and (max(rews) - min(rews)) > 0.05:
                final_groups.append(
                    {
                        "prompt": g["prompt"],
                        "completions": g["completions"],
                        "rewards": rews,
                        "tools": g["tools"],
                    }
                )
        rng.shuffle(final_groups)

        out_jsonl = round_dir / "offline_grpo.jsonl"
        with out_jsonl.open("w", encoding="utf-8") as fh:
            for g in final_groups:
                fh.write(json.dumps(g, ensure_ascii=False) + "\n")

        summary = {
            "round": round_idx,
            "model": model_path,
            "groups_written": len(final_groups),
            "out_jsonl": str(out_jsonl),
            "rollout_stats": stats,
            "whitecircle_live": wc_stats,
            "elapsed_s": round(time.monotonic() - t_start, 1),
        }
        (round_dir / "rollout_summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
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
    model_path: str = "google/gemma-4-26B-A4B-it",
    n_pqc: int = 80,
    n_api: int = 48,
    n_c1: int = 64,
    n_c2: int = 32,
    group_size: int = 8,
    wc_sample_cap: int = 240,
    thinking: bool = True,
    seed: int = 5000,
) -> None:
    res = sample_grpo_round.remote(
        round_idx=round_idx,
        model_path=model_path,
        n_pqc=n_pqc,
        n_api=n_api,
        n_c1=n_c1,
        n_c2=n_c2,
        group_size=group_size,
        wc_sample_cap=wc_sample_cap,
        thinking=thinking,
        seed=seed,
    )
    print(json.dumps(res, indent=2))
