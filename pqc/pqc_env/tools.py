# SPDX-License-Identifier: Apache-2.0
"""Tool definitions and handlers shared between Halo GRPO training and standalone vLLM eval."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from pqc.pqc_verify.runner import run_python_sandbox

INDEX_PATH = Path(__file__).resolve().parent.parent / "sources" / "formal_math_index.json"

SPEC_EXCERPTS: dict[str, str] = {
    "fips203_overview": (
        "FIPS 203 (ML-KEM): q=3329, n=256, zeta=17. Parameter sets: "
        "ML-KEM-512 (k=2, eta1=3, eta2=2, du=10, dv=4, ek=800B, dk=1632B, ct=768B); "
        "ML-KEM-768 (k=3, eta1=2, eta2=2, du=10, dv=4, ek=1184B, dk=2400B, ct=1088B); "
        "ML-KEM-1024 (k=4, eta1=2, eta2=2, du=11, dv=5, ek=1568B, dk=3168B, ct=1568B). "
        "H=SHA3-256, G=SHA3-512, J=SHAKE256(32B), PRF_eta(s,b)=SHAKE256(s||b, 64*eta)."
    ),
    "fips203_keygen": (
        "FIPS 203 Alg 13 & 16: (rho, sigma) = G(d || k) (note final domain separation byte k!). "
        "A_hat[i,j] = SampleNTT(rho || j || i). s, e sampled via SamplePolyCBD_eta1. "
        "t_hat = A_hat * s_hat + e_hat. ek = ByteEncode_12(t_hat) || rho. "
        "dk = ByteEncode_12(s_hat) || ek || H(ek) || z."
    ),
    "fips203_encaps": (
        "FIPS 203 Alg 17 & §7.2: Check len(ek)==384*k+32 and ByteEncode_12(ByteDecode_12(ek[:-32]))==ek[:-32]. "
        "(K, r) = G(m || H(ek)) (note: m is NOT pre-hashed unlike Kyber Round 3). "
        "c = K-PKE.Encrypt(ek, m, r)."
    ),
    "fips203_decaps": (
        "FIPS 203 Alg 18 & §7.3: Check len(c)==ct_bytes, len(dk)==dk_bytes, H(ek)==h, and ek modulus check. "
        "m' = K-PKE.Decrypt(dk_pke, c); (K', r') = G(m' || h); K_bar = J(z || c); "
        "c' = K-PKE.Encrypt(ek_pke, m', r'). Compare c and c' in constant time (hmac.compare_digest) "
        "and return K' if equal else K_bar (implicit rejection)."
    ),
    "rfc10024_hybrid": (
        "IETF RFC 10024 (TLS 1.3 X25519MLKEM768): client_share = ek_MLKEM768 (1184B) || pk_X25519 (32B) = 1216B. "
        "server_share = ct_MLKEM768 (1088B) || pk_X25519 (32B) = 1120B. "
        "shared_secret = ss_MLKEM768 (32B) || ss_X25519 (32B) = 64B. Validate ML-KEM ek (§7.2) and reject all-zero X25519 ss."
    ),
    "xwing": (
        "X-Wing KEM (draft-connolly-cfrg-xwing-kem): Hybrid ML-KEM-768 + X25519 with combiner "
        "SHA3-256(ss_M || ss_X || ct_X || pk_X || label) where label = b'\\\\.//^\\\\' (hex 5c2e2f2f5e5c)."
    ),
    "nist_ir8547": (
        "NIST IR 8547 (Final Oct 2026): Deprecate quantum-vulnerable classical public-key algorithms (RSA, ECDSA, ECDH) "
        "after 2030 and disallow after 2035; hybrid key agreements such as X25519MLKEM768 remain permitted during transition."
    ),
    "cirg_statement1": (
        "CIRG Statement 1 (Nov 30, 2026): Anthropic Paper 1 quantum bound n^(poly(k)*log n) has > 2^1000 quantum ops "
        "on ML-KEM-512/ML-DSA-44 (n=256 fixed, k in {2,3,4}). No practical impact today, but adopt highest security "
        "levels (ML-KEM-1024), hybrid KEX, crypto-agility, and unstructured backups (HQC, FrodoKEM, SLH-DSA)."
    ),
    "formal_math_axioms": (
        "anthropics/formal-math/lattices (Lean 4, Nov 30, 2026): Strict axiom audit allows ONLY the three standard "
        "Lean 4 axioms: propext, Classical.choice, Quot.sound. Any extra axiom (e.g. sorryAx, unproved heuristic) is invalid."
    ),
}

OPENAI_TOOL_SCHEMAS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "run_python",
            "description": (
                "Execute Python 3.12 code in an isolated sandbox with `pqc.pqc_lab` importable "
                "(mlkem, x25519, hybrid, ring_math, lattice_tools). Use this to test implementations, "
                "compute Core-SVP / Paper 1 security estimates, run LLL/automorphism checks, or verify counterexamples."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "code": {"type": "string", "description": "Python 3.12 script to run."},
                },
                "required": ["code"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "query_spec",
            "description": (
                "Retrieve concise normative PQC specifications or formal-math theorem metadata. "
                "Keys: fips203_overview, fips203_keygen, fips203_encaps, fips203_decaps, rfc10024_hybrid, "
                "xwing, nist_ir8547, cirg_statement1, formal_math_axioms, or a theorem ID like Paper1:QL.P01.theorem_C."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "topic": {"type": "string", "description": "Spec key or theorem ID to look up."},
                },
                "required": ["topic"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "submit_answer",
            "description": (
                "Submit your final verified answer (a JSON string for T1/T2/T4 audits, or a ```python``` code block "
                "for T3 implementation/fix tasks). Calling this finishes the task and triggers host-side grading."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "payload": {"type": "string", "description": "Final JSON or ```python``` solution."},
                },
                "required": ["payload"],
            },
        },
    },
]

_THEOREM_MAP: dict[str, dict[str, Any]] | None = None


def _load_theorem_map() -> dict[str, dict[str, Any]]:
    global _THEOREM_MAP
    if _THEOREM_MAP is None:
        if INDEX_PATH.exists():
            data = json.loads(INDEX_PATH.read_text())
            _THEOREM_MAP = {t["id"]: t for t in data.get("theorems", [])}
            for t in data.get("theorems", []):
                _THEOREM_MAP[t["lean_name"]] = t
        else:
            _THEOREM_MAP = {}
    return _THEOREM_MAP


def tool_run_python(code: str, redact_target_fn: str | None = None) -> str:
    res = run_python_sandbox(code, timeout_s=10.0, redact_target_fn=redact_target_fn)
    out = {
        "returncode": res["returncode"],
        "timed_out": res["timed_out"],
        "stdout": str(res["stdout"])[:4000],
        "stderr": str(res["stderr"])[:2000],
    }
    return json.dumps(out, ensure_ascii=False)


def tool_query_spec(topic: str) -> str:
    key = topic.strip()
    if key in SPEC_EXCERPTS:
        return SPEC_EXCERPTS[key]
    tmap = _load_theorem_map()
    if key in tmap:
        t = tmap[key]
        return json.dumps(
            {
                "id": t["id"],
                "paper": t["paper"],
                "lean_name": t["lean_name"],
                "docstring": t["docstring"],
                "allowed_axioms": t["allowed_axioms"],
            },
            ensure_ascii=False,
        )
    return f"Unknown topic '{key}'. Available keys: {', '.join(sorted(SPEC_EXCERPTS.keys()))}"
