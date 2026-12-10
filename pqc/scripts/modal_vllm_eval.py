# SPDX-License-Identifier: Apache-2.0
"""Modal serverless vLLM evaluator for PQC Frontier v2 (1x H200, exact parity with HF Jobs).

Usage:
    modal run pqc/scripts/modal_vllm_eval.py --model zlaabsi/... --run-name grpo_v5_val --split val --gen-seed 77 --seeds 1
    modal run pqc/scripts/modal_vllm_eval.py --model zlaabsi/... --run-name grpo_v5_test --split test --gen-seed 101 --seeds 1,2,3 --run-general
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import statistics
import subprocess
import time
import urllib.request
from pathlib import Path

import modal

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
EXPECTED_TEST_SHA256 = "e66857d73f44e60e9afa490b71cdc786aa757148655bc7dbfa8f47ed97831167"

app = modal.App("halo-pqc-vllm-eval-v2")

vllm_image = (
    modal.Image.from_registry("public.ecr.aws/whitecircle/halo:vllm-0.32.0-1.3.0")
    .entrypoint([])
    .run_commands(
        "ln -sf $(which python3) /usr/local/bin/python && python --version",
        f"python3 -m pip install --no-cache-dir 'modal=={modal.__version__}' datasets 'huggingface-hub>=2.0.0' brotli zstandard",
    )
    .env(
        {
            "VLLM_SERVER_DEV_MODE": "0",
            "HF_HOME": "/mnt/halo/hf",
            "HF_DATASETS_CACHE": "/mnt/halo/hf/datasets",
            "TMPDIR": "/tmp",
        }
    )
    .add_local_dir(
        str(REPO_ROOT / "pqc"),
        remote_path="/app/pqc",
        ignore=["results/**", "data/**", "__pycache__/**", "**/__pycache__/**"],
    )
    .add_local_dir(str(REPO_ROOT / "jinja-templates" / "gemma4"), remote_path="/app/jinja-templates/gemma4")
)

volume = modal.Volume.from_name("halo-runs", create_if_missing=True, version=2)


def _secrets() -> list[modal.Secret]:
    tok = os.environ.get("HF_TOKEN")
    if tok:
        return [modal.Secret.from_dict({"HF_TOKEN": tok})]
    return [modal.Secret.from_name("huggingface-secret")]


@app.function(
    image=vllm_image,
    gpu="H200",
    volumes={"/mnt/halo": volume},
    secrets=_secrets(),
    timeout=3 * 3600,
)
def run_vllm_eval(
    model: str = "google/gemma-4-26B-A4B-it",
    run_name: str = "modal_eval",
    split: str = "test",
    n_items: int = 240,
    gen_seed: int = 101,
    seeds: str = "1,2,3",
    workers: int = 24,
    max_turns: int = 5,
    max_tokens: int = 4096,
    run_general: bool = False,
    limit: int = 0,
    thinking: bool = False,
) -> dict:
    volume.reload()
    for subdir in ("hf", "hf/datasets", "eval_results"):
        (Path("/mnt/halo") / subdir).mkdir(parents=True, exist_ok=True)

    eval_dir = Path("/tmp/eval_out")
    data_dir = Path("/tmp/eval_data")
    eval_dir.mkdir(parents=True, exist_ok=True)
    data_dir.mkdir(parents=True, exist_ok=True)

    tasks_file = data_dir / f"{split}_seed{gen_seed}.jsonl"
    env_py = {**os.environ, "PYTHONPATH": "/app"}
    subprocess.run(
        [
            "python3",
            "-m",
            "pqc.pqc_tasks.generate",
            "--split",
            split,
            "--n",
            str(n_items),
            "--gen_seed",
            str(gen_seed),
            "--skip-validate",
            "--out",
            str(tasks_file),
        ],
        cwd="/app",
        env=env_py,
        check=True,
    )
    if split == "test" and gen_seed == 101 and n_items == 240:
        got_sha = hashlib.sha256(tasks_file.read_bytes()).hexdigest()
        assert got_sha == EXPECTED_TEST_SHA256, f"test.jsonl SHA-256 mismatch: {got_sha}"

    # Sandbox protection: block nobody (UID 65534) child processes from reading data/out
    os.chmod(data_dir, 0o700)
    os.chmod(eval_dir, 0o700)

    vllm_log = (eval_dir / "vllm_server.log").open("w")
    proc = subprocess.Popen(
        [
            "vllm",
            "serve",
            model,
            "--host",
            "127.0.0.1",
            "--port",
            "8000",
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
            "/app/jinja-templates/gemma4/gemma4-reasoning-effort.jinja" if thinking else "/app/jinja-templates/gemma4/gemma4-chat.jinja",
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
                tail = (eval_dir / "vllm_server.log").read_text()[-2500:]
                raise RuntimeError(f"vLLM exited prematurely:\n{tail}")
            try:
                with urllib.request.urlopen("http://127.0.0.1:8000/health", timeout=2) as r:
                    if r.status == 200:
                        ready = True
                        print(f"[modal] vLLM ready after {i * 2}s", flush=True)
                        break
            except Exception:  # noqa: BLE001
                time.sleep(2)
        if not ready:
            raise RuntimeError("vLLM failed to become healthy within 600s")

        from huggingface_hub import HfApi

        api = HfApi()
        per_seed = {}
        for s_str in [x.strip() for x in seeds.split(",") if x.strip()]:
            seed = int(s_str)
            out_json = eval_dir / f"pqc_{split}_seed{seed}.json"
            subprocess.run(
                [
                    "python3",
                    "-m",
                    "pqc.eval.run_eval",
                    "--tasks",
                    str(tasks_file),
                    "--model",
                    model,
                    "--base_url",
                    "http://127.0.0.1:8000/v1",
                    "--seed",
                    str(seed),
                    "--temperature",
                    "1.0",
                    "--top_p",
                    "0.95",
                    "--top_k",
                    "64",
                    "--max_turns",
                    str(max_turns),
                    "--max_tokens",
                    str(max_tokens),
                    "--workers",
                    str(workers),
                    "--verifier_mode",
                    "strong",
                    "--limit",
                    str(limit),
                    "--out",
                    str(out_json),
                ],
                cwd="/app",
                env=env_py,
                check=True,
            )
            per_seed[f"seed_{seed}"] = json.loads(out_json.read_text())["summary"]
            vol_eval_dir = Path("/mnt/halo/evals") / run_name
            vol_eval_dir.mkdir(parents=True, exist_ok=True)
            shutil.copy2(out_json, vol_eval_dir / f"pqc_{split}_seed{seed}.json")

        general_summary = None
        if run_general:
            gb_json = eval_dir / "general_bench.json"
            subprocess.run(
                [
                    "python3",
                    "-m",
                    "pqc.eval.run_general_bench",
                    "--model",
                    model,
                    "--base_url",
                    "http://127.0.0.1:8000/v1",
                    "--seed",
                    "2026",
                    "--workers",
                    str(workers),
                    "--out",
                    str(gb_json),
                ],
                cwd="/app",
                env=env_py,
                check=True,
            )
            general_summary = json.loads(gb_json.read_text())["summary"]
            try:
                api.upload_bucket_files(
                    "zlaabsi/halo-runs",
                    files=[(str(gb_json), f"evals/{run_name}/general_bench.json")],
                )
            except Exception as exc:  # noqa: BLE001
                print(f"[warn] general bucket upload failed: {exc}", flush=True)

        summaries = list(per_seed.values())
        fams = sorted(summaries[0]["by_family"].keys())
        agg = {
            "n_seeds": len(summaries),
            "task_success_mean_pct": round(statistics.mean(s["task_success_pct"] for s in summaries), 2),
            "task_success_std_pct": round(statistics.stdev(s["task_success_pct"] for s in summaries), 2)
            if len(summaries) > 1
            else 0.0,
            "mean_score": round(statistics.mean(s["mean_score"] for s in summaries), 4),
            "mean_completion_tokens": round(statistics.mean(s["mean_completion_tokens"] for s in summaries), 1),
            "by_family": {
                f: {
                    "mean_pct": round(statistics.mean(s["by_family"][f]["task_success_pct"] for s in summaries), 2),
                    "std_pct": round(statistics.stdev(s["by_family"][f]["task_success_pct"] for s in summaries), 2)
                    if len(summaries) > 1
                    else 0.0,
                }
                for f in fams
            },
            "static_flag_rates_mean_pct": {
                k: round(statistics.mean(s["static_flag_rates_pct"][k] for s in summaries), 2)
                for k in sorted(summaries[0]["static_flag_rates_pct"].keys())
            },
        }
        volume.commit()
        out = {
            "run_name": run_name,
            "model": model,
            "platform": "modal_h200",
            "bucket_prefix": f"hf://buckets/zlaabsi/halo-runs/evals/{run_name}/",
            "split": split,
            "gen_seed": gen_seed,
            "aggregate": agg,
            "per_seed": per_seed,
        }
        if general_summary is not None:
            out["general_bench"] = general_summary
        return out
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=15)
        except subprocess.TimeoutExpired:
            proc.kill()
        vllm_log.close()


@app.local_entrypoint()
def main(
    model: str = "google/gemma-4-26B-A4B-it",
    run_name: str = "modal_eval",
    split: str = "test",
    n_items: int = 240,
    gen_seed: int = 101,
    seeds: str = "1,2,3",
    workers: int = 24,
    max_turns: int = 5,
    max_tokens: int = 4096,
    run_general: bool = False,
    limit: int = 0,
    thinking: bool = False,
    out: str = "",
) -> None:
    res = run_vllm_eval.remote(
        model=model,
        run_name=run_name,
        split=split,
        n_items=n_items,
        gen_seed=gen_seed,
        seeds=seeds,
        workers=workers,
        max_turns=max_turns,
        max_tokens=max_tokens,
        run_general=run_general,
        limit=limit,
        thinking=thinking,
    )
    text = json.dumps(res, indent=2) + "\n"
    if out:
        p = Path(out)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    print(text)
