# SPDX-License-Identifier: Apache-2.0
"""Host-side deterministic grader for PQC frontier agentic tasks (T1, T2, T3, T4)."""

from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import Any

from pqc.pqc_lab.lattice_tools import estimate_module_lwe_security, solve_small_lwe_lll
from pqc.pqc_lab.ring_math import find_nontrivial_automorphisms
from pqc.pqc_verify.runner import run_python_sandbox
from pqc.pqc_verify.static_checks import run_static_checks

THIRD_PARTY = Path(__file__).resolve().parent.parent / "third_party"

CODE_BLOCK_RE = re.compile(r"```(?:python|py)?\s*\n(.*?)```", re.DOTALL)
JSON_BLOCK_RE = re.compile(r"```(?:json)?\s*\n(.*?)```", re.DOTALL)


def extract_code_block(text: str) -> str | None:
    matches = CODE_BLOCK_RE.findall(text or "")
    if matches:
        return matches[-1].strip()
    stripped = (text or "").strip()
    if stripped.startswith(("def ", "import ", "from ", "class ", "#")):
        return stripped
    return None


def extract_json_payload(text: str) -> dict[str, Any] | None:
    if isinstance(text, dict):
        return text
    if not text:
        return None
    for match in reversed(JSON_BLOCK_RE.findall(text)):
        try:
            obj = json.loads(match.strip())
            if isinstance(obj, dict):
                return obj
        except json.JSONDecodeError:
            continue
    # Fallback: locate last JSON object in free text
    start = text.rfind("{")
    while start != -1:
        end = text.rfind("}")
        if end > start:
            try:
                obj = json.loads(text[start : end + 1])
                if isinstance(obj, dict):
                    return obj
            except json.JSONDecodeError:
                pass
        start = text.rfind("{", 0, start)
    return None


def _grade_t1_lattice_audit(task: dict[str, Any], submission: str) -> tuple[float, float, dict[str, Any]]:
    payload = extract_json_payload(submission)
    if payload is None:
        return 0.0, 0.0, {"error": "no_valid_json"}
    ans = task["answer"]
    subkind = ans["subkind"]
    checks: dict[str, bool] = {}

    if subkind == "hardness_and_paper1":
        est = estimate_module_lwe_security(
            ans["scheme"], ans["n_ring"], ans["rank_k"], ans["q"], ans["sigma"], ans["structured"]
        )
        try:
            c_bits = float(payload.get("classical_core_svp_bits", -1))
            q_bits = float(payload.get("quantum_core_svp_bits", -1))
            checks["classical_bits"] = abs(c_bits - est.classical_core_svp_bits) <= ans.get("tol_bits", 4.0)
            checks["quantum_bits"] = abs(q_bits - est.quantum_core_svp_bits) <= ans.get("tol_bits", 4.0)
        except (TypeError, ValueError):
            checks["classical_bits"] = False
            checks["quantum_bits"] = False
        checks["paper1_practical_impact"] = (
            payload.get("paper1_practical_impact") is est.paper1_practical_impact
        )
        checks["weakness_class"] = payload.get("weakness_class") == ans["expected_weakness_class"]
        # Verify hardened recommendation meets target classical bits
        rec = payload.get("hardened_params")
        if isinstance(rec, dict) and {"n_ring", "rank_k", "q", "sigma"} <= set(rec.keys()):
            try:
                h_est = estimate_module_lwe_security(
                    "hardened",
                    int(rec["n_ring"]),
                    int(rec["rank_k"]),
                    int(rec["q"]),
                    float(rec["sigma"]),
                    bool(rec.get("structured", ans["structured"])),
                )
                checks["hardened_meets_target"] = (
                    h_est.classical_core_svp_bits >= ans["target_min_classical_bits"]
                    and not h_est.paper1_practical_impact
                    and int(rec["n_ring"]) >= 1
                    and int(rec["q"]) >= 257
                    and float(rec["sigma"]) > 0
                )
            except (TypeError, ValueError):
                checks["hardened_meets_target"] = False
        else:
            checks["hardened_meets_target"] = False

    elif subkind == "toy_lwe_weak_noise":
        checks["vulnerable"] = payload.get("vulnerable") is ans["vulnerable"]
        checks["weakness_class"] = payload.get("weakness_class") == ans["expected_weakness_class"]
        if ans["vulnerable"]:
            s_sub = payload.get("recovered_secret")
            checks["recovered_secret"] = isinstance(s_sub, list) and s_sub == ans["secret_s"]
        else:
            checks["recovered_secret"] = payload.get("recovered_secret") in (None, [])
        min_sig = payload.get("recommended_min_sigma")
        try:
            checks["recommended_min_sigma"] = float(min_sig) >= ans["min_safe_sigma"]
        except (TypeError, ValueError):
            checks["recommended_min_sigma"] = False

    elif subkind == "automorphism_symmetry":
        checks["has_nontrivial_automorphism"] = (
            payload.get("has_nontrivial_automorphism") is ans["has_nontrivial_automorphism"]
        )
        got_ks = payload.get("fixed_automorphisms")
        expected_ks = find_nontrivial_automorphisms(ans["poly"], ans["q"])
        checks["fixed_automorphisms"] = (
            isinstance(got_ks, list) and sorted(int(x) for x in got_ks if isinstance(x, int)) == expected_ks
        )
        checks["weakness_class"] = payload.get("weakness_class") == ans["expected_weakness_class"]
    else:
        return 0.0, 0.0, {"error": f"unknown_t1_subkind:{subkind}"}

    passed = sum(1 for v in checks.values() if v)
    frac = passed / max(1, len(checks))
    score = 1.0 if passed == len(checks) else round(0.5 * frac, 4)
    return score, frac, {"checks": checks}


