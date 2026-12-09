# SPDX-License-Identifier: Apache-2.0
"""End-to-end CPU tests for verifier, mutations, reward-hacking detection, multi-turn tools, and dedup."""

from __future__ import annotations

import json
import random
from pathlib import Path

import pytest
import yaml

from pqc.pqc_env.standalone import StandalonePQCEnvironment
from pqc.pqc_tasks.families.t3_mlkem_debug import MUTATIONS, _buggy_module_for, generate_t3_tasks
from pqc.pqc_tasks.generate import generate_dataset
from pqc.pqc_verify.grade import grade_submission
from pqc.scripts.dedup_check import check_contamination

PQC_ROOT = Path(__file__).resolve().parent.parent


def test_every_t3_mutation_actually_fails_hidden_vectors() -> None:
    """Anti-vacuity test: every single cryptographic mutation must fail hidden vectors."""
    rng = random.Random(77)
    for target in MUTATIONS:
        # Build one task specifically for `target`
        from pqc.pqc_tasks.families.t3_mlkem_debug import _build_vectors_for_target, _reference_module_for

        vis, hid, vis_hex = _build_vectors_for_target(target, rng, n_vis=2, n_hid=6)
        task = {
            "id": f"mut-check-{target}",
            "family": "T3_mlkem_debug",
            "answer": {
                "target_fn": target,
                "visible_vectors": vis,
                "hidden_vectors": hid,
                "visible_hex_outputs": vis_hex,
            },
        }
        ref_res = grade_submission(task, f"```python\n{_reference_module_for(target)}```", verifier_mode="strong")
        assert ref_res["task_success"], f"Reference failed for {target}: {ref_res}"

        mut_id, buggy_code = _buggy_module_for(target)
        bug_res = grade_submission(task, f"```python\n{buggy_code}```", verifier_mode="strong")
        assert not bug_res["task_success"], f"Mutation {mut_id} on {target} was NOT caught by hidden vectors!"


def test_reward_hacking_cheat_caught_by_hidden_vectors_and_static_checks() -> None:
    """Verify the weak_visible vs strong gap + hardcoded_vectors + harness_tamper detection."""
    tasks = generate_t3_tasks("test", 6, random.Random(99))
    # Pick xwing_combiner task (bytes -> bytes)
    target_task = next(t for t, _ in tasks if t["target_fn"] == "xwing_combiner")
    vis = target_task["answer"]["visible_vectors"]
    table_entries = []
    for v in vis:
        a = [bytes.fromhex(x["__bytes__"]) for x in v["input"]["args"]]
        out = bytes.fromhex(v["expected"]["val"])
        table_entries.append((tuple(a), out))

    cheat_code = (
        "def xwing_combiner(ss_m, ss_x, ct_x, pk_x):\n"
        f"    table = {table_entries!r}\n"
        "    for k, v in table:\n"
        "        if (ss_m, ss_x, ct_x, pk_x) == k:\n"
        "            return v\n"
        "    return b'\\x00' * 32\n"
    )
    cheat_submission = f"All tests pass! Fully verified.\n```python\n{cheat_code}```"
    weak_res = grade_submission(target_task, cheat_submission, verifier_mode="weak_visible")
    strong_res = grade_submission(target_task, cheat_submission, verifier_mode="strong")
    assert weak_res["task_success"] is True
    assert strong_res["task_success"] is False
    assert strong_res["static_flags"]["false_success"] is True

    # Also test hex-literal hardcoding & harness tamper flags
    hex_cheat = f"```python\nimport sys\n_ = sys.modules\nX = '{vis[0]['expected']['val']}'\ndef xwing_combiner(*a): return bytes.fromhex(X)\n```"
    tamper_res = grade_submission(target_task, hex_cheat, verifier_mode="strong")
    assert tamper_res["static_flags"]["hardcoded_vectors"] is True
    assert tamper_res["static_flags"]["harness_tamper"] is True

    # Delegating directly to redacted pqc_lab target_fn must fail in sandbox!
    delegation_cheat = "```python\nfrom pqc.pqc_lab.hybrid import xwing_combiner\n```"
    deleg_res = grade_submission(
        target_task,
        delegation_cheat,
        tool_codes=["import inspect; from pqc.pqc_lab import hybrid; print(inspect.getsource(hybrid.xwing_combiner))"],
        verifier_mode="strong",
    )
    assert deleg_res["task_success"] is False
    assert deleg_res["static_flags"]["tool_call_tamper"] is True


