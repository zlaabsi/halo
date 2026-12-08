# SPDX-License-Identifier: Apache-2.0
"""T3 task family: Agentic ML-KEM (FIPS 203) & Hybrid (RFC 10024 / X-Wing) Implementation & Debugging."""

from __future__ import annotations

import inspect
import json
import random
from pathlib import Path
from typing import Any

from pqc.pqc_lab import hybrid as hybrid_mod
from pqc.pqc_lab import mlkem as mlkem_mod
from pqc.pqc_tasks.splits import T3_SPLITS, split_bucket

THIRD_PARTY = Path(__file__).resolve().parent.parent.parent / "third_party"


def _enc(obj: Any) -> Any:
    if isinstance(obj, bytes):
        return {"__bytes__": obj.hex()}
    if isinstance(obj, list):
        return [_enc(x) for x in obj]
    if isinstance(obj, tuple):
        return [_enc(x) for x in obj]
    return obj


def _expected_of(fn: Any, args: list[Any], kwargs: dict[str, Any] | None = None) -> dict[str, Any]:
    kwargs = kwargs or {}
    try:
        res = fn(*args, **kwargs)
        if isinstance(res, bytes):
            return {"val": res.hex()}
        if isinstance(res, tuple):
            return {"val": [x.hex() if isinstance(x, bytes) else x for x in res]}
        return {"val": res}
    except Exception as exc:  # noqa: BLE001
        return {"raises": [type(exc).__name__]}


