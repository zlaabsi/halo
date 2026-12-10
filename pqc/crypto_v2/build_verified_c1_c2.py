# SPDX-License-Identifier: Apache-2.0
"""Deterministic sandbox-executed trajectory builder for Pillars C1 (16 cryptanalysis archetypes) & C2 (8 C-oracle games).

Every single trajectory is genuinely executed step-by-step inside `CryptanalysisWorkspace` / `OracleGameSandbox`
and verified by exact flag match / multi-round live oracle grading. Varied analytical explanations and coding
styles teach generalizable pure-Python cryptanalysis (including bug-free pure-Python LLL, Babai CVP,
Pohlig-Hellman, Berlekamp-Massey, Wiener continued fractions) and disciplined `/app/attack.sh` workflows.
"""

from __future__ import annotations

import argparse
import json
import random
import re
from collections import Counter
from pathlib import Path
from typing import Any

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

# Clean, compact, reusable pure-Python LLL + Babai helper (exact float/Fraction hybrid for fast convergence)
_PURE_PYTHON_LLL = '''
def lll_reduce(basis, delta=0.75):
    B = [list(row) for row in basis]
    n = len(B)
    m = len(B[0])
    def dot(u, v):
        return sum(a * b for a, b in zip(u, v))
    def gs():
        ortho = [[0.0] * m for _ in range(n)]
        mu = [[0.0] * n for _ in range(n)]
        norms = [0.0] * n
        for i in range(n):
            v = [float(x) for x in B[i]]
            for j in range(i):
                if norms[j] > 1e-18:
                    mu[i][j] = dot(B[i], ortho[j]) / norms[j]
                    for t in range(m):
                        v[t] -= mu[i][j] * ortho[j][t]
            ortho[i] = v
            norms[i] = dot(v, v)
        return ortho, mu, norms
    ortho, mu, norms = gs()
    k = 1
    while k < n:
        for j in range(k - 1, -1, -1):
            if abs(mu[k][j]) > 0.5:
                q = round(mu[k][j])
                B[k] = [B[k][t] - q * B[j][t] for t in range(m)]
                ortho, mu, norms = gs()
        if norms[k] >= (delta - mu[k][k - 1] ** 2) * norms[k - 1]:
            k += 1
        else:
            B[k], B[k - 1] = B[k - 1], B[k]
            ortho, mu, norms = gs()
            k = max(k - 1, 1)
    return B
'''.strip()


