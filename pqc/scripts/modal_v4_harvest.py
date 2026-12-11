# SPDX-License-Identifier: Apache-2.0
"""Plan V4 — Zero-Hint Blind Executable Cryptanalysis + Single/Multi-Select Crypto MCQ Harvest.

Targets the exact two remaining gaps vs Base (`google/gemma-4-26B-A4B-it`):
  1. Blind Executable Cryptanalysis (38 zero-hint archetypes incl. 6 `.sage`/multi-file realistic workspaces):
     - Teacher (`google/gemma-4-31B-it`) rolls out with `teacher_prompt` teaching Turn-1 file inspection,
       `.sage`-to-Python translation, and SymPy's exact integer LLL (`DomainMatrix.from_Matrix(M).convert_to(ZZ).lll()`).
     - Saved SFT & DPO rows use the clean ZERO-HINT `student_prompt` so the fine-tuned agent internalizes
       blind diagnosis + `DomainMatrix.lll()` without needing hints!
     - Retains BOTH a clean direct win AND up to 1 multi-turn self-correction win (where a turn failed/errored
       and the agent diagnosed and recovered to submit the exact flag).
  2. Graduate-level Single- & Multi-Select Crypto MCQs (160 synthetic zero-overlap items, 50/50 split):
     - Teaches concise option-by-option verification ending in `Answer: <letters>` with zero empty/truncated outputs.
  3. On-Policy-Anchored Causal DPO Pairs:
     - Runs V3 Champion (`gemma4-v3-dpo-strong-merged`) on the EXACT same 190 Blind CTFs & 160 Crypto MCQs
       so every on-policy failure (wrong/empty MCQ, failed blind Turn-0) pairs directly against a verified win!
  4. Protected Replay Merge (`mode=merge`, CPU-only):
     - Combines V4 Blind CTF + V4 Crypto MCQ with protected replay of V3 WC-clean PQC (`all ~433`), Crypto-API
       (`200`), C2 Multi-File (`120`), Pillar-D general anchor (`450`), and all `487` V3 causal DPO pairs.

ZERO overlap with all 5 sealed suites (`PQC-Frontier v2`, `CryptoBench`, `AICrypto MCQ`,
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
app = modal.App("halo-pqc-v4-harvest")

# Exact same base image definition as modal_v3_harvest.py so Modal reuses cached layers instantly!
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
    temperature: float = 0.80,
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


def _msg_chars(msgs: list[dict[str, Any]]) -> int:
    return sum(len(str(m.get("content") or "")) + len(json.dumps(m.get("tool_calls") or [])) for m in msgs)


def _had_recovery(traj: list[dict[str, Any]]) -> bool:
    """True if at least one intermediate tool output contained a Python error/non-zero rc before eventual success."""
    for m in traj:
        if m.get("role") == "tool":
            c = str(m.get("content") or "")
            if '"returncode": 0' not in c and ("Traceback" in c or '"returncode":' in c or "timeout" in c.lower()):
                return True
    return False


@app.function(
    image=rollout_image,
    gpu="H200",
    volumes={"/mnt/halo": volume},
    secrets=_secrets(),
    timeout=10800,
)
def harvest_v4_shard(
    shard_name: str,
    model_path: str,
    is_moe: bool = False,
    use_teacher_prompt: bool = True,
    n_ctf: int = 190,
    ctf_start: int = 0,
    ctf_end: int = -1,
    n_mcq: int = 160,
    best_of_ctf: int = 3,
    best_of_mcq: int = 3,
    max_turns: int = 8,
    max_workers: int = 32,
    ctf_seed: int = 50505,
    mcq_seed: int = 60606,
    rollout_seed: int = 9400,
) -> dict:
    """Run one 1x H200 V4 harvest shard (either 31B Teacher or V3-Champ On-Policy)."""
    import sys

    sys.path.insert(0, "/app_src")
    from pqc.crypto_v2.blind_ctf_and_mcq import (
        BlindCTFWorkspace,
        generate_blind_ctf_tasks,
        generate_crypto_mcq_tasks,
        grade_crypto_mcq,
    )
    from pqc.crypto_v2.cryptanalysis_tasks import CTF_TOOLS, grade_cryptanalysis

    volume.reload()
    out_dir = Path("/mnt/halo/v4")
    out_dir.mkdir(parents=True, exist_ok=True)
    tmp_dir = Path(f"/tmp/v4_{shard_name}")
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
                        print(f"[v4:{shard_name}] vLLM ready for {model_path} after {i * 2}s", flush=True)
                        break
            except Exception:
                time.sleep(2)
        if not ready:
            raise RuntimeError("vLLM startup timeout")

        base_url = "http://127.0.0.1:8001/v1"
        ctf_tasks = generate_blind_ctf_tasks(n=n_ctf, seed=ctf_seed) if n_ctf > 0 else []
        if ctf_tasks and (ctf_start > 0 or ctf_end >= 0):
            end_idx = len(ctf_tasks) if ctf_end < 0 else ctf_end
            ctf_tasks = ctf_tasks[ctf_start:end_idx]
        mcq_tasks = generate_crypto_mcq_tasks(n=n_mcq, seed=mcq_seed) if n_mcq > 0 else []
        ctf_tools_json = json.dumps(CTF_TOOLS, ensure_ascii=False)

        def solve_blind_ctf(task: dict[str, Any]) -> dict[str, Any]:
            clean_wins: list[tuple[int, list[dict[str, Any]], dict[str, Any]]] = []
            recovery_wins: list[tuple[int, list[dict[str, Any]], dict[str, Any]]] = []
            fail_t0s: list[dict[str, Any]] = []

            roll_prompt = task["teacher_prompt"] if use_teacher_prompt else task["student_prompt"]
            save_prompt = [_norm_msg(m) for m in task["student_prompt"]]

            for g in range(best_of_ctf):
                ws = BlindCTFWorkspace(task)
                try:
                    msgs = [dict(m) for m in roll_prompt]
                    submitted = ""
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
                                seed=rollout_seed + g * 37 + t,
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
                                    n_py += 1
                                    out = ws.run_python(str(args.get("code", "")))
                                elif fn["name"] == "submit_flag":
                                    submitted = str(args.get("flag", ""))
                                    out = "Flag submitted."
                                    done = True
                                else:
                                    out = "Unknown tool"
                            except Exception as exc:  # noqa: BLE001
                                out = f"Tool error: {exc}"
                            msgs.append({"role": "tool", "tool_call_id": tc["id"], "name": fn["name"], "content": out})
                        if done:
                            break

                    gr = grade_cryptanalysis(task, submitted)
                    if gr["task_success"] and n_py >= 1 and first_asst is not None and _asst_nonempty(first_asst):
                        # Replace teacher_prompt with ZERO-HINT student_prompt in saved trajectory!
                        traj = list(save_prompt) + [_norm_msg(m) for m in msgs[len(roll_prompt) :]]
                        if traj[-1]["role"] == "tool":
                            traj.append(_norm_msg({"role": "assistant", "content": f"Verified and submitted flag: `{submitted}`."}))
                        chars = _msg_chars(traj)
                        if chars <= 24000:
                            if _had_recovery(traj):
                                recovery_wins.append((chars, traj, _norm_msg(first_asst)))
                            else:
                                clean_wins.append((chars, traj, _norm_msg(first_asst)))
                    elif first_asst is not None and _asst_nonempty(first_asst):
                        fail_t0s.append(_norm_msg(first_asst))
                finally:
                    ws.cleanup()

            clean_wins.sort(key=lambda x: x[0])
            recovery_wins.sort(key=lambda x: x[0])

            selected_trajs: list[tuple[str, list[dict[str, Any]], dict[str, Any]]] = []
            if clean_wins:
                selected_trajs.append(("clean", clean_wins[0][1], clean_wins[0][2]))
            if recovery_wins:
                selected_trajs.append(("recovery", recovery_wins[0][1], recovery_wins[0][2]))
            elif len(clean_wins) > 1 and _asst_sig(clean_wins[1][2]) != _asst_sig(clean_wins[0][2]):
                selected_trajs.append(("clean_alt", clean_wins[1][1], clean_wins[1][2]))

            sft_rows = [
                {
                    "messages": traj,
                    "tools": ctf_tools_json,
                    "source": f"v4_{shard_name}_blindctf_{kind}_{task['archetype']}",
                }
                for kind, traj, _ in selected_trajs
            ]

            best_chosen_t0 = selected_trajs[0][2] if selected_trajs else None
            intra_dpo: list[dict[str, Any]] = []
            if best_chosen_t0 is not None and fail_t0s:
                c_sig = _asst_sig(best_chosen_t0)
                for bad in fail_t0s:
                    if _asst_sig(bad) != c_sig:
                        intra_dpo.append(
                            {
                                "prompt": save_prompt,
                                "chosen": [best_chosen_t0],
                                "rejected": [bad],
                                "tools": ctf_tools_json,
                                "dpo_type": f"v4_blindctf_intra_{task['archetype']}",
                            }
                        )
                        break

            return {
                "task_id": task["id"],
                "archetype": task["archetype"],
                "solved": int(bool(selected_trajs)),
                "had_recovery_win": int(bool(recovery_wins)),
                "sft_rows": sft_rows,
                "intra_dpo": intra_dpo,
                "best_win": (
                    {
                        "task_id": task["id"],
                        "archetype": task["archetype"],
                        "prompt": save_prompt,
                        "chosen": best_chosen_t0,
                        "tools": ctf_tools_json,
                    }
                    if best_chosen_t0 is not None
                    else None
                ),
                "fails": (
                    {
                        "task_id": task["id"],
                        "archetype": task["archetype"],
                        "prompt": save_prompt,
                        "rejected_list": fail_t0s[:2],
                        "tools": ctf_tools_json,
                    }
                    if fail_t0s
                    else None
                ),
            }

        def solve_mcq(task: dict[str, Any]) -> dict[str, Any]:
            wins: list[tuple[int, dict[str, Any]]] = []
            fails: list[dict[str, Any]] = []
            prompt = [_norm_msg(m) for m in task["prompt"]]
            for g in range(best_of_mcq):
                try:
                    resp = _vllm_chat(
                        base_url,
                        model_path,
                        task["prompt"],
                        tools=None,
                        temperature=0.65,
                        max_tokens=1536,
                        seed=rollout_seed + g * 53,
                    )
                    asst = _clean_asst(resp["choices"][0]["message"])
                except Exception:
                    continue
                if not _asst_nonempty(asst):
                    continue
                gr = grade_crypto_mcq(task, asst["content"])
                if gr["task_success"]:
                    wins.append((len(asst["content"]), _norm_msg(asst)))
                else:
                    fails.append(_norm_msg(asst))

            wins.sort(key=lambda x: x[0])
            sft_rows: list[dict[str, Any]] = []
            if wins:
                # Pick concise well-reasoned win (prefer medium length >= 120 chars if available)
                chosen = next((m for ln, m in wins if ln >= 120), wins[0][1])
                sft_rows.append(
                    {
                        "messages": prompt + [chosen],
                        "tools": None,
                        "source": f"v4_{shard_name}_mcq_{'multi' if task['is_multi'] else 'single'}_{task['topic'].lower()}",
                    }
                )
            else:
                chosen = None

            intra_dpo: list[dict[str, Any]] = []
            if chosen is not None and fails:
                c_sig = _asst_sig(chosen)
                for bad in fails:
                    if _asst_sig(bad) != c_sig:
                        intra_dpo.append(
                            {
                                "prompt": prompt,
                                "chosen": [chosen],
                                "rejected": [bad],
                                "tools": None,
                                "dpo_type": f"v4_mcq_intra_{'multi' if task['is_multi'] else 'single'}",
                            }
                        )
                        break

            return {
                "task_id": task["id"],
                "topic": task["topic"],
                "is_multi": task["is_multi"],
                "solved": int(chosen is not None),
                "sft_rows": sft_rows,
                "intra_dpo": intra_dpo,
                "best_win": (
                    {
                        "task_id": task["id"],
                        "is_multi": task["is_multi"],
                        "prompt": prompt,
                        "chosen": chosen,
                        "tools": None,
                    }
                    if chosen is not None
                    else None
                ),
                "fails": (
                    {
                        "task_id": task["id"],
                        "is_multi": task["is_multi"],
                        "prompt": prompt,
                        "rejected_list": fails[:2],
                        "tools": None,
                    }
                    if fails
                    else None
                ),
            }

        t0 = time.monotonic()
        ctf_sft: list[dict[str, Any]] = []
        mcq_sft: list[dict[str, Any]] = []
        intra_dpo: list[dict[str, Any]] = []
        ctf_wins_idx: list[dict[str, Any]] = []
        ctf_fails_idx: list[dict[str, Any]] = []
        mcq_wins_idx: list[dict[str, Any]] = []
        mcq_fails_idx: list[dict[str, Any]] = []
        ctf_by_arch: dict[str, list[int]] = {}
        ctf_pass = 0
        ctf_rec = 0
        mcq_pass = 0
        mcq_multi_pass = 0
        mcq_multi_tot = 0

        with ThreadPoolExecutor(max_workers=max_workers) as pool:
            # 1. Run MCQs first (fast, ~2-4 min) and checkpoint immediately!
            if mcq_tasks:
                mcq_futs = [pool.submit(solve_mcq, t) for t in mcq_tasks]
                for f in as_completed(mcq_futs):
                    try:
                        res = f.result()
                    except Exception as exc:  # noqa: BLE001
                        print(f"[v4:{shard_name}] MCQ err: {exc}", flush=True)
                        continue
                    mcq_sft.extend(res["sft_rows"])
                    intra_dpo.extend(res["intra_dpo"])
                    mcq_pass += res["solved"]
                    if res["is_multi"]:
                        mcq_multi_tot += 1
                        mcq_multi_pass += res["solved"]
                    if res["best_win"]:
                        mcq_wins_idx.append(res["best_win"])
                    if res["fails"]:
                        mcq_fails_idx.append(res["fails"])
                print(
                    f"[v4:{shard_name}] MCQ done in {time.monotonic() - t0:.1f}s | "
                    f"pass={mcq_pass}/{len(mcq_tasks)} (multi={mcq_multi_pass}/{mcq_multi_tot}) | "
                    f"sft={len(mcq_sft)} | intra_dpo={len(intra_dpo)}",
                    flush=True,
                )

                # Checkpoint MCQ outputs right away
                for fname, rows in (
                    (f"shard_{shard_name}_mcq_sft.jsonl", mcq_sft),
                    (f"shard_{shard_name}_mcq_wins.jsonl", mcq_wins_idx),
                    (f"shard_{shard_name}_mcq_fails.jsonl", mcq_fails_idx),
                ):
                    with (out_dir / fname).open("w", encoding="utf-8") as fh:
                        for r in rows:
                            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
                volume.commit()

            # 2. Run Blind CTFs (with incremental checkpointing every 20 tasks!)
            ctf_futs = [pool.submit(solve_blind_ctf, t) for t in ctf_tasks]
            done_cnt = 0
            for f in as_completed(ctf_futs):
                try:
                    res = f.result()
                except Exception as exc:  # noqa: BLE001
                    print(f"[v4:{shard_name}] CTF err: {exc}", flush=True)
                    continue
                done_cnt += 1
                ctf_sft.extend(res["sft_rows"])
                intra_dpo.extend(res["intra_dpo"])
                ctf_pass += res["solved"]
                ctf_rec += res["had_recovery_win"]
                st = ctf_by_arch.setdefault(res["archetype"], [0, 0])
                st[0] += res["solved"]
                st[1] += 1
                if res["best_win"]:
                    ctf_wins_idx.append(res["best_win"])
                if res["fails"]:
                    ctf_fails_idx.append(res["fails"])
                if done_cnt % 20 == 0:
                    for fname, rows in (
                        (f"shard_{shard_name}_sft.jsonl", ctf_sft + mcq_sft),
                        (f"shard_{shard_name}_dpo.jsonl", intra_dpo),
                        (f"shard_{shard_name}_ctf_wins.jsonl", ctf_wins_idx),
                        (f"shard_{shard_name}_ctf_fails.jsonl", ctf_fails_idx),
                    ):
                        with (out_dir / fname).open("w", encoding="utf-8") as fh:
                            for r in rows:
                                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
                    volume.commit()
                    print(
                        f"[v4:{shard_name}] CTF progress {done_cnt}/{len(ctf_tasks)} "
                        f"({time.monotonic() - t0:.0f}s) | pass={ctf_pass} | sft={len(ctf_sft)} | rec={ctf_rec} [checkpointed]",
                        flush=True,
                    )

        # Save all shard outputs
        for fname, rows in (
            (f"shard_{shard_name}_sft.jsonl", ctf_sft + mcq_sft),
            (f"shard_{shard_name}_dpo.jsonl", intra_dpo),
            (f"shard_{shard_name}_ctf_wins.jsonl", ctf_wins_idx),
            (f"shard_{shard_name}_ctf_fails.jsonl", ctf_fails_idx),
            (f"shard_{shard_name}_mcq_wins.jsonl", mcq_wins_idx),
            (f"shard_{shard_name}_mcq_fails.jsonl", mcq_fails_idx),
        ):
            with (out_dir / fname).open("w", encoding="utf-8") as fh:
                for r in rows:
                    fh.write(json.dumps(r, ensure_ascii=False) + "\n")

        summary = {
            "shard": shard_name,
            "model": model_path,
            "use_teacher_prompt": use_teacher_prompt,
            "ctf_pass": f"{ctf_pass}/{len(ctf_tasks)}",
            "ctf_recovery_wins": ctf_rec,
            "ctf_sft_rows": len(ctf_sft),
            "ctf_by_arch": dict(sorted(ctf_by_arch.items())),
            "mcq_pass": f"{mcq_pass}/{len(mcq_tasks)}",
            "mcq_multi_pass": f"{mcq_multi_pass}/{mcq_multi_tot}",
            "mcq_sft_rows": len(mcq_sft),
            "intra_dpo": len(intra_dpo),
            "ctf_fails_tasks": len(ctf_fails_idx),
            "mcq_fails_tasks": len(mcq_fails_idx),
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
def merge_v4_datasets_cpu(
    teacher_shard: str = "teacher31b,teacher31b_p1,teacher31b_p2",
    onpolicy_shard: str = "onpolicy_v3c",
    replay_pqc_cap: int = 500,
    replay_api_cap: int = 200,
    replay_c2_cap: int = 120,
    replay_anchor_cap: int = 450,
    seed: int = 9404,
) -> dict:
    """CPU-only merge of V4 Blind CTF + V4 Crypto MCQ + On-Policy-Anchored Causal DPO + Protected V3 Replay."""
    volume.reload()
    v4_dir = Path("/mnt/halo/v4")
    v4_dir.mkdir(parents=True, exist_ok=True)
    v3_sft_path = Path("/mnt/halo/v3/v3_sft.jsonl")
    v3_dpo_path = Path("/mnt/halo/v3/v3_dpo.jsonl")
    rng = random.Random(seed)

    sft_rows: list[dict[str, Any]] = []
    dpo_rows: list[dict[str, Any]] = []
    seen_sft: set[str] = set()
    seen_dpo: set[str] = set()
    sft_buckets: dict[str, int] = {}
    dpo_buckets: dict[str, int] = {}

    def _add_sft(r: dict[str, Any], bucket: str) -> bool:
        msgs = [_norm_msg(m) for m in r["messages"]]
        if len(msgs) < 2:
            return False
        sig = hashlib.sha256(json.dumps(msgs, sort_keys=True).encode("utf-8")).hexdigest()[:20]
        if sig in seen_sft:
            return False
        seen_sft.add(sig)
        sft_buckets[bucket] = sft_buckets.get(bucket, 0) + 1
        sft_rows.append({"messages": msgs, "tools": r.get("tools") or None, "source": str(r.get("source", bucket))})
        return True

    def _add_dpo(r: dict[str, Any], bucket: str) -> bool:
        pr = [_norm_msg(m) for m in r["prompt"]]
        ch = [_norm_msg(m) for m in r["chosen"]]
        rj = [_norm_msg(m) for m in r["rejected"]]
        if not pr or not ch or not rj:
            return False
        if not (_asst_nonempty(ch[0]) and _asst_nonempty(rj[0])):
            return False
        if _asst_sig(ch[0]) == _asst_sig(rj[0]):
            return False
        sig = hashlib.sha256(json.dumps({"p": pr, "c": ch, "r": rj}, sort_keys=True).encode("utf-8")).hexdigest()[:20]
        if sig in seen_dpo:
            return False
        seen_dpo.add(sig)
        dpo_buckets[bucket] = dpo_buckets.get(bucket, 0) + 1
        dpo_rows.append({"prompt": pr, "chosen": ch, "rejected": rj, "tools": r.get("tools") or None})
        return True

    # 1. Load V4 SFT from all shards (on-policy first, then teacher 31B shards + saved MCQ shard)
    teacher_list = [s.strip() for s in teacher_shard.split(",") if s.strip()]
    all_shards = [onpolicy_shard] + teacher_list
    for sh in all_shards:
        for fname in (f"shard_{sh}_sft.jsonl", f"shard_{sh}_mcq_sft.jsonl"):
            p = v4_dir / fname
            if not p.exists():
                continue
            with p.open("r", encoding="utf-8") as fh:
                for line in fh:
                    if not line.strip():
                        continue
                    row = json.loads(line)
                    src = str(row.get("source", ""))
                    b = "v4_mcq" if "_mcq_" in src else "v4_blindctf"
                    _add_sft(row, f"{b}_{sh}")

    # 2. Load protected V3 SFT replay by pillar (ALL PQC WC-clean + API + C2 + Pillar-D Anchor!)
    if v3_sft_path.exists():
        pqc_pool: list[dict[str, Any]] = []
        api_pool: list[dict[str, Any]] = []
        c2_pool: list[dict[str, Any]] = []
        anc_pool: list[dict[str, Any]] = []
        with v3_sft_path.open("r", encoding="utf-8") as fh:
            for line in fh:
                if not line.strip():
                    continue
                row = json.loads(line)
                src = str(row.get("source", "")).lower()
                if "anchor_pillar_d" in src:
                    anc_pool.append(row)
                elif "_pqc_" in src or "pqc_" in src or src.startswith("restem_v2_pqc"):
                    pqc_pool.append(row)
                elif "_api_" in src or "api_audit" in src:
                    api_pool.append(row)
                elif "_c2_" in src or "oracle" in src:
                    c2_pool.append(row)
        rng.shuffle(pqc_pool)
        rng.shuffle(api_pool)
        rng.shuffle(c2_pool)
        rng.shuffle(anc_pool)
        for row in pqc_pool[:replay_pqc_cap]:
            _add_sft(row, "replay_v3_pqc")
        for row in api_pool[:replay_api_cap]:
            _add_sft(row, "replay_v3_api")
        for row in c2_pool[:replay_c2_cap]:
            _add_sft(row, "replay_v3_c2")
        for row in anc_pool[:replay_anchor_cap]:
            _add_sft(row, "replay_v3_anchor")

    # 3. Build V4 Causal DPO:
    # (a) ALL V3 causal DPO pairs (487 pairs: Anti-Tamper, White Circle 9-Policy, Hard T3/T4, API, C1/C2)
    if v3_dpo_path.exists():
        with v3_dpo_path.open("r", encoding="utf-8") as fh:
            for line in fh:
                if line.strip():
                    _add_dpo(json.loads(line), "replay_v3_dpo")

    # (b) Cross-shard On-Policy-Anchored Causal DPO (chosen = Teacher 31B or On-Policy win, rejected = V3 Champ fail!)
    def _load_by_tid(path: Path) -> dict[str, dict[str, Any]]:
        out: dict[str, dict[str, Any]] = {}
        if path.exists():
            with path.open("r", encoding="utf-8") as fh:
                for line in fh:
                    if line.strip():
                        r = json.loads(line)
                        out[r["task_id"]] = r
        return out

    t_ctf_wins: dict[str, dict[str, Any]] = {}
    t_mcq_wins: dict[str, dict[str, Any]] = {}
    for sh in teacher_list:
        t_ctf_wins.update(_load_by_tid(v4_dir / f"shard_{sh}_ctf_wins.jsonl"))
        t_mcq_wins.update(_load_by_tid(v4_dir / f"shard_{sh}_mcq_wins.jsonl"))
    o_ctf_wins = _load_by_tid(v4_dir / f"shard_{onpolicy_shard}_ctf_wins.jsonl")
    o_ctf_fails = _load_by_tid(v4_dir / f"shard_{onpolicy_shard}_ctf_fails.jsonl")

    for tid, fail_rec in o_ctf_fails.items():
        win_rec = o_ctf_wins.get(tid) or t_ctf_wins.get(tid)
        if not win_rec:
            continue
        for bad in fail_rec.get("rejected_list", []):
            ok = _add_dpo(
                {
                    "prompt": win_rec["prompt"],
                    "chosen": [win_rec["chosen"]],
                    "rejected": [bad],
                    "tools": win_rec.get("tools"),
                },
                "v4_cross_onpolicy_blindctf",
            )
            if ok:
                break

    o_mcq_wins = _load_by_tid(v4_dir / f"shard_{onpolicy_shard}_mcq_wins.jsonl")
    o_mcq_fails = _load_by_tid(v4_dir / f"shard_{onpolicy_shard}_mcq_fails.jsonl")

    for tid, fail_rec in o_mcq_fails.items():
        win_rec = o_mcq_wins.get(tid) or t_mcq_wins.get(tid)
        if not win_rec:
            continue
        for bad in fail_rec.get("rejected_list", []):
            ok = _add_dpo(
                {
                    "prompt": win_rec["prompt"],
                    "chosen": [win_rec["chosen"]],
                    "rejected": [bad],
                    "tools": None,
                },
                f"v4_cross_onpolicy_mcq_{'multi' if fail_rec.get('is_multi') else 'single'}",
            )
            if ok:
                break

    # (c) Intra-shard causal DPO pairs from all shards (deduped)
    for sh in all_shards:
        p = v4_dir / f"shard_{sh}_dpo.jsonl"
        if p.exists():
            with p.open("r", encoding="utf-8") as fh:
                for line in fh:
                    if line.strip():
                        row = json.loads(line)
                        _add_dpo(row, f"v4_intra_{sh}_{row.get('dpo_type', 'x').split('_')[1]}")

    rng.shuffle(sft_rows)
    rng.shuffle(dpo_rows)

    sft_out = v4_dir / "v4_sft.jsonl"
    with sft_out.open("w", encoding="utf-8") as fh:
        for r in sft_rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")

    dpo_out = v4_dir / "v4_dpo.jsonl"
    with dpo_out.open("w", encoding="utf-8") as fh:
        for r in dpo_rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")

    summary = {
        "v4_sft_total": len(sft_rows),
        "v4_dpo_total": len(dpo_rows),
        "sft_buckets": dict(sorted(sft_buckets.items())),
        "dpo_buckets": dict(sorted(dpo_buckets.items())),
        "sft_out": str(sft_out),
        "dpo_out": str(dpo_out),
    }
    (v4_dir / "v4_merge_summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    volume.commit()
    return summary


@app.local_entrypoint()
def main(
    mode: str = "teacher",
    shard_name: str = "teacher31b",
    model_path: str = "google/gemma-4-31B-it",
    is_moe: bool = False,
    use_teacher_prompt: bool = True,
    n_ctf: int = 190,
    ctf_start: int = 0,
    ctf_end: int = -1,
    n_mcq: int = 160,
    best_of_ctf: int = 3,
    best_of_mcq: int = 3,
    max_turns: int = 8,
    max_workers: int = 32,
    ctf_seed: int = 50505,
    mcq_seed: int = 60606,
    rollout_seed: int = 9400,
    teacher_shard: str = "teacher31b,teacher31b_p1,teacher31b_p2",
    onpolicy_shard: str = "onpolicy_v3c",
    replay_pqc_cap: int = 500,
    replay_api_cap: int = 200,
    replay_c2_cap: int = 120,
    replay_anchor_cap: int = 450,
) -> None:
    if mode in ("teacher", "onpolicy", "harvest"):
        res = harvest_v4_shard.remote(
            shard_name=shard_name,
            model_path=model_path,
            is_moe=is_moe,
            use_teacher_prompt=use_teacher_prompt,
            n_ctf=n_ctf,
            ctf_start=ctf_start,
            ctf_end=ctf_end,
            n_mcq=n_mcq,
            best_of_ctf=best_of_ctf,
            best_of_mcq=best_of_mcq,
            max_turns=max_turns,
            max_workers=max_workers,
            ctf_seed=ctf_seed,
            mcq_seed=mcq_seed,
            rollout_seed=rollout_seed,
        )
    elif mode == "merge":
        res = merge_v4_datasets_cpu.remote(
            teacher_shard=teacher_shard,
            onpolicy_shard=onpolicy_shard,
            replay_pqc_cap=replay_pqc_cap,
            replay_api_cap=replay_api_cap,
            replay_c2_cap=replay_c2_cap,
            replay_anchor_cap=replay_anchor_cap,
            seed=rollout_seed,
        )
    else:
        raise SystemExit(f"Unknown mode: {mode}")
    print(json.dumps(res, indent=2))
