# SPDX-License-Identifier: Apache-2.0
"""Assemble, scrub, Jinja-verify, zero-contamination-audit, and package SFT v4 (4-Pillar Concise Crypto Curriculum)."""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
from collections import Counter
from pathlib import Path
from typing import Any

from jinja2 import BaseLoader, Environment

from pqc.crypto_v2.blocklist import audit_rows_against_sealed

_HOST_PATH_PATTERNS = [
    (re.compile(r"/Users/[^/\s'\",:;)}\]]+"), "/sandbox"),
    (re.compile(r"/private/var/folders/[^\s'\",:;)}\]]+"), "/sandbox"),
    (re.compile(r"/var/folders/[^\s'\",:;)}\]]+"), "/sandbox"),
    (re.compile(r"/tmp/pqc_sb_[^\s'\",:;)}\]]+"), "/sandbox"),
    (re.compile(r"/tmp/c1_ws_[^\s'\",:;)}\]]+"), "/sandbox"),
    (re.compile(r"/tmp/c2_og_[^\s'\",:;)}\]]+"), "/app"),
]


def _scrub_text(text: str) -> str:
    out = text
    for pat, repl in _HOST_PATH_PATTERNS:
        out = pat.sub(repl, out)
    return out


def _scrub_messages(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    cleaned: list[dict[str, Any]] = []
    for m in messages:
        mc = dict(m)
        if isinstance(mc.get("content"), str):
            mc["content"] = _scrub_text(mc["content"])
        if mc.get("tool_calls"):
            new_tcs = []
            for tc in mc["tool_calls"]:
                tc_c = dict(tc)
                fn = dict(tc_c.get("function") or {})
                if isinstance(fn.get("arguments"), str):
                    fn["arguments"] = _scrub_text(fn["arguments"])
                tc_c["function"] = fn
                new_tcs.append(tc_c)
            mc["tool_calls"] = new_tcs
        cleaned.append(mc)
    return cleaned


def _render_check_gemma4(template_path: Path, rows: list[dict[str, Any]]) -> dict[str, Any]:
    src = template_path.read_text(encoding="utf-8")
    env = Environment(loader=BaseLoader())

    def raise_exception(msg: str) -> None:
        raise ValueError(msg)

    env.globals["raise_exception"] = raise_exception
    tmpl = env.from_string(src)

    ok = 0
    errors: list[dict[str, Any]] = []
    char_lens: list[int] = []
    for idx, row in enumerate(rows):
        try:
            msgs = []
            for m in row["messages"]:
                mc = dict(m)
                if mc.get("tool_calls"):
                    parsed_tcs = []
                    for tc in mc["tool_calls"]:
                        fn = dict(tc["function"])
                        raw_args = fn.get("arguments", "{}")
                        args_obj = json.loads(raw_args) if isinstance(raw_args, str) else raw_args
                        if not isinstance(args_obj, dict):
                            raise ValueError(f"tool args not dict: {type(args_obj)}")
                        fn["arguments"] = args_obj
                        parsed_tcs.append({**tc, "function": fn})
                    mc["tool_calls"] = parsed_tcs
                msgs.append(mc)
            tools = json.loads(row["tools"]) if isinstance(row.get("tools"), str) else row.get("tools")
            rendered = tmpl.render(
                messages=msgs,
                tools=tools,
                bos_token="<bos>",
                add_generation_prompt=False,
            )
            if "<|turn>model\n" not in rendered:
                raise ValueError("missing <|turn>model\\n")
            if not rendered.rstrip().endswith("<turn|>"):
                raise ValueError(f"unclosed turn: {rendered[-40:]!r}")
            char_lens.append(len(rendered))
            ok += 1
        except Exception as exc:  # noqa: BLE001
            if len(errors) < 10:
                errors.append({"idx": idx, "task_id": row.get("task_id"), "error": f"{type(exc).__name__}: {exc}"})

    char_lens.sort()
    mean_c = round(sum(char_lens) / max(1, len(char_lens)), 1)
    p95 = char_lens[int(0.95 * (len(char_lens) - 1))] if char_lens else 0
    max_c = char_lens[-1] if char_lens else 0
    return {
        "rows_checked": len(rows),
        "rows_rendered_ok": ok,
        "render_errors": len(rows) - ok,
        "sample_errors": errors,
        "mean_rendered_chars": mean_c,
        "p95_rendered_chars": p95,
        "max_rendered_chars": max_c,
        "est_max_tokens": round(max_c / 3.5),
    }


def _load_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


def main() -> None:
    p = argparse.ArgumentParser(description="Assemble & strictly audit SFT v4 dataset.")
    p.add_argument("--inputs", nargs="+", required=True, type=Path)
    p.add_argument("--max-chars", type=int, default=20000)
    p.add_argument("--template", type=Path, default=Path("jinja-templates/gemma4/gemma4-chat.jinja"))
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--report", required=True, type=Path)
    args = p.parse_args()

    repo_root = Path(__file__).resolve().parent.parent.parent
    raw_rows: list[dict[str, Any]] = []
    for inp in args.inputs:
        raw_rows.extend(_load_jsonl(inp))

    kept: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    seen_sigs: set[str] = set()
    drops: Counter[str] = Counter()

    for r in raw_rows:
        tid = str(r.get("task_id") or "")
        if tid and tid in seen_ids:
            drops["duplicate_task_id"] += 1
            continue
        r = dict(r)
        r["messages"] = _scrub_messages(r["messages"])
        # Normalize tools field to JSON string or None (consistent Parquet/Arrow schema on HF)
        if isinstance(r.get("tools"), (list, dict)):
            r["tools"] = json.dumps(r["tools"], ensure_ascii=False)
        elif not r.get("tools"):
            r["tools"] = None

        raw_len = len(json.dumps(r["messages"], ensure_ascii=False))
        if raw_len > args.max_chars:
            drops["exceeds_max_chars"] += 1
            continue

        sig = hashlib.sha256(json.dumps(r["messages"], sort_keys=True).encode()).hexdigest()
        if sig in seen_sigs:
            drops["duplicate_signature"] += 1
            continue

        # Standardize column schema across all pillars
        clean_row = {
            "messages": r["messages"],
            "tools": r["tools"],
            "task_id": tid or f"row-{len(kept):05d}",
            "family": str(r.get("family", "unknown")),
            "source": str(r.get("source", "unknown")),
            "license": str(r.get("license", "Apache-2.0")),
            "generated_with": str(r.get("generated_with", "unknown")),
            "verified": bool(r.get("verified", True)),
            "grade": float(r.get("grade", 1.0)),
            "gen_seed": int(r.get("gen_seed", args.seed)),
            "tool_calls": int(r.get("tool_calls", 0)),
        }
        seen_ids.add(clean_row["task_id"])
        seen_sigs.add(sig)
        kept.append(clean_row)

    # Zero-contamination check against ALL sealed suites + CAB T1 stems
    contam = audit_rows_against_sealed(kept, repo_root, external_5gram_max=0.45)
    if contam["flagged_count"] > 0:
        flagged = set(contam["flagged_indices"])
        drops["contamination_filtered"] += len(flagged)
        kept = [r for i, r in enumerate(kept) if i not in flagged]
        contam = audit_rows_against_sealed(kept, repo_root, external_5gram_max=0.45)
    if not contam["clean"]:
        raise SystemExit(f"Contamination remains after filtering: {json.dumps(contam, indent=2)}")

    # Host path leak check
    leaks = sum(1 for r in kept if "/Users/" in json.dumps(r) or "/var/folders/" in json.dumps(r))
    if leaks > 0:
        raise SystemExit(f"Host path leaks found in {leaks} rows!")

    rng = random.Random(args.seed)
    rng.shuffle(kept)

    render_stats = _render_check_gemma4(args.template, kept)
    if render_stats["render_errors"] > 0:
        raise SystemExit(f"Jinja render errors: {json.dumps(render_stats, indent=2)}")

    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", encoding="utf-8") as fh:
        for r in kept:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")

    fam_counts = Counter(r["family"] for r in kept)
    pillar_map = {
        "T1_lattice_audit": "A_pqc",
        "T3_mlkem_debug": "A_pqc",
        "T4_protocol_migration": "A_pqc",
        "crypto_api_audit": "B_crypto_api",
        "crypto_ctf_exec": "C_cryptanalysis",
        "crypto_oracle_game": "C_cryptanalysis",
        "crypto_theory_mcq": "C_cryptanalysis",
        "general_oasst1": "D_general",
        "general_gsm8k": "D_general",
        "general_tool_use": "D_general",
        "general_ifeval_synth": "D_general",
    }
    pillar_counts = Counter(pillar_map.get(r["family"], "other") for r in kept)
    pillar_pcts = {k: round(100.0 * v / max(1, len(kept)), 2) for k, v in sorted(pillar_counts.items())}

    summary = {
        "out": str(args.out),
        "total_rows": len(kept),
        "by_pillar": dict(sorted(pillar_counts.items())),
        "by_pillar_pct": pillar_pcts,
        "by_family": dict(sorted(fam_counts.items())),
        "by_teacher": dict(Counter(r["generated_with"] for r in kept)),
        "drop_reasons": dict(drops),
        "host_path_leaks": leaks,
        "contamination_audit": {
            "clean": contam["clean"],
            "cab_stem_leaks": contam["cab_stem_leaks"],
            "suites": contam["suites"],
        },
        "gemma4_jinja_check": render_stats,
    }
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