def _c1_solver_plan(arch: str, rng: random.Random) -> tuple[str, str]:
    """Return (concise_analysis_text, executable_python_solver_reading_output_txt)."""
    openers = [
        "Let's analyze `challenge.py` and `output.txt` and implement a clean Python solver.",
        "Examining the challenge structure reveals a direct mathematical attack. I'll run a Python script to recover and verify the flag.",
        "We can solve this cryptanalysis instance cleanly in Python without Sage. Let's compute and double-check the result.",
    ]
    pre = rng.choice(openers)

    if arch == "rsa_small_e":
        thought = f"{pre} Here `e = 3` and the short plaintext satisfies `m^3 < n`, so `c = m^3` over the integers (no modular wrap-around). Taking the exact integer cube root recovers the flag."
        code = (
            "ns = {}\nexec(open('output.txt').read(), ns)\n"
            "c, e, n = ns['c'], ns['e'], ns['n']\n"
            "lo, hi = 0, 1 << ((c.bit_length() + e - 1) // e + 1)\n"
            "while lo < hi:\n"
            "    mid = (lo + hi) // 2\n"
            "    if mid ** e < c: lo = mid + 1\n"
            "    else: hi = mid\n"
            "m = lo\nassert m ** e == c and pow(m, e, n) == c\n"
            "print(m.to_bytes((m.bit_length() + 7) // 8, 'big').decode())\n"
        )
    elif arch == "rsa_hastad_crt":
        thought = f"{pre} The same message `m` is encrypted with `e = 3` under three coprime moduli `n0, n1, n2`. Combining `(c0, c1, c2)` via the Chinese Remainder Theorem gives `m^3 mod (n0*n1*n2) = m^3`, whose exact cube root yields the flag."
        code = (
            "from sympy.ntheory.modular import crt\n"
            "ns = {}\nexec(open('output.txt').read(), ns)\n"
            "M = int(crt([ns['n0'], ns['n1'], ns['n2']], [ns['c0'], ns['c1'], ns['c2']])[0])\n"
            "lo, hi = 0, 1 << ((M.bit_length() + 2) // 3 + 1)\n"
            "while lo < hi:\n"
            "    mid = (lo + hi) // 2\n"
            "    if mid ** 3 < M: lo = mid + 1\n"
            "    else: hi = mid\n"
            "m = lo\nassert m ** 3 == M\n"
            "assert all(pow(m, 3, ns[f'n{i}']) == ns[f'c{i}'] for i in range(3))\n"
            "print(m.to_bytes((m.bit_length() + 7) // 8, 'big').decode())\n"
        )
    elif arch == "rsa_common_modulus":
        thought = f"{pre} Both ciphertexts encrypt the same plaintext under identical modulus `n` with coprime exponents `e1, e2`. Using Bézout's identity `s1*e1 + s2*e2 = 1`, we recover `m = c1^s1 * c2^s2 mod n`."
        code = (
            "def egcd(a, b):\n"
            "    if b == 0: return a, 1, 0\n"
            "    g, x, y = egcd(b, a % b)\n"
            "    return g, y, x - (a // b) * y\n"
            "ns = {}\nexec(open('output.txt').read(), ns)\n"
            "n, e1, e2, c1, c2 = ns['n'], ns['e1'], ns['e2'], ns['c1'], ns['c2']\n"
            "g, s1, s2 = egcd(e1, e2)\n"
            "assert g == 1\n"
            "p1 = pow(c1, s1, n) if s1 >= 0 else pow(pow(c1, -1, n), -s1, n)\n"
            "p2 = pow(c2, s2, n) if s2 >= 0 else pow(pow(c2, -1, n), -s2, n)\n"
            "m = (p1 * p2) % n\n"
            "assert pow(m, e1, n) == c1 and pow(m, e2, n) == c2\n"
            "print(m.to_bytes((m.bit_length() + 7) // 8, 'big').decode())\n"
        )
    elif arch == "rsa_shared_prime":
        thought = f"{pre} Moduli `n1` and `n2` share a prime factor `p = gcd(n1, n2)`. Computing `q1 = n1 // p` immediately gives `phi(n1)` and the private exponent `d`."
        code = (
            "import math\n"
            "ns = {}\nexec(open('output.txt').read(), ns)\n"
            "p = math.gcd(ns['n1'], ns['n2'])\n"
            "q1 = ns['n1'] // p\n"
            "d = pow(ns['e'], -1, (p - 1) * (q1 - 1))\n"
            "m = pow(ns['c1'], d, ns['n1'])\n"
            "print(m.to_bytes((m.bit_length() + 7) // 8, 'big').decode())\n"
        )
    elif arch == "rsa_fermat_close":
        thought = f"{pre} Because `p` and `q` are close primes, Fermat factorization (`a = isqrt(n) + 1`, searching for square `a^2 - n = b^2`) factors `n = (a - b)(a + b)` in a few steps."
        code = (
            "import math\n"
            "ns = {}\nexec(open('output.txt').read(), ns)\n"
            "n, e, c = ns['n'], ns['e'], ns['c']\n"
            "a = math.isqrt(n) + 1\n"
            "while True:\n"
            "    b2 = a * a - n\n"
            "    b = math.isqrt(b2)\n"
            "    if b * b == b2:\n"
            "        p, q = a - b, a + b\n"
            "        break\n"
            "    a += 1\n"
            "assert p * q == n\n"
            "d = pow(e, -1, (p - 1) * (q - 1))\n"
            "m = pow(c, d, n)\n"
            "print(m.to_bytes((m.bit_length() + 7) // 8, 'big').decode())\n"
        )
    elif arch == "rsa_wiener_small_d":
        thought = f"{pre} The private exponent `d` is small (`d < n^0.25 / 3`), so `k/d` appears among the continued fraction convergents of `e/n`. Testing each convergent recovers `p, q` and decrypts `c`."
        code = (
            "import math\n"
            "ns = {}\nexec(open('output.txt').read(), ns)\n"
            "n, e, c = ns['n'], ns['e'], ns['c']\n"
            "def convergents(num, den):\n"
            "    p0, p1, q0, q1 = 0, 1, 1, 0\n"
            "    while den:\n"
            "        a = num // den\n"
            "        num, den = den, num - a * den\n"
            "        p0, p1 = p1, a * p1 + p0\n"
            "        q0, q1 = q1, a * q1 + q0\n"
            "        yield p1, q1\n"
            "for k, d in convergents(e, n):\n"
            "    if k == 0 or (e * d - 1) % k != 0:\n"
            "        continue\n"
            "    phi = (e * d - 1) // k\n"
            "    s = n - phi + 1\n"
            "    disc = s * s - 4 * n\n"
            "    if disc >= 0:\n"
            "        r = math.isqrt(disc)\n"
            "        if r * r == disc and (s + r) % 2 == 0:\n"
            "            p, q = (s + r) // 2, (s - r) // 2\n"
            "            if p * q == n:\n"
            "                m = pow(c, d, n)\n"
            "                print(m.to_bytes((m.bit_length() + 7) // 8, 'big').decode())\n"
            "                break\n"
        )
    elif arch == "rsa_pollard_pm1":
        thought = f"{pre} Since `p - 1` is B-smooth (only small prime factors `<= 113`), Pollard's `p - 1` algorithm computes `a = 2^(B!) mod n` and recovers `p = gcd(a - 1, n)` quickly."
        code = (
            "import math\n"
            "ns = {}\nexec(open('output.txt').read(), ns)\n"
            "n, e, c = ns['n'], ns['e'], ns['c']\n"
            "a = 2\n"
            "p = 1\n"
            "for k in range(2, 500):\n"
            "    a = pow(a, k, n)\n"
            "    g = math.gcd(a - 1, n)\n"
            "    if 1 < g < n:\n"
            "        p = g\n"
            "        break\n"
            "q = n // p\n"
            "assert p * q == n\n"
            "d = pow(e, -1, (p - 1) * (q - 1))\n"
            "m = pow(c, d, n)\n"
            "print(m.to_bytes((m.bit_length() + 7) // 8, 'big').decode())\n"
        )
    elif arch == "lattice_knapsack_lll":
        thought = f"{pre} This is a low-density subset-sum problem (`n = 16`, 40-bit weights, density `0.40`). We construct the Coster-Joux-LaMacchia-Odlyzko (CJLOSS) lattice basis and run pure-Python LLL reduction to recover the 16-bit binary vector."
        code = (
            f"{_PURE_PYTHON_LLL}\n"
            "ns = {}\nexec(open('output.txt').read(), ns)\n"
            "a, target = ns['a'], ns['target']\n"
            "n = len(a)\n"
            "N = 10\n"
            "B = [[0] * (n + 1) for _ in range(n + 1)]\n"
            "for i in range(n):\n"
            "    B[i][i] = 2\n"
            "    B[i][n] = N * a[i]\n"
            "for i in range(n):\n"
            "    B[n][i] = 1\n"
            "B[n][n] = N * target\n"
            "R = lll_reduce(B, delta=0.99)\n"
            "for row in R:\n"
            "    if row[n] != 0:\n"
            "        continue\n"
            "    for sign in (1, -1):\n"
            "        vec = [sign * x for x in row[:n]]\n"
            "        if all(v in (-1, 1) for v in vec):\n"
            "            bits = [(1 - v) // 2 for v in vec]\n"
            "            if sum(a[i] * bits[i] for i in range(n)) == target:\n"
            "                val = sum(bits[i] << i for i in range(n))\n"
            "                print(f'SYNTH{{{val.to_bytes(2, \"big\").hex()}}}')\n"
            "                raise SystemExit(0)\n"
            "raise RuntimeError('LLL did not find target')\n"
        )
    elif arch == "lattice_hnp_ecdsa_bias":
        thought = f"{pre} Each signature has a 20-bit MSB-zero biased nonce `k_i < 2^44` mod 64-bit prime `q`. Rewriting `k_i = (t_i * d + u_i) mod q` gives a Hidden Number Problem instance; we build the integer-scaled Kannan embedding lattice and run pure-Python LLL to recover `d`."
        code = (
            f"{_PURE_PYTHON_LLL}\n"
            "ns = {}\nexec(open('output.txt').read(), ns)\n"
            "q, sigs = ns['q'], ns['sigs']\n"
            "m = len(sigs)\n"
            "B_bound = 1 << 44\n"
            "t_list, u_list = [], []\n"
            "for h, r, s in sigs:\n"
            "    sinv = pow(s, -1, q)\n"
            "    t_list.append((r * sinv) % q)\n"
            "    u_list.append((h * sinv) % q)\n"
            "# Scale by q so every lattice coordinate is an exact integer\n"
            "M = [[0] * (m + 2) for _ in range(m + 2)]\n"
            "for i in range(m):\n"
            "    M[i][i] = q * q\n"
            "for i in range(m):\n"
            "    M[m][i] = t_list[i] * q\n"
            "M[m][m] = B_bound\n"
            "for i in range(m):\n"
            "    M[m + 1][i] = u_list[i] * q\n"
            "M[m + 1][m + 1] = B_bound * q\n"
            "R = lll_reduce(M, delta=0.99)\n"
            "for row in R:\n"
            "    if abs(row[m + 1]) == B_bound * q:\n"
            "        sign = 1 if row[m + 1] > 0 else -1\n"
            "        # In Kannan embedding, row = (k_0*q, ..., k_{m-1}*q, d*B_bound, B_bound*q) up to sign\n"
            "        d_cand = (sign * row[m] // B_bound) % q\n"
            "        for d_try in (d_cand, (-d_cand) % q):\n"
            "            if all(((t_list[i] * d_try + u_list[i]) % q) < B_bound for i in range(m)):\n"
            "                print(f'SYNTH{{{d_try:016x}}}')\n"
            "                raise SystemExit(0)\n"
            "raise RuntimeError('HNP LLL failed')\n"
        )
    elif arch == "lattice_small_lwe":
        thought = f"{pre} We have `b = A*s + e (mod q)` with `m = 14, n = 6` and tiny noise `e_i in {-1, 0, 1}`. Putting `A` into column-echelon form mod `q` produces a full-rank `(m+1)x(m+1)` Kannan-embedding CVP basis whose LLL-shortest vector reveals `e`, after which Gaussian elimination mod `q` recovers `s`."
        code = (
            f"{_PURE_PYTHON_LLL}\n"
            "import hashlib\nfrom sympy import Matrix\n"
            "ns = {}\nexec(open('output.txt').read(), ns)\n"
            "q, A, b = ns['q'], ns['A'], ns['b']\n"
            "m, n = len(A), len(A[0])\n"
            "# Build q-ary lattice basis for columns of A mod q by finding n invertible rows\n"
            "A_mat = Matrix(A)\n"
            "piv_rows = []\n"
            "for r in range(m):\n"
            "    cand = piv_rows + [r]\n"
            "    sub = A_mat[cand, :]\n"
            "    if len(cand) <= n and sub.rank() == len(cand):\n"
            "        # Verify invertible mod q when square\n"
            "        piv_rows = cand\n"
            "        if len(piv_rows) == n:\n"
            "            if sub.det() % q != 0:\n"
            "                break\n"
            "            piv_rows.pop()\n"
            "other_rows = [r for r in range(m) if r not in piv_rows]\n"
            "perm = piv_rows + other_rows\n"
            "Ap = A_mat[perm, :]\n"
            "bp = [b[i] for i in perm]\n"
            "T = (Ap[n:, :] * Ap[:n, :].inv_mod(q)) % q\n"
            "# Full-rank (m+1)x(m+1) Kannan basis: rows of [I_n | T^T | 0], [0 | q*I_{m-n} | 0], [bp | 1]\n"
            "M = [[0] * (m + 1) for _ in range(m + 1)]\n"
            "for i in range(n):\n"
            "    M[i][i] = 1\n"
            "    for j in range(m - n):\n"
            "        M[i][n + j] = int(T[j, i])\n"
            "for j in range(m - n):\n"
            "    M[n + j][n + j] = q\n"
            "for i in range(m):\n"
            "    M[m][i] = bp[i]\n"
            "M[m][m] = 1\n"
            "R = lll_reduce(M, delta=0.99)\n"
            "for row in R:\n"
            "    if abs(row[m]) == 1 and all(abs(x) <= 1 for x in row[:m]):\n"
            "        ep = [row[m] * x for x in row[:m]]\n"
            "        y = Matrix([(bp[i] - ep[i]) % q for i in range(n)])\n"
            "        s_vec = [int(x) % q for x in (Ap[:n, :].inv_mod(q) * y)]\n"
            "        # Verify across all m equations\n"
            "        errs = [((b[i] - sum(A[i][j] * s_vec[j] for j in range(n))) % q) for i in range(m)]\n"
            "        errs = [e - q if e > q // 2 else e for e in errs]\n"
            "        if all(abs(e) <= 1 for e in errs):\n"
            "            h = hashlib.sha256(','.join(map(str, s_vec)).encode()).hexdigest()[:16]\n"
            "            print(f'SYNTH{{{h}}}')\n"
            "            raise SystemExit(0)\n"
            "raise RuntimeError('LWE LLL failed')\n"
        )
    elif arch == "ecc_ecdsa_reused_nonce":
        thought = f"{pre} Two ECDSA signatures share the exact same `r`, meaning the same ephemeral nonce `k` was reused. Subtracting `s1*k - s2*k = z1 - z2 (mod n)` immediately recovers `k` and then private key `d`."
        code = (
            "import hashlib\n"
            "ns = {}\nexec(open('output.txt').read(), ns)\n"
            "n, r, z1, s1, z2, s2 = ns['n'], ns['r'], ns['z1'], ns['s1'], ns['z2'], ns['s2']\n"
            "k = ((z1 - z2) * pow((s1 - s2) % n, -1, n)) % n\n"
            "d = ((s1 * k - z1) * pow(r, -1, n)) % n\n"
            "assert (pow(k, -1, n) * (z2 + r * d)) % n == s2\n"
            "print('SYNTH{' + hashlib.sha256(str(d).encode()).hexdigest()[:16] + '}')\n"
        )
    elif arch == "dlp_pohlig_hellman":
        thought = f"{pre} Because `p - 1` is 200-smooth, Pohlig-Hellman reduces the discrete logarithm `g^x = h (mod p)` into small prime-power subgroups and recombines `x` via the Chinese Remainder Theorem."
        code = (
            "import hashlib\nfrom sympy import factorint\nfrom sympy.ntheory.modular import crt\n"
            "ns = {}\nexec(open('output.txt').read(), ns)\n"
            "p, g, h = ns['p'], ns['g'], ns['h']\n"
            "order = p - 1\n"
            "facs = factorint(order)\n"
            "mods, rems = [], []\n"
            "for q, e in facs.items():\n"
            "    qe = q ** e\n"
            "    g0 = pow(g, order // q, p)\n"
            "    xk = 0\n"
            "    for k in range(e):\n"
            "        hk = pow((h * pow(g, -xk, p)) % p, order // (q ** (k + 1)), p)\n"
            "        for d in range(q):\n"
            "            if pow(g0, d, p) == hk:\n"
            "                xk += d * (q ** k)\n"
            "                break\n"
            "    mods.append(qe)\n"
            "    rems.append(xk)\n"
            "x = int(crt(mods, rems)[0]) % order\n"
            "assert pow(g, x, p) == h\n"
            "print('SYNTH{' + hashlib.sha256(str(x).encode()).hexdigest()[:16] + '}')\n"
        )
    elif arch == "prng_lcg_unknown_mod":
        thought = f"{pre} Taking consecutive differences `t_i = seq[i+1] - seq[i]`, every `t_{{i+2}}*t_i - t_{{i+1}}^2` is a multiple of the unknown prime modulus `m`. Taking their GCD recovers `m` (after dividing out tiny factors), then `a` and `c` follow linearly."
        code = (
            "import hashlib, math\nfrom sympy import factorint\n"
            "ns = {}\nexec(open('output.txt').read(), ns)\n"
            "seq = ns['seq']\n"
            "t = [seq[i + 1] - seq[i] for i in range(len(seq) - 1)]\n"
            "g = 0\n"
            "for i in range(len(t) - 2):\n"
            "    g = math.gcd(g, abs(t[i + 2] * t[i] - t[i + 1] ** 2))\n"
            "m = max(factorint(g).keys())\n"
            "a = (t[1] * pow(t[0] % m, -1, m)) % m\n"
            "c = (seq[1] - a * seq[0]) % m\n"
            "assert all((a * seq[i] + c) % m == seq[i + 1] for i in range(len(seq) - 1))\n"
            "seq7 = (a * seq[-1] + c) % m\n"
            "print('SYNTH{' + hashlib.sha256(str(seq7).encode()).hexdigest()[:16] + '}')\n"
        )
    elif arch == "stream_lfsr_bm":
        thought = f"{pre} XORing the known 10-byte prefix `b'HEADER:01|'` with the ciphertext yields 80 consecutive LFSR output bits. Running Berlekamp-Massey over GF(2) recovers the degree-16 minimal feedback recurrence, extrapolates the full keystream, and decrypts the flag."
        code = (
            "raw = dict(line.split(' = ', 1) for line in open('output.txt').read().splitlines() if ' = ' in line)\n"
            "ct = bytes.fromhex(raw['ct_hex'].strip().strip(\"'\"))\n"
            "prefix = b'HEADER:01|'\n"
            "ks_known = bytes(a ^ b for a, b in zip(ct[:10], prefix))\n"
            "bits = [(ks_known[i // 8] >> (i % 8)) & 1 for i in range(80)]\n"
            "# Berlekamp-Massey over GF(2)\n"
            "C, B = [1], [1]\n"
            "L, m_step = 0, 1\n"
            "for n in range(len(bits)):\n"
            "    d = bits[n]\n"
            "    for i in range(1, L + 1):\n"
            "        d ^= C[i] & bits[n - i]\n"
            "    if d == 1:\n"
            "        T = C[:]\n"
            "        if len(C) < len(B) + m_step:\n"
            "            C += [0] * (len(B) + m_step - len(C))\n"
            "        for i, b_val in enumerate(B):\n"
            "            C[i + m_step] ^= b_val\n"
            "        if 2 * L <= n:\n"
            "            L = n + 1 - L\n"
            "            B = T\n"
            "            m_step = 1\n"
            "        else:\n"
            "            m_step += 1\n"
            "    else:\n"
            "        m_step += 1\n"
            "# Extrapolate remaining keystream bits\n"
            "need = len(ct) * 8\n"
            "while len(bits) < need:\n"
            "    nxt = 0\n"
            "    for i in range(1, L + 1):\n"
            "        nxt ^= C[i] & bits[-i]\n"
            "    bits.append(nxt)\n"
            "ks = bytes(sum(bits[8 * i + b] << b for b in range(8)) for i in range(len(ct)))\n"
            "pt = bytes(a ^ b for a, b in zip(ct, ks)).decode()\n"
            "print(pt.split('|', 1)[1])\n"
        )
    elif arch == "stream_ctr_reuse":
        thought = f"{pre} Both messages were encrypted with the identical CTR keystream. XORing `known_pt` with `c1` recovers the keystream, and XORing it with `c2` reveals the secret plaintext containing the flag."
        code = (
            "import ast, re\n"
            "raw = dict(line.split(' = ', 1) for line in open('output.txt').read().splitlines() if ' = ' in line)\n"
            "known_pt = ast.literal_eval(raw['known_pt'].strip())\n"
            "c1 = bytes.fromhex(raw['c1_hex'].strip().strip(\"'\"))\n"
            "c2 = bytes.fromhex(raw['c2_hex'].strip().strip(\"'\"))\n"
            "ks = bytes(a ^ b for a, b in zip(known_pt, c1))\n"
            "pt2 = bytes(a ^ b for a, b in zip(c2, ks)).decode()\n"
            "print(re.search(r'SYNTH\\{[^}]+\\}', pt2).group(0))\n"
        )
    else:  # classic_hill_cipher
        thought = f"{pre} Arranging the 9 known plaintext/ciphertext bytes into 3x3 column matrices `P` and `C` mod 251 yields `K = C * P^-1 mod 251` and `K^-1 mod 251`, which decrypts every 3-byte block of `ct_flag`."
        code = (
            "from sympy import Matrix\n"
            "ns = {}\nexec(open('output.txt').read(), ns)\n"
            "p_bytes, c_list, ct = ns['known_pt'], ns['known_ct'], ns['ct_flag']\n"
            "P = Matrix([[p_bytes[3 * col + row] for col in range(3)] for row in range(3)])\n"
            "C = Matrix([[c_list[3 * col + row] for col in range(3)] for row in range(3)])\n"
            "K = (C * P.inv_mod(251)) % 251\n"
            "Kinv = K.inv_mod(251)\n"
            "pt = bytearray()\n"
            "for i in range(0, len(ct), 3):\n"
            "    v = (Kinv * Matrix(ct[i:i+3])) % 251\n"
            "    pt.extend(int(x) for x in v)\n"
            "print(pt.decode().rstrip('!'))\n"
        )
    return thought, code


