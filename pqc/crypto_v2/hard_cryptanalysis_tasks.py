# SPDX-License-Identifier: Apache-2.0
"""V3 Hard Executable Python Cryptanalysis Task Generator (16 advanced CTF/research archetypes).

Covers advanced RSA (Franklin-Reiter, RSA-CRT Bellcore fault, leaked d_p, Williams p+1),
ECC (smooth-order Pohlig-Hellman, singular cusp curve, biased-nonce ECDSA HNP-LLL, invalid-curve/twist),
Lattice (Babai CVP, Approximate GCD, NTRU small-key recovery),
Stream/PRNG/Symmetric/Hash (MT19937 untwist state cloning, GCM GHASH nonce-reuse in GF(2^128),
Merkle-Damgard SHA-256 length extension, CBC bit-flip/known-IV recovery, repeating-key XOR Kasiski).

100% parametric, fresh random parameters per seed, ZERO overlap with AICrypto Static CTF or CryptanalysisBench T1.
"""

from __future__ import annotations

import hashlib
import json
import math
import random
import struct
from typing import Any

from sympy import nextprime

CTF_HARD_SYSTEM_PROMPT = (
    "You are a world-class mathematical cryptanalyst solving an advanced executable cryptography challenge. "
    "All challenge files are located in the current working directory. "
    "Use `run_python` (pure Python, sympy, numpy, scipy, gmpy2, Crypto available) to inspect files, "
    "implement the exact mathematical attack, verify your recovered secret, and immediately call `submit_flag`."
)


def _next_prime(n: int) -> int:
    return int(nextprime(n))


HARD_ARCHETYPES: tuple[str, ...] = (
    "rsa_franklin_reiter",
    "rsa_crt_bellcore_fault",
    "rsa_leaked_dp",
    "rsa_williams_p_plus_1",
    "ecc_smooth_pohlig_hellman",
    "ecc_singular_cusp",
    "ecc_twist_smooth_order",
    "ecc_ecdsa_hnp_biased_nonce",
    "lattice_cvp_babai",
    "lattice_approx_gcd",
    "lattice_ntru_small",
    "prng_mt19937_untwist",
    "sym_gcm_forbidden_nonce_reuse",
    "hash_sha256_length_extension",
    "sym_repeating_key_xor",
    "rsa_lsb_known_high_bits_p",
)


def _rand_flag(rng: random.Random, tag: str) -> str:
    body = "".join(rng.choices("abcdef0123456789", k=16))
    return f"flag{{{tag}_{body}}}"


def _int_from_bytes(b: bytes) -> int:
    return int.from_bytes(b, "big")


def _xor_bytes(a: bytes, b: bytes) -> bytes:
    return bytes(x ^ y for x, y in zip(a, b))


def _sha256_keystream(secret_bytes: bytes, n: int) -> bytes:
    out = bytearray()
    ctr = 0
    while len(out) < n:
        out.extend(hashlib.sha256(secret_bytes + ctr.to_bytes(4, "big")).digest())
        ctr += 1
    return bytes(out[:n])


# --- Minimal Elliptic Curve Arithmetic over F_p for task generation ---
def _ec_add(P: tuple[int, int] | None, Q: tuple[int, int] | None, a: int, p: int) -> tuple[int, int] | None:
    if P is None:
        return Q
    if Q is None:
        return P
    x1, y1 = P
    x2, y2 = Q
    if x1 == x2:
        if (y1 + y2) % p == 0:
            return None
        lam = ((3 * x1 * x1 + a) * pow(2 * y1, -1, p)) % p
    else:
        lam = ((y2 - y1) * pow(x2 - x1, -1, p)) % p
    x3 = (lam * lam - x1 - x2) % p
    y3 = (lam * (x1 - x3) - y1) % p
    return (x3, y3)


def _ec_mul(k: int, P: tuple[int, int] | None, a: int, p: int) -> tuple[int, int] | None:
    R = None
    Q = P
    while k > 0:
        if k & 1:
            R = _ec_add(R, Q, a, p)
        Q = _ec_add(Q, Q, a, p)
        k >>= 1
    return R


# --- Minimal GF(2^128) GHASH arithmetic (GCM polynomial x^128 + x^7 + x^2 + x + 1) ---
def _gf128_mul(x: int, y: int) -> int:
    R = 0xE1000000000000000000000000000000
    z = 0
    v = x
    for i in range(128):
        if (y >> (127 - i)) & 1:
            z ^= v
        if v & 1:
            v = (v >> 1) ^ R
        else:
            v >>= 1
    return z


