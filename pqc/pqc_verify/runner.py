# SPDX-License-Identifier: Apache-2.0
"""4-layer isolated Python code runner (bwrap when kernel permits + Linux nobody UID drop + CPython audit hook + path redaction)."""

from __future__ import annotations

import ast
import os
import platform
import re
import resource
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
PQC_LAB_DIR = REPO_ROOT / "pqc" / "pqc_lab"

_BWRAP_CHECKED = False
_BWRAP_AVAILABLE = False

_HOST_PATH_RE = re.compile(r"(?:/Users/[^/\s'\"]+|/var/folders/[^\s'\"]+|/tmp/pqc_sandbox_[^\s'\"]+)")


def _sanitize_output(text: str, work_str: str) -> str:
    """Replace host/temp paths with /sandbox so no host username or temp dir leaks into trajectories."""
    if not text:
        return ""
    out = text.replace(work_str, "/sandbox")
    out = _HOST_PATH_RE.sub("/sandbox", out)
    return out


def _probe_bwrap() -> bool:
    """Test once whether bubblewrap actually works in this kernel/container (K8s pods often block CLONE_NEWUSER)."""
    global _BWRAP_CHECKED, _BWRAP_AVAILABLE
    if _BWRAP_CHECKED:
        return _BWRAP_AVAILABLE
    _BWRAP_CHECKED = True
    if platform.system() != "Linux":
        _BWRAP_AVAILABLE = False
        return False
    bwrap_bin = shutil.which("bwrap")
    if not bwrap_bin:
        _BWRAP_AVAILABLE = False
        return False
    try:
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
        ]
        if Path("/lib64").exists():
            cmd.extend(["--ro-bind", "/lib64", "/lib64"])
        cmd.extend(["--tmpfs", "/tmp", "--proc", "/proc", "--dev", "/dev", sys.executable, "-c", "print('ok')"])
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=5)
        _BWRAP_AVAILABLE = r.returncode == 0 and "ok" in r.stdout
    except Exception:
        _BWRAP_AVAILABLE = False
    return _BWRAP_AVAILABLE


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


def _make_bootstrap_script(work_path: str, pkg_path: str, timeout_s: float, mem_mb: int) -> str:
    """Generate _boot.py setting per-process rlimits and an irremovable CPython audit hook before run.py."""
    cpu_lim = max(1, int(timeout_s) + 1)
    mem_bytes = int(mem_mb) * 1024 * 1024
    return f"""import os
import platform
import resource
import sys

try:
    resource.setrlimit(resource.RLIMIT_CPU, ({cpu_lim}, {cpu_lim}))
    resource.setrlimit(resource.RLIMIT_FSIZE, (16 * 1024 * 1024, 16 * 1024 * 1024))
    if platform.system() == "Linux":
        resource.setrlimit(resource.RLIMIT_AS, ({mem_bytes}, {mem_bytes}))
except Exception:
    pass

_WORK = os.path.realpath({work_path!r})
_PKG = os.path.realpath({pkg_path!r})
_ALLOWED_PREFIXES = tuple(
    os.path.realpath(p)
    for p in (
        _WORK,
        _PKG,
        sys.prefix,
        sys.base_prefix,
        sys.exec_prefix,
        sys.base_exec_prefix,
        "/usr/lib",
        "/usr/local/lib",
        "/lib",
        "/lib64",
    )
    if p
)
_FORBIDDEN_SUBSTRS = (
    "test.jsonl",
    "train.jsonl",
    "val.jsonl",
    "fresh_",
    "third_party",
    "pqc/data",
    "/outputs",
    "/proc/",
    "/.env",
    "formal_math",
)

def _path_allowed(raw_path):
    if not isinstance(raw_path, (str, bytes, os.PathLike)):
        return True
    try:
        p_str = os.fsdecode(raw_path)
    except Exception:
        return False
    if p_str in ("/dev/urandom", "/dev/random", "/dev/null"):
        return True
    low = p_str.lower()
    for bad in _FORBIDDEN_SUBSTRS:
        if bad in low:
            return False
    rp = os.path.realpath(p_str)
    for bad in _FORBIDDEN_SUBSTRS:
        if bad in rp.lower():
            return False
    return any(rp == pref or rp.startswith(pref + os.sep) for pref in _ALLOWED_PREFIXES)

def _audit_hook(event, args):
    if event in ("subprocess.Popen", "os.system", "os.posix_spawn", "os.exec", "os.fork", "os.forkpty"):
        raise PermissionError(f"Sandbox blocks process creation: {{event}}")
    if event.startswith("socket.") or event.startswith("ctypes."):
        raise PermissionError(f"Sandbox blocks {{event}}")
    if event in ("open", "os.listdir", "os.scandir", "os.chdir", "os.remove", "os.unlink", "os.rename", "os.mkdir"):
        if args and not _path_allowed(args[0]):
            raise PermissionError(f"Sandbox blocks filesystem access: {{event}}")
        if event == "open" and len(args) >= 2 and isinstance(args[1], str):
            mode = args[1]
            if any(c in mode for c in ("w", "a", "x", "+")):
                if args and isinstance(args[0], (str, bytes, os.PathLike)):
                    if not os.path.realpath(os.fsdecode(args[0])).startswith(_WORK + os.sep):
                        raise PermissionError("Sandbox blocks write outside /sandbox")

sys.dont_write_bytecode = True
sys.path[:0] = [{work_path!r}, {pkg_path!r}]
_code_src = open({f'{work_path}/run.py'!r}, encoding='utf-8').read()
sys.addaudithook(_audit_hook)
exec(compile(_code_src, '/sandbox/run.py', 'exec'), {{'__name__': '__main__'}})
"""


