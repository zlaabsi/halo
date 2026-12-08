# SPDX-License-Identifier: Apache-2.0
"""CPU conformance tests for pqc_lab: 100% NIST ACVP, C2SP CCTV, RFC 7748, hybrid & lattice tools."""

from __future__ import annotations

import gzip
import json
import random
from pathlib import Path

import pytest

from pqc.pqc_lab.hybrid import (
    TLS_CLIENT_SHARE_LEN,
    TLS_SERVER_SHARE_LEN,
    TLS_SHARED_SECRET_LEN,
    tls_hybrid_client_finish,
    tls_hybrid_client_keygen,
    tls_hybrid_server_respond,
    xwing_decaps,
    xwing_encaps_derand,
    xwing_keygen_derand,
)
from pqc.pqc_lab.lattice_tools import (
    STANDARD_SCHEMES,
    babai_nearest_plane,
    estimate_module_lwe_security,
    estimate_paper1_log2_quantum_ops,
    lll_reduce,
    solve_small_lwe_lll,
)
from pqc.pqc_lab.mlkem import (
    PARAM_SETS,
    Q,
    byte_decode,
    byte_encode,
    check_decapsulation_key,
    check_encapsulation_key,
    compress,
    decompress,
    mlkem_decaps_internal,
    mlkem_encaps_internal,
    mlkem_keygen_internal,
    multiply_ntts,
    ntt,
    ntt_inv,
    sample_ntt,
)
from pqc.pqc_lab.ring_math import (
    find_nontrivial_automorphisms,
    galois_automorphism,
    poly_mul_negacyclic,
)
from pqc.pqc_lab.x25519 import BASE_POINT, x25519

THIRD_PARTY = Path(__file__).resolve().parent.parent / "third_party"


def _load_acvp(group_dir: str) -> tuple[dict, dict]:
    p = json.loads((THIRD_PARTY / "acvp" / group_dir / "prompt.json").read_text())
    e = json.loads((THIRD_PARTY / "acvp" / group_dir / "expectedResults.json").read_text())
    return p, e


def test_acvp_mlkem_keygen_all() -> None:
    prompt, expected = _load_acvp("ML-KEM-keyGen-FIPS203")
    exp_by_tg = {
        g["tgId"]: {t["tcId"]: t for t in g["tests"]} for g in expected["testGroups"]
    }
    total = 0
    for grp in prompt["testGroups"]:
        pset = grp["parameterSet"]
        exp_tests = exp_by_tg[grp["tgId"]]
        for tc in grp["tests"]:
            ek, dk = mlkem_keygen_internal(
                bytes.fromhex(tc["d"]), bytes.fromhex(tc["z"]), pset
            )
            exp = exp_tests[tc["tcId"]]
            assert ek.hex() == exp["ek"].lower()
            assert dk.hex() == exp["dk"].lower()
            total += 1
    assert total == 75


def test_acvp_mlkem_encap_decap_and_checks_all() -> None:
    prompt, expected = _load_acvp("ML-KEM-encapDecap-FIPS203")
    exp_by_tg = {
        g["tgId"]: {t["tcId"]: t for t in g["tests"]} for g in expected["testGroups"]
    }
    counts: dict[str, int] = {}
    for grp in prompt["testGroups"]:
        pset = grp["parameterSet"]
        fn = grp["function"]
        exp_tests = exp_by_tg[grp["tgId"]]
        for tc in grp["tests"]:
            exp = exp_tests[tc["tcId"]]
            if fn == "encapsulation":
                k, c = mlkem_encaps_internal(
                    bytes.fromhex(tc["ek"]), bytes.fromhex(tc["m"]), pset
                )
                assert c.hex() == exp["c"].lower()
                assert k.hex() == exp["k"].lower()
            elif fn == "decapsulation":
                k = mlkem_decaps_internal(
                    bytes.fromhex(tc["dk"]), bytes.fromhex(tc["c"]), pset
                )
                assert k.hex() == exp["k"].lower()
            elif fn == "encapsulationKeyCheck":
                passed = check_encapsulation_key(bytes.fromhex(tc["ek"]), pset)
                assert passed is exp["testPassed"]
            elif fn == "decapsulationKeyCheck":
                passed = check_decapsulation_key(bytes.fromhex(tc["dk"]), pset)
                assert passed is exp["testPassed"]
            else:
                pytest.fail(f"Unexpected ACVP function: {fn}")
            counts[fn] = counts.get(fn, 0) + 1
    assert counts == {
        "encapsulation": 75,
        "decapsulation": 30,
        "encapsulationKeyCheck": 30,
        "decapsulationKeyCheck": 30,
    }


