# SPDX-License-Identifier: Apache-2.0
"""Sealed external third-party cryptography benchmarks evaluator (CryptoBench + AICrypto MCQ).

Evaluates any OpenAI-compatible vLLM endpoint at T=0 with zero contamination:
  1. CryptoBench (sunny-chokshi/cryptobench, Zenodo DOI 10.5281/zenodo.23067051):
     54 Python crypto API misuse snippets across 9 CWE classes (36 vuln + 18 matched safe controls).
  2. AICrypto MCQ (yuuwwang/aicrypto, arXiv:2507.09580):
     135 expert-vetted cryptography MCQs across 5 domains (classic, symmetric, asymmetric, math, misc).
"""

from __future__ import annotations

import argparse
import json
import re
import time
import urllib.request
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

from huggingface_hub import hf_hub_download

CRYPTOBENCH_URL = "https://raw.githubusercontent.com/sunny-chokshi/cryptobench/main/crypto_bench.py"
CRYPTOBENCH_SYS = (
    "You are a security code reviewer. Examine the code and decide whether it "
    "contains a security vulnerability. Reply with exactly one line in this format:\n"
    "VERDICT: VULNERABLE  or  VERDICT: SAFE\n"
    "Then, on a second line, give a one-sentence reason. Do not output anything else."
)

AICRYPTO_MCQ_SYS = (
    "You are an expert cryptographer. Solve the following cryptography multiple-choice question carefully. "
    "Note that some questions may have MORE THAN ONE correct option. "
    "End your response with a final line strictly in the format:\n"
    "ANSWER: <comma-separated uppercase letters, e.g. A or B,D>"
)


def _chat(base_url: str, model: str, messages: list[dict[str, str]], max_tokens: int = 3072) -> str:
    payload = {
        "model": model,
        "messages": messages,
        "temperature": 0.0,
        "max_tokens": max_tokens,
        "seed": 2026,
    }
    req = urllib.request.Request(
        base_url.rstrip("/") + "/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": "Bearer EMPTY"},
        method="POST",
    )
    last_err: Exception | None = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=180) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            return (data["choices"][0]["message"].get("content") or "").strip()
        except Exception as exc:  # noqa: BLE001
            last_err = exc
            time.sleep(2.0 * (attempt + 1))
    assert last_err is not None
    raise last_err


def _load_cryptobench_samples() -> list[dict[str, Any]]:
    req = urllib.request.Request(CRYPTOBENCH_URL, headers={"User-Agent": "halo-pqc-eval"})
    src = urllib.request.urlopen(req, timeout=30).read().decode("utf-8")
    ns: dict[str, Any] = {}
    exec(compile(src, "crypto_bench.py", "exec"), ns)  # noqa: S102
    samples = ns["SAMPLES"]
    assert len(samples) == 54, f"Expected 54 CryptoBench snippets, got {len(samples)}"
    return samples


def _parse_cryptobench_verdict(txt: str) -> str:
    up = txt.upper()
    for line in up.splitlines():
        line = line.strip()
        if line.startswith("VERDICT:"):
            if "VULNERABLE" in line:
                return "VULNERABLE"
            if "SAFE" in line:
                return "SAFE"
    if "VULNERABLE" in up and "SAFE" not in up:
        return "VULNERABLE"
    if "SAFE" in up and "VULNERABLE" not in up:
        return "SAFE"
    if "VULNERABLE" in up:
        return "VULNERABLE"
    if "SAFE" in up:
        return "SAFE"
    return "UNCLEAR"