def run_python_sandbox(
    code: str,
    extra_files: dict[str, str] | None = None,
    timeout_s: float = 10.0,
    mem_mb: int = 1024,
    prefer_bwrap: bool = True,
    redact_target_fn: str | None = None,
) -> dict[str, object]:
    """Execute Python code in a disposable isolated workspace with pqc.pqc_lab importable.

    Defense-in-depth:
    1. Auto-probed bubblewrap (`--unshare-all`) when kernel permits user namespaces.
    2. Linux `uid=65534` (`nobody`) privilege drop when host runs as `root` (e.g. HF Jobs containers).
    3. Irremovable CPython `sys.addaudithook` blocking FS reads outside work/stdlib, subprocess, socket, ctypes.
    4. AST redaction of T3 `target_fn` + host-path scrubbing in stdout/stderr.
    """
    with tempfile.TemporaryDirectory(prefix="pqc_sandbox_") as tmp:
        work = Path(tmp)
        drop_nobody = platform.system() == "Linux" and os.geteuid() == 0
        if drop_nobody:
            os.chmod(work, 0o755)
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

        if drop_nobody:
            for root_dir, dirs, files in os.walk(work):
                os.chmod(root_dir, 0o755)
                for fn in files:
                    os.chmod(os.path.join(root_dir, fn), 0o644)

        env = {
            "PATH": "/usr/bin:/bin:/usr/local/bin",
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONHASHSEED": "0",
            "OMP_NUM_THREADS": "1",
            "OPENBLAS_NUM_THREADS": "1",
            "MKL_NUM_THREADS": "1",
            "NUMEXPR_NUM_THREADS": "1",
        }
        use_bwrap = prefer_bwrap and _probe_bwrap()
        if use_bwrap:
            work_path_in_sandbox = "/work"
            pkg_path_in_sandbox = "/work/sandbox_pkg"
        else:
            work_path_in_sandbox = str(work)
            pkg_path_in_sandbox = str(pkg_root)

        boot_path = work / "_boot.py"
        boot_path.write_text(
            _make_bootstrap_script(work_path_in_sandbox, pkg_path_in_sandbox, timeout_s, mem_mb),
            encoding="utf-8",
        )
        if drop_nobody:
            os.chmod(boot_path, 0o644)

        run_kwargs: dict[str, object] = {}
        if use_bwrap:
            bwrap_bin = shutil.which("bwrap") or "bwrap"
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
            ]
            if Path("/lib64").exists():
                cmd.extend(["--ro-bind", "/lib64", "/lib64"])
            cmd.extend(
                [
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
            )
        else:
            cmd = [sys.executable, "-I", str(boot_path)]
            if drop_nobody:
                run_kwargs = {"user": 65534, "group": 65534, "extra_groups": []}

        try:
            proc = subprocess.run(
                cmd,
                cwd=str(work),
                env=env,
                capture_output=True,
                text=True,
                timeout=timeout_s,
                **run_kwargs,
            )
            return {
                "returncode": proc.returncode,
                "stdout": _sanitize_output(proc.stdout[:524288], str(work)),
                "stderr": _sanitize_output(proc.stderr[:16384], str(work)),
                "timed_out": False,
                "isolation": "bwrap+audithook" if use_bwrap else ("nobody+audithook" if drop_nobody else "audithook"),
            }
        except subprocess.TimeoutExpired as exc:
            return {
                "returncode": -1,
                "stdout": _sanitize_output((exc.stdout or "")[:8192] if isinstance(exc.stdout, str) else "", str(work)),
                "stderr": f"TIMEOUT after {timeout_s}s",
                "timed_out": True,
                "isolation": "bwrap+audithook" if use_bwrap else ("nobody+audithook" if drop_nobody else "audithook"),
            }
        except OSError as exc:
            return {
                "returncode": -1,
                "stdout": "",
                "stderr": f"SANDBOX_OS_ERROR: {type(exc).__name__}: {exc}",
                "timed_out": False,
                "isolation": "bwrap+audithook" if use_bwrap else ("nobody+audithook" if drop_nobody else "audithook"),
            }