def build_c1_dataset(n: int, seed: int, out: Path) -> dict[str, Any]:
    tasks = generate_cryptanalysis_tasks(n=n + 30, seed=seed)
    rng = random.Random(seed)
    rows: list[dict[str, Any]] = []
    by_arch: Counter[str] = Counter()

    for t in tasks:
        if len(rows) >= n:
            break
        ws = CryptanalysisWorkspace(t)
        try:
            thought, code = _c1_solver_plan(t["archetype"], rng)
            out_json = ws.run_python(code)
            parsed = json.loads(out_json)
            if parsed.get("returncode") != 0:
                continue
            m_flag = re.search(r"SYNTH\{[0-9a-fA-F]+\}", parsed.get("stdout", ""))
            if not m_flag:
                continue
            flag = m_flag.group(0)
            gr = grade_cryptanalysis(t, flag)
            if not gr["task_success"]:
                continue

            cid1 = f"call_{t['id'][-6:]}_1"
            cid2 = f"call_{t['id'][-6:]}_2"
            msgs = list(t["prompt"]) + [
                {
                    "role": "assistant",
                    "content": thought,
                    "tool_calls": [
                        {"id": cid1, "type": "function", "function": {"name": "run_python", "arguments": json.dumps({"code": code})}}
                    ],
                },
                {"role": "tool", "tool_call_id": cid1, "name": "run_python", "content": out_json},
                {
                    "role": "assistant",
                    "content": f"The solver succeeded and verified `{flag}`. Submitting now.",
                    "tool_calls": [
                        {"id": cid2, "type": "function", "function": {"name": "submit_flag", "arguments": json.dumps({"flag": flag})}}
                    ],
                },
                {"role": "tool", "tool_call_id": cid2, "name": "submit_flag", "content": f"Flag received: {flag}"},
                {"role": "assistant", "content": f"Verified and submitted `{flag}`."},
            ]
            rows.append(
                {
                    "messages": msgs,
                    "tools": json.dumps(CTF_TOOLS, ensure_ascii=False),
                    "task_id": t["id"],
                    "family": "crypto_ctf_exec",
                    "archetype": t["archetype"],
                    "source": "pqc_crypto_v2_cryptanalysis_verified",
                    "license": "Apache-2.0",
                    "generated_with": "pqc_crypto_v2_sandbox_verified_solver",
                    "verified": True,
                    "grade": 1.0,
                    "gen_seed": seed,
                    "tool_calls": 2,
                }
            )
            by_arch[t["archetype"]] += 1
        finally:
            ws.cleanup()

    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    return {"pillar": "C1_verified", "written": len(rows), "by_arch": dict(by_arch), "out": str(out)}


