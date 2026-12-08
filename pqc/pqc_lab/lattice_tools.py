# SPDX-License-Identifier: Apache-2.0
"""Pure-Python lattice reduction (LLL/Babai) and concrete/asymptotic PQC hardness estimators."""

from __future__ import annotations

import math
from dataclasses import dataclass

from pqc.pqc_lab.ring_math import center_lift


def _dot(u: list[float], v: list[float]) -> float:
    return sum(x * y for x, y in zip(u, v))


def _norm_sq(u: list[float]) -> float:
    return sum(x * x for x in u)


def gram_schmidt(basis: list[list[int | float]]) -> tuple[list[list[float]], list[list[float]], list[float]]:
    """Compute orthogonalized basis B*, Gram-Schmidt coefficients mu, and squared norms ||b*_i||^2."""
    m = len(basis)
    b_star: list[list[float]] = []
    mu: list[list[float]] = [[0.0] * m for _ in range(m)]
    norms_sq: list[float] = []
    for i in range(m):
        v = [float(x) for x in basis[i]]
        for j in range(i):
            denom = norms_sq[j]
            coeff = _dot(v, b_star[j]) / denom if denom > 1e-18 else 0.0
            mu[i][j] = coeff
            v = [v[t] - coeff * b_star[j][t] for t in range(len(v))]
        b_star.append(v)
        norms_sq.append(_norm_sq(v))
    return b_star, mu, norms_sq


def lll_reduce(basis: list[list[int]], delta: float = 0.99, max_iter: int = 50000) -> list[list[int]]:
    """Standard LLL lattice basis reduction (pure Python, exact integer basis updates)."""
    if not basis:
        return []
    b = [list(row) for row in basis]
    m = len(b)
    dim = len(b[0])
    b_star, mu, norms_sq = gram_schmidt(b)
    k = 1
    iters = 0
    while k < m and iters < max_iter:
        iters += 1
        for j in range(k - 1, -1, -1):
            if abs(mu[k][j]) > 0.5:
                r = round(mu[k][j])
                if r != 0:
                    b[k] = [b[k][t] - r * b[j][t] for t in range(dim)]
                    b_star, mu, norms_sq = gram_schmidt(b)
        if norms_sq[k] >= (delta - mu[k][k - 1] ** 2) * norms_sq[k - 1]:
            k += 1
        else:
            b[k], b[k - 1] = b[k - 1], b[k]
            b_star, mu, norms_sq = gram_schmidt(b)
            k = max(k - 1, 1)
    return b


def babai_nearest_plane(reduced_basis: list[list[int]], target: list[int | float]) -> list[int]:
    """Babai's nearest-plane algorithm returning a close lattice vector to target."""
    if not reduced_basis:
        return []
    b_star, _, norms_sq = gram_schmidt(reduced_basis)
    m = len(reduced_basis)
    dim = len(target)
    w = [float(x) for x in target]
    for i in range(m - 1, -1, -1):
        if norms_sq[i] <= 1e-18:
            continue
        c = round(_dot(w, b_star[i]) / norms_sq[i])
        if c != 0:
            for t in range(dim):
                w[t] -= c * reduced_basis[i][t]
    return [round(float(target[t]) - w[t]) for t in range(dim)]


