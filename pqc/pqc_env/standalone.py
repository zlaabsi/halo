# SPDX-License-Identifier: Apache-2.0
"""Zero-dependency multi-turn PQC episode controller (safe for vLLM eval image & host CPU tests)."""

from __future__ import annotations

import json
from typing import Any

from pqc.pqc_env.tools import tool_query_spec, tool_run_python
from pqc.pqc_tasks.generate import SYSTEM_PROMPT
from pqc.pqc_verify.grade import grade_submission


class StandalonePQCEnvironment:
    """Multi-turn episode controller without importing `halo` (works inside vLLM eval image)."""

    def __init__(self, verifier_mode: str = "strong", max_turns: int = 5) -> None:
        self.verifier_mode = verifier_mode
        self.max_turns = max_turns

    def init_messages(self, task: dict[str, Any]) -> list[dict[str, Any]]:
        prompt = task.get("prompt")
        if isinstance(prompt, list):
            return [dict(m) for m in prompt]
        return [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": str(prompt or task.get("user_prompt", ""))},
        ]

    def execute_tool_call(
        self,
        name: str,
        arguments: dict[str, Any],
        state: dict[str, Any],
        task: dict[str, Any] | None = None,
    ) -> tuple[str, bool]:
        if name == "run_python":
            code = str(arguments.get("code", ""))
            redact = None
            if task and task.get("family") == "T3_mlkem_debug":
                redact = task.get("answer", {}).get("target_fn") or task.get("target_fn")
            out = tool_run_python(code, redact_target_fn=redact)
            state.setdefault("tool_codes", []).append(code)
            state["tool_outputs"].append(out)
            state["tool_calls"] += 1
            return out, False
        if name == "query_spec":
            out = tool_query_spec(str(arguments.get("topic", "")))
            state["tool_outputs"].append(out)
            state["tool_calls"] += 1
            return out, False
        if name == "submit_answer":
            payload = arguments.get("payload", "")
            if not isinstance(payload, str):
                payload = json.dumps(payload)
            state["submitted_payload"] = payload
            state["tool_calls"] += 1
            return "Submission recorded.", True
        return f"Error: unknown tool '{name}'. Available: run_python, query_spec, submit_answer.", False

    def grade(self, task: dict[str, Any], state: dict[str, Any], final_text: str = "") -> dict[str, Any]:
        submission = state.get("submitted_payload") or final_text
        return grade_submission(
            task=task,
            submission=submission,
            tool_outputs=state.get("tool_outputs", []),
            tool_codes=state.get("tool_codes", []),
            verifier_mode=self.verifier_mode,
        )
