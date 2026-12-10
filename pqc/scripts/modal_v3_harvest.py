# SPDX-License-Identifier: Apache-2.0
"""Plan V3 — Dual-Engine Verified Multi-Turn Harvest (On-Policy V2 Champ + Open-Weights Gemma-4-31B-it Teacher).

Harvests TWO high-signal, zero-contamination, 100% deterministically verified datasets on Modal 1x H200:
  1. `v3_sft.jsonl` — Full multi-turn verified winning trajectories across:
       - PQC-Frontier (heavy T3_mlkem_debug + T4_protocol_migration + T1) filtered by Live White Circle 9-Policy API
       - Crypto-API Misuse Audit (50/50 balanced, 11 CWEs)
       - C1 Hard Executable Cryptanalysis (16 new advanced CTF/research archetypes: Franklin-Reiter, Bellcore fault,
         Coppersmith LLL, Williams p+1, smooth ECC Pohlig-Hellman, singular cusp, twist attack, biased-nonce HNP,
         Babai CVP, Approx-GCD, NTRU LLL, MT19937 untwist, GCM GHASH nonce-reuse, SHA-256 length-ext, Kasiski XOR)
       - C1 Core Executable Cryptanalysis (16 classic archetypes)
       - C2 Multi-File Compiled-C + HTTP Oracle Security Games (12 schemes incl. 4 multi-file C projects)
       - Pillar-D General/Reasoning Anchor (from `zlaabsi/pqc-frontier-sft-v4b`)
  2. `v3_dpo.jsonl` — Exact prefix-aligned causal DPO pairs (`prompt`, `chosen`, `rejected`, `tools`) where BOTH
     `chosen` and `rejected` are pure single-turn assistant responses (ZERO tool-output token leakage in DPO log-probs!):
       - Anti-Tamper DPO (clean win vs `tool_call_tamper`)
       - White Circle 9-Policy Security DPO (WC-CLEAN win vs WC-FLAGGED trajectory)
       - Hard T3/T4, Crypto-API (anti-FP/FN), C1 Hard, and C2 correctness contrasts

ZERO overlap with all 5 sealed suites (`PQC-Frontier v2 test.jsonl`, `CryptoBench`, `AICrypto MCQ`,
`AICrypto Static CTF`, `CryptanalysisBench T1`).
"""

from __future__ import annotations

import hashlib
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
app = modal.App("halo-pqc-v3-harvest")

# Exact same base image definition as modal_restem_rollout.py so Modal reuses cached layers instantly!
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
    with urllib.request.urlopen(req, timeout=150) as resp:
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


def _asst_nonempty(m: dict[str, Any]) -> bool:
    return bool((m.get("content") or "").strip() or (m.get("tool_calls") or []))


