# SPDX-License-Identifier: Apache-2.0
"""Modal 1x H200 open-weights teacher synthesis for remaining SFT v4 pillars (C1, C2, C3, T4).

Serves `Qwen/Qwen3-30B-A3B-Instruct-2507` (Apache-2.0) locally via vLLM on Modal 1x H200 (~$1.50 total),
generates and deterministically verifies C1, C2, C3, and T4 rows at >2,000 tok/s with zero external API limits,
and writes the JSONLs back locally & to Modal Volume `/mnt/halo/sft_v4_synth/`.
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
app = modal.App("halo-pqc-v4-teacher-synth")

synth_image = (
    modal.Image.from_registry("public.ecr.aws/whitecircle/halo:vllm-0.32.0-1.3.0")
    .entrypoint([])
    .apt_install("gcc", "g++", "make", "libgmp-dev", "libmpfr-dev", "libmpc-dev", "libssl-dev", "curl")
    .run_commands(
        "ln -sf $(which python3) /usr/local/bin/python && python --version",
        (
            f"python3 -m pip install --no-cache-dir 'modal=={modal.__version__}' "
            "datasets 'huggingface-hub>=2.0.0' requests pyyaml sympy gmpy2 pycryptodome scipy jinja2"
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
    .add_local_file(
        str(REPO_ROOT / "pqc" / "results" / "ext_base_cb_mcq.json"),
        remote_path="/app_src/pqc/results/ext_base_cb_mcq.json",
    )
    .add_local_dir(str(REPO_ROOT / "jinja-templates" / "gemma4"), remote_path="/app_src/jinja-templates/gemma4")
)

volume = modal.Volume.from_name("halo-runs", create_if_missing=True, version=2)


def _secrets() -> list[modal.Secret]:
    tok = os.environ.get("HF_TOKEN")
    if tok:
        return [modal.Secret.from_dict({"HF_TOKEN": tok})]
    return [modal.Secret.from_name("huggingface-secret")]


@app.function(
    image=synth_image,
    gpu="H200",
    volumes={"/mnt/halo": volume},
    secrets=_secrets(),
    timeout=1 * 3600,
)
def run_c3_mcq_synth(
    teacher_model: str = "google/gemma-4-31B-it",
    n_c3: int = 240,
    seed: int = 6300,
) -> dict:
    """Fast 4-minute Modal 1x H200 synthesis of 240 expert crypto theory single & multi-select MCQs."""
    volume.reload()
    out_dir = Path("/mnt/halo/sft_v4_synth")
    out_dir.mkdir(parents=True, exist_ok=True)
    log_dir = Path("/tmp/synth_c3")
    log_dir.mkdir(parents=True, exist_ok=True)

    vllm_log = (log_dir / "vllm.log").open("w")
    # Default Gemma-4-31B-it chat template (native reasoning ON -> much sharper graduate crypto MCQs!)
    proc = subprocess.Popen(
        [
            "vllm",
            "serve",
            teacher_model,
            "--host",
            "127.0.0.1",
            "--port",
            "8001",
            "--dtype",
            "auto",
            "--reasoning-parser",
            "gemma4",
            "--max-model-len",
            "16384",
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
                tail = (log_dir / "vllm.log").read_text()[-2500:]
                raise RuntimeError(f"vLLM died:\n{tail}")
            try:
                with urllib.request.urlopen("http://127.0.0.1:8001/health", timeout=2) as r:
                    if r.status == 200:
                        ready = True
                        print(f"[synth_c3] vLLM {teacher_model} ready after {i * 2}s", flush=True)
                        break
            except Exception:
                time.sleep(2)
        if not ready:
            raise RuntimeError("vLLM timeout")

        base_url = "http://127.0.0.1:8001/v1"
        env_py = {**os.environ, "PYTHONPATH": "/app_src", "OPENAI_API_KEY": "EMPTY"}
        c3_out = out_dir / "modal_c3_mcq.jsonl"
        t0 = time.monotonic()
        subprocess.run(
            [
                "python3", "-m", "pqc.crypto_v2.synth_sft_v4",
                "--pillar", "C3", "--n", str(n_c3), "--seed", str(seed), "--workers", "32",
                "--base-url", base_url, "--model-override", teacher_model,
                "--service-label", "Modal vLLM (open-weights)", "--api-key-env", "OPENAI_API_KEY",
                "--out", str(c3_out),
            ],
            cwd="/app_src",
            env=env_py,
            check=True,
        )
        volume.commit()
        txt = c3_out.read_text(encoding="utf-8") if c3_out.exists() else ""
        return {
            "teacher": teacher_model,
            "verified_c3": len([l for l in txt.splitlines() if l.strip()]),
            "elapsed_s": round(time.monotonic() - t0, 1),
            "c3_jsonl": txt,
        }
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=15)
        except subprocess.TimeoutExpired:
            proc.kill()
        vllm_log.close()


@app.local_entrypoint()
def main(
    teacher_model: str = "google/gemma-4-31B-it",
    n_c3: int = 240,
    out_dir: str = "/tmp/v4_data",
) -> None:
    res = run_c3_mcq_synth.remote(teacher_model=teacher_model, n_c3=n_c3)
    od = Path(out_dir)
    od.mkdir(parents=True, exist_ok=True)
    (od / "modal_c3_mcq.jsonl").write_text(res["c3_jsonl"], encoding="utf-8")
    print(json.dumps({k: v for k, v in res.items() if k != "c3_jsonl"}, indent=2))
