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
    (re.compile(r"/Users/[A-Za-z0-9_\-]+/"), "/home/user/"),
    (re.compile(r"/var/folders/[A-Za-z0-9_\-/]+/"), "/tmp/"),
    (re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}"), "[REDACTED_EMAIL]"),
]


def redact_text(text: str) -> str:
    out = text
    for pat, repl in SECRET_PATTERNS:
        out = pat.sub(repl, out)
    return out


def _redact_obj(obj: object) -> object:
    if isinstance(obj, str):
        return redact_text(obj)
    if isinstance(obj, list):
        return [_redact_obj(x) for x in obj]
    if isinstance(obj, dict):
        return {redact_text(str(k)): _redact_obj(v) for k, v in obj.items()}
    return obj


def sanitize_transcript(src: Path, dst: Path) -> dict[str, int]:
    rows_in = 0
    rows_out = 0
    dst.parent.mkdir(parents=True, exist_ok=True)
    with src.open("r", encoding="utf-8") as inf, dst.open("w", encoding="utf-8") as outf:
        for line in inf:
            if not line.strip():
                continue
            rows_in += 1
            obj = _redact_obj(json.loads(line))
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
