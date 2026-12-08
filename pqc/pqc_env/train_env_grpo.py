# SPDX-License-Identifier: Apache-2.0
"""Torchrun entrypoint registering the custom `pqc_frontier` Halo environment."""

from __future__ import annotations

import pqc.pqc_env.pqc_agent_env  # noqa: F401  # registers "pqc_frontier"
from halo.entrypoints.script import with_distributed_teardown
from scripts.training.grpo.environmental import main

if __name__ == "__main__":
    with_distributed_teardown(main)()