def _parse_kv_file(path: Path) -> dict[str, str]:
    data: dict[str, str] = {}
    for raw in path.read_text().splitlines():
        line = raw.strip()
        if not line or " = " not in line:
            continue
        key, val = line.split(" = ", 1)
        data[key.strip()] = val.strip()
    return data


@pytest.mark.parametrize("pset", ["ML-KEM-512", "ML-KEM-768", "ML-KEM-1024"])
def test_cctv_intermediate(pset: str) -> None:
    # Note: C2SP/CCTV intermediate/ uses FIPS 203 IPD KeyGen (G(d) without || k domain sep),
    # while all downstream primitives (SampleNTT, Encaps, Decaps, NTT, Compress) match FIPS 203 Final.
    kv = _parse_kv_file(THIRD_PARTY / "cctv" / "ML-KEM" / "intermediate" / f"{pset}.txt")
    rho = bytes.fromhex(kv["ρ"])
    a00_text = kv["A[0, 0]"].split(" = ")[0].strip("{}")
    a00_expected = [int(x.strip()) for x in a00_text.split(",")]
    assert sample_ntt(rho + bytes([0, 0])) == a00_expected
    # Verify full A matrix encoding (checks j||i order for all off-diagonal entries too)
    k_rank = PARAM_SETS[pset].k
    a_full_hex = b"".join(
        byte_encode(12, sample_ntt(rho + bytes([j, i])))
        for i in range(k_rank)
        for j in range(k_rank)
    ).hex()
    assert a_full_hex == kv["A"]
    ek = bytes.fromhex(kv["ek"])
    dk = bytes.fromhex(kv["dk"])
    m = bytes.fromhex(kv["m"])
    assert check_encapsulation_key(ek, pset)
    assert check_decapsulation_key(dk, pset)
    k_enc, c = mlkem_encaps_internal(ek, m, pset)
    assert c.hex() == kv["c"]
    assert k_enc.hex() == kv["K"]
    assert mlkem_decaps_internal(dk, c, pset) == k_enc


@pytest.mark.parametrize("pset", ["ML-KEM-512", "ML-KEM-768", "ML-KEM-1024"])
def test_cctv_modulus_all_rejected(pset: str) -> None:
    gz_path = THIRD_PARTY / "cctv" / "ML-KEM" / "modulus" / f"{pset}.txt.gz"
    lines = [l.strip() for l in gzip.decompress(gz_path.read_bytes()).decode().splitlines() if l.strip()]
    assert len(lines) > 0
    for hex_ek in lines:
        ek = bytes.fromhex(hex_ek)
        assert not check_encapsulation_key(ek, pset)
        with pytest.raises(ValueError):
            mlkem_encaps_internal(ek, b"\x00" * 32, pset)