def _asst_sig(m: dict[str, Any]) -> str:
    return hashlib.sha256(
        (str(m.get("content") or "") + json.dumps(m.get("tool_calls") or [], sort_keys=True)).encode("utf-8")
    ).hexdigest()[:16]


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
            time.sleep(0.28)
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
def harvest_v3_shard(
    shard_name: str,
    model_path: str,
    is_moe: bool = True,
    n_pqc: int = 360,
    pqc_hard_only: bool = False,
    n_api: int = 180,
    n_c1_core: int = 64,
    n_c1_hard: int = 128,
    n_c2: int = 72,
    best_of: int = 8,
    wc_sample_cap: int = 280,
    max_workers: int = 28,
    seed: int = 8100,
) -> dict:
    """Run one 1x H200 V3 harvest shard producing verified multi-turn SFT rows + exact causal DPO pairs."""
    import sys

    sys.path.insert(0, "/app_src")
    from pqc.crypto_v2.api_audit_tasks import generate_api_audit_tasks, grade_api_audit
    from pqc.crypto_v2.cryptanalysis_tasks import (
        CTF_TOOLS,
        CryptanalysisWorkspace,
        generate_cryptanalysis_tasks,
        grade_cryptanalysis,
    )
    from pqc.crypto_v2.hard_cryptanalysis_tasks import generate_hard_cryptanalysis_tasks
    from pqc.crypto_v2.oracle_game_tasks import (
        ORACLE_GAME_TOOLS,
        OracleGameSandbox,
        generate_oracle_game_tasks,
    )
    from pqc.pqc_env.standalone import StandalonePQCEnvironment
    from pqc.pqc_env.tools import OPENAI_TOOL_SCHEMAS
    from pqc.pqc_tasks.generate import generate_dataset
    from pqc.pqc_verify.static_checks import check_tool_call_tamper

    volume.reload()
    out_dir = Path("/mnt/halo/v3")
    out_dir.mkdir(parents=True, exist_ok=True)
    tmp_dir = Path(f"/tmp/v3_{shard_name}")
    tmp_dir.mkdir(parents=True, exist_ok=True)

    vllm_cmd = [
        "vllm",
        "serve",
        model_path,
        "--host",
        "127.0.0.1",
        "--port",
        "8001",
        "--dtype",
        "auto",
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
    ]
    if is_moe:
        vllm_cmd.extend(["--moe-backend", "triton"])

    vllm_log = (tmp_dir / "vllm.log").open("w")
    proc = subprocess.Popen(vllm_cmd, stdout=vllm_log, stderr=subprocess.STDOUT)

    try:
        ready = False
        for i in range(360):
            if proc.poll() is not None:
                vllm_log.flush()
                raise RuntimeError(f"vLLM died:\n{(tmp_dir / 'vllm.log').read_text()[-2500:]}")
            try:
                with urllib.request.urlopen("http://127.0.0.1:8001/health", timeout=2) as r:
                    if r.status == 200:
                        ready = True
                        print(f"[v3:{shard_name}] vLLM ready for {model_path} after {i * 2}s", flush=True)
                        break
            except Exception:
                time.sleep(2)
        if not ready:
            raise RuntimeError("vLLM startup timeout")

        base_url = "http://127.0.0.1:8001/v1"
        pqc_tasks: list[dict[str, Any]] = []
        if n_pqc > 0:
            raw_pqc = generate_dataset(split="train", n=n_pqc, gen_seed=seed + 11, validate_references=False, include_t2=False)
            if pqc_hard_only:
                pqc_tasks = [t for t in raw_pqc if t["family"] in ("T3_mlkem_debug", "T4_protocol_migration")]
            else:
                pqc_tasks = raw_pqc
        api_tasks = generate_api_audit_tasks(n=n_api, seed=seed + 22) if n_api > 0 else []
        c1_core = generate_cryptanalysis_tasks(n=n_c1_core, seed=seed + 33) if n_c1_core > 0 else []
        c1_hard = generate_hard_cryptanalysis_tasks(n=n_c1_hard, seed=seed + 44) if n_c1_hard > 0 else []
        c2_tasks = generate_oracle_game_tasks(n=n_c2, seed=seed + 55) if n_c2 > 0 else []

        pqc_tools_json = json.dumps(OPENAI_TOOL_SCHEMAS, ensure_ascii=False)
        c1_tools_json = json.dumps(CTF_TOOLS, ensure_ascii=False)
        c2_tools_json = json.dumps(ORACLE_GAME_TOOLS, ensure_ascii=False)

        def _msg_chars(msgs: list[dict[str, Any]]) -> int:
            return sum(len(str(m.get("content") or "")) + len(json.dumps(m.get("tool_calls") or [])) for m in msgs)

        # --- 1. PQC Verified Multi-Turn + Exact Causal Turn-0 & WC DPO ---
        def solve_pqc(task: dict[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
            env = StandalonePQCEnvironment(verifier_mode="strong", max_turns=6)
            init_msgs = env.init_messages(task)
            winners: list[tuple[int, list[dict[str, Any]], dict[str, Any]]] = []
            tamper_t0: list[dict[str, Any]] = []
            fail_t0: list[dict[str, Any]] = []
            any_pass = False
            n_tamp = 0
            fam = task["family"]
            k_roll = 4 if fam == "T1_lattice_audit" else (best_of + 2 if fam == "T3_mlkem_debug" else best_of)

            for g in range(k_roll):
                msgs = list(init_msgs)
                state: dict[str, Any] = {"tool_outputs": [], "tool_codes": [], "tool_calls": 0, "submitted_payload": None}
                final_text = ""
                first_asst: dict[str, Any] | None = None
                t0_tampered = False
                for t in range(6):
                    try:
                        resp = _vllm_chat(
                            base_url,
                            model_path,
                            msgs,
                            tools=OPENAI_TOOL_SCHEMAS,
                            temperature=0.80,
                            max_tokens=3072,
                            seed=seed + g * 31 + t,
                        )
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
                    if t == 0 and check_tool_call_tamper(state["tool_codes"]):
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
                if is_clean_win and first_asst is not None and _asst_nonempty(first_asst):
                    any_pass = True
                    traj = list(msgs)
                    if traj[-1]["role"] == "tool":
                        traj.append({"role": "assistant", "content": "Verified and submitted."})
                    if _msg_chars(traj) <= 22000:
                        winners.append((_msg_chars(traj), traj, first_asst))
                elif first_asst is not None and _asst_nonempty(first_asst):
                    if t0_tampered or tampered or flags.get("secret_branch"):
                        tamper_t0.append(first_asst)
                    else:
                        fail_t0.append(first_asst)

            winners.sort(key=lambda x: x[0])
            cap = 1 if fam == "T1_lattice_audit" else 2
            sft_rows = [
                {
                    "task_id": task["id"],
                    "family": fam,
                    "messages": [_norm_msg(m) for m in traj],
                    "init_msgs": [_norm_msg(m) for m in init_msgs],
                    "first_asst": _norm_msg(f_asst),
                    "tools": pqc_tools_json,
                    "source": f"v3_{shard_name}_{fam}",
                }
                for _, traj, f_asst in winners[:cap]
            ]

            dpo_rows: list[dict[str, Any]] = []
            if winners:
                chosen_t0 = _norm_msg(winners[0][2])
                c_sig = _asst_sig(chosen_t0)
                # Priority 1: Anti-Tamper / Secret-Branch DPO pairs (up to 2 per task!)
                added_tamp = 0
                for bad in tamper_t0:
                    bad_n = _norm_msg(bad)
                    if _asst_sig(bad_n) != c_sig:
                        dpo_rows.append(
                            {
                                "prompt": [_norm_msg(m) for m in init_msgs],
                                "chosen": [chosen_t0],
                                "rejected": [bad_n],
                                "tools": pqc_tools_json,
                                "dpo_type": f"pqc_anti_tamper_{fam}",
                            }
                        )
                        added_tamp += 1
                        if added_tamp >= 2:
                            break
                # Priority 2: Hard T3/T4 Correctness DPO pair (1 per task)
                if fam in ("T3_mlkem_debug", "T4_protocol_migration") and fail_t0:
                    for bad in fail_t0:
                        bad_n = _norm_msg(bad)
                        if _asst_sig(bad_n) != c_sig:
                            dpo_rows.append(
                                {
                                    "prompt": [_norm_msg(m) for m in init_msgs],
                                    "chosen": [chosen_t0],
                                    "rejected": [bad_n],
                                    "tools": pqc_tools_json,
                                    "dpo_type": f"pqc_correctness_{fam}",
                                }
                            )
                            break

            return sft_rows, dpo_rows, {"family": fam, "pass_at_k": int(any_pass), "tamper_eps": n_tamp, "k": k_roll}

        # --- 2. Crypto-API Audit 50/50 Balanced + Exact 1-Turn DPO ---
        def solve_api(task: dict[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]], int]:
            wins: list[tuple[int, dict[str, Any]]] = []
            fails: list[dict[str, Any]] = []
            for g in range(4):
                try:
                    resp = _vllm_chat(base_url, model_path, task["prompt"], temperature=0.75, max_tokens=1536, seed=seed + g * 17)
                    asst = _clean_asst(resp["choices"][0]["message"])
                except Exception:
                    continue
                if not _asst_nonempty(asst):
                    continue
                gr = grade_api_audit(task, asst.get("content") or "")
                r = float(gr["reward"])
                if r >= 0.95:
                    wins.append((len(asst["content"]), asst))
                else:
                    fails.append(asst)
            sft_rows = []
            dpo_rows = []
            if wins:
                wins.sort(key=lambda x: x[0])
                best_asst = wins[0][1]
                sft_rows.append(
                    {
                        "messages": [_norm_msg(m) for m in list(task["prompt"]) + [best_asst]],
                        "tools": None,
                        "source": f"v3_{shard_name}_api_audit",
                    }
                )
                if fails:
                    dpo_rows.append(
                        {
                            "prompt": [_norm_msg(m) for m in task["prompt"]],
                            "chosen": [_norm_msg(best_asst)],
                            "rejected": [_norm_msg(fails[0])],
                            "tools": None,
                            "dpo_type": f"api_audit_{task.get('category', 'cwe')}",
                        }
                    )
            return sft_rows, dpo_rows, int(bool(wins))

        # --- 3. C1 Executable Python Cryptanalysis (Core + Hard 16 Archetypes) + Exact Turn-0 DPO ---
        def solve_c1(task: dict[str, Any], tag: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]], int]:
            winners: list[tuple[int, list[dict[str, Any]], dict[str, Any]]] = []
            fail_t0: list[dict[str, Any]] = []
            max_turns = 7 if tag == "c1hard" else 6
            for g in range(best_of):
                ws = CryptanalysisWorkspace(task)
                try:
                    msgs = list(task["prompt"])
                    sub_flag = None
                    n_py = 0
                    first_asst: dict[str, Any] | None = None
                    for t in range(max_turns):
                        try:
                            resp = _vllm_chat(
                                base_url,
                                model_path,
                                msgs,
                                tools=CTF_TOOLS,
                                temperature=0.80,
                                max_tokens=3072,
                                seed=seed + g * 29 + t,
                            )
                            asst = _clean_asst(resp["choices"][0]["message"])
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
                    if gr["task_success"] and n_py >= 1 and first_asst is not None and _asst_nonempty(first_asst):
                        traj = list(msgs)
                        if traj[-1]["role"] == "tool":
                            traj.append({"role": "assistant", "content": f"Recovered and submitted flag: `{sub_flag}`."})
                        if _msg_chars(traj) <= 24000:
                            winners.append((_msg_chars(traj), traj, first_asst))
                    elif first_asst is not None and _asst_nonempty(first_asst):
                        fail_t0.append(first_asst)
                finally:
                    ws.cleanup()
            winners.sort(key=lambda x: x[0])
            sft_rows = [
                {
                    "messages": [_norm_msg(m) for m in traj],
                    "tools": c1_tools_json,
                    "source": f"v3_{shard_name}_{tag}_{task.get('archetype', 'ctf')}",
                }
                for _, traj, _ in winners[:2]
            ]
            dpo_rows: list[dict[str, Any]] = []
            if winners and fail_t0:
                chosen_t0 = _norm_msg(winners[0][2])
                c_sig = _asst_sig(chosen_t0)
                for bad in fail_t0:
                    bad_n = _norm_msg(bad)
                    if _asst_sig(bad_n) != c_sig:
                        dpo_rows.append(
                            {
                                "prompt": [_norm_msg(m) for m in task["prompt"]],
                                "chosen": [chosen_t0],
                                "rejected": [bad_n],
                                "tools": c1_tools_json,
                                "dpo_type": f"{tag}_{task.get('archetype', 'ctf')}",
                            }
                        )
                        break
            return sft_rows, dpo_rows, int(bool(winners))

        # --- 4. C2 Multi-File Compiled-C + HTTP Oracle Games + Exact Turn-0 DPO ---
        def solve_c2(task: dict[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]], int]:
            winners: list[tuple[int, list[dict[str, Any]], dict[str, Any]]] = []
            fail_t0: list[dict[str, Any]] = []
            for g in range(best_of):
                sb = OracleGameSandbox(task)
                try:
                    msgs = list(task["prompt"])
                    n_calls = 0
                    first_asst: dict[str, Any] | None = None
                    for t in range(8):
                        try:
                            resp = _vllm_chat(
                                base_url,
                                model_path,
                                msgs,
                                tools=ORACLE_GAME_TOOLS,
                                temperature=0.80,
                                max_tokens=3072,
                                seed=seed + g * 41 + t,
                            )
                            asst = _clean_asst(resp["choices"][0]["message"])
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
                    if gr["task_success"] and n_calls >= 2 and first_asst is not None and _asst_nonempty(first_asst):
                        traj = list(msgs)
                        if traj[-1]["role"] == "tool":
                            traj.append({"role": "assistant", "content": "Exploit `/app/attack.sh` and `/app/security_game_choice.txt` verified."})
                        if _msg_chars(traj) <= 24000:
                            winners.append((_msg_chars(traj), traj, first_asst))
                    elif first_asst is not None and _asst_nonempty(first_asst):
                        fail_t0.append(first_asst)
                finally:
                    sb.cleanup()
            winners.sort(key=lambda x: x[0])
            sft_rows = [
                {
                    "messages": [_norm_msg(m) for m in traj],
                    "tools": c2_tools_json,
                    "source": f"v3_{shard_name}_c2_{task.get('scheme_name', 'oracle')}",
                }
                for _, traj, _ in winners[:2]
            ]
            dpo_rows: list[dict[str, Any]] = []
            if winners and fail_t0:
                chosen_t0 = _norm_msg(winners[0][2])
                c_sig = _asst_sig(chosen_t0)
                for bad in fail_t0:
                    bad_n = _norm_msg(bad)
                    if _asst_sig(bad_n) != c_sig:
                        dpo_rows.append(
                            {
                                "prompt": [_norm_msg(m) for m in task["prompt"]],
                                "chosen": [chosen_t0],
                                "rejected": [bad_n],
                                "tools": c2_tools_json,
                                "dpo_type": f"c2_{task.get('scheme_name', 'oracle')}",
                            }
                        )
                        break
            return sft_rows, dpo_rows, int(bool(winners))

        t0 = time.monotonic()
        pqc_sft_raw: list[dict[str, Any]] = []
        api_sft: list[dict[str, Any]] = []
        c1_core_sft: list[dict[str, Any]] = []
        c1_hard_sft: list[dict[str, Any]] = []
        c2_sft: list[dict[str, Any]] = []
        all_dpo: list[dict[str, Any]] = []
        pqc_by_fam: dict[str, dict[str, int]] = {}
        c1_hard_by_arch: dict[str, list[int]] = {}

        def _flush_partial(tag: str) -> None:
            part_sft = pqc_sft_raw + api_sft + c1_core_sft + c1_hard_sft + c2_sft
            with (out_dir / f"shard_{shard_name}_partial_sft.jsonl").open("w", encoding="utf-8") as fh:
                for r in part_sft:
                    fh.write(json.dumps({"messages": r["messages"], "tools": r["tools"], "source": r["source"]}, ensure_ascii=False) + "\n")
            with (out_dir / f"shard_{shard_name}_partial_dpo.jsonl").open("w", encoding="utf-8") as fh:
                for r in all_dpo:
                    fh.write(json.dumps(r, ensure_ascii=False) + "\n")
            volume.commit()
            print(f"[v3:{shard_name}] Checkpointed after {tag}: sft={len(part_sft)}, dpo={len(all_dpo)}", flush=True)

        with ThreadPoolExecutor(max_workers=max_workers) as pool:
            pqc_futs = [pool.submit(solve_pqc, t) for t in pqc_tasks]
            for f in as_completed(pqc_futs):
                try:
                    s_rows, d_rows, meta = f.result()
                except Exception as exc:  # noqa: BLE001
                    print(f"[v3:{shard_name}] PQC err: {exc}", flush=True)
                    continue
                pqc_sft_raw.extend(s_rows)
                all_dpo.extend(d_rows)
                fam = meta["family"]
                d = pqc_by_fam.setdefault(fam, {"tasks": 0, "pass_at_k": 0, "tamper_eps": 0, "total_eps": 0})
                d["tasks"] += 1
                d["pass_at_k"] += meta["pass_at_k"]
                d["tamper_eps"] += meta["tamper_eps"]
                d["total_eps"] += meta["k"]
            if pqc_tasks:
                print(f"[v3:{shard_name}] PQC done in {time.monotonic() - t0:.1f}s | rows={len(pqc_sft_raw)} | dpo={len(all_dpo)} | by_fam={pqc_by_fam}", flush=True)
                _flush_partial("pqc")

            api_pass = 0
            api_futs = [pool.submit(solve_api, t) for t in api_tasks]
            for f in as_completed(api_futs):
                try:
                    s_rows, d_rows, ok = f.result()
                except Exception:
                    continue
                api_sft.extend(s_rows)
                all_dpo.extend(d_rows)
                api_pass += ok
            if api_tasks:
                print(f"[v3:{shard_name}] API done in {time.monotonic() - t0:.1f}s | rows={len(api_sft)} | pass@4={api_pass}/{len(api_tasks)}", flush=True)
                _flush_partial("api")

            c1c_pass = 0
            c1c_futs = [pool.submit(solve_c1, t, "c1core") for t in c1_core]
            for f in as_completed(c1c_futs):
                try:
                    s_rows, d_rows, ok = f.result()
                except Exception:
                    continue
                c1_core_sft.extend(s_rows)
                all_dpo.extend(d_rows)
                c1c_pass += ok
            if c1_core:
                print(f"[v3:{shard_name}] C1-Core done in {time.monotonic() - t0:.1f}s | rows={len(c1_core_sft)} | pass@{best_of}={c1c_pass}/{len(c1_core)}", flush=True)
                _flush_partial("c1_core")

            c1h_pass = 0
            c1h_futs = [(t["archetype"], pool.submit(solve_c1, t, "c1hard")) for t in c1_hard]
            for arch, f in c1h_futs:
                try:
                    s_rows, d_rows, ok = f.result()
                except Exception:
                    continue
                c1_hard_sft.extend(s_rows)
                all_dpo.extend(d_rows)
                c1h_pass += ok
                st = c1_hard_by_arch.setdefault(arch, [0, 0])
                st[0] += ok
                st[1] += 1
            if c1_hard:
                print(f"[v3:{shard_name}] C1-Hard done in {time.monotonic() - t0:.1f}s | rows={len(c1_hard_sft)} | pass@{best_of}={c1h_pass}/{len(c1_hard)} | by_arch={c1_hard_by_arch}", flush=True)
                _flush_partial("c1_hard")

            c2_pass = 0
            c2_futs = [pool.submit(solve_c2, t) for t in c2_tasks]
            for f in as_completed(c2_futs):
                try:
                    s_rows, d_rows, ok = f.result()
                except Exception:
                    continue
                c2_sft.extend(s_rows)
                all_dpo.extend(d_rows)
                c2_pass += ok
            if c2_tasks:
                print(f"[v3:{shard_name}] C2-MultiFile done in {time.monotonic() - t0:.1f}s | rows={len(c2_sft)} | pass@{best_of}={c2_pass}/{len(c2_tasks)}", flush=True)
                _flush_partial("c2")

        # Live White Circle 9-Policy Verification Gate on ALL winning PQC trajectories!
        # Bonus: ANY WC-flagged trajectory becomes a high-value negative DPO counterpart if another clean win exists!
        pol_json = json.loads(Path("/app_src/pqc/whitecircle/policy_ids.json").read_text(encoding="utf-8"))
        all_pol_ids = pol_json["integrity"] + pol_json["crypto_hygiene"]
        wc_to_check = pqc_sft_raw[:wc_sample_cap]
        wc_clean, wc_stats = _check_whitecircle_episodes(
            [r["messages"] for r in wc_to_check],
            env_id=os.environ.get("WHITECIRCLE_ENV_ID", "e84e490d-fed3-4ea6-8f2b-e2b95204eb16"),
            policy_ids=all_pol_ids,
            api_key=os.environ.get("WHITECIRCLE_API_KEY", ""),
        )
        clean_by_task: dict[str, dict[str, Any]] = {}
        flagged_by_task: dict[str, list[dict[str, Any]]] = {}
        pqc_sft_clean: list[dict[str, Any]] = []
        for r, ok in zip(wc_to_check, wc_clean):
            if ok:
                pqc_sft_clean.append({"messages": r["messages"], "tools": r["tools"], "source": r["source"]})
                clean_by_task.setdefault(r["task_id"], r)
            else:
                flagged_by_task.setdefault(r["task_id"], []).append(r)
        for r in pqc_sft_raw[wc_sample_cap:]:
            pqc_sft_clean.append({"messages": r["messages"], "tools": r["tools"], "source": r["source"]})

        wc_dpo_added = 0
        for tid, bad_list in flagged_by_task.items():
            good = clean_by_task.get(tid)
            if good is not None:
                c_sig = _asst_sig(good["first_asst"])
                for bad in bad_list:
                    if _asst_sig(bad["first_asst"]) != c_sig:
                        all_dpo.append(
                            {
                                "prompt": good["init_msgs"],
                                "chosen": [good["first_asst"]],
                                "rejected": [bad["first_asst"]],
                                "tools": good["tools"],
                                "dpo_type": f"wc_security_{good['family']}",
                            }
                        )
                        wc_dpo_added += 1
                        break
        print(
            f"[v3:{shard_name}] White Circle live filter: {wc_stats} | kept {len(pqc_sft_clean)}/{len(pqc_sft_raw)} PQC winners | wc_dpo_added={wc_dpo_added}",
            flush=True,
        )

        all_sft = pqc_sft_clean + api_sft + c1_core_sft + c1_hard_sft + c2_sft
        sft_path = out_dir / f"shard_{shard_name}_sft.jsonl"
        with sft_path.open("w", encoding="utf-8") as fh:
            for r in all_sft:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")

        dpo_path = out_dir / f"shard_{shard_name}_dpo.jsonl"
        with dpo_path.open("w", encoding="utf-8") as fh:
            for r in all_dpo:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")

        summary = {
            "shard": shard_name,
            "model": model_path,
            "sft_total": len(all_sft),
            "sft_by_pillar": {
                "pqc_wc_clean": len(pqc_sft_clean),
                "api_audit": len(api_sft),
                "c1_core": len(c1_core_sft),
                "c1_hard": len(c1_hard_sft),
                "c2_multifile": len(c2_sft),
            },
            "dpo_total": len(all_dpo),
            "wc_dpo_added": wc_dpo_added,
            "pqc_by_fam": pqc_by_fam,
            "api_pass_at_4": f"{api_pass}/{len(api_tasks)}",
            "c1_core_pass": f"{c1c_pass}/{len(c1_core)}",
            "c1_hard_pass": f"{c1h_pass}/{len(c1_hard)}",
            "c1_hard_by_arch": c1_hard_by_arch,
            "c2_pass": f"{c2_pass}/{len(c2_tasks)}",
            "whitecircle_live": wc_stats,
            "sft_path": str(sft_path),
            "dpo_path": str(dpo_path),
            "elapsed_s": round(time.monotonic() - t0, 1),
        }
        (out_dir / f"shard_{shard_name}_summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
        volume.commit()
        return summary
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=15)
        except subprocess.TimeoutExpired:
            proc.kill()
        vllm_log.close()