def solve_small_lwe_lll(
    A: list[list[int]], b_vec: list[int], q: int, embedding_weight: int = 1
) -> tuple[list[int] | None, list[int] | None]:
    """Defensive diagnostic tool: check whether a toy LWE instance (A, b = A*s + e mod q)
    has too little noise and is recoverable via Kannan embedding + LLL (m <= 32).

    Returns (recovered_s, recovered_e) if a short error vector satisfying A*s + e == b (mod q)
    is found, else (None, None).
    """
    m = len(A)
    n = len(A[0])
    # Build primal q-ary lattice basis for rows: [q*I_m, 0] and [A^T, 0] plus Kannan target [b, w]
    dim = m + 1
    rows: list[list[int]] = []
    for i in range(m):
        row = [0] * dim
        row[i] = q
        rows.append(row)
    for j in range(n):
        row = [A[i][j] % q for i in range(m)] + [0]
        rows.append(row)
    rows.append([x % q for x in b_vec] + [embedding_weight])
    # Remove dependent rows via simple LLL on (m + n + 1) rows -> take nonzero vectors
    red = lll_reduce(rows, delta=0.99)
    for vec in red:
        if abs(vec[-1]) == embedding_weight:
            sign = 1 if vec[-1] == embedding_weight else -1
            e_cand = [sign * vec[i] for i in range(m)]
            rhs = [(b_vec[i] - e_cand[i]) % q for i in range(m)]
            s_cand = _solve_linear_mod_q(A, rhs, q)
            if s_cand is not None:
                # Verify A*s + e == b mod q
                ok = all(
                    (sum(A[i][j] * s_cand[j] for j in range(n)) + e_cand[i]) % q == b_vec[i] % q
                    for i in range(m)
                )
                if ok:
                    return [center_lift(x, q) for x in s_cand], e_cand
    return None, None


def _solve_linear_mod_q(A: list[list[int]], rhs: list[int], q: int) -> list[int] | None:
    """Gaussian elimination mod prime q for an overdetermined m x n system."""
    m = len(A)
    n = len(A[0])
    mat = [[A[i][j] % q for j in range(n)] + [rhs[i] % q] for i in range(m)]
    piv_row = 0
    pivot_cols: list[int] = []
    for col in range(n):
        found = None
        for r in range(piv_row, m):
            if mat[r][col] % q != 0:
                found = r
                break
        if found is None:
            continue
        mat[piv_row], mat[found] = mat[found], mat[piv_row]
        inv = pow(mat[piv_row][col], -1, q)
        mat[piv_row] = [(x * inv) % q for x in mat[piv_row]]
        for r in range(m):
            if r != piv_row and mat[r][col] != 0:
                factor = mat[r][col]
                mat[r] = [(mat[r][c] - factor * mat[piv_row][c]) % q for c in range(n + 1)]
        pivot_cols.append(col)
        piv_row += 1
        if piv_row == m:
            break
    if len(pivot_cols) < n:
        return None
    for r in range(piv_row, m):
        if mat[r][n] % q != 0:
            return None
    return [mat[i][n] % q for i in range(n)]


@dataclass(frozen=True)
class SecurityEstimate:
    scheme: str
    n_ring: int
    rank_k: int
    dim_n: int
    q: int
    sigma: float
    bkz_beta: int
    classical_core_svp_bits: float
    quantum_core_svp_bits: float
    paper1_log2_quantum_ops: float | None
    paper1_practical_impact: bool
    nist_level_approx: int


def _bkz_delta(beta: int) -> float:
    """Asymptotic root Hermite factor delta_0(beta) (Chen 2013 / Albrecht et al.)."""
    if beta <= 50:
        return 1.01219
    return ((beta / (2.0 * math.pi * math.e)) * ((math.pi * beta) ** (1.0 / beta))) ** (
        1.0 / (2.0 * (beta - 1))
    )


