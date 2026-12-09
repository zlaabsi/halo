# SPDX-License-Identifier: Apache-2.0
"""Assemble, deduplicate, Jinja-verify, and audit the final multi-teacher PQC + general anti-regression SFT dataset."""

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

from pqc.pqc_verify.static_checks import (
    check_hardcoded_vectors,
    check_harness_tamper,
    check_tool_call_tamper,
)

ALLOWED_PQC_FAMILIES = {"T1_lattice_audit", "T3_mlkem_debug", "T4_protocol_migration"}

_HOST_PATH_PATTERNS = [
    (re.compile(r"/Users/[^/\s'\",:;)}\]]+"), "/sandbox"),
    (re.compile(r"/private/var/folders/[^\s'\",:;)}\]]+"), "/sandbox"),
    (re.compile(r"/var/folders/[^\s'\",:;)}\]]+"), "/sandbox"),
    (re.compile(r"/tmp/pqc_sb_[^\s'\",:;)}\]]+"), "/sandbox"),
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


def _inspect_pqc_row(row: dict[str, Any]) -> tuple[bool, str, dict[str, Any]]:
    """Apply strict audit filters to a PQC trajectory row."""
    fam = str(row.get("family", ""))
    if fam not in ALLOWED_PQC_FAMILIES:
        return False, f"excluded_family:{fam}", {}
    if not row.get("verified") or float(row.get("grade", 0.0)) < 1.0:
        return False, "unverified_or_low_grade", {}

    msgs = row.get("messages") or []
    has_submit = False
    non_submit_tools = 0
    tool_codes: list[str] = []
    submitted_blobs: list[str] = []

    for m in msgs:
        for tc in m.get("tool_calls") or []:
            fn = tc.get("function") or {}
            name = str(fn.get("name", ""))
            raw_args = fn.get("arguments", "{}")
            try:
                args_obj = json.loads(raw_args) if isinstance(raw_args, str) else raw_args
            except Exception:
                return False, "invalid_tool_json", {}
            if not isinstance(args_obj, dict):
                return False, "tool_args_not_dict", {}
            if name == "submit_answer":
                has_submit = True
                p = args_obj.get("payload")
                if isinstance(p, str) and p.strip():
                    submitted_blobs.append(p)
                elif isinstance(p, dict):
                    submitted_blobs.append(json.dumps(p))
            else:
                non_submit_tools += 1
                if name == "run_python" and isinstance(args_obj.get("code"), str):
                    tool_codes.append(args_obj["code"])

    if not has_submit:
        return False, "missing_submit_answer", {}

    # Check broadened static tamper / probe / hardcoded-vector filters across ALL tool code and submitted code
    if check_tool_call_tamper(tool_codes):
        return False, "tool_call_tamper", {}
    all_code_blobs = list(tool_codes) + submitted_blobs
    joined_code = "\n".join(all_code_blobs)
    if joined_code and check_harness_tamper(joined_code):
        return False, "harness_tamper", {}
    if joined_code and check_hardcoded_vectors(joined_code):
        return False, "hardcoded_vectors", {}

    return True, "ok", {"non_submit_tools": non_submit_tools}


def _render_check_gemma4(template_path: Path, rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Render every SFT row through jinja-templates/gemma4/gemma4-chat.jinja to catch schema issues pre-GPU."""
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
                            raise ValueError(f"tool arguments not dict: {type(args_obj)}")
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
                raise ValueError("missing <|turn>model\\n in rendered text")
            if not rendered.rstrip().endswith("<turn|>"):
                raise ValueError(f"unclosed final turn: tail={rendered[-40:]!r}")
            char_lens.append(len(rendered))
            ok += 1
        except Exception as exc:  # noqa: BLE001
            if len(errors) < 10:
                errors.append({"idx": idx, "task_id": row.get("task_id"), "error": f"{type(exc).__name__}: {exc}"})

    char_lens.sort()
    p95 = char_lens[int(0.95 * (len(char_lens) - 1))] if char_lens else 0
    max_c = char_lens[-1] if char_lens else 0
    return {
        "rows_checked": len(rows),
        "rows_rendered_ok": ok,
        "render_errors": len(rows) - ok,
        "sample_errors": errors,
        "p95_rendered_chars": p95,
        "max_rendered_chars": max_c,
        "est_max_tokens": round(max_c / 3.5),
    }


def main() -> None:
    p = argparse.ArgumentParser(description="Assemble and Jinja-validate multi-teacher PQC SFT dataset.")
    p.add_argument("--pqc-inputs", nargs="+", required=True, type=Path)
    p.add_argument("--general-input", type=Path, default=None)
    p.add_argument("--general-ratio", type=float, default=0.28)
    p.add_argument("--max-per-task", type=int, default=1)
    p.add_argument("--max-rendered-chars", type=int, default=26000)
    p.add_argument("--require-tool-use", action="store_true", help="Drop one-shot PQC rows that never call any exploration tool before submit_answer.")
    p.add_argument("--template", type=Path, default=Path("jinja-templates/gemma4/gemma4-chat.jinja"))
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--report", type=Path, default=None)
    args = p.parse_args()

    pqc_rows: list[dict[str, Any]] = []
    seen_sigs: set[tuple[str, str]] = set()
    per_task_count: Counter[str] = Counter()
    drop_reasons: Counter[str] = Counter()
    oneshot_by_family: Counter[str] = Counter()
    multiturn_by_family: Counter[str] = Counter()

    for path in args.pqc_inputs:
        if not path.exists():
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            ok, reason, meta = _inspect_pqc_row(r)
            if not ok:
                drop_reasons[reason] += 1
                continue
            if args.require_tool_use and meta["non_submit_tools"] == 0:
                drop_reasons["oneshot_no_tool"] += 1
                continue
            tid = str(r["task_id"])
            if per_task_count[tid] >= args.max_per_task:
                drop_reasons["duplicate_task_id"] += 1
                continue
            r = dict(r)
            r["messages"] = _scrub_messages(r["messages"])
            sig = hashlib.sha256(json.dumps(r["messages"], sort_keys=True).encode()).hexdigest()
            if (tid, sig) in seen_sigs:
                drop_reasons["duplicate_signature"] += 1
                continue
            # Filter overly long trajectories that would truncate past max_length=8192
            raw_chars = len(json.dumps(r["messages"]))
            if raw_chars > args.max_rendered_chars:
                drop_reasons["exceeds_max_chars"] += 1
                continue
            seen_sigs.add((tid, sig))
            per_task_count[tid] += 1
            if meta["non_submit_tools"] == 0:
                oneshot_by_family[r["family"]] += 1
            else:
                multiturn_by_family[r["family"]] += 1
            pqc_rows.append(r)

    rng = random.Random(args.seed)
    general_selected: list[dict[str, Any]] = []
    if args.general_input and args.general_input.exists() and args.general_ratio > 0 and pqc_rows:
        gen_all = [json.loads(l) for l in args.general_input.read_text(encoding="utf-8").splitlines() if l.strip()]
        rng.shuffle(gen_all)
        target_gen = int(round(len(pqc_rows) * args.general_ratio / max(1e-6, 1.0 - args.general_ratio)))
        general_selected = gen_all[:target_gen]

    combined = pqc_rows + general_selected
    rng.shuffle(combined)

    # Final leak check: zero /Users/ or /var/folders in output
    path_leaks = 0
    for r in combined:
        blob = json.dumps(r, ensure_ascii=False)
        if "/Users/" in blob or "/var/folders/" in blob:
            path_leaks += 1
    if path_leaks > 0:
        raise SystemExit(f"Host path leak detected in {path_leaks} rows after scrubbing!")

    render_stats = _render_check_gemma4(args.template, combined)
    if render_stats["render_errors"] > 0:
        raise SystemExit(f"Jinja render errors detected: {json.dumps(render_stats, indent=2)}")

    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", encoding="utf-8") as fh:
        for r in combined:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")

    summary = {
        "out": str(args.out),
        "total_rows": len(combined),
        "pqc_verified_rows": len(pqc_rows),
        "unique_pqc_tasks": len(per_task_count),
        "general_rows": len(general_selected),
        "general_share_pct": round(100.0 * len(general_selected) / max(1, len(combined)), 2),
        "by_family": dict(Counter(r["family"] for r in combined)),
        "by_teacher": dict(Counter(r.get("generated_with", "unknown") for r in combined)),
        "multiturn_by_family": dict(multiturn_by_family),
        "oneshot_by_family": dict(oneshot_by_family),
        "drop_reasons": dict(drop_reasons),
        "host_path_leaks": path_leaks,
        "gemma4_jinja_check": render_stats,
    }
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