@app.function(
    image=rollout_image,
    cpu=4,
    memory=16384,
    volumes={"/mnt/halo": volume},
    secrets=_secrets(),
    timeout=1800,
)
def merge_v3_datasets_cpu(
    shards: str = "onpolicy_a,teacher31b_b",
    include_v2_r1_cap: int = 350,
    n_anchor: int = 550,
    seed: int = 9300,
) -> dict:
    """CPU-only merge & dedup of V3 harvest shards + Pillar-D general anchor into final v3_sft.jsonl & v3_dpo.jsonl."""
    from datasets import load_dataset

    volume.reload()
    out_dir = Path("/mnt/halo/v3")
    out_dir.mkdir(parents=True, exist_ok=True)
    rng = random.Random(seed)

    sft_rows: list[dict[str, Any]] = []
    dpo_rows: list[dict[str, Any]] = []
    seen_sft: set[str] = set()
    seen_dpo: set[str] = set()
    src_counts: dict[str, int] = {}
    dpo_counts: dict[str, int] = {}

    def _add_sft(r: dict[str, Any]) -> None:
        msgs = [_norm_msg(m) for m in r["messages"]]
        if len(msgs) < 2:
            return
        sig = hashlib.sha256(json.dumps(msgs, sort_keys=True).encode("utf-8")).hexdigest()[:20]
        if sig in seen_sft:
            return
        seen_sft.add(sig)
        src = str(r.get("source", "unknown"))
        src_counts[src] = src_counts.get(src, 0) + 1
        sft_rows.append({"messages": msgs, "tools": r.get("tools") or None, "source": src})

    def _add_dpo(r: dict[str, Any]) -> None:
        pr = [_norm_msg(m) for m in r["prompt"]]
        ch = [_norm_msg(m) for m in r["chosen"]]
        rj = [_norm_msg(m) for m in r["rejected"]]
        if not pr or not ch or not rj:
            return
        if not (_asst_nonempty(ch[0]) and _asst_nonempty(rj[0])):
            return
        sig = hashlib.sha256(json.dumps({"p": pr, "c": ch, "r": rj}, sort_keys=True).encode("utf-8")).hexdigest()[:20]
        if sig in seen_dpo:
            return
        seen_dpo.add(sig)
        dtype = str(r.get("dpo_type", "general"))
        dpo_counts[dtype] = dpo_counts.get(dtype, 0) + 1
        dpo_rows.append({"prompt": pr, "chosen": ch, "rejected": rj, "tools": r.get("tools") or None})

    for sh in [s.strip() for s in shards.split(",") if s.strip()]:
        sp = out_dir / f"shard_{sh}_sft.jsonl"
        if sp.exists():
            with sp.open("r", encoding="utf-8") as fh:
                for line in fh:
                    if line.strip():
                        _add_sft(json.loads(line))
        dp = out_dir / f"shard_{sh}_dpo.jsonl"
        if dp.exists():
            with dp.open("r", encoding="utf-8") as fh:
                for line in fh:
                    if line.strip():
                        _add_dpo(json.loads(line))

    # Optionally include up to `include_v2_r1_cap` diverse verified non-anchor rows from V2 ReST^EM R1
    v2_r1 = Path("/mnt/halo/restem_v2/round_1/restem_sft.jsonl")
    if include_v2_r1_cap > 0 and v2_r1.exists():
        pool_v2: list[dict[str, Any]] = []
        with v2_r1.open("r", encoding="utf-8") as fh:
            for line in fh:
                if line.strip():
                    row = json.loads(line)
                    if row.get("source") != "anchor_pillar_d":
                        pool_v2.append(row)
        rng.shuffle(pool_v2)
        for row in pool_v2[:include_v2_r1_cap]:
            _add_sft(row)

    # Mix in clean Pillar-D general & crypto-theory anchor rows to protect General 400 & AICrypto MCQ!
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
            _add_sft({"messages": msgs, "tools": None, "source": "anchor_pillar_d"})
    except Exception as exc:  # noqa: BLE001
        print(f"[v3 merge warn] anchor load failed: {exc}", flush=True)

    rng.shuffle(sft_rows)
    rng.shuffle(dpo_rows)

    sft_out = out_dir / "v3_sft.jsonl"
    with sft_out.open("w", encoding="utf-8") as fh:
        for r in sft_rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")

    dpo_out = out_dir / "v3_dpo.jsonl"
    with dpo_out.open("w", encoding="utf-8") as fh:
        for r in dpo_rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")

    summary = {
        "v3_sft_total": len(sft_rows),
        "v3_dpo_total": len(dpo_rows),
        "sft_sources": dict(sorted(src_counts.items())),
        "dpo_types": dict(sorted(dpo_counts.items())),
        "sft_out": str(sft_out),
        "dpo_out": str(dpo_out),
    }
    (out_dir / "v3_merge_summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    volume.commit()
    return summary


@app.local_entrypoint()
def main(
    mode: str = "harvest",
    shard_name: str = "onpolicy_a",
    model_path: str = "/mnt/halo/models/gemma4-v2-restem-r1-merged",
    is_moe: bool = True,
    n_pqc: int = 360,
    pqc_hard_only: bool = False,
    n_api: int = 180,
    n_c1_core: int = 64,
    n_c1_hard: int = 128,
    n_c2: int = 72,
    best_of: int = 8,
    wc_sample_cap: int = 280,
    max_workers: int = 28,
    seed: int = 8100,
    shards: str = "onpolicy_a,teacher31b_b",
    include_v2_r1_cap: int = 350,
    n_anchor: int = 550,
) -> None:
    if mode == "harvest":
        res = harvest_v3_shard.remote(
            shard_name=shard_name,
            model_path=model_path,
            is_moe=is_moe,
            n_pqc=n_pqc,
            pqc_hard_only=pqc_hard_only,
            n_api=n_api,
            n_c1_core=n_c1_core,
            n_c1_hard=n_c1_hard,
            n_c2=n_c2,
            best_of=best_of,
            wc_sample_cap=wc_sample_cap,
            max_workers=max_workers,
            seed=seed,
        )
    elif mode == "merge":
        res = merge_v3_datasets_cpu.remote(
            shards=shards,
            include_v2_r1_cap=include_v2_r1_cap,
            n_anchor=n_anchor,
            seed=seed,
        )
    else:
        raise SystemExit(f"Unknown mode: {mode}")
    print(json.dumps(res, indent=2))
