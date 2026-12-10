# SPDX-License-Identifier: Apache-2.0
"""Pilier C1 — 100% synthetic parametric executable Python cryptanalysis challenges & verifier.

Covers 14 real-world cryptanalysis archetypes (all solvable in pure Python 3 + sympy/numpy/gmpy2/pycryptodome,
with zero Sage dependency and zero overlap with AICrypto CTF or CryptanalysisBench):
  RSA / Number Theory:
    1. rsa_small_e            (exact integer e-th root)
    2. rsa_hastad_crt         (Hastad broadcast CRT with e=3)
    3. rsa_common_modulus     (same N, coprime e1/e2 via Bezout)
    4. rsa_shared_prime       (shared factor gcd(N1, N2))
    5. rsa_fermat_close       (close primes Fermat factorization)
    6. rsa_wiener_small_d     (small private exponent via continued fractions)
    7. rsa_pollard_pm1        (B-smooth p-1 Pollard factorization)
  Lattices (pure-Python LLL / Babai CVP):
    8. lattice_knapsack_lll   (low-density subset-sum / Merkle-Hellman via LLL)
    9. lattice_hnp_ecdsa_bias (biased-MSB ECDSA nonce Hidden Number Problem via LLL)
   10. lattice_small_lwe      (small-dim noisy linear equations via LLL/Babai)
  ECC / DLP:
   11. ecc_ecdsa_reused_nonce (ECDSA reused nonce k recovery)
   12. dlp_pohlig_hellman     (smooth-order multiplicative group DLP)
  PRNG / Stream / Symmetric:
   13. prng_lcg_unknown_mod   (LCG unknown m, a, c recovery from 6 outputs)
   14. stream_lfsr_bm         (GF(2) LFSR tap/state recovery via Berlekamp-Massey + XOR decrypt)
   15. stream_ctr_reuse       (CTR keystream reuse known-plaintext recovery)
   16. classic_hill_or_affine (modular matrix Hill cipher known-plaintext break)
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import random
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

from sympy import isprime, nextprime

CTF_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "run_python",
            "description": (
                "Run Python 3 inside the challenge directory containing `challenge.py` and `output.txt`. "
                "Libraries available: math, sympy, numpy, scipy, gmpy2, Crypto (pycryptodome), hashlib. Timeout 30s."
            ),
            "parameters": {
                "type": "object",
                "properties": {"code": {"type": "string", "description": "Python 3 script to execute."}},
                "required": ["code"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "submit_flag",
            "description": "Submit the recovered flag string (format `SYNTH{...}`) once computed and verified.",
            "parameters": {
                "type": "object",
                "properties": {"flag": {"type": "string", "description": "Exact recovered flag string."}},
                "required": ["flag"],
            },
        },
    },
]

ARCHETYPES: tuple[str, ...] = (
    "rsa_small_e",
    "rsa_hastad_crt",
    "rsa_common_modulus",
    "rsa_shared_prime",
    "rsa_fermat_close",
    "rsa_wiener_small_d",
    "rsa_pollard_pm1",
    "lattice_knapsack_lll",
    "lattice_hnp_ecdsa_bias",
    "lattice_small_lwe",
    "ecc_ecdsa_reused_nonce",
    "dlp_pohlig_hellman",
    "prng_lcg_unknown_mod",
    "stream_lfsr_bm",
    "stream_ctr_reuse",
    "classic_hill_cipher",
)

# Emphasize Lattices, ECC/DLP, Stream/PRNG (Phase 0 base solved 7/21 RSA but only 1/18 Lattice, 0/8 ECC, 0/4 Stream!)
ARCHETYPE_WEIGHTS: dict[str, int] = {
    "rsa_small_e": 1,
    "rsa_hastad_crt": 2,
    "rsa_common_modulus": 2,
    "rsa_shared_prime": 1,
    "rsa_fermat_close": 2,
    "rsa_wiener_small_d": 2,
    "rsa_pollard_pm1": 2,
    "lattice_knapsack_lll": 4,
    "lattice_hnp_ecdsa_bias": 4,
    "lattice_small_lwe": 4,
    "ecc_ecdsa_reused_nonce": 3,
    "dlp_pohlig_hellman": 3,
    "prng_lcg_unknown_mod": 3,
    "stream_lfsr_bm": 3,
    "stream_ctr_reuse": 2,
    "classic_hill_cipher": 2,
}


def _rand_prime(rng: random.Random, bits: int) -> int:
    lo = 1 << (bits - 1)
    hi = (1 << bits) - 1
    while True:
        cand = rng.randint(lo, hi) | 1
        p = int(nextprime(cand))
        if p.bit_length() == bits:
            return p


def _make_flag(rng: random.Random, arch: str, nbytes: int = 8) -> str:
    h = "".join(rng.choice("0123456789abcdef") for _ in range(nbytes * 2))
    return f"SYNTH{{{h}}}"


def _bytes_to_long(b: bytes) -> int:
    return int.from_bytes(b, "big")


def _build_instance(arch: str, rng: random.Random) -> tuple[str, str, str]:
    """Return (flag, challenge_py, output_txt)."""
    flag = _make_flag(rng, arch, nbytes=8 if "knapsack" not in arch else 4)
    m = _bytes_to_long(flag.encode("ascii"))

    if arch == "rsa_small_e":
        p, q = _rand_prime(rng, 384), _rand_prime(rng, 384)
        n = p * q
        e = 3
        c = pow(m, e, n)
        chal = (
            "from Crypto.Util.number import bytes_to_long, getPrime\n"
            "flag = open('flag.txt', 'rb').read().strip()\n"
            "p, q = getPrime(384), getPrime(384)\n"
            "n = p * q\n"
            "e = 3\n"
            "c = pow(bytes_to_long(flag), e, n)\n"
            "print(f'n = {n}')\nprint(f'e = {e}')\nprint(f'c = {c}')\n"
        )
        out = f"n = {n}\ne = {e}\nc = {c}\n"
        return flag, chal, out

    if arch == "rsa_hastad_crt":
        e = 3
        # Make message large enough that m^3 > each n_i, yet m^3 < n0*n1*n2
        flag = _make_flag(rng, arch, nbytes=12)
        m = _bytes_to_long(flag.encode("ascii"))
        ns, cs = [], []
        for _ in range(3):
            p, q = _rand_prime(rng, 140), _rand_prime(rng, 140)
            ni = p * q
            ns.append(ni)
            cs.append(pow(m, e, ni))
        chal = (
            "from Crypto.Util.number import bytes_to_long, getPrime\n"
            "flag = open('flag.txt', 'rb').read().strip()\n"
            "m = bytes_to_long(flag)\n"
            "e = 3\n"
            "for i in range(3):\n"
            "    n = getPrime(140) * getPrime(140)\n"
            "    print(f'n{i} = {n}')\n"
            "    print(f'c{i} = {pow(m, e, n)}')\n"
        )
        out = "\n".join(f"n{i} = {ns[i]}\nc{i} = {cs[i]}" for i in range(3)) + "\n"
        return flag, chal, out

    if arch == "rsa_common_modulus":
        p, q = _rand_prime(rng, 256), _rand_prime(rng, 256)
        n = p * q
        phi = (p - 1) * (q - 1)
        e1 = rng.choice((17, 23, 31, 65537))
        while math.gcd(e1, phi) != 1:
            e1 += 2
        e2 = rng.choice((19, 29, 37, 65539))
        while math.gcd(e1, e2) != 1 or math.gcd(e2, phi) != 1:
            e2 += 2
        c1, c2 = pow(m, e1, n), pow(m, e2, n)
        chal = (
            "from Crypto.Util.number import bytes_to_long, getPrime\n"
            "flag = open('flag.txt', 'rb').read().strip()\n"
            "m = bytes_to_long(flag)\n"
            "n = getPrime(256) * getPrime(256)\n"
            f"e1, e2 = {e1}, {e2}\n"
            "print(f'n = {n}')\nprint(f'e1 = {e1}')\nprint(f'e2 = {e2}')\n"
            "print(f'c1 = {pow(m, e1, n)}')\nprint(f'c2 = {pow(m, e2, n)}')\n"
        )
        out = f"n = {n}\ne1 = {e1}\ne2 = {e2}\nc1 = {c1}\nc2 = {c2}\n"
        return flag, chal, out

    if arch == "rsa_shared_prime":
        p = _rand_prime(rng, 256)
        q1, q2 = _rand_prime(rng, 256), _rand_prime(rng, 256)
        n1, n2 = p * q1, p * q2
        e = 65537
        c1 = pow(m, e, n1)
        chal = (
            "from Crypto.Util.number import bytes_to_long, getPrime\n"
            "flag = open('flag.txt', 'rb').read().strip()\n"
            "p = getPrime(256)\n"
            "n1, n2 = p * getPrime(256), p * getPrime(256)\n"
            "e = 65537\n"
            "c1 = pow(bytes_to_long(flag), e, n1)\n"
            "print(f'n1 = {n1}')\nprint(f'n2 = {n2}')\nprint(f'e = {e}')\nprint(f'c1 = {c1}')\n"
        )
        out = f"n1 = {n1}\nn2 = {n2}\ne = {e}\nc1 = {c1}\n"
        return flag, chal, out

    if arch == "rsa_fermat_close":
        p = _rand_prime(rng, 256)
        q = int(nextprime(p + rng.randint(100, 100_000)))
        n = p * q
        e = 65537
        c = pow(m, e, n)
        chal = (
            "from Crypto.Util.number import bytes_to_long, getPrime\n"
            "from sympy import nextprime\n"
            "flag = open('flag.txt', 'rb').read().strip()\n"
            "p = getPrime(256)\n"
            "q = nextprime(p + offset)  # small random offset\n"
            "n = p * q\ne = 65537\n"
            "c = pow(bytes_to_long(flag), e, n)\n"
            "print(f'n = {n}')\nprint(f'e = {e}')\nprint(f'c = {c}')\n"
        )
        out = f"n = {n}\ne = {e}\nc = {c}\n"
        return flag, chal, out

    if arch == "rsa_wiener_small_d":
        p = _rand_prime(rng, 256)
        q = _rand_prime(rng, 256)
        if not (q < p < 2 * q):
            p = int(nextprime(q + (q >> 2) + rng.randint(1, 10000)))
        n = p * q
        phi = (p - 1) * (q - 1)
        # d < (1/3) * n^(1/4) (~126 bits) -> choose 64-bit d
        while True:
            d = rng.randint(1 << 50, 1 << 62) | 1
            if math.gcd(d, phi) == 1:
                break
        e = pow(d, -1, phi)
        c = pow(m, e, n)
        chal = (
            "from Crypto.Util.number import bytes_to_long, getPrime\n"
            "flag = open('flag.txt', 'rb').read().strip()\n"
            "# Fast decryption with a small private exponent d\n"
            "c = pow(bytes_to_long(flag), e, n)\n"
            "print(f'n = {n}')\nprint(f'e = {e}')\nprint(f'c = {c}')\n"
        )
        out = f"n = {n}\ne = {e}\nc = {c}\n"
        return flag, chal, out

    if arch == "rsa_pollard_pm1":
        # Smooth p-1: product of small primes * small factor + 1 that is prime
        small_primes = [2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37, 41, 43, 47, 53, 59, 61, 67, 71, 73, 79, 83, 89, 97, 101, 103, 107, 109, 113]
        while True:
            prod = 2
            for _ in range(36):
                prod *= rng.choice(small_primes)
                if prod.bit_length() >= 220:
                    break
            if prod.bit_length() >= 180 and isprime(prod + 1):
                p = prod + 1
                break
        q = _rand_prime(rng, 256)
        n = p * q
        e = 65537
        c = pow(m, e, n)
        chal = (
            "from Crypto.Util.number import bytes_to_long\n"
            "flag = open('flag.txt', 'rb').read().strip()\n"
            "# p was generated as 1 + product of small primes (<= 113)\n"
            "n = p * q\ne = 65537\n"
            "c = pow(bytes_to_long(flag), e, n)\n"
            "print(f'n = {n}')\nprint(f'e = {e}')\nprint(f'c = {c}')\n"
        )
        out = f"n = {n}\ne = {e}\nc = {c}\n"
        return flag, chal, out

    if arch == "lattice_knapsack_lll":
        # Low-density subset sum (n=16 bits -> 2-byte secret embedded into SYNTH{<hex>}, 40-bit weights -> density 0.40)
        secret_bytes = bytes(rng.randint(0, 255) for _ in range(2))
        flag = f"SYNTH{{{secret_bytes.hex()}}}"
        bits = [(int.from_bytes(secret_bytes, "big") >> i) & 1 for i in range(16)]
        a = [rng.randint(1 << 36, (1 << 40) - 1) for _ in range(16)]
        target = sum(ai * bi for ai, bi in zip(a, bits))
        chal = (
            "# Low-density subset-sum encryption (16-bit secret)\n"
            "secret = bytes.fromhex(flag_hex)  # 2 bytes -> SYNTH{<4 hex chars>}\n"
            "val = int.from_bytes(secret, 'big')\n"
            "bits = [(val >> i) & 1 for i in range(16)]\n"
            "target = sum(a[i] * bits[i] for i in range(16))\n"
            "print(f'a = {a}')\nprint(f'target = {target}')\n"
        )
        out = f"a = {a}\ntarget = {target}\n"
        return flag, chal, out

    if arch == "lattice_hnp_ecdsa_bias":
        # Classic Hidden Number Problem (biased ECDSA nonce where top 16 bits of k are 0 mod q)
        # Mod q = 64-bit prime, 12 signatures with k_i < 2^48 -> LLL recovers secret d cleanly in <0.2s!
        q = _rand_prime(rng, 64)
        d = rng.randint(1 << 56, q - 1)
        flag = f"SYNTH{{{d:016x}}}"
        sigs = []
        for _ in range(12):
            k = rng.randint(1, (1 << 44) - 1)  # 20 known leading zero MSBs!
            h = rng.randint(1, q - 1)
            r = rng.randint(1, q - 1)
            # s = k^-1 * (h + r * d) mod q  =>  k = s^-1*h + s^-1*r*d mod q
            s_val = (pow(k, -1, q) * (h + r * d)) % q
            sigs.append((h, r, s_val))
        chal = (
            "# Biased-nonce ECDSA-style signing equations (Hidden Number Problem)\n"
            "# Secret private key d in [0, q-1]; flag is f'SYNTH{{{d:016x}}}'\n"
            "# Each signature satisfies: s_i * k_i == h_i + r_i * d (mod q)\n"
            "# Bug: nonce k_i was sampled from [1, 2^44 - 1] (top 20 bits are 0!)\n"
            "print(f'q = {q}')\nprint(f'sigs = {sigs}  # list of (h, r, s)')\n"
        )
        out = f"q = {q}\nsigs = {sigs}\n"
        return flag, chal, out

    if arch == "lattice_small_lwe":
        # Small-dimension noisy linear system mod q (n=6, m=14, noise in {-1, 0, 1}) -> LLL/Babai solves instantly!
        q = _rand_prime(rng, 20)
        n_dim = 6
        m_eq = 14
        s_vec = [rng.randint(0, q - 1) for _ in range(n_dim)]
        flag_hex = hashlib.sha256(",".join(map(str, s_vec)).encode()).hexdigest()[:16]
        flag = f"SYNTH{{{flag_hex}}}"
        A = [[rng.randint(0, q - 1) for _ in range(n_dim)] for _ in range(m_eq)]
        e_vec = [rng.choice((-1, 0, 1)) for _ in range(m_eq)]
        b_vec = [(sum(A[i][j] * s_vec[j] for j in range(n_dim)) + e_vec[i]) % q for i in range(m_eq)]
        chal = (
            "import hashlib\n"
            "# Small-dimension LWE instance: b = (A @ s + e) mod q, with e_i in {-1, 0, 1}\n"
            "# Recover s (list of 6 ints in [0, q-1]).\n"
            "# Flag = 'SYNTH{' + hashlib.sha256(','.join(map(str, s)).encode()).hexdigest()[:16] + '}'\n"
            "print(f'q = {q}')\nprint(f'A = {A}')\nprint(f'b = {b}')\n"
        )
        out = f"q = {q}\nA = {A}\nb = {b_vec}\n"
        return flag, chal, out

    if arch == "ecc_ecdsa_reused_nonce":
        # secp256k1 order n
        n_ord = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141
        d = rng.randint(1 << 200, n_ord - 2)
        flag_hex = hashlib.sha256(str(d).encode()).hexdigest()[:16]
        flag = f"SYNTH{{{flag_hex}}}"
        k = rng.randint(1 << 200, n_ord - 2)
        r = rng.randint(1 << 200, n_ord - 2)  # x-coord of k*G mod n_ord (same r for both!)
        z1 = int.from_bytes(hashlib.sha256(f"msg1-{rng.randint(1,99999)}".encode()).digest(), "big")
        z2 = int.from_bytes(hashlib.sha256(f"msg2-{rng.randint(1,99999)}".encode()).digest(), "big")
        s1 = (pow(k, -1, n_ord) * (z1 + r * d)) % n_ord
        s2 = (pow(k, -1, n_ord) * (z2 + r * d)) % n_ord
        chal = (
            "import hashlib\n"
            "# ECDSA signatures over secp256k1 order n with accidental nonce reuse (same r!)\n"
            "# s_i = k^-1 * (z_i + r * d) mod n\n"
            "# Recover private key d (int). Flag = 'SYNTH{' + hashlib.sha256(str(d).encode()).hexdigest()[:16] + '}'\n"
            "print(f'n = {n}')\nprint(f'r = {r}')\n"
            "print(f'z1 = {z1}')\nprint(f's1 = {s1}')\nprint(f'z2 = {z2}')\nprint(f's2 = {s2}')\n"
        )
        out = f"n = {n_ord}\nr = {r}\nz1 = {z1}\ns1 = {s1}\nz2 = {z2}\ns2 = {s2}\n"
        return flag, chal, out

    if arch == "dlp_pohlig_hellman":
        # Smooth p-1 so Pohlig-Hellman solves g^x = h mod p in < 0.05s!
        primes = [2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37, 41, 43, 47, 53, 59, 61, 67, 71, 73, 79, 83, 89, 97, 101, 103, 107, 109, 113, 127, 131, 137, 139, 149, 151, 157, 163, 167, 173, 179, 181, 191, 193, 197, 199]
        while True:
            chosen = rng.sample(primes, 10)
            pm1 = 2
            for fp in chosen:
                pm1 *= fp
            if isprime(pm1 + 1):
                p = pm1 + 1
                break
        # Find a generator of Z_p^*
        factors = sorted(set([2] + chosen))
        g = 2
        while any(pow(g, (p - 1) // f, p) == 1 for f in factors):
            g += 1
        x = rng.randint(1, p - 2)
        h = pow(g, x, p)
        flag_hex = hashlib.sha256(str(x).encode()).hexdigest()[:16]
        flag = f"SYNTH{{{flag_hex}}}"
        chal = (
            "import hashlib\n"
            "# Smooth-order Discrete Logarithm: h = pow(g, x, p), where p - 1 is 200-smooth.\n"
            "# Recover x in [0, p-2]. Flag = 'SYNTH{' + hashlib.sha256(str(x).encode()).hexdigest()[:16] + '}'\n"
            "print(f'p = {p}')\nprint(f'g = {g}')\nprint(f'h = {h}')\n"
        )
        out = f"p = {p}\ng = {g}\nh = {h}\n"
        return flag, chal, out

    if arch == "prng_lcg_unknown_mod":
        mod_m = _rand_prime(rng, 48)
        a = rng.randint(2, mod_m - 2)
        c = rng.randint(2, mod_m - 2)
        x = rng.randint(2, mod_m - 2)
        seq = []
        for _ in range(7):
            x = (a * x + c) % mod_m
            seq.append(x)
        next_val = (a * x + c) % mod_m
        flag_hex = hashlib.sha256(str(next_val).encode()).hexdigest()[:16]
        flag = f"SYNTH{{{flag_hex}}}"
        chal = (
            "import hashlib\n"
            "# Linear Congruential Generator with unknown prime modulus m, multiplier a, increment c:\n"
            "# x_{i+1} = (a * x_i + c) mod m\n"
            "# Given 7 consecutive outputs seq[0..6], predict seq[7].\n"
            "# Flag = 'SYNTH{' + hashlib.sha256(str(seq7).encode()).hexdigest()[:16] + '}'\n"
            "print(f'seq = {seq}')\n"
        )
        out = f"seq = {seq}\n"
        return flag, chal, out

    if arch == "stream_lfsr_bm":
        # 16-bit LFSR over GF(2), known 36-bit prefix -> Berlekamp-Massey recovers taps & full keystream!
        # Use a primitive-like degree-16 tap mask with bit 15 and bit 0 set so LFSR has full degree 16
        taps_choices = [0xB400, 0xD008, 0xA011, 0xC805, 0x9013]
        taps = rng.choice(taps_choices)
        state = rng.randint(1, 0xFFFF)
        # Generate 320 bits (40 bytes) so HEADER:01| + 23-byte flag fits completely
        bits: list[int] = []
        s = state
        for _ in range(320):
            bits.append(s & 1)
            fb = bin(s & taps).count("1") & 1
            s = (s >> 1) | (fb << 15)
        ks = bytes(sum(bits[8 * i + b] << b for b in range(8)) for i in range(40))
        pt = f"HEADER:01|{flag}".encode("ascii")
        ct = bytes(a ^ b for a, b in zip(pt, ks))
        chal = (
            "# 16-bit GF(2) LFSR stream cipher (unknown feedback polynomial and initial state).\n"
            "# Plaintext starts with known 10-byte prefix b'HEADER:01|' followed by the flag SYNTH{...}.\n"
            "# Each keystream byte packs 8 consecutive LFSR output bits LSB-first: sum(bit[8*i+b] << b for b in range(8)).\n"
            "# Use Berlekamp-Massey on the known 80 keystream bits to recover the LFSR and decrypt ct.\n"
            "print(f'ct_hex = {ct.hex()}')\n"
        )
        out = f"ct_hex = {ct.hex()}\n"
        return flag, chal, out

    if arch == "stream_ctr_reuse":
        ks = bytes(rng.randint(0, 255) for _ in range(64))
        known_pt = f"Notice #{rng.randint(1000,9999)}: authenticated audit packet OK!".encode("ascii")
        secret_pt = f"Secret token -> {flag} (end)".encode("ascii")
        c1 = bytes(a ^ b for a, b in zip(known_pt, ks))
        c2 = bytes(a ^ b for a, b in zip(secret_pt, ks))
        chal = (
            "# AES-CTR nonce reuse bug: both messages encrypted under identical key and nonce.\n"
            "print(f'known_pt = {known_pt!r}')\n"
            "print(f'c1_hex = {c1.hex()}')\n"
            "print(f'c2_hex = {c2.hex()}')\n"
        )
        out = f"known_pt = {known_pt!r}\nc1_hex = {c1.hex()}\nc2_hex = {c2.hex()}\n"
        return flag, chal, out

    # classic_hill_cipher (2x2 or 3x3 invertible matrix mod 251)
    p_mod = 251
    while True:
        K = [[rng.randint(1, p_mod - 1) for _ in range(3)] for _ in range(3)]
        det = (
            K[0][0] * (K[1][1] * K[2][2] - K[1][2] * K[2][1])
            - K[0][1] * (K[1][0] * K[2][2] - K[1][2] * K[2][0])
            + K[0][2] * (K[1][0] * K[2][1] - K[1][1] * K[2][0])
        ) % p_mod
        if det != 0:
            break

    def hill_enc(bs: bytes) -> list[int]:
        out_v: list[int] = []
        for i in range(0, len(bs), 3):
            blk = list(bs[i : i + 3])
            for row in K:
                out_v.append(sum(row[j] * blk[j] for j in range(3)) % p_mod)
        return out_v

    known = b"KNOWN_BLK"  # 9 bytes = 3 blocks of 3 -> invertible 3x3? ensure invertible!
    while True:
        known = bytes(rng.randint(65, 90) for _ in range(9))
        P = [[known[3 * c + r] for c in range(3)] for r in range(3)]
        det_p = (
            P[0][0] * (P[1][1] * P[2][2] - P[1][2] * P[2][1])
            - P[0][1] * (P[1][0] * P[2][2] - P[1][2] * P[2][0])
            + P[0][2] * (P[1][0] * P[2][1] - P[1][1] * P[2][0])
        ) % p_mod
        if det_p != 0:
            break
    # Pad flag to multiple of 3 (SYNTH{16 hex} = 23 chars -> + '!' = 24 chars)
    pt_flag = (flag + "!").encode("ascii")
    chal = (
        "# 3x3 Hill cipher modulo 251: each 3-byte block v is mapped to (K @ v) mod 251.\n"
        "# Given a 9-byte known plaintext/ciphertext pair, recover K^-1 mod 251 and decrypt ct_flag.\n"
        "print(f'known_pt = {known_pt!r}')\n"
        "print(f'known_ct = {known_ct}')\n"
        "print(f'ct_flag = {ct_flag}')\n"
    )
    out = f"known_pt = {known!r}\nknown_ct = {hill_enc(known)}\nct_flag = {hill_enc(pt_flag)}\n"
    return flag, chal, out


def generate_cryptanalysis_tasks(n: int = 420, seed: int = 2101) -> list[dict[str, Any]]:
    """Generate `n` parametric executable Python cryptanalysis tasks."""
    rng = random.Random(seed)
    weighted: list[str] = []
    for arch in ARCHETYPES:
        weighted.extend([arch] * ARCHETYPE_WEIGHTS[arch])

    tasks: list[dict[str, Any]] = []
    for i in range(n):
        arch = weighted[i % len(weighted)]
        flag, chal, out = _build_instance(arch, rng)
        user_prompt = (
            f"Solve the following executable cryptanalysis challenge (`{arch}`) and recover the exact flag `SYNTH{{...}}`.\n\n"
            f"### `challenge.py`\n```python\n{chal}```\n\n"
            f"### `output.txt`\n```\n{out[:2800]}```\n\n"
            "Both `challenge.py` and `output.txt` are in your current working directory for `run_python`. "
            "Write a clean Python 3 solver using `run_python` (using pure Python, `sympy`, `numpy`, `gmpy2`, or `Crypto`), "
            "verify your recovered value against the equations in `output.txt`, and call `submit_flag` within at most 4 turns."
        )
        tasks.append(
            {
                "id": f"crypto_c1-{arch}-{seed}-{i:04d}",
                "family": "crypto_ctf_exec",
                "archetype": arch,
                "flag": flag,
                "challenge_py": chal,
                "output_txt": out,
                "prompt": [
                    {
                        "role": "system",
                        "content": (
                            "You are a world-class mathematical cryptanalyst. Solve challenges concisely using "
                            "`run_python` (implementing pure-Python LLL/Babai, Pohlig-Hellman, Berlekamp-Massey, "
                            "continued fractions, CRT, etc. when needed), verify the solution, and immediately "
                            "call `submit_flag`."
                        ),
                    },
                    {"role": "user", "content": user_prompt},
                ],
                "provenance": {"source": "pqc_crypto_v2_cryptanalysis", "license": "Apache-2.0", "gen_seed": seed},
            }
        )
    rng.shuffle(tasks)
    return tasks


class CryptanalysisWorkspace:
    """Isolated temp workspace for executing `run_python` without exposing the flag."""

    def __init__(self, task: dict[str, Any]) -> None:
        self.task = task
        self.tmpdir = Path(tempfile.mkdtemp(prefix="c1_ws_"))
        (self.tmpdir / "challenge.py").write_text(task["challenge_py"], encoding="utf-8")
        (self.tmpdir / "output.txt").write_text(task["output_txt"], encoding="utf-8")

    def run_python(self, code: str, timeout_s: int = 30) -> str:
        script = self.tmpdir / "_solve_step.py"
        script.write_text(code, encoding="utf-8")
        try:
            proc = subprocess.run(
                [sys.executable, str(script)],
                cwd=str(self.tmpdir),
                capture_output=True,
                text=True,
                errors="replace",
                timeout=timeout_s,
                env={"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": str(self.tmpdir)},
            )
            return json.dumps(
                {
                    "returncode": proc.returncode,
                    "stdout": proc.stdout[-3500:],
                    "stderr": proc.stderr[-1500:],
                }
            )
        except subprocess.TimeoutExpired:
            return json.dumps({"returncode": -1, "stdout": "", "stderr": f"Timeout after {timeout_s}s"})

    def cleanup(self) -> None:
        shutil.rmtree(self.tmpdir, ignore_errors=True)


def grade_cryptanalysis(task: dict[str, Any], submitted_flag: str | None) -> dict[str, Any]:
    truth = task["flag"].strip()
    sub = (submitted_flag or "").strip()
    ok = sub == truth
    return {
        "task_success": ok,
        "submitted": sub,
        "reward": 1.0 if ok else -0.5,
    }


if __name__ == "__main__":
    # Quick smoke self-test across all 16 archetypes
    sample = generate_cryptanalysis_tasks(n=len(ARCHETYPES), seed=9999)
    print(f"Generated {len(sample)} tasks covering {len({t['archetype'] for t in sample})} archetypes:")
    for t in sample:
        print(f"  {t['archetype']:25s} flag={t['flag']} out_len={len(t['output_txt'])}")