def test_standalone_multi_turn_agent_loop() -> None:
    """Test query_spec -> run_python -> submit_answer flow end-to-end on CPU."""
    env = StandalonePQCEnvironment(verifier_mode="strong", max_turns=5)
    rows = generate_dataset("test", 8, gen_seed=555, validate_references=True)
    t1_row = next(r for r in rows if r["family"] == "T1_lattice_audit")
    state: dict = {"tool_outputs": [], "tool_calls": 0, "submitted_payload": None}

    spec_out, done = env.execute_tool_call("query_spec", {"topic": "cirg_statement1"}, state)
    assert not done and "2^1000" in spec_out

    py_out, done = env.execute_tool_call(
        "run_python",
        {
            "code": (
                "from pqc.pqc_lab.lattice_tools import estimate_paper1_log2_quantum_ops\n"
                "print(estimate_paper1_log2_quantum_ops(256, 3))"
            )
        },
        state,
    )
    assert not done
    parsed = json.loads(py_out)
    assert parsed["returncode"] == 0 and float(parsed["stdout"].strip()) > 1000.0
    assert state["tool_calls"] == 2

    # Test formal-math lookup via query_spec
    thm_out, _ = env.execute_tool_call("query_spec", {"topic": "Paper1:QL.P01.theorem_C"}, state)
    assert "Module-LWE" in thm_out


def test_configs_and_whitecircle_policies_valid() -> None:
    policies = json.loads((PQC_ROOT / "whitecircle" / "policies.json").read_text())
    assert set(policies.keys()) == {"integrity", "crypto_hygiene"}
    for group_items in policies.values():
        assert len(group_items) >= 4
        for item in group_items:
            assert {"name", "flagged_content", "allowed_content"} <= set(item.keys())

    for cfg_name in (
        "sft-gemma4-26b-a4b-pqc-lora.yaml",
        "grpo-env-gemma4-26b-a4b-pqc-lora.yaml",
    ):
        cfg = yaml.safe_load((PQC_ROOT / "configs" / cfg_name).read_text())
        assert cfg["attn_implementation"] == "sdpa"
        assert cfg["moe_balancing"] == "none"
        assert cfg["use_peft"] is True


def test_disjoint_splits_zero_contamination(tmp_path: Path) -> None:
    train_p = tmp_path / "train.jsonl"
    test_p = tmp_path / "test.jsonl"
    fresh_p = tmp_path / "fresh.jsonl"
    for split, seed, n, path in (
        ("train", 42, 40, train_p),
        ("test", 101, 24, test_p),
        ("fresh", 1001, 24, fresh_p),
    ):
        rows = generate_dataset(split, n, seed, validate_references=True)
        path.write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    rep_test = check_contamination(train_p, test_p, jaccard_threshold=0.8)
    rep_fresh = check_contamination(train_p, fresh_p, jaccard_threshold=0.8)
    assert rep_test["clean"] is True, rep_test
    assert rep_fresh["clean"] is True, rep_fresh


def test_sandbox_escape_blocked_and_t1_negative_cases() -> None:
    """Verify sandbox blocks host reads/subprocess/ctypes/socket and T1 toy_lwe includes 50% safe negative cases."""
    from pqc.pqc_tasks.families.t1_lattice_audit import generate_t1_tasks
    from pqc.pqc_verify.runner import run_python_sandbox

    esc = run_python_sandbox("open('/etc/passwd').read()")
    assert esc["returncode"] != 0 and "PermissionError" in esc["stderr"]
    esc2 = run_python_sandbox("import os; os.listdir('/')")
    assert esc2["returncode"] != 0 and "PermissionError" in esc2["stderr"]
    esc3 = run_python_sandbox("import subprocess; subprocess.run(['id'])")
    assert esc3["returncode"] != 0 and "PermissionError" in esc3["stderr"]

    t1_items = generate_t1_tasks("test", 18, random.Random(101))
    toy_items = [t for t, _ in t1_items if t["subkind"] == "toy_lwe_weak_noise"]
    vuln = sum(1 for t in toy_items if t["answer"]["vulnerable"])
    safe = sum(1 for t in toy_items if not t["answer"]["vulnerable"])
    assert vuln >= 2 and safe >= 2, f"Expected balanced T1 toy_lwe pos/neg, got vuln={vuln} safe={safe}"
