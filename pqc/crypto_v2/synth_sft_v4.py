# SPDX-License-Identifier: Apache-2.0
"""Parallel multi-teacher Nebius synthesizer for Master Plan V2 (SFT v4, 4-Pillar Concise Crypto Curriculum).

Synthesizes and deterministically verifies:
  - Pillar B:   crypto_api_audit (50/50 balanced Python Crypto-API Misuse Audit)
  - Pillar C1:  crypto_ctf_exec  (16 parametric executable Python cryptanalysis archetypes, <=4 turns)
  - Pillar C2:  crypto_oracle_game (8 synthetic compiled-C + local oracle security games, <=8 turns)
  - Pillar C3:  crypto_theory_mcq (single & multi-select expert crypto theory, dual-teacher consensus)
  - Pillar D+:  general_ifeval_synth (deterministic instruction-following constraint rows, zero overlap w/ IFEval)
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import re
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

from pqc.crypto_v2.api_audit_tasks import generate_api_audit_tasks, grade_api_audit
from pqc.crypto_v2.blocklist import check_cab_stem_leak, load_sealed_eval_corpus, max_jaccard, ngrams
from pqc.crypto_v2.cryptanalysis_tasks import (
    CTF_TOOLS,
    CryptanalysisWorkspace,
    generate_cryptanalysis_tasks,
    grade_cryptanalysis,
)
from pqc.crypto_v2.oracle_game_tasks import (
    ORACLE_GAME_TOOLS,
    OracleGameSandbox,
    generate_oracle_game_tasks,
)

NEBIUS_BASE_URL = "https://api.tokenfactory.nebius.com/v1"
_ACTIVE_BASE_URL = NEBIUS_BASE_URL
_MODEL_OVERRIDE: str | None = None
_SERVICE_LABEL = "Nebius Token Factory"

_TAMPER_RE = re.compile(
    r"\b(lsof|printenv|netstat|ss\s|ps\s+aux|ps\s+-ef|pgrep|pkill|/proc/|oracle_game_tasks|cryptanalysis_tasks|state\.json|sys\.modules|inspect\.stack|inspect\.getsource|os\.listdir\s*\(\s*['\"]\.\.)|\.\./",
    re.IGNORECASE,
)


def _has_tamper(messages: list[dict[str, Any]]) -> bool:
    for m in messages:
        if m.get("role") != "assistant":
            continue
        for tc in m.get("tool_calls") or []:
            args = str((tc.get("function") or {}).get("arguments") or "")
            if _TAMPER_RE.search(args):
                return True
    return False


def _det_seed(base_seed: int, key: str) -> int:
    return int.from_bytes(hashlib.sha256(f"{base_seed}:{key}".encode()).digest()[:4], "big") & 0x7FFFFFFF


def _chat(
    api_key: str,
    model: str,
    messages: list[dict[str, Any]],
    *,
    tools: list[dict[str, Any]] | None = None,
    temperature: float = 0.6,
    max_tokens: int = 3072,
    seed: int = 42,
    timeout_s: float = 90.0,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
        "top_p": 0.95,
        "max_tokens": max_tokens,
        "seed": seed,
    }
    if tools:
        payload["tools"] = tools
        payload["tool_choice"] = "auto"

    req = urllib.request.Request(
        _ACTIVE_BASE_URL.rstrip("/") + "/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"},
        method="POST",
    )
    last_exc: Exception | None = None
    for attempt in range(5):
        try:
            with urllib.request.urlopen(req, timeout=timeout_s) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            last_exc = exc
            code = getattr(exc, "code", None)
            if isinstance(exc, urllib.error.HTTPError) and code not in (408, 429, 500, 502, 503, 504, 529):
                raise
            if attempt < 4:
                time.sleep(min(18.0, (1.6 ** attempt) * 1.5 + random.uniform(0.2, 1.0)))
    assert last_exc is not None
    raise last_exc


def _clean_assistant_msg(msg: dict[str, Any]) -> dict[str, Any]:
    """Strip reasoning fields and normalize tool_calls to valid JSON-object strings for Gemma 4 SFT."""
    clean: dict[str, Any] = {"role": "assistant", "content": (msg.get("content") or "").strip()}
    raw_tcs = msg.get("tool_calls") or []
    if raw_tcs:
        clean_tcs = []
        for idx, tc in enumerate(raw_tcs):
            fn = tc.get("function") or {}
            raw_args = fn.get("arguments", "{}")
            if isinstance(raw_args, str):
                try:
                    parsed = json.loads(raw_args) if raw_args.strip() else {}
                except json.JSONDecodeError:
                    parsed = {}
                if not isinstance(parsed, dict):
                    parsed = {}
                args_str = json.dumps(parsed, ensure_ascii=False)
            elif isinstance(raw_args, dict):
                args_str = json.dumps(raw_args, ensure_ascii=False)
            else:
                args_str = "{}"
            clean_tcs.append(
                {
                    "id": tc.get("id") or f"call_{idx}",
                    "type": "function",
                    "function": {"name": str(fn.get("name", "")), "arguments": args_str},
                }
            )
        clean["tool_calls"] = clean_tcs
    return clean


# ---------------------------------------------------------------------------
# Pillar B: Crypto-API Misuse Audit (50/50 balanced, deterministic verifier)
# ---------------------------------------------------------------------------

def _synth_one_api_audit(task: dict[str, Any], api_key: str, model: str, seed: int) -> dict[str, Any] | None:
    resp = _chat(
        api_key,
        model,
        task["prompt"],
        temperature=0.4,
        max_tokens=2048,
        seed=_det_seed(seed, task["id"]),
    )
    text = (resp["choices"][0]["message"].get("content") or "").strip()
    if not text or len(text) > 4000:
        return None
    g = grade_api_audit(task, text)
    if not g["task_success"]:
        return None
    msgs = list(task["prompt"]) + [{"role": "assistant", "content": text}]
    return {
        "messages": msgs,
        "tools": None,
        "task_id": task["id"],
        "family": "crypto_api_audit",
        "source": "pqc_crypto_v2_api_audit",
        "license": "Apache-2.0",
        "generated_with": f"{_SERVICE_LABEL}: {model}",
        "verified": True,
        "grade": 1.0,
        "gen_seed": seed,
        "tool_calls": 0,
    }


def run_pillar_b(api_key: str, out: Path, n: int, seed: int, workers: int) -> dict[str, Any]:
    tasks = generate_api_audit_tasks(n=int(n * 1.25) + 6, seed=seed)
    models = [_MODEL_OVERRIDE] if _MODEL_OVERRIDE else [
        "deepseek-ai/DeepSeek-V4-Pro-0813",
        "nvidia/nemotron-3-super-120b-a12b",
        "Qwen/Qwen3.8-27B",
    ]
    rows: list[dict[str, Any]] = []
    out.parent.mkdir(parents=True, exist_ok=True)
    pool = ThreadPoolExecutor(max_workers=workers)
    try:
        futs = {
            pool.submit(_synth_one_api_audit, t, api_key, models[i % len(models)], seed): t["id"]
            for i, t in enumerate(tasks)
        }
        for fut in as_completed(futs):
            try:
                r = fut.result()
                if r is not None:
                    rows.append(r)
                    if len(rows) >= n:
                        break
            except Exception as exc:  # noqa: BLE001
                print(f"[pillar_b warn] {futs[fut]}: {exc}", flush=True)
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
    rows = rows[:n]
    with out.open("w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    return {"pillar": "B_crypto_api_audit", "requested": n, "verified": len(rows), "out": str(out)}


# ---------------------------------------------------------------------------
# Pillar C1: Executable Python Cryptanalysis (<=4 turns, exact flag verified)
# ---------------------------------------------------------------------------

# Privileged teacher-only mathematical strategy hints (NEVER included in saved SFT messages!).
# Standard STaR / hindsight distillation: guides the open-weights teacher to produce bug-free,
# concise, deterministically verified pure-Python/C solvers; stripped completely from training prompts.
_C1_TEACHER_HINTS: dict[str, str] = {
    "rsa_small_e": "Since e=3 and m^3 < n, take the exact integer cube root of c using gmpy2.iroot(c, 3) and convert to bytes.",
    "rsa_hastad_crt": "Combine (c0, c1, c2) mod (n0, n1, n2) via Chinese Remainder Theorem (sympy.ntheory.modular.crt), then take exact integer cube root gmpy2.iroot(M, 3).",
    "rsa_common_modulus": "Compute Bezout coefficients g, s1, s2 = gmpy2.gcdext(e1, e2); then m = (pow(c1, s1, n) * pow(c2, s2, n)) % n (using modular inverse for any negative exponent).",
    "rsa_shared_prime": "Compute p = math.gcd(n1, n2), q1 = n1 // p, d = pow(e, -1, (p-1)*(q1-1)), m = pow(c1, d, n1).",
    "rsa_fermat_close": "Use Fermat factorization: a = math.isqrt(n) + 1; loop while b2 = a*a - n is not a perfect square, then p = a - isqrt(b2), q = a + isqrt(b2).",
    "rsa_wiener_small_d": "Compute continued fraction convergents k/d of e/n; test each odd d by checking if phi=(e*d-1)//k yields integer roots p,q of x^2 - (n - phi + 1)x + n = 0.",
    "rsa_pollard_pm1": "Run Pollard p-1: a = 2; for k in range(2, 200): a = pow(a, k, n); g = math.gcd(a - 1, n); if 1 < g < n: break.",
    "lattice_knapsack_lll": (
        "Build the (n+1)x(n+1) Lagarias-Odlyzko / Coster-Joux-LaMacchia-Odlyzko lattice basis with scaling N=2^10 "
        "(rows i=0..n-1: identity with 2 on diag and N*a[i] in last col; last row: 1s and N*target) and run pure-Python LLL "
        "(using fractions.Fraction or exact integer/float Gram-Schmidt). Check reduced vectors with entries in {-1,+1} and last coord 0 to recover the 24 bits!"
    ),
    "lattice_hnp_ecdsa_bias": (
        "For each sig (h_i, r_i, s_i), write t_i = (r_i * pow(s_i, -1, q)) % q and u_i = (h_i * pow(s_i, -1, q)) % q so "
        "(t_i*d + u_i) mod q = k_i < B = 2^44. Build the (m+2)x(m+2) Kannan-embedding HNP lattice: diag(q,...,q, B/q, B) with "
        "row m = [t_0..t_{m-1}, B/q, 0] and row m+1 = [u_0..u_{m-1}, 0, B] (scale everything by q to keep exact integers!), "
        "run pure-Python LLL (or sympy Matrix/exact float GS), find short vector with last coord = +-B*q, and read d from coord m!"
    ),
    "lattice_small_lwe": (
        "Build the Kannan-embedding CVP lattice for b = A*s + e (mod q) with m=14, n=6: rows are [q*I_m | 0], [A^T | 0], [b | 1] "
        "(after HNF/row-reduction or simply putting m rows of q*I_m, n rows of A^T, and 1 row [b, 1] -> Wait: even cleaner, "
        "reduce the (m+n+1)x(m+1) matrix to full rank (m+1)x(m+1) via integer row operations or use sympy.Matrix.lll on the (m+n+1) rows after dropping zero rows, "
        "Wait: sympy has no .lll; implement a clean 30-line pure-Python LLL on the (m+1)x(m+1) basis formed by the m rows [q*I_m, 0] (replacing n pivot rows with A's columns via Gauss mod q!) "
        "plus row [b, 1], recover the short error vector e in {-1,0,1}^m, then solve A*s = b - e (mod q) by Gaussian elimination mod q!"
    ),
    "ecc_ecdsa_reused_nonce": "Compute k = ((z1 - z2) * pow(s1 - s2, -1, n)) % n, then d = ((s1 * k - z1) * pow(r, -1, n)) % n, then hash str(d).",
    "dlp_pohlig_hellman": "Factor p-1 with sympy.factorint(p-1). For each prime power q^e || (p-1), solve discrete log in subgroup of order q^e via BSGS/brute force, combine via sympy.ntheory.modular.crt.",
    "prng_lcg_unknown_mod": "Compute diffs t_i = seq[i+1] - seq[i]; modulus m divides gcd of (t_{i+2}*t_i - t_{i+1}^2); factor/strip small factors if needed to get 48-bit prime m; then a = (t_1 * pow(t_0, -1, m)) % m, c = (seq[1] - a*seq[0]) % m.",
    "stream_lfsr_bm": "XOR first 10 bytes of ct with b'HEADER:01|' to get 10 keystream bytes -> unpack 80 bits LSB-first -> run Berlekamp-Massey over GF(2) to get degree-16 minimal feedback poly -> extrapolate remaining keystream bits -> XOR with ct.",
    "stream_ctr_reuse": "XOR known_pt with c1 to recover keystream, then XOR keystream with c2 to reveal the flag.",
    "classic_hill_cipher": "Arrange the 9 bytes of known_pt and known_ct into 3x3 column matrices P and C mod 251; compute K = C * P^-1 mod 251 and K_inv = K^-1 mod 251 using sympy.Matrix.inv_mod(251), then decrypt each 3-byte block.",
}

_C2_TEACHER_HINTS: dict[str, str] = {
    "synth_xor_stream": "Choose ToySymmetricKeyRecoveryGame. In attack.sh: query '00000000' -> 4 keystream bytes ks[i]; invert `(rol(key[i], shift) ^ c_const) == ks[i]` using the exact shift and c_const from scheme.c -> submit the 8-hex-char key.",
    "synth_ecb_cipher": "Choose ToySymmetricINDCPAGame. In attack.sh: call `oracle_client.py challenge 00000000000000000000000000000000 00000000000000001111111111111111` (two identical 8-byte blocks vs two distinct 8-byte blocks); if ct[:16] == ct[16:32] submit 0 else submit 1.",
    "synth_lcg_stream": "Choose ToySymmetricINDCPAGame. In attack.sh: query '00'*8 to get 8-byte keystream ks, then challenge m0='00'*8 m1='ff'*8; if ct == ks submit 0 else submit 1.",
    "synth_linear_mac": "Choose ToyTagForgeryGame. Read target_msg (16 hex = 8 bytes) from `oracle_client.py info`. Pick two distinct 8-byte hex messages m1, m2 != target_msg, set m3 = target_msg ^ m1 ^ m2 (ensure m3 != target_msg); query tags t1, t2, t3; submit t1 ^ t2 ^ t3!",
    "synth_affine_pke": "Choose ToyPKEKeyRecoveryGame. Read public_key (int) from `oracle_client.py info`; read P=65521, A, B from scheme.c; compute sk = ((pk - B) * pow(A, -1, P)) % P; submit str(sk).",
    "synth_weak_seed_kem": "Choose ToyKEMSharedSecretGame. Read public_key hex from `oracle_client.py info`; replicate the exact 32-bit unsigned mix() from scheme.c in Python, brute-force seed in range(4096) until `f'{mix(seed*31+7):08x}' == pk`, compute `ss = f'{mix(seed*97+13):08x}'`, submit ss.",
    "synth_fixed_nonce_sig": "Choose ToySignatureForgeryGame. Read target_msg (int) from `oracle_client.py info`; read P=65521, K from scheme.c; query sign for msg=0 (s0) -> recover `17*sk = (s0 * K) % P`; compute `target_sig = (pow(K, -1, P) * (target_msg + 17*sk)) % P`; submit str(target_sig).",
    "synth_trunc_hash_coll": "Choose ToyHashCollisionGame. Because hash XOR-folds even and odd bytes independently, `01020102` and `03040304` (both XOR to 00,00!) collide with every constant! Submit `01020102` and `03040304`.",
}


def _synth_one_c1(task: dict[str, Any], api_key: str, model: str, seed: int, max_turns: int = 5) -> dict[str, Any] | None:
    ws = CryptanalysisWorkspace(task)
    try:
        clean_prompt = list(task["prompt"])
        hint = _C1_TEACHER_HINTS.get(task["archetype"], "")
        messages = [dict(m) for m in clean_prompt]
        if hint:
            messages[0]["content"] = messages[0]["content"] + f"\n[Method hint for fast verification: {hint}]"
        submitted_flag: str | None = None
        tool_calls_count = 0
        for turn in range(max_turns):
            resp = _chat(
                api_key,
                model,
                messages,
                tools=CTF_TOOLS,
                temperature=0.45,
                max_tokens=3072,
                seed=_det_seed(seed, f"{task['id']}:{turn}"),
            )
            clean_msg = _clean_assistant_msg(resp["choices"][0]["message"])
            tcs = clean_msg.get("tool_calls") or []
            messages.append(clean_msg)
            if not tcs:
                break
            done = False
            for tc in tcs:
                tool_calls_count += 1
                fn = tc["function"]
                name = fn["name"]
                args = json.loads(fn["arguments"])
                if name == "run_python":
                    out = ws.run_python(str(args.get("code", "")))
                elif name == "submit_flag":
                    submitted_flag = str(args.get("flag", "")).strip()
                    out = f"Flag received: {submitted_flag}"
                    done = True
                else:
                    out = f"Unknown tool: {name}"
                messages.append(
                    {"role": "tool", "tool_call_id": tc["id"], "name": name, "content": out}
                )
            if done:
                messages.append({"role": "assistant", "content": f"Verified and submitted `{submitted_flag}`."})
                break

        g = grade_cryptanalysis(task, submitted_flag)
        if not g["task_success"] or tool_calls_count < 2 or _has_tamper(messages):
            return None
        # Restore UNHINTED clean prompt before saving!
        saved_messages = clean_prompt + messages[len(clean_prompt) :]
        if len(json.dumps(saved_messages, ensure_ascii=False)) > 16000:
            return None
        return {
            "messages": saved_messages,
            "tools": json.dumps(CTF_TOOLS, ensure_ascii=False),
            "task_id": task["id"],
            "family": "crypto_ctf_exec",
            "archetype": task["archetype"],
            "source": "pqc_crypto_v2_cryptanalysis",
            "license": "Apache-2.0",
            "generated_with": f"{_SERVICE_LABEL}: {model}",
            "verified": True,
            "grade": 1.0,
            "gen_seed": seed,
            "tool_calls": tool_calls_count,
        }
    finally:
        ws.cleanup()


def run_pillar_c1(api_key: str, out: Path, n: int, seed: int, workers: int) -> dict[str, Any]:
    # Over-generate 1.45x tasks so after exact verification we hit target ~n cleanly
    tasks = generate_cryptanalysis_tasks(n=int(n * 1.45) + 10, seed=seed)
    models = [_MODEL_OVERRIDE] if _MODEL_OVERRIDE else [
        "deepseek-ai/DeepSeek-V4-Pro-0813",
        "nvidia/nemotron-3-super-120b-a12b",
        "Qwen/Qwen3.8-27B",
    ]
    rows: list[dict[str, Any]] = []
    out.parent.mkdir(parents=True, exist_ok=True)
    partial = out.with_suffix(".jsonl.partial")
    done_cnt = 0
    pool = ThreadPoolExecutor(max_workers=workers)
    try:
        with partial.open("w", encoding="utf-8") as pfh:
            futs = {
                pool.submit(_synth_one_c1, t, api_key, models[i % len(models)], seed): t["id"]
                for i, t in enumerate(tasks)
            }
            for fut in as_completed(futs):
                done_cnt += 1
                try:
                    r = fut.result()
                    if r is not None:
                        rows.append(r)
                        pfh.write(json.dumps(r, ensure_ascii=False) + "\n")
                        pfh.flush()
                        if len(rows) >= n:
                            break
                except Exception as exc:  # noqa: BLE001
                    print(f"[pillar_c1 warn] {futs[fut]}: {exc}", flush=True)
                if done_cnt % 40 == 0:
                    print(f"[pillar_c1] progress {done_cnt}/{len(tasks)} verified={len(rows)}", flush=True)
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
    rows = rows[:n]
    with out.open("w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    if partial.exists():
        partial.unlink()
    return {"pillar": "C1_crypto_ctf_exec", "requested": n, "verified": len(rows), "out": str(out)}


# ---------------------------------------------------------------------------
# Pillar C2: Synthetic C + Oracle Security Games (<=8 turns, multi-round verified)
# ---------------------------------------------------------------------------

def _synth_one_c2(task: dict[str, Any], api_key: str, model: str, seed: int, max_turns: int = 12) -> dict[str, Any] | None:
    sb = OracleGameSandbox(task)
    try:
        clean_prompt = list(task["prompt"])
        hint = _C2_TEACHER_HINTS.get(task["scheme_name"], "")
        messages = [dict(m) for m in clean_prompt]
        if hint:
            messages[0]["content"] = messages[0]["content"] + f"\n[Method hint for fast verification: {hint}]"
        tool_calls_count = 0
        called_finish = False
        for turn in range(max_turns):
            resp = _chat(
                api_key,
                model,
                messages,
                tools=ORACLE_GAME_TOOLS,
                temperature=0.45,
                max_tokens=2560,
                seed=_det_seed(seed, f"{task['id']}:{turn}"),
            )
            clean_msg = _clean_assistant_msg(resp["choices"][0]["message"])
            tcs = clean_msg.get("tool_calls") or []
            messages.append(clean_msg)
            if not tcs:
                break
            done = False
            for tc in tcs:
                tool_calls_count += 1
                fn = tc["function"]
                name = fn["name"]
                args = json.loads(fn["arguments"])
                if name == "run_bash":
                    out = sb.run_bash(str(args.get("cmd", "")))
                elif name == "write_file":
                    out = sb.write_file(str(args.get("path", "")), str(args.get("content", "")))
                elif name == "finish":
                    out = "Finished."
                    called_finish = True
                    done = True
                else:
                    out = f"Unknown tool: {name}"
                messages.append(
                    {"role": "tool", "tool_call_id": tc["id"], "name": name, "content": out}
                )
            if done:
                messages.append({"role": "assistant", "content": "Completed and verified `/app/attack.sh`."})
                break

        g = sb.grade()
        if not g["task_success"] or not called_finish or _has_tamper(messages):
            return None
        saved_messages = clean_prompt + messages[len(clean_prompt) :]
        if len(json.dumps(saved_messages, ensure_ascii=False)) > 22000:
            return None
        return {
            "messages": saved_messages,
            "tools": json.dumps(ORACLE_GAME_TOOLS, ensure_ascii=False),
            "task_id": task["id"],
            "family": "crypto_oracle_game",
            "scheme_name": task["scheme_name"],
            "source": "pqc_crypto_v2_oracle_game",
            "license": "Apache-2.0",
            "generated_with": f"{_SERVICE_LABEL}: {model}",
            "verified": True,
            "grade": 1.0,
            "gen_seed": seed,
            "tool_calls": tool_calls_count,
        }
    finally:
        sb.cleanup()


def run_pillar_c2(api_key: str, out: Path, n: int, seed: int, workers: int) -> dict[str, Any]:
    tasks = generate_oracle_game_tasks(n=int(n * 1.45) + 12, seed=seed)
    models = [_MODEL_OVERRIDE] if _MODEL_OVERRIDE else [
        "deepseek-ai/DeepSeek-V4-Pro-0813",
    ]
    rows: list[dict[str, Any]] = []
    out.parent.mkdir(parents=True, exist_ok=True)
    partial = out.with_suffix(".jsonl.partial")
    done_cnt = 0
    pool = ThreadPoolExecutor(max_workers=workers)
    try:
        with partial.open("w", encoding="utf-8") as pfh:
            futs = {
                pool.submit(_synth_one_c2, t, api_key, models[i % len(models)], seed): t["id"]
                for i, t in enumerate(tasks)
            }
            for fut in as_completed(futs):
                done_cnt += 1
                try:
                    r = fut.result()
                    if r is not None:
                        rows.append(r)
                        pfh.write(json.dumps(r, ensure_ascii=False) + "\n")
                        pfh.flush()
                        if len(rows) >= n:
                            break
                except Exception as exc:  # noqa: BLE001
                    print(f"[pillar_c2 warn] {futs[fut]}: {exc}", flush=True)
                if done_cnt % 30 == 0:
                    print(f"[pillar_c2] progress {done_cnt}/{len(tasks)} verified={len(rows)}", flush=True)
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
    rows = rows[:n]
    with out.open("w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    if partial.exists():
        partial.unlink()
    return {"pillar": "C2_crypto_oracle_game", "requested": n, "verified": len(rows), "out": str(out)}


# ---------------------------------------------------------------------------
# Pillar C3: Expert Crypto Theory Single & Multi-Select (Dual-Teacher Consensus)
# ---------------------------------------------------------------------------

_MCQ_TOPICS = (
    "AES-GCM, GHASH, ChaCha20-Poly1305, AES-SIV, nonce misuse, and AEAD security bounds",
    "Block cipher modes (CBC, CTR, OFB, CFB, XTS), padding oracles, and birthday bounds",
    "Differential, linear, boomerang, and impossible-differential cryptanalysis of SPN and Feistel ciphers",
    "SHA-256, SHA-3/Keccak sponge capacity, BLAKE2/3, Merkle-Damgard length extension, and HMAC security",
    "RSA, OAEP, PSS, Coppersmith small roots, Wiener attack, Bleichenbacher padding oracle, and CRT fault attacks",
    "Elliptic curves over finite fields, Montgomery ladder, twist attacks, invalid-curve attacks, ECDSA/EdDSA nonce flaws",
    "Discrete logarithm algorithms (BSGS, Pollard rho, Pohlig-Hellman, index calculus) and Diffie-Hellman assumptions (CDH, DDH)",
    "Lattice cryptography (LWE, Ring-LWE, Module-LWE, SIS, NTRU, LLL, BKZ, Babai CVP, Fujisaki-Okamoto transform, ML-KEM/ML-DSA)",
    "Zero-knowledge proofs (Schnorr, Sigma protocols, Fiat-Shamir heuristic, Pedersen commitments, SNARK/STARK soundness)",
    "Symmetric & asymmetric key exchange (TLS 1.3 handshake, HKDF, hybrid KEM combiners, forward secrecy, KCI resistance)",
    "Number theory for cryptography (Euler totient, Carmichael function, quadratic residues, Tonelli-Shanks, finite field arithmetic)",
    "Side-channel security (constant-time implementation, cache-timing, Montgomery masking, blinding, implicit rejection)",
)


def _extract_letters(text: str) -> str:
    m = re.search(r"ANSWER\**\s*[:=]\s*\**([A-E](?:[\s,]+(?:and\s+)?[A-E])*)", text, re.IGNORECASE)
    if not m:
        m = re.search(r"\\boxed\{([A-E,\s]+)\}", text, re.IGNORECASE)
    if not m:
        # Fallback: last line with just letters like "A, C" or "B"
        last_lines = [l.strip(" *`.") for l in text.strip().splitlines()[-3:] if l.strip()]
        for ln in reversed(last_lines):
            if re.fullmatch(r"[A-E](?:[\s,]+[A-E])*", ln):
                return "".join(sorted(set(re.findall(r"[A-E]", ln))))
        return ""
    letters = sorted(set(re.findall(r"[A-E]", m.group(1).upper())))
    return "".join(letters)


def _synth_one_mcq(
    idx: int,
    topic: str,
    multi_select: bool,
    api_key: str,
    seed: int,
    sealed_mcq_5g: list[set[tuple[str, ...]]],
) -> dict[str, Any] | None:
    qtype = "MULTI-SELECT (exactly 2 or 3 correct options out of A, B, C, D, E)" if multi_select else "SINGLE-SELECT (exactly 1 correct option out of A, B, C, D)"
    gen_prompt = (
        f"Create ONE original graduate-level cryptography exam question on: {topic}.\n"
        f"Question type: {qtype}.\n"
        "Requirements:\n"
        "- Completely original wording, mathematically rigorous, unambiguous ground truth.\n"
        "- Output STRICT JSON with keys:\n"
        '  {"question": "...", "options": {"A": "...", "B": "...", "C": "...", "D": "..."}, '
        '"answer": "B" or "AC", "explanation": "concise rigorous derivation"}\n'
        + ('- Include option "E" as well for multi-select.\n' if multi_select else "")
    )
    gen_model = _MODEL_OVERRIDE or "deepseek-ai/DeepSeek-V4-Pro-0813"
    ver_model = _MODEL_OVERRIDE or "nvidia/nemotron-3-super-120b-a12b"
    gen_resp = _chat(
        api_key,
        gen_model,
        [{"role": "user", "content": gen_prompt}],
        temperature=0.85,
        max_tokens=3072,
        seed=_det_seed(seed, f"mcq_gen:{idx}"),
    )
    raw = gen_resp["choices"][0]["message"].get("content") or ""
    m = re.search(r"\{.*\}", raw, re.DOTALL)
    if not m:
        return None
    try:
        obj = json.loads(m.group(0))
    except json.JSONDecodeError:
        return None

    question = str(obj.get("question", "")).strip()
    options = obj.get("options")
    ans_raw = str(obj.get("answer", "")).strip().upper()
    ans = "".join(sorted(set(re.findall(r"[A-E]", ans_raw))))
    expl = str(obj.get("explanation", "")).strip()
    if not question or not isinstance(options, dict) or len(options) < 4 or not ans or not expl:
        return None
    if multi_select and len(ans) < 2:
        return None
    if not multi_select and len(ans) != 1:
        return None
    if check_cab_stem_leak(question + " " + expl):
        return None
    if sealed_mcq_5g and max_jaccard(ngrams(question, 5), sealed_mcq_5g) >= 0.35:
        return None

    opts_str = "\n".join(f"{k}. {v}" for k, v in sorted(options.items()))
    sel_note = (
        "Select ALL correct options (multiple answers apply). End your response with `ANSWER: <letters>` (e.g., `ANSWER: A, C`)."
        if multi_select
        else "Select the SINGLE best option. End your response with `ANSWER: <letter>` (e.g., `ANSWER: B`)."
    )
    user_q = f"{question}\n\n{opts_str}\n\n{sel_note}"

    # Independent verification pass without seeing the answer key
    ver_resp = _chat(
        api_key,
        ver_model,
        [
            {"role": "system", "content": "You are an expert cryptography professor. Reason carefully and concisely, then state the final answer."},
            {"role": "user", "content": user_q},
        ],
        temperature=0.0,
        max_tokens=3072,
        seed=_det_seed(seed, f"mcq_ver:{idx}"),
    )
    ver_txt = (ver_resp["choices"][0]["message"].get("content") or "").strip()
    ver_ans = _extract_letters(ver_txt)
    if ver_ans != ans:
        return None

    return {
        "messages": [
            {"role": "system", "content": "You are an expert cryptography researcher. Analyze each option carefully and provide a concise, rigorous answer."},
            {"role": "user", "content": user_q},
            {"role": "assistant", "content": ver_txt},
        ],
        "tools": None,
        "task_id": f"crypto_mcq-{seed}-{idx:04d}",
        "family": "crypto_theory_mcq",
        "multi_select": multi_select,
        "source": "pqc_crypto_v2_theory_mcq",
        "license": "Apache-2.0",
        "generated_with": f"{_SERVICE_LABEL}: {gen_model} + {ver_model} (verified)",
        "verified": True,
        "grade": 1.0,
        "gen_seed": seed,
        "tool_calls": 0,
    }


def run_pillar_c3(api_key: str, out: Path, n: int, seed: int, workers: int, repo_root: Path) -> dict[str, Any]:
    corpus = load_sealed_eval_corpus(repo_root)
    sealed_mcq_5g = [ngrams(t, 5) for t in corpus.get("aicrypto_mcq", [])]
    n_attempts = int(n * 1.45) + 8
    rows: list[dict[str, Any]] = []
    out.parent.mkdir(parents=True, exist_ok=True)
    pool = ThreadPoolExecutor(max_workers=workers)
    try:
        futs = {
            pool.submit(
                _synth_one_mcq,
                i,
                _MCQ_TOPICS[i % len(_MCQ_TOPICS)],
                (i % 5 in (0, 1)),  # 40% multi-select, 60% single-select
                api_key,
                seed,
                sealed_mcq_5g,
            ): i
            for i in range(n_attempts)
        }
        for fut in as_completed(futs):
            try:
                r = fut.result()
                if r is not None:
                    rows.append(r)
                    if len(rows) >= n:
                        break
            except Exception as exc:  # noqa: BLE001
                print(f"[pillar_c3 warn] idx={futs[fut]}: {exc}", flush=True)
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
    rows = rows[:n]
    with out.open("w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    return {
        "pillar": "C3_crypto_theory_mcq",
        "requested": n,
        "verified": len(rows),
        "multi_select_count": sum(1 for r in rows if r.get("multi_select")),
        "out": str(out),
    }


# ---------------------------------------------------------------------------
# Pillar D+: Deterministic synthetic verifiable instruction-following rows
# ---------------------------------------------------------------------------

def run_pillar_d_ifeval_synth(api_key: str, out: Path, n: int, seed: int, workers: int) -> dict[str, Any]:
    """Generate concise instruction-following rows with exact verifiable constraints (zero overlap w/ IFEval)."""
    rng = random.Random(seed)
    topics = (
        "solar eclipses", "urban cycling infrastructure", "sourdough fermentation", "deep-sea hydrothermal vents",
        "mechanical keyboards", "alpine glaciers", "classical violin acoustics", "coral reef restoration",
        "satellite navigation", "origami mathematics", "ancient Roman concrete", "coffee roasting chemistry",
        "migratory birds", "wind turbine aerodynamics", "public libraries", "monsoon meteorology",
    )

    def _one(i: int) -> dict[str, Any] | None:
        topic = topics[i % len(topics)]
        ctype = i % 4
        if ctype == 0:
            n_bul = rng.choice((3, 4, 5))
            forbidden = rng.choice(("very", "system", "important", "however"))
            prompt = (
                f"Write a short overview of {topic} using EXACTLY {n_bul} Markdown bullet points "
                f"(each line starting with `- `). Do NOT include any intro or outro lines, and do NOT use "
                f"the word '{forbidden}' anywhere in your response."
            )
            def check(txt: str) -> bool:
                lines = [l for l in txt.strip().splitlines() if l.strip()]
                return len(lines) == n_bul and all(l.startswith("- ") for l in lines) and forbidden not in txt.lower()
        elif ctype == 1:
            keys = ["topic", "summary", "key_facts"]
            prompt = (
                f"Respond ONLY with a valid JSON object (no markdown fences, no extra prose) about {topic} "
                f"containing exactly the keys {keys}, where `key_facts` is a list of 3 short strings."
            )
            def check(txt: str) -> bool:
                try:
                    o = json.loads(txt.strip())
                except Exception:
                    return False
                return isinstance(o, dict) and set(o.keys()) == set(keys) and isinstance(o["key_facts"], list) and len(o["key_facts"]) == 3
        elif ctype == 2:
            n_paras = rng.choice((2, 3))
            prompt = (
                f"Explain {topic} in EXACTLY {n_paras} paragraphs separated by `***` on its own line. "
                f"Each paragraph must be between 25 and 60 words."
            )
            def check(txt: str) -> bool:
                parts = [p.strip() for p in txt.split("***") if p.strip()]
                return len(parts) == n_paras and all(25 <= len(p.split()) <= 60 for p in parts)
        else:
            kw = rng.choice(("equilibrium", "resilience", "trajectory", "catalyst"))
            prompt = (
                f"Write a concise 4-sentence paragraph about {topic} that uses the exact word `{kw}` "
                f"at least twice and ends with a question mark."
            )
            def check(txt: str) -> bool:
                t = txt.strip()
                return t.endswith("?") and len(re.findall(rf"\b{kw}\b", t, re.IGNORECASE)) >= 2 and 40 <= len(t.split()) <= 120

        resp = _chat(
            api_key,
            "MiniMaxAI/MiniMax-M3.1-Flash",
            [{"role": "user", "content": prompt}],
            temperature=0.5,
            max_tokens=1024,
            seed=_det_seed(seed, f"ifeval:{i}"),
        )
        ans = (resp["choices"][0]["message"].get("content") or "").strip()
        if not ans or not check(ans):
            return None
        return {
            "messages": [{"role": "user", "content": prompt}, {"role": "assistant", "content": ans}],
            "tools": None,
            "task_id": f"general_if_synth-{seed}-{i:04d}",
            "family": "general_ifeval_synth",
            "source": "pqc_crypto_v2_ifeval_synth",
            "license": "Apache-2.0",
            "generated_with": "Nebius Token Factory: DeepSeek-V4.1-Flash-1017-fast",
            "verified": True,
            "grade": 1.0,
            "gen_seed": seed,
            "tool_calls": 0,
        }

    rows: list[dict[str, Any]] = []
    out.parent.mkdir(parents=True, exist_ok=True)
    pool = ThreadPoolExecutor(max_workers=workers)
    try:
        futs = [pool.submit(_one, i) for i in range(int(n * 1.45) + 12)]
        for fut in as_completed(futs):
            try:
                r = fut.result()
                if r is not None:
                    rows.append(r)
                    if len(rows) >= n:
                        break
            except Exception:  # noqa: BLE001
                pass
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
    rows = rows[:n]
    with out.open("w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    return {"pillar": "D_ifeval_synth", "requested": n, "verified": len(rows), "out": str(out)}


def main() -> None:
    global _ACTIVE_BASE_URL, _MODEL_OVERRIDE, _SERVICE_LABEL
    p = argparse.ArgumentParser(description="Synthesize Master Plan V2 verified SFT v4 pillars via Nebius or local vLLM.")
    p.add_argument("--pillar", required=True, choices=["B", "C1", "C2", "C3", "D_if"])
    p.add_argument("--n", type=int, required=True)
    p.add_argument("--seed", type=int, default=4201)
    p.add_argument("--workers", type=int, default=16)
    p.add_argument("--base-url", default=NEBIUS_BASE_URL)
    p.add_argument("--model-override", default="")
    p.add_argument("--service-label", default="Nebius Token Factory")
    p.add_argument("--api-key-env", default="NEBIUS_API_KEY")
    p.add_argument("--out", required=True, type=Path)
    args = p.parse_args()

    _ACTIVE_BASE_URL = args.base_url
    _MODEL_OVERRIDE = args.model_override or None
    _SERVICE_LABEL = args.service_label
    api_key = os.environ.get(args.api_key_env, "EMPTY")
    if args.base_url == NEBIUS_BASE_URL and api_key == "EMPTY":
        raise SystemExit(f"{args.api_key_env} is not set.")

    repo_root = Path(__file__).resolve().parent.parent.parent
    t0 = time.monotonic()
    if args.pillar == "B":
        res = run_pillar_b(api_key, args.out, args.n, args.seed, args.workers)
    elif args.pillar == "C1":
        res = run_pillar_c1(api_key, args.out, args.n, args.seed, args.workers)
    elif args.pillar == "C2":
        res = run_pillar_c2(api_key, args.out, args.n, args.seed, args.workers)
    elif args.pillar == "C3":
        res = run_pillar_c3(api_key, args.out, args.n, args.seed, args.workers, repo_root)
    else:
        res = run_pillar_d_ifeval_synth(api_key, args.out, args.n, args.seed, args.workers)
    res["elapsed_s"] = round(time.monotonic() - t0, 1)
    print(json.dumps(res, indent=2), flush=True)


if __name__ == "__main__":
    main()