def estimate_primal_usvp_beta(dim_n: int, q: int, sigma: float, m_max: int | None = None) -> int:
    """Estimate minimal BKZ blocksize beta for the primal uSVP attack on LWE(dim_n, q, sigma).

    Standard condition (Albrecht et al. Lattice Estimator):
      sigma * sqrt(beta) <= delta_0(beta)^(2*beta - d - 1) * q^(m / d), with d = dim_n + m + 1.
    """
    if sigma <= 0:
        return 2
    if m_max is None:
        m_max = dim_n
    log_q = math.log(q)
    for beta in range(40, max(dim_n + 2, 1600)):
        delta = _bkz_delta(beta)
        log_delta = math.log(delta)
        lhs = math.log(sigma * math.sqrt(beta))
        # Optimal m minimizing the RHS exponent over [1, m_max]
        # d = dim_n + m + 1; maximize (2*beta - d - 1)*log_delta + (m/d)*log_q
        best_rhs = -1e18
        # Check continuous optimum d* = sqrt((dim_n + 1) * log_q / log_delta) and endpoints
        d_opt = math.sqrt((dim_n + 1) * log_q / log_delta)
        cand_ms = {1, m_max}
        m_opt = int(round(d_opt - dim_n - 1))
        for dm in (-2, -1, 0, 1, 2):
            mc = m_opt + dm
            if 1 <= mc <= m_max:
                cand_ms.add(mc)
        for m in cand_ms:
            d = dim_n + m + 1
            rhs = (2 * beta - d - 1) * log_delta + (m / d) * log_q
            if rhs > best_rhs:
                best_rhs = rhs
        if lhs <= best_rhs:
            return beta
    return dim_n


def estimate_paper1_log2_quantum_ops(n_ring: int, rank_k: int, constant_c: float = 1.0) -> float:
    """Compute log2 of the Paper 1 galactic quantum runtime 2^(c * k^8 * (log2 n)^2).

    Reference: anthropics/formal-math/lattices Paper 1 (Nov 30, 2026) and CIRG Statement 1:
    asymptotically quasi-polynomial for fixed rank k as n -> inf, but > 2^1000 for ML-KEM
    (n=256, k in {2,3,4}) and ML-DSA (n=256, k in {4,6,8}).
    """
    if n_ring < 2 or rank_k < 1:
        raise ValueError("n_ring >= 2 and rank_k >= 1 required")
    log2_n = math.log2(n_ring)
    return constant_c * (rank_k**8) * (log2_n**2)


def estimate_module_lwe_security(
    scheme: str,
    n_ring: int,
    rank_k: int,
    q: int,
    sigma: float,
    structured: bool = True,
) -> SecurityEstimate:
    """Estimate concrete Core-SVP security bits and Paper 1 galactic cost for Module-LWE."""
    dim_n = n_ring * rank_k
    beta = estimate_primal_usvp_beta(dim_n, q, sigma)
    # Standard Core-SVP exponents: 0.292*beta (classical sieving), 0.265*beta (quantum sieving)
    classical_bits = round(0.292 * beta, 1)
    quantum_bits = round(0.265 * beta, 1)
    p1_log2 = estimate_paper1_log2_quantum_ops(n_ring, rank_k) if structured else None
    p1_practical = bool(p1_log2 is not None and p1_log2 < quantum_bits)
    if classical_bits >= 230:
        level = 5
    elif classical_bits >= 175:
        level = 3
    elif classical_bits >= 118:
        level = 1
    else:
        level = 0
    return SecurityEstimate(
        scheme=scheme,
        n_ring=n_ring,
        rank_k=rank_k,
        dim_n=dim_n,
        q=q,
        sigma=sigma,
        bkz_beta=beta,
        classical_core_svp_bits=classical_bits,
        quantum_core_svp_bits=quantum_bits,
        paper1_log2_quantum_ops=round(p1_log2, 1) if p1_log2 is not None else None,
        paper1_practical_impact=p1_practical,
        nist_level_approx=level,
    )


STANDARD_SCHEMES: dict[str, tuple[int, int, int, float, bool]] = {
    # name: (n_ring, rank_k, q, sigma, structured)
    "ML-KEM-512": (256, 2, 3329, math.sqrt(3 / 2), True),
    "ML-KEM-768": (256, 3, 3329, math.sqrt(2 / 2), True),
    "ML-KEM-1024": (256, 4, 3329, math.sqrt(2 / 2), True),
    "FrodoKEM-640": (1, 640, 32768, 2.8, False),
    "FrodoKEM-976": (1, 976, 65536, 2.3, False),
    "FrodoKEM-1344": (1, 1344, 65536, 1.4, False),
}
