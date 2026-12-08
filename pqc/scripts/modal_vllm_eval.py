# SPDX-License-Identifier: Apache-2.0
"""Modal serverless vLLM evaluator for PQC Frontier Agentic tasks (1x H200 or B200).

Follows Halo 1.3.0 human-docs/modal.md §Serving with vLLM:
- Uses public.ecr.aws/whitecircle/halo:vllm-0.32.0-1.3.0
- Installs matching modal client version to avoid grpclib sitecustomize collision
- Mounts local pqc/ and Gemma 4 chat template cleanly into /app
- Runs vllm serve + pqc/eval/run_eval.py for one or more seeds and returns JSON summary

Usage (after `modal setup` and `modal secret create huggingface-secret HF_TOKEN=...`):
    modal run pqc/scripts/modal_vllm_eval.py --model google/gemma-4-26B-A4B-it --seeds 1,2,3 --limit 0
"""

from __future__ import annotations

import json
import subprocess
import time
import urllib.request
from pathlib import Path

import modal

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
app = modal.App("halo-pqc-vllm-eval")

vllm_image = (
    modal.Image.from_registry("public.ecr.aws/whitecircle/halo:vllm-0.32.0-1.3.0")
    .entrypoint([])
    .run_commands(f"python3 -m pip install --no-cache-dir 'modal=={modal.__version__}'")
    .env(
        {
            "VLLM_SERVER_DEV_MODE": "0",
            "HF_HOME": "/mnt/halo/hf",
            "HF_DATASETS_CACHE": "/mnt/halo/hf/datasets",
            "TMPDIR": "/mnt/halo/tmp",
        }
    )
    .add_local_dir(str(REPO_ROOT / "pqc"), remote_path="/app/pqc")
    .add_local_dir(str(REPO_ROOT / "jinja-templates" / "gemma4"), remote_path="/app/jinja-templates/gemma4")
)

volume = modal.Volume.from_name("halo-runs", create_if_missing=True, version=2)


@app.function(
    image=vllm_image,
    gpu="H100",
    volumes={"/mnt/halo": volume},
    secrets=[modal.Secret.from_name("huggingface-secret")],
    timeout=3 * 3600,
)
def run_vllm_eval(
    model: str = "google/gemma-4-26B-A4B-it",
    split: str = "test",
    n_items: int = 240,
    gen_seed: int = 101,
    seeds: str = "1,2,3",
    max_turns: int = 5,
    max_tokens: int = 4096,
    limit: int = 0,
) -> dict:
    for subdir in ("hf", "hf/datasets", "tmp", "eval_results"):
        (Path("/mnt/halo") / subdir).mkdir(parents=True, exist_ok=True)

    tasks_file = Path(f"/mnt/halo/eval_results/{split}_seed{gen_seed}.jsonl")
    if not tasks_file.exists():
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
                "--out",
                str(tasks_file),
            ],
            cwd="/app",
            env={"PATH": "/usr/local/bin:/usr/bin:/bin", "PYTHONPATH": "/app"},
            check=True,
        )

    vllm_log = Path("/mnt/halo/eval_results/vllm_server.log").open("w")
    proc = subprocess.Popen(
        [
            "vllm",
            "serve",
            model,
            "--max-model-len",
            "16384",
            "--gpu-memory-utilization",
            "0.90",
            "--chat-template",
            "/app/jinja-templates/gemma4/gemma4-chat.jinja",
            "--enable-auto-tool-choice",
            "--tool-call-parser",
            "gemma4",
            "--reasoning-parser",
            "gemma4",
            "--port",
            "8000",
        ],
        stdout=vllm_log,
        stderr=subprocess.STDOUT,
    )
    try:
        ready = False
        for _ in range(240):
            if proc.poll() is not None:
                raise RuntimeError("vLLM server exited prematurely; check /mnt/halo/eval_results/vllm_server.log")
            try:
                with urllib.request.urlopen("http://127.0.0.1:8000/health", timeout=2) as r:
                    if r.status == 200:
                        ready = True
                        break
            except Exception:  # noqa: BLE001
                time.sleep(2)
        if not ready:
            raise RuntimeError("vLLM server failed to become healthy within 480s")

        summaries = {}
        for s_str in [x.strip() for x in seeds.split(",") if x.strip()]:
            seed = int(s_str)
            safe_model = model.replace("/", "__")
            out_json = Path(f"/mnt/halo/eval_results/{safe_model}_{split}_s{seed}.json")
            subprocess.run(
                [
                    "python3",
                    "/app/pqc/eval/run_eval.py",
                    "--tasks",
                    str(tasks_file),
                    "--model",
                    model,
                    "--base_url",
                    "http://127.0.0.1:8000/v1",
                    "--seed",
                    str(seed),
                    "--max_turns",
                    str(max_turns),
                    "--max_tokens",
                    str(max_tokens),
                    "--limit",
                    str(limit),
                    "--out",
                    str(out_json),
                ],
                cwd="/app",
                env={"PATH": "/usr/local/bin:/usr/bin:/bin", "PYTHONPATH": "/app"},
                check=True,
            )
            summaries[str(seed)] = json.loads(out_json.read_text())["summary"]
        volume.commit()
        return {"model": model, "split": split, "summaries": summaries}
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
    split: str = "test",
    n_items: int = 240,
    gen_seed: int = 101,
    seeds: str = "1,2,3",
    max_turns: int = 5,
    max_tokens: int = 4096,
    limit: int = 0,
) -> None:
    res = run_vllm_eval.remote(
        model=model,
        split=split,
        n_items=n_items,
        gen_seed=gen_seed,
        seeds=seeds,
        max_turns=max_turns,
        max_tokens=max_tokens,
        limit=limit,
    )
    print(json.dumps(res, indent=2))
