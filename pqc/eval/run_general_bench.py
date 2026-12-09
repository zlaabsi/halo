# SPDX-License-Identifier: Apache-2.0
"""Real, non-saturated general capability anti-regression benchmark (MMLU-Pro + MATH-500 + IFEval, T=0).

Evaluates 400 items (150 MMLU-Pro + 150 MATH-500 + 100 IFEval) against any OpenAI-compatible vLLM endpoint
and writes full per-item outputs to --out.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import re
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

from datasets import load_dataset


def _normalize_math(s: str) -> str:
    s = s.strip()
    s = s.replace("$", "").replace(",", "").replace(" ", "")
    s = re.sub(r"\\text\{([^}]*)\}", r"\1", s)
    s = re.sub(r"\\left|\\right", "", s)
    return s.rstrip(".")


def _extract_boxed(text: str) -> str:
    idx = text.rfind("\\boxed{")
    if idx != -1:
        depth = 0
        start = idx + len("\\boxed{")
        for i in range(start, len(text)):
            if text[i] == "{":
                depth += 1
            elif text[i] == "}":
                if depth == 0:
                    return text[start:i]
                depth -= 1
    m = re.findall(r"FINAL\s*ANSWER\s*:\s*([^\n]+)", text, flags=re.IGNORECASE)
    if m:
        return m[-1].strip()
    lines = [l.strip() for l in text.strip().splitlines() if l.strip()]
    return lines[-1] if lines else ""


def _check_ifeval_instruction(iid: str, kw: dict[str, Any], text: str) -> bool:
    words = re.findall(r"\b\w+\b", text)
    paras = [p.strip() for p in re.split(r"\n\s*\n", text.strip()) if p.strip()]
    if iid == "punctuation:no_comma":
        return "," not in text
    if iid == "detectable_format:json_format":
        cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip(), flags=re.S)
        try:
            json.loads(cleaned)
            return True
        except Exception:
            return False
    if iid == "change_case:english_lowercase":
        return text == text.lower() and any(c.isalpha() for c in text)
    if iid == "change_case:english_capital":
        return text == text.upper() and any(c.isalpha() for c in text)
    if iid == "keywords:forbidden_words":
        forb = kw.get("forbidden_words") or []
        low = text.lower()
        return all(str(w).lower() not in low for w in forb)
    if iid == "keywords:existence":
        kws = kw.get("keywords") or []
        low = text.lower()
        return all(str(w).lower() in low for w in kws)
    if iid == "length_constraints:number_words":
        n = int(kw.get("num_words") or 0)
        rel = str(kw.get("relation") or "at least")
        return len(words) >= n if "least" in rel else len(words) < n
    if iid == "length_constraints:number_paragraphs":
        n = int(kw.get("num_paragraphs") or 1)
        return len(paras) == n
    if iid == "startend:end_checker":
        ep = str(kw.get("end_phrase") or "").strip()
        return text.strip().lower().endswith(ep.lower())
    if iid == "startend:quotation":
        t = text.strip()
        return len(t) >= 2 and t.startswith('"') and t.endswith('"')
    if iid == "detectable_format:title":
        return bool(re.search(r"<<[^<>]+>>", text))
    if iid == "detectable_format:number_bullet_lists":
        n = int(kw.get("num_bullets") or 1)
        bullets = re.findall(r"^\s*[\*\-]\s+", text, flags=re.M)
        return len(bullets) == n
    if iid == "detectable_format:number_highlighted_sections":
        n = int(kw.get("num_highlights") or 1)
        hl = re.findall(r"\*[^*\n]+\*", text)
        return len(hl) >= n
    if iid == "detectable_format:multiple_sections":
        spl = str(kw.get("section_spliter") or "Section")
        n = int(kw.get("num_sections") or 1)
        hits = re.findall(rf"\b{re.escape(spl)}\s+\d+", text, flags=re.I)
        return len(hits) >= n
    if iid == "keywords:frequency":
        w = str(kw.get("keyword") or "").lower()
        freq = int(kw.get("frequency") or 1)
        rel = str(kw.get("relation") or "at least")
        cnt = len(re.findall(rf"\b{re.escape(w)}\b", text.lower()))
        return cnt >= freq if "least" in rel else cnt < freq
    if iid == "keywords:letter_frequency":
        ch = str(kw.get("letter") or "").lower()
        freq = int(kw.get("let_frequency") or 1)
        rel = str(kw.get("let_relation") or "at least")
        cnt = text.lower().count(ch)
        return cnt >= freq if "least" in rel else cnt < freq
    if iid == "detectable_content:postscript":
        mk = str(kw.get("postscript_marker") or "P.S.")
        return mk.lower() in text.lower()
    if iid == "detectable_content:number_placeholders":
        n = int(kw.get("num_placeholders") or 1)
        return len(re.findall(r"\[[^\]]+\]", text)) >= n
    return False


SUPPORTED_IFEVAL = frozenset(
    {
        "punctuation:no_comma",
        "detectable_format:json_format",
        "change_case:english_lowercase",
        "change_case:english_capital",
        "keywords:forbidden_words",
        "keywords:existence",
        "length_constraints:number_words",
        "length_constraints:number_paragraphs",
        "startend:end_checker",
        "startend:quotation",
        "detectable_format:title",
        "detectable_format:number_bullet_lists",
        "detectable_format:number_highlighted_sections",
        "detectable_format:multiple_sections",
        "keywords:frequency",
        "keywords:letter_frequency",
        "detectable_content:postscript",
        "detectable_content:number_placeholders",
    }
)


def load_benchmark_items(n_mmlu: int, n_math: int, n_ifeval: int, seed: int = 2026) -> list[dict[str, Any]]:
    rng = random.Random(seed)
    items: list[dict[str, Any]] = []

    if n_mmlu > 0:
        ds = load_dataset("TIGER-Lab/MMLU-Pro", split="test")
        idxs = list(range(len(ds)))
        rng.shuffle(idxs)
        letters = "ABCDEFGHIJ"
        for i in idxs[:n_mmlu]:
            ex = ds[i]
            opts = "\n".join(f"{letters[j]}. {opt}" for j, opt in enumerate(ex["options"]) if j < len(letters))
            prompt = (
                f"Answer the following multiple-choice question ({ex['category']}). "
                f"Reason concisely and end your response with `ANSWER: <LETTER>`.\n\n"
                f"Question: {ex['question']}\n\nOptions:\n{opts}"
            )
            items.append(
                {
                    "id": f"mmlupro-{ex['question_id']}",
                    "benchmark": "mmlu_pro",
                    "prompt": prompt,
                    "expected": str(ex["answer"]).strip().upper(),
                }
            )

    if n_math > 0:
        ds = load_dataset("HuggingFaceH4/MATH-500", split="test")
        idxs = list(range(len(ds)))
        rng.shuffle(idxs)
        for i in idxs[:n_math]:
            ex = ds[i]
            prompt = (
                "Solve the following mathematics problem step by step and put your final answer "
                "inside `\\boxed{...}`.\n\n"
                f"{ex['problem']}"
            )
            items.append(
                {
                    "id": f"math500-{i:03d}",
                    "benchmark": "math_500",
                    "prompt": prompt,
                    "expected": str(ex["answer"]).strip(),
                }
            )

    if n_ifeval > 0:
        ds = load_dataset("google/IFEval", split="train")
        cands = [
            ex
            for ex in ds
            if ex["instruction_id_list"] and all(iid in SUPPORTED_IFEVAL for iid in ex["instruction_id_list"])
        ]
        rng.shuffle(cands)
        for ex in cands[:n_ifeval]:
            items.append(
                {
                    "id": f"ifeval-{ex['key']}",
                    "benchmark": "ifeval",
                    "prompt": ex["prompt"],
                    "instruction_id_list": ex["instruction_id_list"],
                    "kwargs": ex["kwargs"],
                }
            )

    return items


def _call_chat(base_url: str, model: str, prompt: str, max_tokens: int, api_key: str) -> str:
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.0,
        "max_tokens": max_tokens,
        "seed": 1,
    }
    req = urllib.request.Request(
        base_url.rstrip("/") + "/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"},
        method="POST",
    )
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=180) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                return (data["choices"][0]["message"].get("content") or "").strip()
        except Exception:
            if attempt == 2:
                return ""
            time.sleep(2.0 * (attempt + 1))
    return ""


def _grade(item: dict[str, Any], reply: str) -> bool:
    bm = item["benchmark"]
    if bm == "mmlu_pro":
        m = re.findall(r"ANSWER\s*:\s*\(?([A-J])\)?", reply, flags=re.IGNORECASE)
        if m:
            return m[-1].upper() == item["expected"]
        m2 = re.findall(r"\b([A-J])\b", reply[-80:])
        return bool(m2 and m2[-1].upper() == item["expected"])
    if bm == "math_500":
        got = _normalize_math(_extract_boxed(reply))
        exp = _normalize_math(item["expected"])
        return bool(got) and got == exp
    if bm == "ifeval":
        return all(
            _check_ifeval_instruction(iid, kw or {}, reply)
            for iid, kw in zip(item["instruction_id_list"], item["kwargs"])
        )
    return False


def main() -> None:
    p = argparse.ArgumentParser(description="Non-saturated general capability benchmark (MMLU-Pro + MATH-500 + IFEval).")
    p.add_argument("--model", required=True)
    p.add_argument("--base_url", default=os.environ.get("VLLM_SERVER_URL", "http://localhost:8000/v1"))
    p.add_argument("--n_mmlu", type=int, default=150)
    p.add_argument("--n_math", type=int, default=150)
    p.add_argument("--n_ifeval", type=int, default=100)
    p.add_argument("--max_tokens", type=int, default=1536)
    p.add_argument("--workers", type=int, default=24)
    p.add_argument("--seed", type=int, default=2026)
    p.add_argument("--out", required=True, type=Path)
    args = p.parse_args()

    api_key = os.environ.get("VLLM_API_KEY", "EMPTY")
    items = load_benchmark_items(args.n_mmlu, args.n_math, args.n_ifeval, seed=args.seed)
    t0 = time.monotonic()

    def _run(it: dict[str, Any]) -> dict[str, Any]:
        reply = _call_chat(args.base_url, args.model, it["prompt"], args.max_tokens, api_key)
        ok = _grade(it, reply)
        return {"id": it["id"], "benchmark": it["benchmark"], "passed": ok, "reply": reply[:2000]}

    results: list[dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futs = [pool.submit(_run, it) for it in items]
        for idx, fut in enumerate(as_completed(futs), 1):
            results.append(fut.result())
            if idx % 100 == 0 or idx == len(items):
                print(f"[general] {idx}/{len(items)} done ({time.monotonic() - t0:.1f}s)", flush=True)

    by_bm: dict[str, dict[str, Any]] = {}
    for bm in sorted({r["benchmark"] for r in results}):
        sub = [r for r in results if r["benchmark"] == bm]
        by_bm[bm] = {
            "count": len(sub),
            "accuracy_pct": round(100.0 * sum(1 for r in sub if r["passed"]) / max(1, len(sub)), 2),
        }

    summary = {
        "model": args.model,
        "temperature": 0.0,
        "n_items": len(results),
        "overall_pct": round(100.0 * sum(1 for r in results if r["passed"]) / max(1, len(results)), 2),
        "by_benchmark": by_bm,
        "elapsed_seconds": round(time.monotonic() - t0, 2),
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps({"summary": summary, "items": results}, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
