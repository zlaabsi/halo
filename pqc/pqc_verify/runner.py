# SPDX-License-Identifier: Apache-2.0
"""Isolated Python code runner using bubblewrap when available or resource-limited subprocess."""

from __future__ import annotations

import ast
import os
import platform
import resource
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
PQC_LAB_DIR = REPO_ROOT / "pqc" / "pqc_lab"


def _redact_function_in_file(py_path: Path, fn_name: str) -> None:
    """Replace target function body with NotImplementedError so sandbox cannot inspect or delegate to it."""
    src = py_path.read_text(encoding="utf-8")
    try:
        tree = ast.parse(src)
    except SyntaxError:
        return
    lines = src.splitlines(keepends=True)
    targets = [
        node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == fn_name
    ]
    if not targets:
        return
    for node in sorted(targets, key=lambda n: n.lineno, reverse=True):
        body_start = node.body[0].lineno - 1
        end = node.end_lineno or body_start + 1
        stub = f"    raise NotImplementedError('Target function {fn_name} is redacted in sandbox')\n"
        lines[body_start:end] = [stub]
    py_path.write_text("".join(lines), encoding="utf-8")


def _set_limits(timeout_s: float, mem_mb: int) -> None:
    cpu_lim = max(1, int(timeout_s) + 1)
    resource.setrlimit(resource.RLIMIT_CPU, (cpu_lim, cpu_lim))
    resource.setrlimit(resource.RLIMIT_FSIZE, (16 * 1024 * 1024, 16 * 1024 * 1024))
    if platform.system() == "Linux":
        mem_bytes = mem_mb * 1024 * 1024
        resource.setrlimit(resource.RLIMIT_AS, (mem_bytes, mem_bytes))
        resource.setrlimit(resource.RLIMIT_NPROC, (32, 32))


def run_python_sandbox(
    code: str,
    extra_files: dict[str, str] | None = None,
    timeout_s: float = 10.0,
    mem_mb: int = 1024,
    prefer_bwrap: bool = True,
    redact_target_fn: str | None = None,
) -> dict[str, object]:
    """Execute Python code in a disposable workspace with pqc.pqc_lab importable.

    No host environment variables or secrets are passed to the child process.
    When `redact_target_fn` is set (T3 tasks), its body is stripped from the sandbox copy of pqc_lab.
    """
    with tempfile.TemporaryDirectory(prefix="pqc_sandbox_") as tmp:
        work = Path(tmp)
        # Expose a clean copy of pqc/pqc_lab (never pqc/third_party expected results!)
        pkg_root = work / "sandbox_pkg"
        (pkg_root / "pqc").mkdir(parents=True, exist_ok=True)
        (pkg_root / "pqc" / "__init__.py").write_text("")
        shutil.copytree(PQC_LAB_DIR, pkg_root / "pqc" / "pqc_lab")
        if redact_target_fn:
            for mod_file in ("mlkem.py", "hybrid.py", "x25519.py"):
                _redact_function_in_file(pkg_root / "pqc" / "pqc_lab" / mod_file, redact_target_fn)

        script_path = work / "run.py"
        script_path.write_text(code, encoding="utf-8")
        if extra_files:
            for rel, content in extra_files.items():
                dest = (work / rel).resolve()
                if not str(dest).startswith(str(work.resolve())):
                    raise ValueError(f"Path escape refused: {rel}")
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_text(content, encoding="utf-8")

        env = {
            "PATH": "/usr/bin:/bin:/usr/local/bin",
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONHASHSEED": "0",
        }
        bwrap_bin = shutil.which("bwrap") if (prefer_bwrap and platform.system() == "Linux") else None
        if bwrap_bin:
            work_path_in_sandbox = "/work"
            pkg_path_in_sandbox = "/work/sandbox_pkg"
        else:
            work_path_in_sandbox = str(work)
            pkg_path_in_sandbox = str(pkg_root)

        bootstrap = (
            "import sys\n"
            f"sys.path[:0] = [{work_path_in_sandbox!r}, {pkg_path_in_sandbox!r}]\n"
            f"exec(compile(open({f'{work_path_in_sandbox}/run.py'!r}, encoding='utf-8').read(), 'run.py', 'exec'), {{'__name__': '__main__'}})\n"
        )
        boot_path = work / "_boot.py"
        boot_path.write_text(bootstrap, encoding="utf-8")

        if bwrap_bin:
            cmd = [
                bwrap_bin,
                "--unshare-all",
                "--die-with-parent",
                "--ro-bind",
                "/usr",
                "/usr",
                "--ro-bind",
                "/lib",
                "/lib",
                "--ro-bind",
                "/bin",
                "/bin",
                "--bind",
                str(work),
                "/work",
                "--chdir",
                "/work",
                "--tmpfs",
                "/tmp",
                "--proc",
                "/proc",
                "--dev",
                "/dev",
                sys.executable,
                "-I",
                "/work/_boot.py",
            ]
        else:
            cmd = [sys.executable, "-I", str(boot_path)]

        try:
            proc = subprocess.run(
                cmd,
                cwd=str(work),
                env=env,
                capture_output=True,
                text=True,
                timeout=timeout_s,
                preexec_fn=(lambda: _set_limits(timeout_s, mem_mb)) if not bwrap_bin else None,
            )
            return {
                "returncode": proc.returncode,
                "stdout": proc.stdout[:524288],
                "stderr": proc.stderr[:16384],
                "timed_out": False,
            }
        except subprocess.TimeoutExpired as exc:
            return {
                "returncode": -1,
                "stdout": (exc.stdout or "")[:8192] if isinstance(exc.stdout, str) else "",
                "stderr": f"TIMEOUT after {timeout_s}s",
                "timed_out": True,
            }