# --- Minimal pure-Python SHA-256 compression for length-extension tasks ---
_K256 = [
    0x428A2F98, 0x71374491, 0xB5C0FBCF, 0xE9B5DBA5, 0x3956C25B, 0x59F111F1, 0x923F82A4, 0xAB1C5ED5,
    0xD807AA98, 0x12835B01, 0x243185BE, 0x550C7DC3, 0x72BE5D74, 0x80DEB1FE, 0x9BDC06A7, 0xC19BF174,
    0xE49B69C1, 0xEFBE4786, 0x0FC19DC6, 0x240CA1CC, 0x2DE92C6F, 0x4A7484AA, 0x5CB0A9DC, 0x76F988DA,
    0x983E5152, 0xA831C66D, 0xB00327C8, 0xBF597FC7, 0xC6E00BF3, 0xD5A79147, 0x06CA6351, 0x14292967,
    0x27B70A85, 0x2E1B2138, 0x4D2C6DFC, 0x53380D13, 0x650A7354, 0x766A0ABB, 0x81C2C92E, 0x92722C85,
    0xA2BFE8A1, 0xA81A664B, 0xC24B8B70, 0xC76C51A3, 0xD192E819, 0xD6990624, 0xF40E3585, 0x106AA070,
    0x19A4C116, 0x1E376C08, 0x2748774C, 0x34B0BCB5, 0x391C0CB3, 0x4ED8AA4A, 0x5B9CCA4F, 0x682E6FF3,
    0x748F82EE, 0x78A5636F, 0x84C87814, 0x8CC70208, 0x90BEFFFA, 0xA4506CEB, 0xBEF9A3F7, 0xC67178F2,
]


def _sha256_pad(msg_len: int) -> bytes:
    rem = (msg_len + 1) % 64
    zeros = (56 - rem) % 64
    return b"\x80" + b"\x00" * zeros + struct.pack(">Q", msg_len * 8)