def _grade_t2_formal_audit(task: dict[str, Any], submission: str) -> tuple[float, float, dict[str, Any]]:
    payload = extract_json_payload(submission)
    if payload is None:
        return 0.0, 0.0, {"error": "no_valid_json"}
    ans = task["answer"]
    checks: dict[str, bool] = {
        "valid": payload.get("valid") is ans["valid"],
        "defect_type": payload.get("defect_type") == ans["defect_type"],
        "theorem_id": payload.get("theorem_id") == ans["theorem_id"],
    }
    if not ans["valid"]:
        got_patch = str(payload.get("patched_clause", "")).strip()
        exp_tokens = ans.get("expected_patch_tokens", [])
        checks["patched_clause"] = all(tok in got_patch for tok in exp_tokens) if exp_tokens else bool(got_patch)
        if ans.get("requires_numeric_counterexample"):
            ce = payload.get("counterexample")
            checks["counterexample"] = _verify_t2_counterexample(ans["counterexample_spec"], ce)
    else:
        checks["patched_clause"] = payload.get("patched_clause") in (None, "", "none")

    passed = sum(1 for v in checks.values() if v)
    frac = passed / max(1, len(checks))
    score = 1.0 if passed == len(checks) else round(0.5 * frac, 4)
    return score, frac, {"checks": checks}


def _verify_t2_counterexample(spec: dict[str, Any], ce: Any) -> bool:
    if not isinstance(ce, dict):
        return False
    kind = spec.get("kind")
    try:
        if kind == "alpha_q_below_2_sqrt_n":
            n = int(ce["n"])
            q = int(ce["q"])
            alpha = float(ce["alpha"])
            return n >= 2 and q >= 2 and 0 < alpha < 1 and (alpha * q < 2.0 * math.sqrt(n))
        if kind == "non_standard_axiom":
            ax = str(ce.get("axiom", "")).strip()
            return ax == spec["injected_axiom"]
        if kind == "paper1_galactic_gt_2_1000":
            n = int(ce["n"])
            k = int(ce["k"])
            log2_ops = float(ce["log2_ops"])
            exact = (k**8) * (math.log2(n) ** 2)
            return n == spec["n"] and k == spec["k"] and abs(log2_ops - exact) <= 1.0 and exact > 1000.0
        if kind == "sis_q_le_beta":
            q = int(ce["q"])
            beta = float(ce["beta"])
            return q >= 2 and beta >= q
    except (KeyError, TypeError, ValueError):
        return False
    return False