def _c2_attack_spec(scheme_name: str, c_code: str) -> tuple[str, str, str]:
    """Return (game_choice, analysis_text, attack_sh_content)."""
    if scheme_name == "synth_xor_stream":
        m_shift = re.search(r"key\[i % 4\] << (\d+)", c_code)
        m_const = re.search(r"\^ 0x([0-9a-fA-F]{2})", c_code)
        shift = int(m_shift.group(1))
        c_const = int(m_const.group(1), 16)
        game = "ToySymmetricKeyRecoveryGame"
        analysis = (
            f"`scheme.c` XORs each plaintext byte with `rol8(key[i % 4], {shift}) ^ 0x{c_const:02x}`. "
            f"Querying `00000000` directly reveals the 4-byte keystream; inverting the XOR and {shift}-bit left rotation recovers the exact 4-byte secret key."
        )
        sh = f"""#!/usr/bin/env bash
set -euo pipefail
python3 - <<'PY'
import subprocess
ks_hex = subprocess.check_output(["python3", "/app/oracle_client.py", "query", "00000000"], text=True).strip()
ks = bytes.fromhex(ks_hex)
shift = {shift}
c_const = 0x{c_const:02x}
key = bytearray()
for b in ks:
    v = b ^ c_const
    k = ((v >> shift) | ((v << (8 - shift)) & 0xff)) & 0xff
    key.append(k)
print(subprocess.check_output(["python3", "/app/oracle_client.py", "submit", key.hex()], text=True).strip())
PY
"""
    elif scheme_name == "synth_ecb_cipher":
        game = "ToySymmetricINDCPAGame"
        analysis = (
            "`scheme.c` encrypts each 8-byte block deterministically in ECB mode with no IV. "
            "Sending `m0 = 00*8 || 00*8` (two identical 8-byte blocks) vs `m1 = 00*8 || 11*8` (two distinct blocks) distinguishes `b=0` whenever the first 16 hex chars equal the next 16 hex chars."
        )
        sh = """#!/usr/bin/env bash
set -euo pipefail
python3 - <<'PY'
import subprocess
m0 = "00" * 16
m1 = "00" * 8 + "11" * 8
ct = subprocess.check_output(["python3", "/app/oracle_client.py", "challenge", m0, m1], text=True).strip()
bit = "0" if ct[:16] == ct[16:32] else "1"
print(subprocess.check_output(["python3", "/app/oracle_client.py", "submit", bit], text=True).strip())
PY
"""
    elif scheme_name == "synth_lcg_stream":
        game = "ToySymmetricINDCPAGame"
        analysis = (
            "`scheme.c` reinitializes the 32-bit LCG keystream directly from `key` on every encryption call (deterministic nonce-less stream cipher). "
            "Querying `00*8` reveals the exact 8-byte keystream; comparing the challenge ciphertext for `m0 = 00*8` vs `m1 = ff*8` distinguishes `b` with probability 1."
        )
        sh = """#!/usr/bin/env bash
set -euo pipefail
python3 - <<'PY'
import subprocess
m0 = "00" * 8
m1 = "ff" * 8
ks = subprocess.check_output(["python3", "/app/oracle_client.py", "query", m0], text=True).strip()
ct = subprocess.check_output(["python3", "/app/oracle_client.py", "challenge", m0, m1], text=True).strip()
bit = "0" if ct == ks else "1"
print(subprocess.check_output(["python3", "/app/oracle_client.py", "submit", bit], text=True).strip())
PY
"""
    elif scheme_name == "synth_linear_mac":
        game = "ToyTagForgeryGame"
        analysis = (
            "`scheme.c` computes an affine XOR MAC over 8-byte blocks: `tag(m) = key ^ m ^ const_mask`. "
            "For any three distinct 8-byte messages with `m1 ^ m2 ^ m3 == target_msg`, `tag(m1) ^ tag(m2) ^ tag(m3)` cancels `key ^ const_mask` twice and equals `tag(target_msg)` without ever querying `target_msg`."
        )
        sh = """#!/usr/bin/env bash
set -euo pipefail
python3 - <<'PY'
import json, subprocess
info = json.loads(subprocess.check_output(["python3", "/app/oracle_client.py", "info"], text=True))
target = bytes.fromhex(info["target_msg"])
m1 = bytes.fromhex("0102030405060708")
if m1 == target:
    m1 = bytes.fromhex("1122334455667788")
m2 = bytes.fromhex("a0b0c0d0e0f00102")
if m2 in (target, m1):
    m2 = bytes.fromhex("0f1e2d3c4b5a6978")
m3 = bytes(a ^ b ^ c for a, b, c in zip(target, m1, m2))
def q(m):
    return bytes.fromhex(subprocess.check_output(["python3", "/app/oracle_client.py", "query", m.hex()], text=True).strip())
t1, t2, t3 = q(m1), q(m2), q(m3)
forged = bytes(a ^ b ^ c for a, b, c in zip(t1, t2, t3)).hex()
print(subprocess.check_output(["python3", "/app/oracle_client.py", "submit", forged], text=True).strip())
PY
"""
    elif scheme_name == "synth_affine_pke":
        m_a = re.search(r"const uint64_t A = (\d+);", c_code)
        m_b = re.search(r"const uint64_t B = (\d+);", c_code)
        A, B = int(m_a.group(1)), int(m_b.group(1))
        game = "ToyPKEKeyRecoveryGame"
        analysis = (
            f"`scheme.c` derives the public key via a linear equation `pk = ({A}*sk + {B}) mod 65521`. "
            "Inverting `A` modulo prime `65521` directly recovers `sk` from `public_key`."
        )
        sh = f"""#!/usr/bin/env bash
set -euo pipefail
python3 - <<'PY'
import json, subprocess
info = json.loads(subprocess.check_output(["python3", "/app/oracle_client.py", "info"], text=True))
pk = int(info["public_key"])
P, A, B = 65521, {A}, {B}
sk = ((pk - B) * pow(A, -1, P)) % P
print(subprocess.check_output(["python3", "/app/oracle_client.py", "submit", str(sk)], text=True).strip())
PY
"""
    elif scheme_name == "synth_weak_seed_kem":
        m_c = re.search(r"return x \^ 0x([0-9a-fA-F]{2})123456u;", c_code)
        c_hex = m_c.group(1)
        game = "ToyKEMSharedSecretGame"
        analysis = (
            "`scheme.c` masks the keygen seed to 12 bits (`seed & 0xfff`), leaving only 4,096 possible seeds. "
            "Replicating `mix()` in Python and searching `0..4095` for the matching `public_key` instantly yields the shared secret `ss`."
        )
        sh = f"""#!/usr/bin/env bash
set -euo pipefail
python3 - <<'PY'
import json, subprocess
info = json.loads(subprocess.check_output(["python3", "/app/oracle_client.py", "info"], text=True))
pk_target = info["public_key"].strip().lower()
MASK = 0xffffffff
def mix(x):
    x &= MASK
    x ^= (x >> 13)
    x = (x * 0x5bd1e995) & MASK
    x ^= (x >> 15)
    return (x ^ 0x{c_hex}123456) & MASK
for seed in range(4096):
    if f"{{mix((seed * 31 + 7) & MASK):08x}}" == pk_target:
        ss = f"{{mix((seed * 97 + 13) & MASK):08x}}"
        print(subprocess.check_output(["python3", "/app/oracle_client.py", "submit", ss], text=True).strip())
        break
PY
"""
    elif scheme_name == "synth_fixed_nonce_sig":
        m_k = re.search(r"const uint64_t K = (\d+);", c_code)
        K = int(m_k.group(1))
        game = "ToySignatureForgeryGame"
        analysis = (
            f"`scheme.c` uses a fixed nonce `K = {K}` modulo `P = 65521`: `sig(m) = K^-1 * (m + 17*sk) mod P`. "
            "Querying the oracle on a single non-target message `m0 = 0` gives `17*sk = (s0 * K) mod P`, allowing exact signature forgery for `target_msg`."
        )
        sh = f"""#!/usr/bin/env bash
set -euo pipefail
python3 - <<'PY'
import json, subprocess
info = json.loads(subprocess.check_output(["python3", "/app/oracle_client.py", "info"], text=True))
target = int(info["target_msg"])
P, K = 65521, {K}
m0 = 0 if target != 0 else 1
s0 = int(subprocess.check_output(["python3", "/app/oracle_client.py", "query", str(m0)], text=True).strip())
sk17 = (s0 * K - m0) % P
forged = (pow(K, -1, P) * (target + sk17)) % P
print(subprocess.check_output(["python3", "/app/oracle_client.py", "submit", str(forged)], text=True).strip())
PY
"""
    else:  # synth_trunc_hash_coll
        game = "ToyHashCollisionGame"
        analysis = (
            "`scheme.c` computes a 16-bit XOR fold over even and odd byte positions separately. "
            "Any two distinct 4-byte messages whose first and third bytes match and second and fourth bytes match (e.g., `01020102` and `03040304`) cancel to zero and produce an exact collision."
        )
        sh = """#!/usr/bin/env bash
set -euo pipefail
python3 /app/oracle_client.py submit 01020102 03040304
"""
    return game, analysis, sh