@pytest.mark.parametrize("pset", ["ML-KEM-512", "ML-KEM-768", "ML-KEM-1024"])
def test_cctv_strcmp_and_unluckysample(pset: str) -> None:
    # CCTV strcmp & unluckysample use FIPS 203 IPD KeyGen; verify Encaps/Decaps and unlucky SampleNTT directly.
    kv_strcmp = _parse_kv_file(THIRD_PARTY / "cctv" / "ML-KEM" / "strcmp" / f"{pset}.txt")
    dk = bytes.fromhex(kv_strcmp["dk"])
    c = bytes.fromhex(kv_strcmp["c"])
    assert check_decapsulation_key(dk, pset)
    k_dec = mlkem_decaps_internal(dk, c, pset)
    assert k_dec.hex() == kv_strcmp["K"]

    kv_unlucky = _parse_kv_file(THIRD_PARTY / "cctv" / "ML-KEM" / "unluckysample" / f"{pset}.txt")
    ek_u = bytes.fromhex(kv_unlucky["ek"])
    dk_u = bytes.fromhex(kv_unlucky["dk"])
    rho_u = ek_u[-32:]
    # Exercise unlucky SampleNTT across all matrix entries (requires > 575 XOF bytes)
    k_rank = PARAM_SETS[pset].k
    for i in range(k_rank):
        for j in range(k_rank):
            poly = sample_ntt(rho_u + bytes([j, i]))
            assert len(poly) == 256 and all(0 <= coeff < Q for coeff in poly)
    k_enc_u, c_u = mlkem_encaps_internal(ek_u, bytes.fromhex(kv_unlucky["m"]), pset)
    assert c_u.hex() == kv_unlucky["c"]
    assert k_enc_u.hex() == kv_unlucky["K"]
    assert mlkem_decaps_internal(dk_u, c_u, pset) == k_enc_u


def test_ntt_matches_negacyclic_poly_mul() -> None:
    rng = random.Random(42)
    f = [rng.randrange(Q) for _ in range(256)]
    g = [rng.randrange(Q) for _ in range(256)]
    via_ntt = ntt_inv(multiply_ntts(ntt(f), ntt(g)))
    direct = poly_mul_negacyclic(f, g, Q)
    assert via_ntt == direct
    # ByteEncode/Decode & Compress/Decompress roundtrip sanity
    assert byte_decode(12, byte_encode(12, f)) == f
    for d in (1, 4, 5, 10, 11):
        for x in (0, 1, 1664, 1665, 3328):
            y = compress(d, x)
            assert 0 <= y < (1 << d)
            xr = decompress(d, y)
            assert 0 <= xr < Q


def test_x25519_rfc7748_vectors() -> None:
    # RFC 7748 §5.2 test vector 1
    s1 = bytes.fromhex("a546e36bf0527c9d3b16154b82465edd62144c0ac1fc5a18506a2244ba449ac4")
    u1 = bytes.fromhex("e6db6867583030db3594c1a424b15f7c726624ec26b3353b10a903a6d0ab1c4c")
    out1 = "c3da55379de9c6908e94ea4df28d084f32eccf03491c71f754b4075577a28552"
    assert x25519(s1, u1).hex() == out1

    # RFC 7748 §6.1 Diffie-Hellman test
    alice_sk = bytes.fromhex("77076d0a7318a57d3c16c17251b26645df4c2f87ebc0992ab177fba51db92c2a")
    alice_pk = "8520f0098930a754748b7ddcb43ef75a0dbf3a0d26381af4eba4a98eaa9b4e6a"
    bob_sk = bytes.fromhex("5dab087e624a8a4b79e17f8b83800ee66f3bb1292618b6fd1c2f8b27ff88e0eb")
    bob_pk = "de9edb7d7b7dc1b4d35b61c2ece435373f8343c85b78674dadfc7e146f882b4f"
    shared = "4a5d9d5ba4ce2de1728e3bf480350f25e07e21c947d19e3376f09b3c1e161742"
    assert x25519(alice_sk, BASE_POINT).hex() == alice_pk
    assert x25519(bob_sk, BASE_POINT).hex() == bob_pk
    assert x25519(alice_sk, bytes.fromhex(bob_pk)).hex() == shared
    assert x25519(bob_sk, bytes.fromhex(alice_pk)).hex() == shared


