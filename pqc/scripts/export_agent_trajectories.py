# SPDX-License-Identifier: Apache-2.0
"""Sanitize and export coding-agent conversation trajectories for open-source submission (zero secrets/PII)."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

SECRET_PATTERNS = [
    (re.compile(r"hf_[A-Za-z0-9]{16,}"), "[REDACTED_HF_TOKEN]"),
    (re.compile(r"wc-[A-Za-z0-9_\-]{16,}"), "[REDACTED_WC_KEY]"),
    (re.compile(r"sk-[A-Za-z0-9_\-]{16,}"), "[REDACTED_API_KEY]"),
    (re.compile(r"ak-[A-Za-z0-9_\-]{16,}"), "[REDACTED_MODAL_KEY]"),
    (re.compile(r"as-[A-Za-z0-9_\-]{16,}"), "[REDACTED_MODAL_SECRET]"),
    (re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}"), "[REDACTED_GH_TOKEN]"),
    (re.compile(r"github_pat_[A-Za-z0-9_]{20,}"), "[REDACTED_GH_TOKEN]"),
    (re.compile(r"AIza[0-9A-Za-z_\-]{30,}"), "[REDACTED_GCP_KEY]"),
    (re.compile(r"AKIA[0-9A-Z]{16}"), "[REDACTED_AWS_KEY]"),
    (re.compile(r"v1\.[A-Za-z0-9_\-\.]{40,}"), "[REDACTED_NEBIUS_KEY]"),
    (re.compile(r"eyJ[A-Za-z0-9_\-]{20,}\.[A-Za-z0-9_\-]{20,}\.[A-Za-z0-9_\-]{10,}"), "[REDACTED_JWT]"),
    (re.compile(r"Bearer\s+[A-Za-z0-9_\-\.]{16,}"), "Bearer [REDACTED]"),
    (re.compile(r"-----BEGIN [A-Z0-9 ]+PRIVATE KEY-----[\s\S]*?-----END [A-Z0-9 ]+PRIVATE KEY-----"), "[REDACTED_PRIVATE_KEY]"),
    (re.compile(r"data:image/[a-zA-Z0-9.+\-]+;base64,[A-Za-z0-9+/=\s]{200,}"), "[REDACTED_BASE64_IMAGE]"),
    (re.compile(r"/Users/[A-Za-z0-9_\-]+"), "/home/user"),
    (re.compile(r"/var/folders/[A-Za-z0-9_\-/]+/"), "/tmp/"),
    (re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}"), "[REDACTED_EMAIL]"),
]

_B64_RE = re.compile(r"^[A-Za-z0-9+/=\s]{2000,}$")


def redact_text(text: str, extra_secrets: list[str] | None = None) -> str:
    out = text
    if extra_secrets:
        for sec in extra_secrets:
            if sec and len(sec) >= 12 and sec in out:
                out = out.replace(sec, "[REDACTED_ENV_SECRET]")
    for pat, repl in SECRET_PATTERNS:
        out = pat.sub(repl, out)
    return out


def _redact_obj(obj: object, extra_secrets: list[str] | None = None) -> object:
    if isinstance(obj, str):
        if len(obj) >= 2000 and _B64_RE.match(obj):
            return "[REDACTED_BASE64_BLOB]"
        return redact_text(obj, extra_secrets)
    if isinstance(obj, list):
        return [_redact_obj(x, extra_secrets) for x in obj]
    if isinstance(obj, dict):
        if obj.get("type") == "base64" and isinstance(obj.get("data"), str) and len(obj["data"]) > 200:
            cleaned = {redact_text(str(k), extra_secrets): _redact_obj(v, extra_secrets) for k, v in obj.items() if k != "data"}
            cleaned["data"] = "[REDACTED_BASE64_IMAGE]"
            return cleaned
        return {redact_text(str(k), extra_secrets): _redact_obj(v, extra_secrets) for k, v in obj.items()}
    return obj


def sanitize_transcript(src: Path, dst: Path, extra_secrets: list[str] | None = None) -> dict[str, int]:
    rows_in = 0
    rows_out = 0
    dst.parent.mkdir(parents=True, exist_ok=True)
    with src.open("r", encoding="utf-8") as inf, dst.open("w", encoding="utf-8") as outf:
        for line in inf:
            if not line.strip():
                continue
            rows_in += 1
            obj = _redact_obj(json.loads(line), extra_secrets)
            outf.write(json.dumps(obj, ensure_ascii=False) + "\n")
            rows_out += 1
    return {"rows_in": rows_in, "rows_out": rows_out}


def main() -> None:
    p = argparse.ArgumentParser(description="Export secret-redacted coding agent trajectory JSONL.")
    p.add_argument("--input", required=True, type=Path)
    p.add_argument("--out", required=True, type=Path)
    args = p.parse_args()
    stats = sanitize_transcript(args.input, args.out)
    print(json.dumps({"out": str(args.out), **stats}, indent=2))


if __name__ == "__main__":
    main()