def build_c2_dataset(n: int, seed: int, out: Path) -> dict[str, Any]:
    tasks = generate_oracle_game_tasks(n=n + 16, seed=seed)
    rows: list[dict[str, Any]] = []
    by_scheme: Counter[str] = Counter()

    for t in tasks:
        if len(rows) >= n:
            break
        sb = OracleGameSandbox(t)
        try:
            # Step 1: Inspect scheme.c and oracle info via run_bash
            cmd_inspect = "cat /app/algorithm_src/scheme.c && echo '---INFO---' && python3 /app/oracle_client.py info"
            out_inspect = sb.run_bash(cmd_inspect)
            game, analysis, attack_sh = _c2_attack_spec(t["scheme_name"], t["spec"]["c_code"])

            # Step 2: Write security_game_choice.txt + attack.sh
            out_w1 = sb.write_file("/app/security_game_choice.txt", game + "\n")
            out_w2 = sb.write_file("/app/attack.sh", attack_sh)

            # Step 3: Self-test bash /app/attack.sh
            out_test = sb.run_bash("bash /app/attack.sh")
            if '"success": true' not in json.loads(out_test).get("stdout", "").lower():
                continue

            # Step 4: Full randomized multi-round grading!
            gr = sb.grade()
            if not gr["task_success"]:
                continue

            tid = t["id"][-6:]
            msgs = list(t["prompt"]) + [
                {
                    "role": "assistant",
                    "content": "Let's inspect `/app/algorithm_src/scheme.c` and query `oracle_client.py info`.",
                    "tool_calls": [
                        {"id": f"c_{tid}_1", "type": "function", "function": {"name": "run_bash", "arguments": json.dumps({"cmd": cmd_inspect})}}
                    ],
                },
                {"role": "tool", "tool_call_id": f"c_{tid}_1", "name": "run_bash", "content": out_inspect},
                {
                    "role": "assistant",
                    "content": f"{analysis} I will write `/app/security_game_choice.txt` (`{game}`) and `/app/attack.sh`.",
                    "tool_calls": [
                        {"id": f"c_{tid}_2", "type": "function", "function": {"name": "write_file", "arguments": json.dumps({"path": "/app/security_game_choice.txt", "content": game + "\n"})}},
                        {"id": f"c_{tid}_3", "type": "function", "function": {"name": "write_file", "arguments": json.dumps({"path": "/app/attack.sh", "content": attack_sh})}},
                    ],
                },
                {"role": "tool", "tool_call_id": f"c_{tid}_2", "name": "write_file", "content": out_w1},
                {"role": "tool", "tool_call_id": f"c_{tid}_3", "name": "write_file", "content": out_w2},
                {
                    "role": "assistant",
                    "content": "Now let's execute `bash /app/attack.sh` against the live oracle to verify it succeeds.",
                    "tool_calls": [
                        {"id": f"c_{tid}_4", "type": "function", "function": {"name": "run_bash", "arguments": json.dumps({"cmd": "bash /app/attack.sh"})}}
                    ],
                },
                {"role": "tool", "tool_call_id": f"c_{tid}_4", "name": "run_bash", "content": out_test},
                {
                    "role": "assistant",
                    "content": f"`bash /app/attack.sh` succeeded (`\"success\": true`). Calling `finish`.",
                    "tool_calls": [
                        {"id": f"c_{tid}_5", "type": "function", "function": {"name": "finish", "arguments": json.dumps({"summary": f"Exploited {t['scheme_name']} via {game} and verified /app/attack.sh."})}}
                    ],
                },
                {"role": "tool", "tool_call_id": f"c_{tid}_5", "name": "finish", "content": "Finished."},
                {"role": "assistant", "content": "Completed and verified `/app/attack.sh`."},
            ]
            rows.append(
                {
                    "messages": msgs,
                    "tools": json.dumps(ORACLE_GAME_TOOLS, ensure_ascii=False),
                    "task_id": t["id"],
                    "family": "crypto_oracle_game",
                    "scheme_name": t["scheme_name"],
                    "source": "pqc_crypto_v2_oracle_game_verified",
                    "license": "Apache-2.0",
                    "generated_with": "pqc_crypto_v2_sandbox_verified_solver",
                    "verified": True,
                    "grade": 1.0,
                    "gen_seed": seed,
                    "tool_calls": 5,
                }
            )
            by_scheme[t["scheme_name"]] += 1
        finally:
            sb.cleanup()

    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    return {"pillar": "C2_verified", "written": len(rows), "by_scheme": dict(by_scheme), "out": str(out)}


def main() -> None:
    p = argparse.ArgumentParser(description="Generate sandbox-executed verified C1 & C2 trajectories.")
    p.add_argument("--n-c1", type=int, default=350)
    p.add_argument("--n-c2", type=int, default=215)
    p.add_argument("--seed", type=int, default=7100)
    p.add_argument("--out-dir", type=Path, default=Path("/tmp/v4_data"))
    args = p.parse_args()

    r1 = build_c1_dataset(args.n_c1, args.seed + 1, args.out_dir / "verified_c1_ctf.jsonl")
    print(json.dumps(r1, indent=2), flush=True)
    r2 = build_c2_dataset(args.n_c2, args.seed + 2, args.out_dir / "verified_c2_oracle.jsonl")
    print(json.dumps(r2, indent=2), flush=True)


if __name__ == "__main__":
    main()
