# SPDX-License-Identifier: Apache-2.0
"""Upload assembled SFT v4 dataset privately to Hugging Face Hub with a full provenance & audit Dataset Card."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from huggingface_hub import HfApi


def build_dataset_card(report: dict, repo_id: str) -> str:
    by_pillar = report.get("by_pillar", {})
    by_pillar_pct = report.get("by_pillar_pct", {})
    by_family = report.get("by_family", {})
    by_teacher = report.get("by_teacher", {})
    contam = report.get("contamination_audit", {})
    jinja = report.get("gemma4_jinja_check", {})

    pillar_rows = "\n".join(
        f"| `{k}` | {by_pillar[k]} | {by_pillar_pct.get(k, 0.0)}% |"
        for k in sorted(by_pillar)
    )
    fam_rows = "\n".join(f"| `{k}` | {v} |" for k, v in sorted(by_family.items()))
    teacher_rows = "\n".join(f"| `{k}` | {v} |" for k, v in sorted(by_teacher.items(), key=lambda x: -x[1]))

    return f"""---
license: apache-2.0
task_categories:
- text-generation
- question-answering
language:
- en
tags:
- cryptography
- post-quantum-cryptography
- cryptanalysis
- ml-kem
- fips-203
- agentic
- halo
pretty_name: PQC-Frontier & General Cryptography SFT v4 (4-Pillar Concise Curriculum)
---

# {repo_id}

Multi-pillar, deterministically verified, 100% open-weights / open-license SFT dataset for post-training `google/gemma-4-26B-A4B-it` with White Circle Halo.

## Summary
- **Total verified rows**: `{report.get("total_rows")}`
- **Zero-contamination audit**: `clean={contam.get("clean")}`, `cab_stem_leaks={contam.get("cab_stem_leaks")}`
- **Host path leaks**: `{report.get("host_path_leaks")}`
- **Gemma 4 Jinja check (`gemma4-chat.jinja`)**: `{jinja.get("rows_rendered_ok")}/{jinja.get("rows_checked")}` OK, mean `{jinja.get("mean_rendered_chars")}` chars, p95 `{jinja.get("p95_rendered_chars")}` chars, est max `{jinja.get("est_max_tokens")}` tokens.

## 4-Pillar Balance
| Pillar | Rows | Share |
| --- | ---: | ---: |
{pillar_rows}

## Task Families
| Family | Rows |
| --- | ---: |
{fam_rows}

## Provenance (100% Open-Weights Teachers & Open-License Human Data)
No proprietary closed-model outputs (no ChatGPT/GPT-4, Claude, or Gemini) were used.

| Source / Generator | Rows |
| --- | ---: |
{teacher_rows}

## Zero-Contamination Audit Against All 5 Sealed Suites
```json
{json.dumps(contam, indent=2)}
```
"""


def main() -> None:
    p = argparse.ArgumentParser(description="Upload SFT v4 JSONL + Dataset Card privately to HF Hub.")
    p.add_argument("--jsonl", required=True, type=Path)
    p.add_argument("--report", required=True, type=Path)
    p.add_argument("--repo-id", default="zlaabsi/pqc-frontier-sft-v4")
    args = p.parse_args()

    tok = os.environ.get("HF_TOKEN")
    if not tok:
        raise SystemExit("HF_TOKEN is not set.")

    report = json.loads(args.report.read_text(encoding="utf-8"))
    readme_text = build_dataset_card(report, args.repo_id)
    readme_path = args.jsonl.parent / "README.md"
    readme_path.write_text(readme_text, encoding="utf-8")

    api = HfApi(token=tok)
    api.create_repo(args.repo_id, repo_type="dataset", private=True, exist_ok=True)
    api.upload_file(
        path_or_fileobj=str(args.jsonl),
        path_in_repo="data/train.jsonl",
        repo_id=args.repo_id,
        repo_type="dataset",
        commit_message=f"Upload SFT v4 ({report.get('total_rows')} verified 4-pillar rows, 0 contamination)",
    )
    api.upload_file(
        path_or_fileobj=str(args.report),
        path_in_repo="audit_report.json",
        repo_id=args.repo_id,
        repo_type="dataset",
        commit_message="Upload SFT v4 audit & zero-contamination report",
    )
    api.upload_file(
        path_or_fileobj=str(readme_path),
        path_in_repo="README.md",
        repo_id=args.repo_id,
        repo_type="dataset",
        commit_message="Add SFT v4 Dataset Card",
    )
    print(f"Uploaded {args.jsonl} privately to https://huggingface.co/datasets/{args.repo_id}")


if __name__ == "__main__":
    main()
