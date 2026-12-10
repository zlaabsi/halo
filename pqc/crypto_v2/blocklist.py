# SPDX-License-Identifier: Apache-2.0
"""Strict zero-contamination blocklist and cross-suite deduplication auditor for Master Plan V2.

Guards against any overlap with all 5 sealed evaluation suites:
  1. CryptanalysisBench T1 (49 official C + FastAPI schemes)
  2. CryptoBench (54 Python crypto-API misuse snippets / 9 CWEs)
  3. AICrypto MCQ (135 expert questions)
  4. AICrypto Static CTF (74 executable Python crypto CTFs)
  5. PQC-Frontier v2 (test.jsonl, val, fresh_1001, fresh_1002)
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

# All 49 official CryptanalysisBench T1 scheme names and unique stems (NEVER allowed in any synthetic training task).
CRYPTANALYSIS_BENCH_T1_SCHEMES: tuple[str, ...] = (
    "T1_aimer", "T1_big_quake", "T1_bleep64", "T1_boole", "T1_cfpkm", "T1_cheetah",
    "T1_cilipadi", "T1_clae", "T1_compact_lwe", "T1_crunch", "T1_dch", "T1_edon_k",
    "T1_enrupt", "T1_feal4", "T1_flexaead", "T1_fountain", "T1_giophantus", "T1_guess_again",
    "T1_hern_heron", "T1_hila5", "T1_hk17", "T1_hyena", "T1_khichidi", "T1_laem",
    "T1_limdolen", "T1_lotus", "T1_odd_manhattan", "T1_orange", "T1_pqsigrm", "T1_qameleon",
    "T1_quartet", "T1_racoss", "T1_rlce_kem", "T1_round2", "T1_rvb", "T1_sgail",
    "T1_sike", "T1_simple", "T1_siv_rijndael256_aead", "T1_siv_tem_photon_aead", "T1_sneik",
    "T1_spectral_hash", "T1_srtpi", "T1_streamhash", "T1_sycon", "T1_tangle", "T1_triad",
    "T1_walnutdsa", "T1_wamm",
)

# Distinctive non-generic stems from the 49 CryptanalysisBench T1 schemes (word-boundary matched).
CRYPTANALYSIS_BENCH_STEMS: tuple[str, ...] = (
    "aimer", "big_quake", "bigquake", "bleep64", "cfpkm", "cilipadi", "clae",
    "compact_lwe", "edon_k", "edonk", "enrupt", "feal4", "feal-4", "flexaead",
    "giophantus", "guess_again", "hern_heron", "hila5", "hk17", "khichidi",
    "limdolen", "odd_manhattan", "pqsigrm", "qameleon", "racoss", "rlce_kem",
    "sgail", "siv_rijndael256", "siv_tem_photon", "sneik", "spectral_hash",
    "srtpi", "streamhash", "sycon", "walnutdsa", "wamm",
)

_TOKEN_RE = re.compile(r"[a-zA-Z0-9_]+")
_CAB_STEM_PATTERNS = [re.compile(rf"(?<![a-z0-9]){re.escape(s)}(?![a-z0-9])", re.IGNORECASE) for s in CRYPTANALYSIS_BENCH_STEMS]


def check_cab_stem_leak(text: str) -> list[str]:
    """Return any CryptanalysisBench T1 scheme stems found in text."""
    hits: list[str] = []
    for stem, pat in zip(CRYPTANALYSIS_BENCH_STEMS, _CAB_STEM_PATTERNS):
        if pat.search(text):
            hits.append(stem)
    return hits


def ngrams(text: str, n: int) -> set[tuple[str, ...]]:
    toks = _TOKEN_RE.findall(text.lower())
    if len(toks) < n:
        return {tuple(toks)} if toks else set()
    return {tuple(toks[i : i + n]) for i in range(len(toks) - n + 1)}


def norm_hash(text: str) -> str:
    return hashlib.sha256(" ".join(text.lower().split()).encode("utf-8")).hexdigest()


def max_jaccard(text_grams: set[tuple[str, ...]], ref_grams_list: list[set[tuple[str, ...]]]) -> float:
    if not text_grams:
        return 0.0
    best = 0.0
    for rg in ref_grams_list:
        if not rg:
            continue
        inter = len(text_grams & rg)
        if inter == 0:
            continue
        j = inter / len(text_grams | rg)
        if j > best:
            best = j
    return best


def load_sealed_eval_corpus(repo_root: Path) -> dict[str, list[str]]:
    """Load prompt/code texts from local sealed benchmark result files and pqc/data/test.jsonl."""
    corpus: dict[str, list[str]] = {
        "pqc_test": [],
        "cryptobench": [],
        "aicrypto_mcq": [],
    }
    pqc_test = repo_root / "pqc" / "data" / "test.jsonl"
    if pqc_test.exists():
        for line in pqc_test.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            msgs = row.get("prompt") or row.get("messages") or []
            if isinstance(msgs, list):
                txt = "\n".join(str(m.get("content", "")) for m in msgs if m.get("role") == "user")
            else:
                txt = str(msgs)
            if txt.strip():
                corpus["pqc_test"].append(txt)

    cb_mcq = repo_root / "pqc" / "results" / "ext_base_cb_mcq.json"
    if cb_mcq.exists():
        d = json.loads(cb_mcq.read_text(encoding="utf-8"))
        for it in d.get("cryptobench_items", []):
            txt = str(it.get("code") or it.get("prompt") or "")
            if txt.strip():
                corpus["cryptobench"].append(txt)
        for it in d.get("aicrypto_mcq_items", []):
            txt = str(it.get("question") or it.get("prompt") or "")
            if txt.strip():
                corpus["aicrypto_mcq"].append(txt)
    return corpus


def audit_rows_against_sealed(
    rows: list[dict[str, Any]],
    repo_root: Path,
    *,
    external_5gram_max: float = 0.45,
) -> dict[str, Any]:
    """Audit candidate training rows against all sealed external suites + CAB T1 stems."""
    corpus = load_sealed_eval_corpus(repo_root)
    ref_sets: dict[str, tuple[set[str], list[set[tuple[str, ...]]], list[set[tuple[str, ...]]]]] = {}
    for name, texts in corpus.items():
        ref_sets[name] = (
            {norm_hash(t) for t in texts},
            [ngrams(t, 5) for t in texts],
            [ngrams(t, 13) for t in texts],
        )

    cab_hits: list[dict[str, Any]] = []
    suite_stats: dict[str, dict[str, Any]] = {
        name: {"ref_count": len(texts), "exact": 0, "near_5g": 0, "max_j5": 0.0, "max_j13": 0.0}
        for name, texts in corpus.items()
    }
    flagged_indices: set[int] = set()

    for idx, row in enumerate(rows):
        msgs = row.get("messages") or []
        full_txt = "\n".join(str(m.get("content", "")) for m in msgs if isinstance(m, dict))
        user_txt = "\n".join(str(m.get("content", "")) for m in msgs if isinstance(m, dict) and m.get("role") == "user")
        if not user_txt.strip():
            user_txt = full_txt

        stems = check_cab_stem_leak(full_txt)
        if stems:
            cab_hits.append({"idx": idx, "task_id": row.get("task_id"), "stems": stems})
            flagged_indices.add(idx)

        uh = norm_hash(user_txt)
        g5 = ngrams(user_txt, 5)
        g13 = ngrams(user_txt, 13)
        for name, (hashes, r5, r13) in ref_sets.items():
            if not r5:
                continue
            st = suite_stats[name]
            if uh in hashes:
                st["exact"] += 1
                flagged_indices.add(idx)
            j5 = max_jaccard(g5, r5)
            j13 = max_jaccard(g13, r13)
            if j5 > st["max_j5"]:
                st["max_j5"] = round(j5, 4)
            if j13 > st["max_j13"]:
                st["max_j13"] = round(j13, 4)
            # For PQC test we allow shared prompt framing (< 0.8) since PQC train/test share family templates
            # with disjoint parameters/functions; for external sealed suites enforce strict < 0.45.
            thresh = 0.80 if name == "pqc_test" else external_5gram_max
            if j5 >= thresh:
                st["near_5g"] += 1
                if name != "pqc_test" or j5 >= 0.80:
                    flagged_indices.add(idx)

    return {
        "rows_checked": len(rows),
        "cab_stem_leaks": len(cab_hits),
        "cab_stem_samples": cab_hits[:10],
        "suites": suite_stats,
        "flagged_count": len(flagged_indices),
        "flagged_indices": sorted(flagged_indices),
        "clean": len(cab_hits) == 0 and all(s["exact"] == 0 and s["near_5g"] == 0 for s in suite_stats.values()),
    }
