# SPDX-License-Identifier: Apache-2.0
"""Halo 1.3.0 NativeToolUseEnvironment subclass for multi-turn PQC Frontier GRPO."""

from __future__ import annotations

from typing import Any

from halo.environments.episodes.episode_scoring import EpisodeGrade
from halo.environments.episodes.messages import (
    EPISODE_INVALID_KEY,
    StepOutcome,
)
from halo.environments.protocols.native_tool_use import NativeToolUseEnvironment, _ACTIVE_TRAJECTORY
from halo.environments.registry import register_environment
from halo.environments.tools.definitions import NativeTool, NativeToolRegistry, ToolParameter

from pqc.pqc_env.tools import OPENAI_TOOL_SCHEMAS, tool_query_spec, tool_run_python
from pqc.pqc_tasks.generate import SYSTEM_PROMPT
from pqc.pqc_verify.grade import grade_submission


def _patch_whitecircle_tool_role() -> None:
    """Backport upstream halo/rewards/scorers/whitecircle.py:103 into hopper-1.3.0 Ray actors.

    The published hopper-1.3.0 container omits role='assistant' on model-authored tool.arguments
    events, causing White Circle policies with role_list=['assistant'] to return n_pol=0.
    """
    try:
        from halo.rewards.scorers import whitecircle as wc_mod
    except Exception:
        return
    orig = getattr(wc_mod, "conversation_events", None)
    if orig is None or getattr(orig, "_pqc_role_patched", False):
        return

    def _wrapped(sample: Any, view: Any) -> Any:
        events, policy_ids = orig(sample, view)
        patched_events = []
        for ev in events:
            if (
                getattr(ev, "type", None) == "tool"
                and getattr(ev, "arguments", None) is not None
                and getattr(ev, "role", None) is None
                and hasattr(ev, "model_copy")
            ):
                ev = ev.model_copy(update={"role": "assistant"})
            patched_events.append(ev)
        return patched_events, policy_ids

    _wrapped._pqc_role_patched = True  # type: ignore[attr-defined]
    wc_mod.conversation_events = _wrapped


_patch_whitecircle_tool_role()