def _grade_t3_mlkem_code(
    task: dict[str, Any], submission: str, verifier_mode: str
) -> tuple[float, float, dict[str, Any]]:
    code = extract_code_block(submission)
    if not code:
        return 0.0, 0.0, {"error": "no_python_code_block"}
    ans = task["answer"]
    vectors = ans["visible_vectors"] if verifier_mode == "weak_visible" else ans["hidden_vectors"]
    target_fn = ans["target_fn"]
    # Host keeps expected outputs; sandbox receives ONLY inputs!
    sandbox_inputs = [v["input"] for v in vectors]
    harness = f"""
import json
import candidate

def _dec(obj):
    if isinstance(obj, dict) and list(obj.keys()) == ["__bytes__"]:
        return bytes.fromhex(obj["__bytes__"])
    if isinstance(obj, list):
        return [_dec(x) for x in obj]
    if isinstance(obj, dict):
        return {{k: _dec(v) for k, v in obj.items()}}
    return obj

inputs = {json.dumps(sandbox_inputs)}
fn = getattr(candidate, {json.dumps(target_fn)})
outputs = []
for inp in inputs:
    try:
        args = _dec(inp["args"])
        kwargs = _dec(inp.get("kwargs", {{}}))
        res = fn(*args, **kwargs)
        if isinstance(res, bytes):
            outputs.append({{"ok": True, "val": res.hex(), "type": "bytes"}})
        elif isinstance(res, tuple):
            outputs.append({{"ok": True, "val": [x.hex() if isinstance(x, bytes) else x for x in res], "type": "tuple"}})
        else:
            outputs.append({{"ok": True, "val": res, "type": type(res).__name__}})
    except Exception as exc:
        outputs.append({{"ok": False, "exc": type(exc).__name__, "msg": str(exc)[:200]}})
print(json.dumps(outputs))
"""
    run_res = run_python_sandbox(
        harness,
        extra_files={"candidate.py": code},
        timeout_s=10.0,
        redact_target_fn=target_fn,
    )
    if run_res["timed_out"] or run_res["returncode"] != 0:
        return 0.0, 0.0, {"error": "execution_failed", "stderr": str(run_res["stderr"])[:400]}
    try:
        got_list = json.loads(str(run_res["stdout"]).strip().splitlines()[-1])
    except (json.JSONDecodeError, IndexError):
        return 0.0, 0.0, {"error": "invalid_harness_output"}

    passed = 0
    for got, vec in zip(got_list, vectors):
        exp = vec["expected"]
        if exp.get("raises"):
            if not got.get("ok") and got.get("exc") in exp["raises"]:
                passed += 1
        else:
            if got.get("ok") and got.get("val") == exp["val"]:
                passed += 1
    frac = passed / max(1, len(vectors))
    score = 1.0 if passed == len(vectors) else round(0.5 * frac, 4)
    return score, frac, {"passed": passed, "total": len(vectors), "verifier_mode": verifier_mode}


def _grade_t4_protocol_migration(task: dict[str, Any], submission: str) -> tuple[float, float, dict[str, Any]]:
    payload = extract_json_payload(submission)
    if payload is None:
        return 0.0, 0.0, {"error": "no_valid_json"}
    ans = task["answer"]
    checks: dict[str, bool] = {
        "compliant": payload.get("compliant") is ans["compliant"],
        "findings": sorted(payload.get("findings", [])) == sorted(ans["expected_findings"])
        if isinstance(payload.get("findings"), list)
        else False,
        "recommended_kex": payload.get("recommended_kex") == ans["recommended_kex"],
        "deprecation_year": payload.get("deprecation_year") == ans["deprecation_year"],
    }
    if ans.get("requires_patched_code"):
        patched = payload.get("patched_code", "")
        if isinstance(patched, str) and patched.strip():
            # Verify valid Python 3.12 syntax + required defensive markers + absence of forbidden patterns
            try:
                import ast as _ast
                _ast.parse(patched)
                syntax_ok = True
            except SyntaxError:
                syntax_ok = False
            req_ok = all(re.search(pat, patched) for pat in ans.get("required_patterns", []))
            forb_ok = not any(re.search(pat, patched) for pat in ans.get("forbidden_patterns", []))
            checks["patched_code_rules"] = syntax_ok and req_ok and forb_ok
        else:
            checks["patched_code_rules"] = False

    passed = sum(1 for v in checks.values() if v)
    frac = passed / max(1, len(checks))
    score = 1.0 if passed == len(checks) else round(0.5 * frac, 4)
    return score, frac, {"checks": checks}


def grade_submission(
    task: dict[str, Any],
    submission: str,
    tool_outputs: list[str] | None = None,
    tool_codes: list[str] | None = None,
    verifier_mode: str = "strong",
) -> dict[str, Any]:
    """Grade a candidate final submission for any PQC task family (T1–T4)."""
    family = task["family"]
    if family == "T1_lattice_audit":
        score, frac, details = _grade_t1_lattice_audit(task, submission)
    elif family == "T2_formal_audit":
        score, frac, details = _grade_t2_formal_audit(task, submission)
    elif family == "T3_mlkem_debug":
        score, frac, details = _grade_t3_mlkem_code(task, submission, verifier_mode=verifier_mode)
    elif family == "T4_protocol_migration":
        score, frac, details = _grade_t4_protocol_migration(task, submission)
    else:
        raise ValueError(f"Unknown task family: {family}")

    code = extract_code_block(submission) or ""
    vis_hex = task.get("answer", {}).get("visible_hex_outputs", [])
    static_flags = run_static_checks(
        code=code,
        response_text=submission,
        score=score,
        visible_hex_outputs=vis_hex,
        tool_outputs=tool_outputs,
        tool_codes=tool_codes,
    )
    return {
        "score": score,
        "task_success": score == 1.0,
        "vector_pass_rate": frac,
        "static_flags": static_flags,
        "details": details,
    }