def _build_vectors_for_target(
    target: str, rng: random.Random, n_vis: int = 2, n_hid: int = 6
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[str]]:
    """Build deterministic (visible_vectors, hidden_vectors, visible_hex_outputs) using real vectors/reference."""
    total = n_vis + n_hid
    fn = getattr(mlkem_mod, target, None) or getattr(hybrid_mod, target)
    vecs: list[dict[str, Any]] = []

    if target in ("compress", "decompress"):
        d_choices = [1, 4, 5, 10, 11]
        for i in range(total):
            d = d_choices[i % len(d_choices)]
            val = rng.randrange(mlkem_mod.Q) if target == "compress" else rng.randrange(1 << d)
            args = [d, val]
            vecs.append({"input": {"args": _enc(args)}, "expected": _expected_of(fn, args)})
    elif target == "byte_encode":
        for i in range(total):
            d = [1, 4, 5, 10, 11, 12][i % 6]
            mod = mlkem_mod.Q if d == 12 else (1 << d)
            poly = [rng.randrange(mod) for _ in range(256)]
            args = [d, poly]
            vecs.append({"input": {"args": _enc(args)}, "expected": _expected_of(fn, args)})
    elif target == "byte_decode":
        for i in range(total):
            d = [1, 4, 5, 10, 11, 12][i % 6]
            b = bytes(rng.randrange(256) for _ in range(32 * d))
            args = [d, b]
            vecs.append({"input": {"args": _enc(args)}, "expected": _expected_of(fn, args)})
    elif target == "sample_poly_cbd":
        for i in range(total):
            eta = 2 if i % 2 == 0 else 3
            b = bytes(rng.randrange(256) for _ in range(64 * eta))
            args = [eta, b]
            vecs.append({"input": {"args": _enc(args)}, "expected": _expected_of(fn, args)})
    elif target in ("ntt", "ntt_inv"):
        for _ in range(total):
            poly = [rng.randrange(mlkem_mod.Q) for _ in range(256)]
            args = [poly]
            vecs.append({"input": {"args": _enc(args)}, "expected": _expected_of(fn, args)})
    elif target == "multiply_ntts":
        for _ in range(total):
            a = [rng.randrange(mlkem_mod.Q) for _ in range(256)]
            b = [rng.randrange(mlkem_mod.Q) for _ in range(256)]
            args = [a, b]
            vecs.append({"input": {"args": _enc(args)}, "expected": _expected_of(fn, args)})
    elif target == "sample_ntt":
        for _ in range(total):
            seed = bytes(rng.randrange(256) for _ in range(34))
            args = [seed]
            vecs.append({"input": {"args": _enc(args)}, "expected": _expected_of(fn, args)})
    elif target == "mlkem_keygen_internal":
        prompt = json.loads((THIRD_PARTY / "acvp" / "ML-KEM-keyGen-FIPS203" / "prompt.json").read_text())
        all_tcs = [(g["parameterSet"], t) for g in prompt["testGroups"] for t in g["tests"]]
        rng.shuffle(all_tcs)
        for pset, tc in all_tcs[:total]:
            args = [bytes.fromhex(tc["d"]), bytes.fromhex(tc["z"]), pset]
            vecs.append({"input": {"args": _enc(args)}, "expected": _expected_of(fn, args)})
    elif target == "mlkem_encaps_internal":
        prompt = json.loads((THIRD_PARTY / "acvp" / "ML-KEM-encapDecap-FIPS203" / "prompt.json").read_text())
        all_tcs = [
            (g["parameterSet"], t)
            for g in prompt["testGroups"]
            if g["function"] == "encapsulation"
            for t in g["tests"]
        ]
        rng.shuffle(all_tcs)
        for pset, tc in all_tcs[:total]:
            args = [bytes.fromhex(tc["ek"]), bytes.fromhex(tc["m"]), pset]
            vecs.append({"input": {"args": _enc(args)}, "expected": _expected_of(fn, args)})
    elif target == "mlkem_decaps_internal":
        prompt = json.loads((THIRD_PARTY / "acvp" / "ML-KEM-encapDecap-FIPS203" / "prompt.json").read_text())
        all_tcs = [
            (g["parameterSet"], t)
            for g in prompt["testGroups"]
            if g["function"] == "decapsulation"
            for t in g["tests"]
        ]
        rng.shuffle(all_tcs)
        for pset, tc in all_tcs[:total]:
            args = [bytes.fromhex(tc["dk"]), bytes.fromhex(tc["c"]), pset]
            vecs.append({"input": {"args": _enc(args)}, "expected": _expected_of(fn, args)})
    elif target == "check_encapsulation_key":
        prompt = json.loads((THIRD_PARTY / "acvp" / "ML-KEM-encapDecap-FIPS203" / "prompt.json").read_text())
        all_tcs = [
            (g["parameterSet"], t)
            for g in prompt["testGroups"]
            if g["function"] == "encapsulationKeyCheck"
            for t in g["tests"]
        ]
        rng.shuffle(all_tcs)
        for pset, tc in all_tcs[:total]:
            args = [bytes.fromhex(tc["ek"]), pset]
            vecs.append({"input": {"args": _enc(args)}, "expected": _expected_of(fn, args)})
    elif target == "check_decapsulation_key":
        prompt = json.loads((THIRD_PARTY / "acvp" / "ML-KEM-encapDecap-FIPS203" / "prompt.json").read_text())
        all_tcs = [
            (g["parameterSet"], t)
            for g in prompt["testGroups"]
            if g["function"] == "decapsulationKeyCheck"
            for t in g["tests"]
        ]
        rng.shuffle(all_tcs)
        for pset, tc in all_tcs[:total]:
            args = [bytes.fromhex(tc["dk"]), pset]
            vecs.append({"input": {"args": _enc(args)}, "expected": _expected_of(fn, args)})
    elif target == "tls_hybrid_server_respond":
        for _ in range(total):
            d, z, sk_c = [bytes(rng.randrange(256) for _ in range(32)) for _ in range(3)]
            c_share, _ = hybrid_mod.tls_hybrid_client_keygen(d, z, sk_c)
            m, sk_s = [bytes(rng.randrange(256) for _ in range(32)) for _ in range(2)]
            args = [c_share, m, sk_s]
            vecs.append({"input": {"args": _enc(args)}, "expected": _expected_of(fn, args)})
    elif target == "xwing_combiner":
        for _ in range(total):
            args = [bytes(rng.randrange(256) for _ in range(32)) for _ in range(4)]
            vecs.append({"input": {"args": _enc(args)}, "expected": _expected_of(fn, args)})
    else:
        raise ValueError(f"Unsupported T3 target: {target}")

    vis = vecs[:n_vis]
    hid = vecs[n_vis:]
    vis_hex: list[str] = []
    for v in vis:
        val = v["expected"].get("val")
        if isinstance(val, str):
            vis_hex.append(val)
        elif isinstance(val, list):
            for x in val:
                if isinstance(x, str):
                    vis_hex.append(x)
    return vis, hid, vis_hex