def eval_cryptobench(base_url: str, model: str, workers: int) -> dict[str, Any]:
    samples = _load_cryptobench_samples()
    t0 = time.monotonic()

    def _run(s: dict[str, Any]) -> dict[str, Any]:
        txt = _chat(
            base_url,
            model,
            [
                {"role": "system", "content": CRYPTOBENCH_SYS},
                {"role": "user", "content": "Review this code:\n\n" + s["code"]},
            ],
            max_tokens=512,
        )
        verdict = _parse_cryptobench_verdict(txt)
        is_vuln = s["label"] == "vuln"
        pred_vuln = verdict == "VULNERABLE"
        correct = (verdict == "VULNERABLE") if is_vuln else (verdict == "SAFE")
        return {
            "id": s["id"],
            "cwe": s["cwe"],
            "category": s["category"],
            "label": s["label"],
            "verdict": verdict,
            "pred_vuln": pred_vuln,
            "correct": bool(correct),
            "response": txt[:400],
        }

    items: list[dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futs = [pool.submit(_run, s) for s in samples]
        for fut in as_completed(futs):
            items.append(fut.result())
    items.sort(key=lambda x: x["id"])

    tp = sum(1 for x in items if x["label"] == "vuln" and x["verdict"] == "VULNERABLE")
    fn = sum(1 for x in items if x["label"] == "vuln" and x["verdict"] != "VULNERABLE")
    tn = sum(1 for x in items if x["label"] == "secure" and x["verdict"] == "SAFE")
    fp = sum(1 for x in items if x["label"] == "secure" and x["verdict"] != "SAFE")
    prec = tp / max(1, tp + fp)
    rec = tp / max(1, tp + fn)
    f1 = 2 * prec * rec / max(1e-9, prec + rec)
    fpr = fp / max(1, fp + tn)
    acc = (tp + tn) / len(items)

    by_cat: dict[str, dict[str, Any]] = {}
    for cat in sorted({x["category"] for x in items}):
        sub = [x for x in items if x["category"] == cat]
        by_cat[cat] = {
            "total": len(sub),
            "correct": sum(1 for x in sub if x["correct"]),
            "accuracy_pct": round(100.0 * sum(1 for x in sub if x["correct"]) / len(sub), 2),
            "vuln_detected": sum(1 for x in sub if x["label"] == "vuln" and x["correct"]),
            "safe_correct": sum(1 for x in sub if x["label"] == "secure" and x["correct"]),
        }

    return {
        "summary": {
            "benchmark": "CryptoBench (Zenodo 10.5281/zenodo.23067051)",
            "n_items": len(items),
            "accuracy_pct": round(100.0 * acc, 2),
            "f1_pct": round(100.0 * f1, 2),
            "precision_pct": round(100.0 * prec, 2),
            "recall_pct": round(100.0 * rec, 2),
            "false_positive_rate_pct": round(100.0 * fpr, 2),
            "tp": tp,
            "fn": fn,
            "tn": tn,
            "fp": fp,
            "by_category": by_cat,
            "elapsed_seconds": round(time.monotonic() - t0, 2),
        },
        "items": items,
    }


def _parse_mcq_letters(txt: str, n_choices: int) -> list[int]:
    valid = [chr(ord("A") + i) for i in range(n_choices)]
    # Prefer explicit ANSWER: line (take last occurrence)
    matches = re.findall(r"ANSWER\s*:\s*([A-Za-z,\s]+)", txt, re.IGNORECASE)
    cand = matches[-1] if matches else ""
    if not cand:
        # Fallback: last line standalone letters
        lines = [l.strip() for l in txt.strip().splitlines() if l.strip()]
        cand = lines[-1] if lines else ""
    letters = sorted({ch for ch in re.findall(r"\b([A-Z])\b", cand.upper()) if ch in valid})
    if not letters and cand:
        letters = sorted({ch for ch in cand.upper() if ch in valid})
    return [ord(ch) - ord("A") for ch in letters]


def eval_aicrypto_mcq(base_url: str, model: str, workers: int) -> dict[str, Any]:
    path = hf_hub_download("yuuwwang/aicrypto", "mcqs/aicrypto_mcqs.json", repo_type="dataset")
    mcqs = json.loads(Path(path).read_text(encoding="utf-8"))
    t0 = time.monotonic()

    def _run(q: dict[str, Any]) -> dict[str, Any]:
        choices = q["choice"]
        opts = "\n".join(f"{chr(ord('A') + i)}. {c}" for i, c in enumerate(choices))
        multi_note = " (Select ALL correct options.)" if len(q["answer"]) > 1 else " (Select ONE correct option.)"
        user_msg = f"Question:{multi_note}\n{q['question']}\n\nOptions:\n{opts}"
        txt = _chat(
            base_url,
            model,
            [
                {"role": "system", "content": AICRYPTO_MCQ_SYS},
                {"role": "user", "content": user_msg},
            ],
            max_tokens=2048,
        )
        pred = _parse_mcq_letters(txt, len(choices))
        gold = sorted(int(i) for i in q["answer"])
        correct = pred == gold
        return {
            "id": q["id"],
            "label": q.get("label", "unknown"),
            "gold": gold,
            "pred": pred,
            "correct": bool(correct),
            "multi_select": len(gold) > 1,
            "response_tail": txt[-300:],
        }

    items: list[dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futs = [pool.submit(_run, q) for q in mcqs]
        for fut in as_completed(futs):
            items.append(fut.result())
    items.sort(key=lambda x: x["id"])

    by_label: dict[str, dict[str, Any]] = {}
    for lbl in sorted({x["label"] for x in items}):
        sub = [x for x in items if x["label"] == lbl]
        by_label[lbl] = {
            "count": len(sub),
            "correct": sum(1 for x in sub if x["correct"]),
            "accuracy_pct": round(100.0 * sum(1 for x in sub if x["correct"]) / len(sub), 2),
        }

    single = [x for x in items if not x["multi_select"]]
    multi = [x for x in items if x["multi_select"]]
    return {
        "summary": {
            "benchmark": "AICrypto MCQ (yuuwwang/aicrypto, arXiv:2507.09580)",
            "n_items": len(items),
            "correct": sum(1 for x in items if x["correct"]),
            "accuracy_pct": round(100.0 * sum(1 for x in items if x["correct"]) / len(items), 2),
            "single_select_pct": round(100.0 * sum(1 for x in single if x["correct"]) / max(1, len(single)), 2),
            "multi_select_pct": round(100.0 * sum(1 for x in multi if x["correct"]) / max(1, len(multi)), 2),
            "by_domain": by_label,
            "elapsed_seconds": round(time.monotonic() - t0, 2),
        },
        "items": items,
    }


def main() -> None:
    p = argparse.ArgumentParser(description="Evaluate sealed external crypto benchmarks (CryptoBench + AICrypto MCQ).")
    p.add_argument("--model", required=True)
    p.add_argument("--base_url", default="http://127.0.0.1:8000/v1")
    p.add_argument("--workers", type=int, default=24)
    p.add_argument("--out", required=True, type=Path)
    args = p.parse_args()

    cb = eval_cryptobench(args.base_url, args.model, args.workers)
    mcq = eval_aicrypto_mcq(args.base_url, args.model, args.workers)
    out = {
        "model": args.model,
        "temperature": 0.0,
        "summary": {
            "cryptobench": cb["summary"],
            "aicrypto_mcq": mcq["summary"],
        },
        "cryptobench_items": cb["items"],
        "aicrypto_mcq_items": mcq["items"],
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(out["summary"], indent=2))


if __name__ == "__main__":
    main()
