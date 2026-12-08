# SPDX-License-Identifier: Apache-2.0
"""Cyclotomic ring arithmetic Z_q[X]/(X^n + 1) and Galois automorphism utilities."""

from __future__ import annotations

import math


def center_lift(x: int, q: int) -> int:
    """Lift x mod q into the centered interval (-q/2, q/2]."""
    r = x % q
    return r - q if r > q // 2 else r


def poly_center(f: list[int], q: int) -> list[int]:
    return [center_lift(c, q) for c in f]


def poly_add(a: list[int], b: list[int], q: int) -> list[int]:
    if len(a) != len(b):
        raise ValueError("Polynomial lengths must match")
    return [(x + y) % q for x, y in zip(a, b)]


def poly_sub(a: list[int], b: list[int], q: int) -> list[int]:
    if len(a) != len(b):
        raise ValueError("Polynomial lengths must match")
    return [(x - y) % q for x, y in zip(a, b)]


def poly_mul_negacyclic(a: list[int], b: list[int], q: int) -> list[int]:
    """Multiply two polynomials in Z_q[X]/(X^n + 1)."""
    n = len(a)
    if len(b) != n:
        raise ValueError("Polynomial lengths must match")
    res = [0] * n
    for i, ai in enumerate(a):
        if ai == 0:
            continue
        for j, bj in enumerate(b):
            if bj == 0:
                continue
            idx = i + j
            if idx < n:
                res[idx] = (res[idx] + ai * bj) % q
            else:
                res[idx - n] = (res[idx - n] - ai * bj) % q
    return res


def poly_norm_l2(f: list[int], q: int | None = None) -> float:
    vals = poly_center(f, q) if q is not None else f
    return math.sqrt(sum(c * c for c in vals))


def poly_norm_inf(f: list[int], q: int | None = None) -> int:
    vals = poly_center(f, q) if q is not None else f
    return max((abs(c) for c in vals), default=0)


def galois_automorphism(f: list[int], k: int, q: int | None = None) -> list[int]:
    """Apply the cyclotomic Galois automorphism sigma_k: X -> X^k in R/(X^n + 1).

    Requires n a power of 2 and k odd (coprime to 2n).
    """
    n = len(f)
    if n == 0 or (n & (n - 1)) != 0:
        raise ValueError(f"Degree n={n} must be a power of 2")
    if k % 2 == 0:
        raise ValueError(f"Automorphism index k={k} must be odd")
    out = [0] * n
    two_n = 2 * n
    for i, coeff in enumerate(f):
        exp = (i * k) % two_n
        if exp < n:
            val = coeff
            idx = exp
        else:
            val = -coeff
            idx = exp - n
        out[idx] = (out[idx] + val) % q if q is not None else (out[idx] + val)
    return out


def fixed_by_automorphism(f: list[int], k: int, q: int) -> bool:
    """Return True if sigma_k(f) == f mod q (nontrivial symmetry detection)."""
    return galois_automorphism(f, k, q) == [c % q for c in f]


def find_nontrivial_automorphisms(f: list[int], q: int) -> list[int]:
    """List all odd k in (1, 2n) such that sigma_k(f) == f mod q."""
    n = len(f)
    return [k for k in range(3, 2 * n, 2) if fixed_by_automorphism(f, k, q)]


def negacyclic_matrix(a: list[int], q: int) -> list[list[int]]:
    """Build the n x n negacyclic multiplication matrix M(a) where (M(a) * v) mod q = a*v."""
    n = len(a)
    mat = [[0] * n for _ in range(n)]
    for col in range(n):
        for row in range(n):
            diff = row - col
            if diff >= 0:
                mat[row][col] = a[diff] % q
            else:
                mat[row][col] = (-a[diff + n]) % q
    return mat