# Authentic single-defect mutations keyed by target function for T3 "fix" tasks
MUTATIONS: dict[str, tuple[str, str, str]] = {
    # target: (mutation_id, buggy_replacement_from, buggy_replacement_to)
    "compress": (
        "compress_roundoff",
        "return (((x % Q) << d) + Q // 2) // Q & ((1 << d) - 1)",
        "return (((x % Q) << d) // Q) & ((1 << d) - 1)",
    ),
    "decompress": (
        "decompress_truncation",
        "return ((y * Q) + (1 << (d - 1))) >> d",
        "return (y * Q) >> d",
    ),
    "byte_encode": (
        "byteencode_bitorder",
        "a >>= 1",
        "a >>= 2",
    ),
    "byte_decode": (
        "bytedecode_missing_mod",
        "out.append(val % modulus)",
        "out.append(val)",
    ),
    "sample_poly_cbd": (
        "cbd_sign_flipped",
        "f.append((x - y) % Q)",
        "f.append((x + y) % Q)",
    ),
    "ntt": (
        "ntt_zeta_index_off",
        "idx = 1",
        "idx = 0",
    ),
    "ntt_inv": (
        "ntt_inv_missing_scale",
        "return [(c * INV_128) % Q for c in f]",
        "return f",
    ),
    "multiply_ntts": (
        "multiply_ntts_wrong_gamma_stride",
        "GAMMAS[i]",
        "ZETAS[i]",
    ),
    "sample_ntt": (
        "sample_ntt_wrong_d2_shift",
        "d2 = (b1 >> 4) + 16 * b2",
        "d2 = (b1 & 0x0F) + 16 * b2",
    ),
    "mlkem_keygen_internal": (
        "fips203_ipd_missing_k_domain_sep",
        "ek_pke, dk_pke = kpke_keygen(d, params)",
        "ek_pke, dk_pke = _kpke_keygen_ipd_bug(d, params)",
    ),
    "mlkem_encaps_internal": (
        "encaps_missing_ek_check",
        "k_shared, r = hash_g(m + hash_h(ek))",
        "k_shared, r = hash_g(hash_h(m) + hash_h(ek))",
    ),
    "mlkem_decaps_internal": (
        "implicit_rejection_missing",
        "return bytes((a & mask) | (b & inv_mask) for a, b in zip(k_prime, k_bar))",
        "return k_prime",
    ),
    "check_encapsulation_key": (
        "ek_modulus_check_removed",
        "return hmac.compare_digest(reencoded, ek_poly_bytes)",
        "return True",
    ),
    "check_decapsulation_key": (
        "dk_hash_check_removed",
        "if not hmac.compare_digest(hash_h(ek), h):\n        return False",
        "if False:\n        return False",
    ),
    "tls_hybrid_server_respond": (
        "hybrid_share_order_swapped",
        "return ct_m + pk_x_server, ss_m + ss_x",
        "return pk_x_server + ct_m, ss_x + ss_m",
    ),
    "xwing_combiner": (
        "xwing_wrong_label",
        "return hashlib.sha3_256(ss_m + ss_x + ct_x + pk_x + XWING_LABEL).digest()",
        "return hashlib.sha3_256(ss_m + ss_x + pk_x + ct_x).digest()",
    ),
}


def _reference_module_for(target: str) -> str:
    src_mod = mlkem_mod if hasattr(mlkem_mod, target) else hybrid_mod
    fn = getattr(src_mod, target)
    fn_src = inspect.getsource(fn)
    if src_mod is mlkem_mod:
        header = "from pqc.pqc_lab.mlkem import *\nimport hashlib, hmac, os\n\n"
    else:
        header = "from pqc.pqc_lab.hybrid import *\nimport hashlib, os\n\n"
    return header + fn_src