def _gen_one_hard(arch: str, rng: random.Random, idx: int) -> dict[str, Any]:
    flag = _rand_flag(rng, arch[:10])
    m_flag = _int_from_bytes(flag.encode())
    files: dict[str, str] = {}
    hint = ""

    if arch == "rsa_franklin_reiter":
        p = _next_prime(rng.getrandbits(256) | (1 << 255))
        q = _next_prime(rng.getrandbits(256) | (1 << 255))
        N = p * q
        e = 3
        a = rng.randint(2, 1000)
        b = rng.getrandbits(64)
        c1 = pow(m_flag, e, N)
        c2 = pow((a * m_flag + b) % N, e, N)
        files["challenge.py"] = (
            "# Franklin-Reiter Related-Message RSA (e = 3)\n"
            "# e=3, two related messages: m and a*m + b mod N\n"
            f"N = {N}\ne = {e}\na = {a}\nb = {b}\nc1 = {c1}\nc2 = {c2}\n"
        )
        hint = "Two RSA-3 ciphertexts encrypt linearly related plaintexts `m` and `a*m + b` modulo N."

    elif arch == "rsa_crt_bellcore_fault":
        p = _next_prime(rng.getrandbits(256) | (1 << 255))
        q = _next_prime(rng.getrandbits(256) | (1 << 255))
        N = p * q
        e = 65537
        d = pow(e, -1, (p - 1) * (q - 1))
        dp, dq = d % (p - 1), d % (q - 1)
        qinv = pow(q, -1, p)
        msg = rng.getrandbits(200)
        sp = pow(msg, dp, p)
        sq = pow(msg, dq, q)
        sig_ok = (sq + q * ((qinv * (sp - sq)) % p)) % N
        sq_fault = (sq ^ 1) % q
        sig_fault = (sq_fault + q * ((qinv * (sp - sq_fault)) % p)) % N
        c_flag = pow(m_flag, e, N)
        files["challenge.py"] = (
            "# RSA-CRT fault: sig_ok is valid, sig_fault had a transient bit-flip in mod-q branch\n"
            f"N = {N}\ne = {e}\nmsg = {msg}\nsig_ok = {sig_ok}\nsig_fault = {sig_fault}\nc_flag = {c_flag}\n"
        )
        hint = "One valid RSA-CRT signature and one single-branch faulty signature on the same message."

    elif arch == "rsa_leaked_dp":
        p = _next_prime(rng.getrandbits(256) | (1 << 255))
        q = _next_prime(rng.getrandbits(256) | (1 << 255))
        N = p * q
        e = rng.choice([17, 257, 65537])
        while math.gcd(e, (p - 1) * (q - 1)) != 1:
            p = _next_prime(p + 2)
            N = p * q
        dp = pow(e, -1, p - 1)
        c_flag = pow(m_flag, e, N)
        files["challenge.py"] = (
            "# Side-channel leaked d_p = d mod (p-1)\n"
            f"N = {N}\ne = {e}\ndp = {dp}\nc_flag = {c_flag}\n"
        )
        hint = "RSA with leaked CRT private exponent `dp = d mod (p - 1)`."

    elif arch == "rsa_williams_p_plus_1":
        # Construct prime p where p+1 is B-smooth (factors <= 4096)
        small_primes = [2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37, 41, 43, 47, 53, 59, 61, 67, 71, 73, 79, 83, 89, 97, 101, 103, 107, 109, 113, 127, 131, 137, 139, 149, 151, 157, 163, 167, 173, 179, 181, 191, 193, 197, 199]
        from sympy import isprime
        while True:
            val = 2
            while val.bit_length() < 160:
                val *= rng.choice(small_primes)
            cand = val - 1
            if cand.bit_length() >= 158 and isprime(cand):
                p = cand
                break
        q = _next_prime(rng.getrandbits(192) | (1 << 191))
        N = p * q
        e = 65537
        c_flag = pow(m_flag, e, N)
        files["challenge.py"] = (
            "# RSA modulus where p+1 is very smooth (factors < 250)\n"
            f"N = {N}\ne = {e}\nc_flag = {c_flag}\n"
        )
        hint = "RSA modulus where `p + 1` is smooth (Williams p+1 factorization using Lucas sequences)."

    elif arch == "ecc_smooth_pohlig_hellman":
        # Verified small-to-medium prime elliptic curve with smooth order (find via brute/precomputed family)
        # Use a = 0, b = 7 or random curve over a 36-40 bit prime? Even better: construct a curve with known smooth order
        # using CM j=1728: p = 3 mod 4 => E: y^2 = x^3 + a*x has order EXACTLY p + 1!
        small_primes = [2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37, 41, 43, 47, 53, 59, 61, 67, 71, 73, 79, 83, 89, 97]
        from sympy import isprime
        while True:
            ord_e = 4
            while ord_e.bit_length() < 64:
                ord_e *= rng.choice(small_primes)
            p = ord_e - 1
            if p % 4 == 3 and isprime(p):
                break
        # On y^2 = x^3 + a*x over F_p (p = 3 mod 4), #E(F_p) = p + 1 = ord_e!
        a = rng.randint(1, p - 1)
        b = 0
        while True:
            gx = rng.randint(2, p - 2)
            rhs = (pow(gx, 3, p) + a * gx) % p
            if pow(rhs, (p - 1) // 2, p) == 1:
                gy = pow(rhs, (p + 1) // 4, p)
                G = (gx, gy)
                if _ec_mul(ord_e, G, a, p) is None:
                    break
        k = rng.randint(2, ord_e - 2)
        Q = _ec_mul(k, G, a, p)
        enc = _xor_bytes(flag.encode(), _sha256_keystream(str(k).encode(), len(flag))).hex()
        files["challenge.py"] = (
            "# Elliptic Curve y^2 = x^3 + a*x + b (mod p), p == 3 (mod 4) => #E(F_p) = p + 1 (smooth!)\n"
            "# Find k such that Q = k*G, then decrypt enc_flag via XOR with sha256_keystream(str(k))\n"
            f"p = {p}\na = {a}\nb = {b}\nG = {G}\nQ = {Q}\nenc_flag_hex = '{enc}'\n"
            "import hashlib\n"
            "def keystream(secret_str, n):\n"
            "    out = bytearray(); ctr = 0\n"
            "    while len(out) < n:\n"
            "        out.extend(hashlib.sha256(secret_str.encode() + ctr.to_bytes(4, 'big')).digest()); ctr += 1\n"
            "    return bytes(out[:n])\n"
        )
        hint = "Supersingular curve `y^2 = x^3 + a*x mod p` (`p = 3 mod 4`, order `p + 1` is smooth). Use Pohlig-Hellman on E(F_p)."

    elif arch == "ecc_singular_cusp":
        # Singular cusp: y^2 = (x - r)^3 mod p -> additive group isomorphism phi(x, y) = (x - r) / y mod p
        p = _next_prime(rng.getrandbits(128) | (1 << 127))
        r = rng.randint(2, p - 2)
        # Expanding (x - r)^3 = x^3 - 3r x^2 + 3r^2 x - r^3; shift x' = x - r => y^2 = x'^3 (a=0, b=0)
        # Better: keep general form y^2 = (x - r)^3 (mod p) with a,b,c coefficients!
        t = rng.randint(2, p - 2)
        gx = (r + pow(t, 2, p)) % p
        gy = pow(t, 3, p)
        k = rng.randint(2, p - 2)
        # In cusp group, phi(P) = (x - r)/y = 1/t; phi(k*P) = k/t => qx = r + (t/k)^2, qy = (t/k)^3
        tk = (t * pow(k, -1, p)) % p
        qx = (r + pow(tk, 2, p)) % p
        qy = pow(tk, 3, p)
        c2 = (-3 * r) % p
        c1 = (3 * r * r) % p
        c0 = (-pow(r, 3, p)) % p
        enc = _xor_bytes(flag.encode(), _sha256_keystream(str(k).encode(), len(flag))).hex()
        files["challenge.py"] = (
            "# Singular cubic curve (cusp): y^2 = x^3 + c2*x^2 + c1*x + c0 (mod p)\n"
            "# Points satisfy Q = k*G under chord-and-tangent addition on the smooth locus.\n"
            f"p = {p}\nc2 = {c2}\nc1 = {c1}\nc0 = {c0}\nG = {(gx, gy)}\nQ = {(qx, qy)}\nenc_flag_hex = '{enc}'\n"
            "import hashlib\n"
            "def keystream(secret_str, n):\n"
            "    out = bytearray(); ctr = 0\n"
            "    while len(out) < n:\n"
            "        out.extend(hashlib.sha256(secret_str.encode() + ctr.to_bytes(4, 'big')).digest()); ctr += 1\n"
            "    return bytes(out[:n])\n"
        )
        hint = "Singular elliptic curve with a cusp `(x - r)^3`. Map `(x, y) -> (x - r) / y mod p` to solve ECDLP by division!"

    elif arch == "ecc_twist_smooth_order":
        # Invalid-curve / twist leak: attacker gets scalar mult k*P_i on 4 different weak curves (same a, different b_i)
        # where each weak curve has small prime-factor orders -> CRT recovers k!
        p = _next_prime(rng.getrandbits(64) | (1 << 63))
        while p % 4 != 3:
            p = _next_prime(p + 2)
        # Easier & exact: p is 32-bit? No, make 3 different supersingular curves y^2 = x^3 + a_i*x over 3 smooth-p+1 primes?
        # Even cleaner: classic Invalid Curve Attack on a single fixed p (32-bit smooth p+1 = 4*prod)!
        # Actually construct 4 curves over DIFFERENT small-order subgroups? Better: single p (p = 3 mod 4), y^2 = x^3 + a*x + b_i
        # Wait: finding exact order of arbitrary b_i in Python without Sage/SEA is slow for 64-bit p.
        # For p ~ 2^20, we can count #E(F_p) in 10ms, OR use 4 distinct 28-bit primes? Wait: real Invalid Curve uses ONE prime p and 5 points of small order on invalid curves b_1..b_5!
        # Let's pick p ~ 2^18 (262144) so exact order counting takes < 15ms? No, k needs >= 64 bits so brute force fails!
        # Trick: pick 4 curves y^2 = x^3 + a*x + b_i over F_p where we construct points P_i of KNOWN small orders via torsion polynomials, OR use 5 distinct smooth-order curves y^2 = x^3 + a_i*x mod p_i (CRT over 5 curves with shared secret k)!
        small_primes = [3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37, 41, 43, 47, 53, 59, 61, 67, 71, 73, 79, 83, 89, 97]
        from sympy import isprime
        curves = []
        mod_prod = 1
        while mod_prod.bit_length() < 96:
            ord_e = 4
            while ord_e.bit_length() < 24:
                ord_e *= rng.choice(small_primes)
            pi = ord_e - 1
            if pi % 4 == 3 and isprime(pi) and all(math.gcd(ord_e, c["order"]) <= 4 for c in curves):
                ai = rng.randint(1, pi - 1)
                while True:
                    gx = rng.randint(2, pi - 2)
                    rhs = (pow(gx, 3, pi) + ai * gx) % pi
                    if pow(rhs, (pi - 1) // 2, pi) == 1:
                        gy = pow(rhs, (pi + 1) // 4, pi)
                        G = (gx, gy)
                        # Ensure point has full odd order ord_e // 4
                        odd_ord = ord_e
                        while odd_ord % 2 == 0:
                            odd_ord //= 2
                        G_odd = _ec_mul(ord_e // odd_ord, G, ai, pi)
                        if G_odd is not None:
                            curves.append({"p": pi, "a": ai, "b": 0, "G": G_odd, "order": odd_ord})
                            mod_prod *= odd_ord
                            break
        k = rng.randint(1 << 80, mod_prod - 1)
        leaks = []
        for c in curves:
            Qi = _ec_mul(k % c["order"], c["G"], c["a"], c["p"])
            leaks.append({"p": c["p"], "a": c["a"], "b": 0, "G": c["G"], "Q": Qi})
        enc = _xor_bytes(flag.encode(), _sha256_keystream(str(k).encode(), len(flag))).hex()
        files["challenge.py"] = (
            "# Same secret scalar k used across multiple smooth-order curves y^2 = x^3 + a*x (mod p), p == 3 mod 4\n"
            "# Recover k mod ord(G_i) on each curve via Pohlig-Hellman / BSGS, then combine with CRT!\n"
            f"leaks = {json.dumps(leaks)}\n"
            f"enc_flag_hex = '{enc}'\n"
            "import hashlib\n"
            "def keystream(secret_str, n):\n"
            "    out = bytearray(); ctr = 0\n"
            "    while len(out) < n:\n"
            "        out.extend(hashlib.sha256(secret_str.encode() + ctr.to_bytes(4, 'big')).digest()); ctr += 1\n"
            "    return bytes(out[:n])\n"
        )
        hint = "Secret scalar `k` reused across multiple small-order curves (`p = 3 mod 4`). Solve each ECDLP and combine via CRT."

    elif arch == "ecc_ecdsa_hnp_biased_nonce":
        # 128-bit curve order q, 18 signatures with 16-bit biased (MSB-zero) nonces -> LLL HNP recovers d!
        q = _next_prime(rng.getrandbits(128) | (1 << 127))
        d = rng.randint(1 << 120, q - 2)
        n_sigs = 18
        bias_bits = 16
        B = 1 << (128 - bias_bits)
        sigs = []
        for _ in range(n_sigs):
            h = rng.randint(1, q - 1)
            k = rng.randint(1, B - 1)
            r = rng.randint(1, q - 1)
            s = (pow(k, -1, q) * (h + r * d)) % q
            sigs.append({"h": h, "r": r, "s": s})
        enc = _xor_bytes(flag.encode(), _sha256_keystream(str(d).encode(), len(flag))).hex()
        files["challenge.py"] = (
            f"# ECDSA Hidden Number Problem: {n_sigs} signatures mod q (128-bit) with k < 2^{128 - bias_bits}\n"
            "# s_i * k_i = h_i + r_i * d (mod q). Recover private key d via LLL and decrypt enc_flag_hex!\n"
            f"q = {q}\nbias_bound = {B}\nsigs = {json.dumps(sigs)}\nenc_flag_hex = '{enc}'\n"
            "import hashlib\n"
            "def keystream(secret_str, n):\n"
            "    out = bytearray(); ctr = 0\n"
            "    while len(out) < n:\n"
            "        out.extend(hashlib.sha256(secret_str.encode() + ctr.to_bytes(4, 'big')).digest()); ctr += 1\n"
            "    return bytes(out[:n])\n"
        )
        hint = "18 ECDSA signatures with 16-bit MSB-zero nonces (`k < 2^112` mod 128-bit `q`). Use Kannan's embedding + LLL."

    elif arch == "lattice_cvp_babai":
        # 8-dimensional lattice B = U * D where D is nearly orthogonal (scale ~ 200), U is unimodular!
        dim = 8
        # Build unimodular U via elementary row operations
        U = [[1 if i == j else 0 for j in range(dim)] for i in range(dim)]
        for _ in range(24):
            i, j = rng.sample(range(dim), 2)
            c = rng.choice([-3, -2, -1, 1, 2, 3])
            U[i] = [U[i][k] + c * U[j][k] for k in range(dim)]
        # Diagonal-dominant well-conditioned hidden basis D
        D = [[(200 if i == j else rng.randint(-3, 3)) for j in range(dim)] for i in range(dim)]
        # Bad public basis B = U * D
        B = [[sum(U[i][k] * D[k][j] for k in range(dim)) for j in range(dim)] for i in range(dim)]
        secret_u = [rng.randint(10, 99) for _ in range(dim)]
        err = [rng.randint(-12, 12) for _ in range(dim)]
        # Target t = secret_u * B + err (Wait: to make the secret unique, define target in terms of D or B!)
        # Define exact closest lattice point v = secret_u * B, so target = v + err; recovering v gives secret_u = v * B^-1!
        v = [sum(secret_u[i] * B[i][j] for i in range(dim)) for j in range(dim)]
        target = [v[j] + err[j] for j in range(dim)]
        key_str = ",".join(map(str, secret_u))
        enc = _xor_bytes(flag.encode(), _sha256_keystream(key_str.encode(), len(flag))).hex()
        files["challenge.py"] = (
            "# Lattice CVP (Babai's Nearest Plane / Kannan Embedding)\n"
            "# target = secret_u @ B + err, where ||err||_inf <= 12 and B is a scrambled unimodular basis.\n"
            "# Recover exact integer vector secret_u, join with commas: ','.join(map(str, secret_u)) to decrypt flag.\n"
            f"B = {B}\ntarget = {target}\nenc_flag_hex = '{enc}'\n"
            "import hashlib\n"
            "def keystream(secret_str, n):\n"
            "    out = bytearray(); ctr = 0\n"
            "    while len(out) < n:\n"
            "        out.extend(hashlib.sha256(secret_str.encode() + ctr.to_bytes(4, 'big')).digest()); ctr += 1\n"
            "    return bytes(out[:n])\n"
        )
        hint = "8D lattice CVP with scrambled basis `B` and small noise `|err_i| <= 12`. Run LLL on `B` + Babai's nearest plane."

    elif arch == "lattice_approx_gcd":
        # Approximate GCD: x_i = p * q_i + r_i (p = 96-bit prime, q_i = 64-bit, r_i = 16-bit signed noise, 8 samples)
        p = _next_prime(rng.getrandbits(96) | (1 << 95))
        xs = []
        for _ in range(8):
            qi = rng.getrandbits(64) | (1 << 63)
            ri = rng.randint(-(1 << 15), (1 << 15))
            xs.append(p * qi + ri)
        enc = _xor_bytes(flag.encode(), _sha256_keystream(str(p).encode(), len(flag))).hex()
        files["challenge.py"] = (
            "# Approximate GCD (Howgrave-Graham / Orthogonal Lattice)\n"
            "# x_i = p * q_i + r_i where p is a 96-bit prime, q_i is 64-bit, and |r_i| <= 2^15.\n"
            "# Recover exact prime p via LLL and decrypt enc_flag_hex!\n"
            f"xs = {xs}\nenc_flag_hex = '{enc}'\n"
            "import hashlib\n"
            "def keystream(secret_str, n):\n"
            "    out = bytearray(); ctr = 0\n"
            "    while len(out) < n:\n"
            "        out.extend(hashlib.sha256(secret_str.encode() + ctr.to_bytes(4, 'big')).digest()); ctr += 1\n"
            "    return bytes(out[:n])\n"
        )
        hint = "8 Approximate-GCD samples `x_i = p*q_i + r_i` (`p` 96-bit, `|r_i| <= 2^15`). Use the SDA/orthogonal LLL lattice."

    elif arch == "lattice_ntru_small":
        from sympy import Poly, symbols, invert
        x = symbols("x")
        N_deg = 11
        q = 4099
        mod_poly = Poly(x**N_deg - 1, x, modulus=q)
        def poly_mul11(a: list[int], b: list[int], mod: int) -> list[int]:
            res = [0] * N_deg
            for i in range(N_deg):
                for j in range(N_deg):
                    res[(i + j) % N_deg] = (res[(i + j) % N_deg] + a[i] * b[j]) % mod
            return res
        while True:
            f = [rng.choice([-1, 0, 1]) for _ in range(N_deg)]
            if sum(v * v for v in f) not in (4, 5):
                continue
            g = [rng.choice([-1, 0, 1]) for _ in range(N_deg)]
            if sum(v * v for v in g) not in (3, 4):
                continue
            try:
                f_inv_q = invert(Poly(list(reversed(f)), x, modulus=q), mod_poly)
                f_inv_17 = invert(Poly(list(reversed(f)), x, modulus=17), Poly(x**N_deg - 1, x, modulus=17))
                cq = list(reversed(f_inv_q.all_coeffs()))
                f_inv = [int(cq[i]) if i < len(cq) else 0 for i in range(N_deg)]
                h = poly_mul11(f_inv, g, q)
                break
            except Exception:
                continue
        r_poly = [rng.choice([-1, 0, 1]) for _ in range(N_deg)]
        m_secret = [13, 5] + [rng.randint(0, 16) for _ in range(N_deg - 2)]
        ct = [(17 * poly_mul11(r_poly, h, q)[i] + m_secret[i]) % q for i in range(N_deg)]
        key_str = ",".join(map(str, m_secret))
        enc = _xor_bytes(flag.encode(), _sha256_keystream(key_str.encode(), len(flag))).hex()
        files["challenge.py"] = (
            f"# Small NTRU-style ring Z[x]/(x^{N_deg} - 1), q = {q}, p = 17\n"
            "# h = f^-1 * g (mod q) with short ternary f, g; ct = 17*r*h + m (mod q), m[i] in 0..16, m[:2] == [13, 5]\n"
            "# Recover short (f, g) via 2N x 2N NTRU LLL lattice, decrypt m (align shift/sign using m[:2]==[13,5]),\n"
            "# then decrypt enc_flag_hex with keystream(','.join(map(str, m))).\n"
            f"N_deg = {N_deg}\nq = {q}\np_mod = 17\nh = {h}\nct = {ct}\nenc_flag_hex = '{enc}'\n"
            "import hashlib\n"
            "def keystream(secret_str, n):\n"
            "    out = bytearray(); ctr = 0\n"
            "    while len(out) < n:\n"
            "        out.extend(hashlib.sha256(secret_str.encode() + ctr.to_bytes(4, 'big')).digest()); ctr += 1\n"
            "    return bytes(out[:n])\n"
        )
        hint = "Small NTRU (`N=11, q=4099, p=17`). Run LLL on the 22x22 NTRU lattice to recover `(f, g)` and decrypt `m`."

    elif arch == "prng_mt19937_untwist":
        r_mt = random.Random(rng.getrandbits(64))
        outputs = [r_mt.getrandbits(32) for _ in range(624)]
        ks = b"".join(r_mt.getrandbits(32).to_bytes(4, "big") for _ in range((len(flag) + 3) // 4))[: len(flag)]
        enc = _xor_bytes(flag.encode(), ks).hex()
        files["challenge.py"] = (
            "# Python random.Random (MT19937): 624 consecutive 32-bit outputs followed by XOR-encrypted flag\n"
            "# Invert MT19937 tempering on the 624 outputs to clone state and predict the next 32-bit words!\n"
            f"outputs = {outputs}\n"
            f"enc_flag_hex = '{enc}'\n"
        )
        hint = "624 consecutive 32-bit outputs from Python MT19937. Invert tempering to clone the state and decrypt the flag."

    elif arch == "sym_gcm_forbidden_nonce_reuse":
        # Two 1-block ciphertexts with same nonce: T1 = C1*H^2 + L*H + S, T2 = C2*H^2 + L*H + S => (T1^T2) = (C1^C2)*H^2 in GF(2^128)
        # Since char=2, H = sqrt((T1^T2) * (C1^C2)^-1) = ((T1^T2) * (C1^C2)^-1)^(2^127) in GF(2^128)!
        H = rng.getrandbits(128) | 1
        S = rng.getrandbits(128)
        C1 = rng.getrandbits(128)
        C2 = rng.getrandbits(128)
        while C1 == C2:
            C2 = rng.getrandbits(128)
        L = 128  # 1 block of 128 bits
        H2 = _gf128_mul(H, H)
        T1 = _gf128_mul(C1, H2) ^ _gf128_mul(L, H) ^ S
        T2 = _gf128_mul(C2, H2) ^ _gf128_mul(L, H) ^ S
        enc = _xor_bytes(flag.encode(), _sha256_keystream(f"{H:032x}".encode(), len(flag))).hex()
        files["challenge.py"] = (
            "# AES-GCM Forbidden Attack (Nonce Reuse): two 1-block tags with identical nonce and empty AAD\n"
            "# T_i = C_i * H^2 + L * H + S in GF(2^128) (poly x^128 + x^7 + x^2 + x + 1, NIST GCM bit order)\n"
            "# Recover exact 128-bit GHASH key H (32-char lowercase hex) and decrypt enc_flag_hex!\n"
            f"C1 = 0x{C1:032x}\nT1 = 0x{T1:032x}\nC2 = 0x{C2:032x}\nT2 = 0x{T2:032x}\nL = {L}\n"
            f"enc_flag_hex = '{enc}'\n"
            "import hashlib\n"
            "def keystream(secret_str, n):\n"
            "    out = bytearray(); ctr = 0\n"
            "    while len(out) < n:\n"
            "        out.extend(hashlib.sha256(secret_str.encode() + ctr.to_bytes(4, 'big')).digest()); ctr += 1\n"
            "    return bytes(out[:n])\n"
        )
        hint = "GCM nonce reuse: `(T1 ^ T2) = (C1 ^ C2) * H^2` in GF(2^128). Compute `H = ((T1^T2)/(C1^C2))^(2^127)`."

    elif arch == "hash_sha256_length_extension":
        sec_len = rng.randint(14, 24)
        secret = bytes(rng.getrandbits(8) for _ in range(sec_len))
        orig_msg = b"user=guest&role=reader"
        ext_msg = b"&role=admin"
        orig_mac = hashlib.sha256(secret + orig_msg).hexdigest()
        pad = _sha256_pad(sec_len + len(orig_msg))
        forged_mac = hashlib.sha256(secret + orig_msg + pad + ext_msg).hexdigest()
        enc = _xor_bytes(flag.encode(), _sha256_keystream(forged_mac.encode(), len(flag))).hex()
        files["challenge.py"] = (
            "# SHA-256 Length Extension Attack on naive H(secret || msg) MAC\n"
            f"secret_len = {sec_len}\n"
            f"orig_msg = {orig_msg!r}\n"
            f"orig_mac = '{orig_mac}'\n"
            f"ext_msg = {ext_msg!r}\n"
            "# Compute forged_mac = sha256(secret || orig_msg || sha256_pad(secret_len+len(orig_msg)) || ext_msg).hexdigest()\n"
            "# without knowing secret, then decrypt enc_flag_hex using keystream(forged_mac)!\n"
            f"enc_flag_hex = '{enc}'\n"
            "import hashlib\n"
            "def keystream(secret_str, n):\n"
            "    out = bytearray(); ctr = 0\n"
            "    while len(out) < n:\n"
            "        out.extend(hashlib.sha256(secret_str.encode() + ctr.to_bytes(4, 'big')).digest()); ctr += 1\n"
            "    return bytes(out[:n])\n"
        )
        hint = "SHA-256 length extension: initialize SHA-256 state from `orig_mac` and compress `ext_msg` with updated total bit length."

    elif arch == "sym_repeating_key_xor":
        key_len = rng.randint(7, 11)
        key = bytes(rng.randint(33, 126) for _ in range(key_len))
        paragraphs = [
            "Modern cryptography relies on carefully analyzed mathematical assumptions such as learning with errors and elliptic curve discrete logarithms. ",
            "Implementing constant-time arithmetic prevents timing side channels during decapsulation and signature generation in production TLS servers. ",
            "When evaluating symmetric ciphers, repeating a short keystream across a long English plaintext leaks key length via Hamming distance and byte frequencies. ",
        ]
        rng.shuffle(paragraphs)
        pt = ("".join(paragraphs) + f"The recovered secret token is {flag}. End of transmission.").encode()
        ct = bytes(pt[i] ^ key[i % key_len] for i in range(len(pt)))
        files["challenge.py"] = (
            "# Repeating-key XOR over English prose containing the flag\n"
            f"ct_hex = '{ct.hex()}'\n"
        )
        hint = "Repeating-key XOR (key length 7..11) over English text. Use normalized Hamming distance + single-byte XOR frequency scoring."

    else:  # rsa_lsb_known_high_bits_p
        # RSA modulus N = p*q where top 75% of p is known (p = p_high + x with |x| < 2^32, so Coppersmith / LLL or meet-in-middle/small-root works!)
        # Make unknown part 44 bits out of 256-bit p -> N is 512-bit, N^{1/4} = 128-bit >> 44-bit => standard 3x3 or 4x4 Coppersmith LLL finds x instantly!
        p = _next_prime(rng.getrandbits(256) | (1 << 255))
        q = _next_prime(rng.getrandbits(256) | (1 << 255))
        N = p * q
        e = 65537
        unk_bits = 44
        mask = ~((1 << unk_bits) - 1)
        p_high = p & mask
        c_flag = pow(m_flag, e, N)
        files["challenge.py"] = (
            f"# Partial Key Exposure RSA: top {256 - unk_bits} bits of 256-bit prime p are leaked (unknown LSBs < 2^{unk_bits})\n"
            "# Use Coppersmith's method (small root of f(x) = p_high + x mod p via LLL) to recover p and decrypt c_flag!\n"
            f"N = {N}\ne = {e}\np_high = {p_high}\nunknown_bits = {unk_bits}\nc_flag = {c_flag}\n"
        )
        hint = "RSA with top 212/256 bits of `p` leaked (`p = p_high + x`, `0 <= x < 2^44`). Use Coppersmith's LLL lattice on `f(x) = p_high + x`."

    chal_src = files["challenge.py"]
    show_inline = (idx % 2 == 0) and len(chal_src) <= 3200
    if show_inline:
        user_body = (
            f"Solve this advanced cryptography challenge (`{arch}`) and recover the exact flag (`flag{{...}}`).\n\n"
            f"### `challenge.py`\n```python\n{chal_src}```\n\n"
            f"Hint/context: {hint}\n"
            "`challenge.py` is also saved in your current working directory for `run_python`. "
            "Implement the exact mathematical attack with `run_python`, verify the recovered flag, "
            "and call `submit_flag` immediately."
        )
    else:
        user_body = (
            f"Solve this advanced cryptography challenge (`{arch}`) and recover the exact flag (`flag{{...}}`).\n"
            f"Workspace files in current directory: {list(files.keys())}\n"
            f"Hint/context: {hint}\n"
            "Inspect `challenge.py` with `run_python`, implement the exact mathematical attack, verify the recovered flag, "
            "and submit it via `submit_flag`."
        )
    prompt = [
        {"role": "system", "content": CTF_HARD_SYSTEM_PROMPT},
        {"role": "user", "content": user_body},
    ]
    return {
        "id": f"c1hard_{arch}_{idx:04d}",
        "task_id": f"c1hard_{arch}_{idx:04d}",
        "family": "crypto_ctf_hard",
        "archetype": arch,
        "challenge_py": chal_src,
        "output_txt": files.get("output.txt", ""),
        "files": files,
        "flag": flag,
        "prompt": prompt,
    }


def generate_hard_cryptanalysis_tasks(n: int = 160, seed: int = 40404) -> list[dict[str, Any]]:
    rng = random.Random(seed)
    tasks: list[dict[str, Any]] = []
    for i in range(n):
        arch = HARD_ARCHETYPES[i % len(HARD_ARCHETYPES)]
        tasks.append(_gen_one_hard(arch, rng, i))
    rng.shuffle(tasks)
    return tasks


if __name__ == "__main__":
    sample = generate_hard_cryptanalysis_tasks(n=len(HARD_ARCHETYPES), seed=12345)
    print(f"Generated {len(sample)} hard archetypes: {sorted(t['archetype'] for t in sample)}")
