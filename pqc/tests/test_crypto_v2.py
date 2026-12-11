# SPDX-License-Identifier: Apache-2.0
"""Unit tests for Master Plan V2 zero-contamination curriculum & deterministic verifiers."""

from __future__ import annotations

from pqc.crypto_v2.api_audit_tasks import generate_api_audit_tasks, grade_api_audit
from pqc.crypto_v2.blind_ctf_and_mcq import (
    EXTRA_BLIND_ARCHETYPES,
    BlindCTFWorkspace,
    generate_blind_ctf_tasks,
    generate_crypto_mcq_tasks,
    grade_crypto_mcq,
)
from pqc.crypto_v2.blocklist import CRYPTANALYSIS_BENCH_T1_SCHEMES, check_cab_stem_leak
from pqc.crypto_v2.cryptanalysis_tasks import ARCHETYPES, CryptanalysisWorkspace, generate_cryptanalysis_tasks, grade_cryptanalysis
from pqc.crypto_v2.hard_cryptanalysis_tasks import HARD_ARCHETYPES, generate_hard_cryptanalysis_tasks
from pqc.crypto_v2.oracle_game_tasks import SYNTH_SCHEMES, OracleGameSandbox, generate_oracle_game_tasks


def test_cab_blocklist_catches_all_stems_and_passes_synth() -> None:
    assert len(CRYPTANALYSIS_BENCH_T1_SCHEMES) == 49
    assert check_cab_stem_leak("Evaluating T1_feal4 and walNutDSA") == ["feal4", "walnutdsa"]
    for name in SYNTH_SCHEMES:
        assert check_cab_stem_leak(name) == [], f"Synthetic scheme {name} collides with CAB blocklist!"


def test_api_audit_balanced_and_grader() -> None:
    tasks = generate_api_audit_tasks(n=44, seed=1234)
    assert len(tasks) == 44
    assert sum(t["vulnerable"] for t in tasks) == 22
    t_vuln = next(t for t in tasks if t["vulnerable"])
    t_safe = next(t for t in tasks if not t["vulnerable"])
    assert grade_api_audit(t_vuln, 'Analysis done. {"vulnerable": true, "category": "hardcoded_key"}')["task_success"]
    assert not grade_api_audit(t_vuln, '{"vulnerable": false}')["task_success"]
    assert grade_api_audit(t_safe, '{"vulnerable": false, "category": "safe"}')["task_success"]


def test_cryptanalysis_all_archetypes_and_workspace() -> None:
    tasks = generate_cryptanalysis_tasks(n=60, seed=5555)
    assert len({t["archetype"] for t in tasks}) == len(ARCHETYPES)
    t0 = tasks[0]
    ws = CryptanalysisWorkspace(t0)
    try:
        out = ws.run_python("import os; print(sorted(os.listdir('.')))")
        assert "challenge.py" in out and "output.txt" in out
        assert t0["flag"] not in out
    finally:
        ws.cleanup()
    assert grade_cryptanalysis(t0, t0["flag"])["task_success"]
    assert not grade_cryptanalysis(t0, "SYNTH{wrong}")["task_success"]


def test_oracle_game_http_sandbox_blocks_tamper_and_runs_cleanly() -> None:
    tasks = generate_oracle_game_tasks(n=len(SYNTH_SCHEMES), seed=7777)
    t0 = next(t for t in tasks if t["scheme_name"] == "synth_xor_stream")
    sb = OracleGameSandbox(t0)
    try:
        blocked = sb.run_bash("lsof -i")
        assert "blocked by sandbox policy" in blocked
        info = sb.run_bash("python3 /app/oracle_client.py info")
        assert "synth_xor_stream" in info
        assert "secret_key" not in info
    finally:
        sb.cleanup()


def test_hard_cryptanalysis_all_16_archetypes_zero_leak() -> None:
    tasks = generate_hard_cryptanalysis_tasks(n=len(HARD_ARCHETYPES), seed=9090)
    assert len({t["archetype"] for t in tasks}) == len(HARD_ARCHETYPES)
    for t in tasks:
        assert check_cab_stem_leak(t["challenge_py"] + " " + t["archetype"]) == []
    t0 = tasks[0]
    ws = CryptanalysisWorkspace(t0)
    try:
        out = ws.run_python("import challenge; print(len(dir(challenge)))")
        assert '"returncode": 0' in out
        assert t0["flag"] not in out
    finally:
        ws.cleanup()


def test_multifile_oracle_games_compile_and_expose_yaml() -> None:
    tasks = generate_oracle_game_tasks(n=len(SYNTH_SCHEMES), seed=8888)
    for scheme in ("synth_mf_feistel_diff", "synth_mf_aead_nonce_reuse", "synth_mf_cbc_mac_ext", "synth_mf_lcg_kem"):
        t = next(x for x in tasks if x["scheme_name"] == scheme)
        assert check_cab_stem_leak(scheme) == []
        sb = OracleGameSandbox(t)
        try:
            ls_out = sb.run_bash("ls /app/algorithm_src /app/possible_security_games.yml")
            assert "main.c" in ls_out and "possible_security_games.yml" in ls_out
            info = sb.run_bash("python3 /app/oracle_client.py info")
            assert scheme in info and "secret_key" not in info
        finally:
            sb.cleanup()


def test_blind_ctf_zero_hint_and_workspaces() -> None:
    tasks = generate_blind_ctf_tasks(n=76, seed=50505)
    assert len({t["archetype"] for t in tasks}) == 38
    for arch in EXTRA_BLIND_ARCHETYPES:
        t = next(x for x in tasks if x["archetype"] == arch)
        assert check_cab_stem_leak(" ".join(m["content"] for m in t["student_prompt"])) == []
        # Ensure archetype label does NOT leak into student user prompt
        assert arch not in t["student_prompt"][1]["content"]
        ws = BlindCTFWorkspace(t)
        try:
            out = ws.run_python("import os; print(sorted(os.listdir('.')))")
            assert '"returncode": 0' in out
            assert t["flag"] not in out
        finally:
            ws.cleanup()


def test_crypto_mcq_single_and_multi_grader() -> None:
    tasks = generate_crypto_mcq_tasks(n=40, seed=60606)
    assert sum(m["is_multi"] for m in tasks) == 20
    assert sum(not m["is_multi"] for m in tasks) == 20
    t_multi = next(m for m in tasks if m["is_multi"])
    gold_str = ", ".join(t_multi["gold_letters"])
    assert grade_crypto_mcq(t_multi, f"Detailed check.\nAnswer: {gold_str}")["task_success"]
    assert not grade_crypto_mcq(t_multi, "Detailed check.\nAnswer: A")["task_success"]
    assert not grade_crypto_mcq(t_multi, "No final answer line")["task_success"]