def test_hybrid_tls_and_xwing_roundtrip() -> None:
    d, z, sk_c = bytes([1] * 32), bytes([2] * 32), bytes([3] * 32)
    m, sk_s = bytes([4] * 32), bytes([5] * 32)
    c_share, c_state = tls_hybrid_client_keygen(d, z, sk_c)
    assert len(c_share) == TLS_CLIENT_SHARE_LEN
    s_share, ss_server = tls_hybrid_server_respond(c_share, m, sk_s)
    assert len(s_share) == TLS_SERVER_SHARE_LEN
    assert len(ss_server) == TLS_SHARED_SECRET_LEN
    ss_client = tls_hybrid_client_finish(c_state, s_share)
    assert ss_client == ss_server

    # X-Wing deterministic roundtrip
    pk_xw, sk_xw = xwing_keygen_derand(bytes([7] * 32))
    ss_e, ct_xw = xwing_encaps_derand(pk_xw, bytes([9] * 64))
    ss_d = xwing_decaps(ct_xw, sk_xw)
    assert ss_e == ss_d and len(ss_e) == 32


def test_lattice_tools_and_automorphisms() -> None:
    # Galois automorphism symmetry detection on Z_q[X]/(X^8 + 1)
    q_small = 97
    # Polynomial invariant under sigma_3: X -> X^3 (e.g. f(X) = c0 + 0*X + ...)
    f_sym = [5, 0, 0, 0, 0, 0, 0, 0]
    assert find_nontrivial_automorphisms(f_sym, q_small) == [3, 5, 7, 9, 11, 13, 15]
    # sigma_3 composed with itself 2 times on X^8+1: 3^2 = 9 = 1 mod 8 -> X^9 = -X (order 4)
    p = [1, 2, 3, 4, 5, 6, 7, 8]
    p4 = galois_automorphism(
        galois_automorphism(
            galois_automorphism(galois_automorphism(p, 3, q_small), 3, q_small),
            3,
            q_small,
        ),
        3,
        q_small,
    )
    assert p4 == [c % q_small for c in p]

    # LLL + Babai sanity
    basis = [[1, 1, 1], [-1, 0, 2], [3, 5, 6]]
    red = lll_reduce(basis)
    assert sum(x * x for x in red[0]) <= sum(x * x for x in basis[0])
    close = babai_nearest_plane(red, [1, 1, 2])
    assert len(close) == 3

    # Weak-noise toy LWE instance diagnostic recovery via Kannan embedding + LLL
    rng = random.Random(123)
    n_toy, m_toy, q_toy = 6, 12, 251
    A = [[rng.randrange(q_toy) for _ in range(n_toy)] for _ in range(m_toy)]
    s_true = [rng.choice([-1, 0, 1]) for _ in range(n_toy)]
    e_true = [rng.choice([-1, 0, 1]) for _ in range(m_toy)]
    b_vec = [
        (sum(A[i][j] * s_true[j] for j in range(n_toy)) + e_true[i]) % q_toy
        for i in range(m_toy)
    ]
    s_rec, e_rec = solve_small_lwe_lll(A, b_vec, q_toy)
    assert s_rec == s_true
    assert e_rec == e_true

    # Concrete Core-SVP & Paper 1 galactic cost estimates on ML-KEM
    for name, (nr, rk, qv, sig, struct) in STANDARD_SCHEMES.items():
        est = estimate_module_lwe_security(name, nr, rk, qv, sig, struct)
        assert est.classical_core_svp_bits > 100
        if struct:
            assert est.paper1_log2_quantum_ops is not None
            assert est.paper1_log2_quantum_ops > 1000.0
            assert not est.paper1_practical_impact
    assert estimate_paper1_log2_quantum_ops(256, 2) == 2**8 * 64.0  # 16384.0
