# SPDX-License-Identifier: Apache-2.0
"""Modal 1x H200 runner for Phase 0B sealed agentic crypto benchmarks:
  - AICrypto Static CTF (74 executable Python crypto challenges)
  - CryptanalysisBench T1 (49 official C + FastAPI security game tasks)

vLLM serves on port 8001 so port 8000 remains free for CryptanalysisBench's official game_controller!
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
app = modal.App("halo-pqc-phase0b-agentic-crypto")

agentic_image = (
    modal.Image.from_registry("public.ecr.aws/whitecircle/halo:vllm-0.32.0-1.3.0")
    .entrypoint([])
    .apt_install(
        "gcc", "g++", "make", "git", "unzip", "zip", "xz-utils", "bzip2", "patch", "pkg-config",
        "libgmp-dev", "libmpfr-dev", "libmpc-dev", "libssl-dev", "cmake", "curl",
    )
    .run_commands(
        "ln -sf $(which python3) /usr/local/bin/python && python --version",
        (
            f"python3 -m pip install --no-cache-dir 'modal=={modal.__version__}' "
            "datasets 'huggingface-hub>=2.0.0' brotli zstandard "
            "fastapi uvicorn requests pydantic pyyaml sympy gmpy2 pycryptodome scipy"
        ),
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
        remote_path="/app_src/pqc",
        ignore=["results/**", "data/**", "__pycache__/**", "**/__pycache__/**"],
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
    image=agentic_image,
    gpu="H200",
    volumes={"/mnt/halo": volume},
    secrets=_secrets(),
    timeout=3 * 3600,
)
def run_phase0b(
    model: str,
    run_ctf: bool = True,
    run_cab: bool = True,
    ctf_limit: int = 0,
    cab_limit: int = 0,
    ctf_turns: int = 8,
    cab_turns: int = 12,
    thinking: bool = False,
) -> dict:
    volume.reload()
    for subdir in ("hf", "hf/datasets", "eval_results"):
        (Path("/mnt/halo") / subdir).mkdir(parents=True, exist_ok=True)
    eval_dir = Path("/tmp/phase0b_out")
    eval_dir.mkdir(parents=True, exist_ok=True)
    tmpl = "/app_src/jinja-templates/gemma4/gemma4-reasoning-effort.jinja" if thinking else "/app_src/jinja-templates/gemma4/gemma4-chat.jinja"

    # Serve vLLM on port 8001 so CryptanalysisBench game_controller owns port 8000!
    vllm_log = (eval_dir / "vllm.log").open("w")
    proc = subprocess.Popen(
        [
            "vllm",
            "serve",
            model,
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
                with urllib.request.urlopen("http://127.0.0.1:8001/health", timeout=2) as r:
                    if r.status == 200:
                        ready = True
                        print(f"[phase0b] vLLM ready on :8001 after {i * 2}s", flush=True)
                        break
            except Exception:  # noqa: BLE001
                time.sleep(2)
        if not ready:
            raise RuntimeError("vLLM failed to become healthy within 600s")

        env_py = {**os.environ, "PYTHONPATH": "/app_src"}
        result: dict = {"model": model}

        if run_ctf:
            ctf_out = eval_dir / "aicrypto_ctf.json"
            subprocess.run(
                [
                    "python3",
                    "-m",
                    "pqc.eval.run_aicrypto_ctf",
                    "--model",
                    model,
                    "--base_url",
                    "http://127.0.0.1:8001/v1",
                    "--cache_dir",
                    "/mnt/halo/aicrypto_ctf",
                    "--max_turns",
                    str(ctf_turns),
                    "--workers",
                    "16",
                    "--limit",
                    str(ctf_limit),
                    "--out",
                    str(ctf_out),
                ],
                cwd="/app_src",
                env=env_py,
                check=True,
            )
            result["aicrypto_ctf"] = json.loads(ctf_out.read_text(encoding="utf-8"))

        if run_cab:
            cab_out = eval_dir / "cryptanalysis_bench_t1.json"
            subprocess.run(
                [
                    "python3",
                    "-m",
                    "pqc.eval.run_cryptanalysis_bench",
                    "--model",
                    model,
                    "--base_url",
                    "http://127.0.0.1:8001/v1",
                    "--repo_dir",
                    "/tmp/cryptanalysis-benchmark",
                    "--tier",
                    "T1",
                    "--max_turns",
                    str(cab_turns),
                    "--limit",
                    str(cab_limit),
                    "--out",
                    str(cab_out),
                ],
                cwd="/app_src",
                env=env_py,
                check=True,
            )
            result["cryptanalysis_bench_t1"] = json.loads(cab_out.read_text(encoding="utf-8"))

        volume.commit()
        return result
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
    run_ctf: bool = True,
    run_cab: bool = True,
    ctf_limit: int = 0,
    cab_limit: int = 0,
    ctf_turns: int = 8,
    cab_turns: int = 12,
    thinking: bool = False,
    out: str = "",
) -> None:
    res = run_phase0b.remote(
        model=model,
        run_ctf=run_ctf,
        run_cab=run_cab,
        ctf_limit=ctf_limit,
        cab_limit=cab_limit,
        ctf_turns=ctf_turns,
        cab_turns=cab_turns,
        thinking=thinking,
    )
    if out:
        p = Path(out)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(res, indent=2) + "\n", encoding="utf-8")
    summary = {k: v["summary"] for k, v in res.items() if isinstance(v, dict) and "summary" in v}
    print(json.dumps(summary, indent=2))
