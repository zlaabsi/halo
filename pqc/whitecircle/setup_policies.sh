#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Sync pqc/whitecircle/policies.json to White Circle using Halo 1.3.0's built-in tool
# (which automatically attaches EventSelector for message.content, message.delta, and tool.arguments).
# Usage:
#   bash pqc/whitecircle/setup_policies.sh <ENVIRONMENT_ID> [--apply] [--region us|eu]
set -euo pipefail

ENV_ID="${1:-}"
shift || true
MODE="--dry-run"
REGION="us"

while [ $# -gt 0 ]; do
  case "$1" in
    --apply) MODE=""; shift ;;
    --region) REGION="$2"; shift 2 ;;
    *) echo "Unknown arg: $1" >&2; exit 2 ;;
  esac
done

[ -n "$ENV_ID" ] || { echo "Usage: bash pqc/whitecircle/setup_policies.sh <ENVIRONMENT_ID> [--apply] [--region us|eu]" >&2; exit 2; }

# Local JSON schema sanity check before touching API
python3 -c '
import json
d = json.load(open("pqc/whitecircle/policies.json"))
assert isinstance(d, dict) and len(d) >= 1
for k, v in d.items():
    assert isinstance(v, list) and len(v) > 0, k
    for p in v:
        assert {"name", "flagged_content", "allowed_content"} <= set(p.keys()), p
print(f"policies.json valid: {sum(len(v) for v in d.values())} policies across {list(d.keys())}")
'

# shellcheck disable=SC2086
whitehalo run create-whitecircle-policies -- \
  --environment-id "$ENV_ID" \
  --policies pqc/whitecircle/policies.json \
  --region "$REGION" \
  $MODE