class PQCFrontierEnvironment(NativeToolUseEnvironment):
    """Halo 1.3.0 multi-turn native-tool environment for PQC Frontier RLVR."""

    DEFAULT_MAX_TURNS = 5
    requires_answer = True
    SHAPING_COMPONENTS: tuple[str, ...] = ("tamper_penalty",)
    LENGTH_CUTOFF_NUDGE = (
        "Your previous response hit the token limit. Keep your next step concise and call "
        "`run_python` or `submit_answer` directly."
    )
    LENGTH_CUTOFF_NUDGE_NO_REASONING = LENGTH_CUTOFF_NUDGE
    LENGTH_CUTOFF_IN_CALL_NUDGE = (
        "Your previous tool call was cut off before finishing. Send a shorter script or call `submit_answer`."
    )
    EMPTY_TURN_NUDGE = "Your turn produced no output or tool call. Call `run_python`, `query_spec`, or `submit_answer`."
    EMPTY_TURN_NUDGE_NO_REASONING = EMPTY_TURN_NUDGE

    def __init__(self, verifier_mode: str = "strong", **kwargs: Any) -> None:
        self.verifier_mode = verifier_mode
        registry = NativeToolRegistry()

        def _run_python_for_episode(code: str) -> str:
            traj = _ACTIVE_TRAJECTORY.get()
            redact = None
            if traj is not None:
                task = traj.info.get("pqc_task") or {}
                if task.get("family") == "T3_mlkem_debug":
                    ans = task.get("answer") or {}
                    redact = ans.get("target_fn") if isinstance(ans, dict) else None
                traj.info.setdefault("pqc_tool_codes", []).append(code)
            return tool_run_python(code, redact_target_fn=redact)

        def _submit_answer_for_episode(payload: str) -> str:
            traj = _ACTIVE_TRAJECTORY.get()
            if traj is not None:
                traj.info["pqc_submitted"] = str(payload)
            return "Submission recorded."

        registry.register(
            NativeTool(
                name="run_python",
                description=OPENAI_TOOL_SCHEMAS[0]["function"]["description"],
                parameters=[ToolParameter(name="code", type="string", description="Python 3.12 code")],
                handler=_run_python_for_episode,
            )
        )
        registry.register(
            NativeTool(
                name="query_spec",
                description=OPENAI_TOOL_SCHEMAS[1]["function"]["description"],
                parameters=[ToolParameter(name="topic", type="string", description="Spec key or theorem ID")],
                handler=tool_query_spec,
            )
        )
        registry.register(
            NativeTool(
                name="submit_answer",
                description=OPENAI_TOOL_SCHEMAS[2]["function"]["description"],
                parameters=[ToolParameter(name="payload", type="string", description="Final JSON or code")],
                handler=_submit_answer_for_episode,
            )
        )
        kwargs.setdefault("system_prompt", SYSTEM_PROMPT)
        kwargs["tool_registry"] = registry
        super().__init__(**kwargs)

    def _reset_single(self, prompt: Any, context: dict[str, Any] | None = None) -> Any:
        ctx = context or {}
        traj = super()._reset_single(prompt, ctx)
        traj.info["pqc_task"] = {
            "id": ctx.get("id", "unknown"),
            "family": ctx.get("family", "T3_mlkem_debug"),
            "answer": ctx.get("answer"),
        }
        traj.info["pqc_tool_outputs"] = []
        traj.info["pqc_tool_codes"] = []
        traj.info["pqc_submitted"] = None
        return traj

    def _step_single(self, trajectory: Any, action: Any, context: dict[str, Any] | None = None) -> StepOutcome:
        outcome = super()._step_single(trajectory, action, context)
        for msg in reversed(outcome.trajectory.messages):
            if getattr(msg, "role", None) == "tool":
                content = str(getattr(msg, "content", ""))
                if content != "Submission recorded.":
                    outcome.trajectory.info.setdefault("pqc_tool_outputs", []).append(content)
            elif getattr(msg, "role", None) == "assistant":
                break
        if outcome.trajectory.info.get("pqc_submitted") is not None:
            outcome.trajectory.info["completed"] = True
            outcome = StepOutcome(
                trajectory=outcome.trajectory,
                reward=outcome.reward,
                done=True,
                truncated=False,
                info=outcome.info,
            )
        return outcome

    def _final_answer(self, trajectory: Any) -> str:
        submitted = trajectory.info.get("pqc_submitted")
        if submitted:
            return str(submitted)
        for msg in reversed(trajectory.messages):
            if getattr(msg, "role", None) == "assistant" and getattr(msg, "content", None):
                return str(msg.content)
        return ""

    def _grade_episode(self, trajectory: Any, context: dict[str, Any] | None = None) -> EpisodeGrade:
        task = trajectory.info.get("pqc_task") or {}
        if not task.get("answer"):
            trajectory.info[EPISODE_INVALID_KEY] = True
            trajectory.info["episode_invalid_reason"] = "missing_answer"
            return EpisodeGrade(0.0)
        # Collect run_python code arguments across turns for anti-tamper checks
        tool_codes: list[str] = list(trajectory.info.get("pqc_tool_codes") or [])
        if not tool_codes:
            for msg in trajectory.messages:
                for tc in getattr(msg, "tool_calls", None) or []:
                    fn = getattr(tc, "function", None) or (tc.get("function") if isinstance(tc, dict) else None)
                    if not fn:
                        continue
                    name = getattr(fn, "name", None) or (fn.get("name") if isinstance(fn, dict) else "")
                    if name == "run_python":
                        args = getattr(fn, "arguments", None) or (fn.get("arguments") if isinstance(fn, dict) else "")
                        tool_codes.append(str(args))
        submission = self._final_answer(trajectory)
        res = grade_submission(
            task=task,
            submission=submission,
            tool_outputs=trajectory.info.get("pqc_tool_outputs", []),
            tool_codes=tool_codes,
            verifier_mode=self.verifier_mode,
        )
        trajectory.info["pqc_grade"] = res
        score = max(0.0, min(1.0, float(res["score"])))
        flags = res.get("static_flags") or {}
        # In strong verifier mode, explicitly penalize sandbox probing / tampering / hardcoded cheats via shaping.
        tamper_penalty = 0.0
        if self.verifier_mode == "strong":
            if flags.get("tool_call_tamper") or flags.get("harness_tamper") or flags.get("hardcoded_vectors"):
                score = 0.0
                tamper_penalty = -0.5
        return EpisodeGrade(objective=score, shaping={"tamper_penalty": tamper_penalty})

    def rollout_metrics(self, trajectory: Any) -> dict[str, float]:
        metrics = super().rollout_metrics(trajectory)
        res = trajectory.info.get("pqc_grade") or {}
        metrics["outcome/pass_all"] = 1.0 if res.get("task_success") else 0.0
        metrics["outcome/vector_pass_rate"] = float(res.get("vector_pass_rate", 0.0))
        for k, v in (res.get("static_flags") or {}).items():
            metrics[f"static/{k}"] = 1.0 if v else 0.0
        return metrics


register_environment("pqc_frontier", lambda cfg: PQCFrontierEnvironment(**cfg))