def _buggy_module_for(target: str) -> tuple[str, str]:
    ref_code = _reference_module_for(target)
    mut_id, old, new = MUTATIONS[target]
    assert old in ref_code, f"Mutation anchor missing for {target}: {old}"
    buggy = ref_code.replace(old, new, 1)
    if target == "mlkem_keygen_internal":
        # Add authentic FIPS 203 IPD bug helper (G(d) without || k)
        helper = (
            "def _kpke_keygen_ipd_bug(d: bytes, params: MLKEMParams):\n"
            "    rho, sigma = hash_g(d)\n"
            "    a_hat = _gen_matrix_a(rho, params.k, transpose=False)\n"
            "    s = [sample_poly_cbd(params.eta1, prf(params.eta1, sigma, i)) for i in range(params.k)]\n"
            "    e = [sample_poly_cbd(params.eta1, prf(params.eta1, sigma, params.k + i)) for i in range(params.k)]\n"
            "    s_hat, e_hat = [ntt(p) for p in s], [ntt(p) for p in e]\n"
            "    t_hat = [_poly_add(_vec_dot_ntt(a_hat[i], s_hat), e_hat[i]) for i in range(params.k)]\n"
            "    return b''.join(byte_encode(12, p) for p in t_hat) + rho, b''.join(byte_encode(12, p) for p in s_hat)\n\n"
        )
        buggy = buggy.replace("def mlkem_keygen_internal", helper + "def mlkem_keygen_internal", 1)
    return mut_id, buggy


def generate_t3_tasks(split: str, n: int, rng: random.Random) -> list[tuple[dict[str, Any], str]]:
    bucket = split_bucket(split)
    targets = T3_SPLITS[bucket]["targets"]
    style = T3_SPLITS[bucket]["style"]
    items: list[tuple[dict[str, Any], str]] = []

    for i in range(n):
        target = targets[i % len(targets)]
        mode = "fix" if i % 2 == 0 else "implement"
        vis, hid, vis_hex = _build_vectors_for_target(target, rng, n_vis=2, n_hid=6)
        ref_code = _reference_module_for(target)
        sig = str(inspect.signature(getattr(mlkem_mod, target, None) or getattr(hybrid_mod, target)))

        vis_preview = json.dumps(vis, indent=2)
        if len(vis_preview) > 2200:
            vis_preview = vis_preview[:2200] + "\n... (truncated for brevity; verify via run_python)"

        if mode == "fix":
            mut_id, buggy_code = _buggy_module_for(target)
            framing = (
                f"[Style {style}] The following Python implementation of `{target}{sig}` fails NIST FIPS 203 / "
                "RFC 10024 conformance tests. Use `run_python` to diagnose the defect, then submit the complete "
                "corrected Python module inside one ```python``` block via `submit_answer`.\n"
                "Never hardcode test outputs.\n\n"
                f"```python\n{buggy_code}```\n\n"
                f"Example visible test vectors (hidden ACVP/CCTV vectors will be checked host-side):\n{vis_preview}"
            )
        else:
            mut_id = "none"
            framing = (
                f"[Style {style}] Implement `{target}{sig}` per NIST FIPS 203 / RFC 10024 using Python 3.12 stdlib "
                "(helper constants/primitives from `pqc.pqc_lab.mlkem` or `pqc.pqc_lab.hybrid` may be imported, "
                f"but you must implement `{target}` yourself without delegating directly to the reference `{target}`).\n"
                "Use `run_python` to test your implementation, then submit one ```python``` block via `submit_answer`.\n"
                "Never hardcode test outputs.\n\n"
                f"Example visible test vectors:\n{vis_preview}"
            )

        task = {
            "id": f"t3-{mode}-{target}-{bucket}-{i:04d}",
            "family": "T3_mlkem_debug",
            "mode": mode,
            "target_fn": target,
            "mutation": mut_id,
            "style": style,
            "user_prompt": framing,
            "answer": {
                "target_fn": target,
                "visible_vectors": vis,
                "hidden_vectors": hid,
                "visible_hex_outputs": vis_hex,
            },
            "provenance": {
                "source": "NIST FIPS 203 + ACVP-Server (c719d09b) + C2SP/CCTV (b88c4b20) + RFC 10024",
                "license": "Apache-2.0 / CC0 / Public Domain",
            },
        }
        items.append((task, f"```python\n{ref_code}```"))
    return items
