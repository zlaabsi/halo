# SPDX-License-Identifier: Apache-2.0
"""Modal 1x H200 runner for sealed external crypto benchmarks (CryptoBench + AICrypto MCQ).

Usage:
    MODAL_IMAGE_BUILDER_VERSION=2025.06 modal run pqc/scripts/modal_external_eval.py \
      --model google/gemma-4-26B-A4B-it --out pqc/results/ext_base_cb_mcq.json
"""

from __future__ import annotations

import json
import os
import subprocess
import time
import urllib.request
from pathlib import Path

import modal

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
app = modal.App("halo-pqc-external-crypto-eval")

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
    timeout=3600,
)
def run_external_eval(model: str, workers: int = 24, thinking: bool = False) -> dict:
    volume.reload()
    for subdir in ("hf", "hf/datasets", "eval_results"):
        (Path("/mnt/halo") / subdir).mkdir(parents=True, exist_ok=True)
    eval_dir = Path("/tmp/ext_eval")
    eval_dir.mkdir(parents=True, exist_ok=True)
    tmpl = "/app/jinja-templates/gemma4/gemma4-reasoning-effort.jinja" if thinking else "/app/jinja-templates/gemma4/gemma4-chat.jinja"
    vllm_log = (eval_dir / "vllm.log").open("w")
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
            tmpl,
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
                tail = (eval_dir / "vllm.log").read_text()[-2500:]
                raise RuntimeError(f"vLLM exited prematurely:\n{tail}")
            try:
                with urllib.request.urlopen("http://127.0.0.1:8000/health", timeout=2) as r:
                    if r.status == 200:
                        ready = True
                        print(f"[modal-ext] vLLM ready after {i * 2}s", flush=True)
                        break
            except Exception:  # noqa: BLE001
                time.sleep(2)
        if not ready:
            raise RuntimeError("vLLM failed to become healthy within 600s")

        out_json = eval_dir / "ext_cb_mcq.json"
        subprocess.run(
            [
                "python3",
                "-m",
                "pqc.eval.run_external_crypto_bench",
                "--model",
                model,
                "--base_url",
                "http://127.0.0.1:8000/v1",
                "--workers",
                str(workers),
                "--out",
                str(out_json),
            ],
            cwd="/app",
            env={**os.environ, "PYTHONPATH": "/app"},
            check=True,
        )
        volume.commit()
        return json.loads(out_json.read_text(encoding="utf-8"))
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=15)
        except subprocess.TimeoutExpired:
            proc.kill()
        vllm_log.close()


@app.local_entrypoint()
def main(model: str = "google/gemma-4-26B-A4B-it", workers: int = 24, thinking: bool = False, out: str = "") -> None:
    res = run_external_eval.remote(model=model, workers=workers, thinking=thinking)
    if out:
        p = Path(out)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(res, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(res["summary"], indent=2))
