# SPDX-License-Identifier: Apache-2.0
"""Extract structured theorem metadata from vendored anthropics/formal-math/lattices files."""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FM_DIR = ROOT / "third_party" / "formal_math_lattices"
OUT_PATH = ROOT / "sources" / "formal_math_index.json"
PINNED_COMMIT = "6bb031d7ecd6f25331359cd20e5d4333f389da9b"

THEOREM_BLOCK_RE = re.compile(
    r"(?:/--\s*(.*?)\s*-/\s*)?(?:open\s+Classical\s+in\s*)?theorem\s+([A-Za-z0-9_.']+)\s*(.*?):=\s*by\s+sorry",
    re.DOTALL,
)


def _paper_of(lean_name: str, source_file: str) -> str:
    if source_file == "Machine.lean":
        return "Machine"
    if lean_name.startswith("QL.P01.") or lean_name.startswith("QL.Minimal."):
        return "Paper1"
    if lean_name.startswith("QL.P02."):
        return "Paper2"
    if lean_name.startswith("QL.P03."):
        return "Paper3"
    if lean_name.startswith("QL.P04."):
        return "Paper4"
    return source_file.removesuffix(".lean")


def extract() -> dict:
    comparators: dict[str, set[str]] = {}
    for comp_file in ("comparator-machine.json", "comparator-paper1.json", "comparator-papers2to4.json"):
        data = json.loads((FM_DIR / comp_file).read_text())
        comparators[comp_file] = set(data.get("theorem_names", []))

    theorems: list[dict] = []
    for fname in ("Machine.lean", "Paper1.lean", "Papers2to4.lean"):
        text = (FM_DIR / "Challenge" / fname).read_text()
        for m in THEOREM_BLOCK_RE.finditer(text):
            doc_raw, name, sig_raw = m.group(1) or "", m.group(2).strip(), m.group(3).strip()
            doc = " ".join(line.strip() for line in doc_raw.splitlines() if line.strip())
            sig = " ".join(line.strip() for line in sig_raw.splitlines() if line.strip())
            paper = _paper_of(name, fname)
            full_name = f"Crypto.Complexity.{name}" if fname == "Machine.lean" and "." not in name else name
            in_comp = [c for c, names in comparators.items() if name in names or full_name in names]
            theorems.append(
                {
                    "id": f"{paper}:{name}",
                    "paper": paper,
                    "source_file": f"Challenge/{fname}",
                    "lean_name": full_name,
                    "docstring": doc,
                    "lean_signature": sig,
                    "comparators": in_comp,
                    "allowed_axioms": ["propext", "Classical.choice", "Quot.sound"],
                }
            )

    by_paper: dict[str, int] = {}
    for t in theorems:
        by_paper[t["paper"]] = by_paper.get(t["paper"], 0) + 1

    payload = {
        "source": "anthropics/formal-math/lattices",
        "commit": PINNED_COMMIT,
        "license": "Apache-2.0",
        "total_theorems": len(theorems),
        "counts_by_paper": by_paper,
        "theorems": theorems,
    }
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n")
    return payload


if __name__ == "__main__":
    res = extract()
    print(f"Extracted {res['total_theorems']} theorems -> {OUT_PATH}")
    print("By paper:", res["counts_by_paper"])
