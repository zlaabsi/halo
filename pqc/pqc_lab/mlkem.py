# SPDX-License-Identifier: Apache-2.0
"""Pure-Python stdlib reference implementation of NIST FIPS 203 (ML-KEM)."""

from __future__ import annotations

import hashlib
import hmac
import os
from dataclasses import dataclass

Q = 3329
N = 256
ZETA = 17


@dataclass(frozen=True)
class MLKEMParams:
    name: str
    k: int
    eta1: int
    eta2: int
    du: int
    dv: int

    @property
    def ek_bytes(self) -> int:
        return 384 * self.k + 32

    @property
    def dk_pke_bytes(self) -> int:
        return 384 * self.k

    @property
    def dk_bytes(self) -> int:
        return 768 * self.k + 96

    @property
    def ct_bytes(self) -> int:
        return 32 * (self.du * self.k + self.dv)


PARAM_SETS: dict[str, MLKEMParams] = {
    "ML-KEM-512": MLKEMParams("ML-KEM-512", k=2, eta1=3, eta2=2, du=10, dv=4),
    "ML-KEM-768": MLKEMParams("ML-KEM-768", k=3, eta1=2, eta2=2, du=10, dv=4),
    "ML-KEM-1024": MLKEMParams("ML-KEM-1024", k=4, eta1=2, eta2=2, du=11, dv=5),
}


def bit_rev_7(x: int) -> int:
    r = 0
    for _ in range(7):
        r = (r << 1) | (x & 1)
        x >>= 1
    return r


ZETAS: tuple[int, ...] = tuple(pow(ZETA, bit_rev_7(i), Q) for i in range(128))
GAMMAS: tuple[int, ...] = tuple(pow(ZETA, 2 * bit_rev_7(i) + 1, Q) for i in range(128))
INV_128: int = pow(128, -1, Q)  # 3303


def hash_h(s: bytes) -> bytes:
    """FIPS 203 §4.1 H(s) = SHA3-256(s)."""
    return hashlib.sha3_256(s).digest()


def hash_g(c: bytes) -> tuple[bytes, bytes]:
    """FIPS 203 §4.1 G(c) = SHA3-512(c) split into two 32-byte halves."""
    digest = hashlib.sha3_512(c).digest()
    return digest[:32], digest[32:]


def hash_j(s: bytes) -> bytes:
    """FIPS 203 §4.1 J(s) = SHAKE256(s, 32)."""
    return hashlib.shake_256(s).digest(32)


def prf(eta: int, s: bytes, b: int) -> bytes:
    """FIPS 203 §4.1 PRF_eta(s, b) = SHAKE256(s || b, 64*eta)."""
    return hashlib.shake_256(s + bytes([b])).digest(64 * eta)


def bytes_to_bits(b: bytes) -> list[int]:
    """FIPS 203 Algorithm 4: BytesToBits."""
    bits: list[int] = []
    for byte in b:
        for j in range(8):
            bits.append((byte >> j) & 1)
    return bits


def bits_to_bytes(bits: list[int]) -> bytes:
    """FIPS 203 Algorithm 3: BitsToBytes."""
    out = bytearray(len(bits) // 8)
    for i, bit in enumerate(bits):
        out[i // 8] |= (bit & 1) << (i % 8)
    return bytes(out)


def compress(d: int, x: int) -> int:
    """FIPS 203 §4.2.1 Compress_d(x) = round((2^d / q) * x) mod 2^d."""
    return (((x % Q) << d) + Q // 2) // Q & ((1 << d) - 1)


def decompress(d: int, y: int) -> int:
    """FIPS 203 §4.2.1 Decompress_d(y) = round((q / 2^d) * y)."""
    return ((y * Q) + (1 << (d - 1))) >> d


def byte_encode(d: int, f: list[int]) -> bytes:
    """FIPS 203 Algorithm 5: ByteEncode_d."""
    if len(f) != N:
        raise ValueError(f"Expected 256 coefficients, got {len(f)}")
    bits: list[int] = []
    mask = (1 << d) - 1 if d < 12 else None
    for coeff in f:
        a = coeff % Q if d == 12 else (coeff & mask)  # type: ignore[operator]
        for _ in range(d):
            bits.append(a & 1)
            a >>= 1
    return bits_to_bytes(bits)


def byte_decode(d: int, b: bytes) -> list[int]:
    """FIPS 203 Algorithm 6: ByteDecode_d."""
    if len(b) != 32 * d:
        raise ValueError(f"Expected {32 * d} bytes for d={d}, got {len(b)}")
    bits = bytes_to_bits(b)
    modulus = Q if d == 12 else (1 << d)
    out: list[int] = []
    for i in range(N):
        val = 0
        base = i * d
        for j in range(d):
            val |= bits[base + j] << j
        out.append(val % modulus)
    return out


def sample_ntt(seed_34: bytes) -> list[int]:
    """FIPS 203 Algorithm 7: SampleNTT(B) on 34-byte input rho || j || i."""
    if len(seed_34) != 34:
        raise ValueError(f"Expected 34 bytes for SampleNTT, got {len(seed_34)}")
    xof_len = 840
    while True:
        buf = hashlib.shake_128(seed_34).digest(xof_len)
        a_hat: list[int] = []
        pos = 0
        while len(a_hat) < N and pos + 3 <= len(buf):
            b0, b1, b2 = buf[pos], buf[pos + 1], buf[pos + 2]
            pos += 3
            d1 = b0 + 256 * (b1 & 0x0F)
            d2 = (b1 >> 4) + 16 * b2
            if d1 < Q:
                a_hat.append(d1)
            if d2 < Q and len(a_hat) < N:
                a_hat.append(d2)
        if len(a_hat) == N:
            return a_hat
        xof_len += 504


def sample_poly_cbd(eta: int, b: bytes) -> list[int]:
    """FIPS 203 Algorithm 8: SamplePolyCBD_eta."""
    if len(b) != 64 * eta:
        raise ValueError(f"Expected {64 * eta} bytes for eta={eta}, got {len(b)}")
    bits = bytes_to_bits(b)
    f: list[int] = []
    for i in range(N):
        base = 2 * i * eta
        x = sum(bits[base + j] for j in range(eta))
        y = sum(bits[base + eta + j] for j in range(eta))
        f.append((x - y) % Q)
    return f


def ntt(f: list[int]) -> list[int]:
    """FIPS 203 Algorithm 9: NTT."""
    f_hat = [c % Q for c in f]
    idx = 1
    length = 128
    while length >= 2:
        for start in range(0, N, 2 * length):
            zeta = ZETAS[idx]
            idx += 1
            for j in range(start, start + length):
                t = (zeta * f_hat[j + length]) % Q
                f_hat[j + length] = (f_hat[j] - t) % Q
                f_hat[j] = (f_hat[j] + t) % Q
        length //= 2
    return f_hat


def ntt_inv(f_hat: list[int]) -> list[int]:
    """FIPS 203 Algorithm 10: NTT^-1."""
    f = [c % Q for c in f_hat]
    idx = 127
    length = 2
    while length <= 128:
        for start in range(0, N, 2 * length):
            zeta = ZETAS[idx]
            idx -= 1
            for j in range(start, start + length):
                t = f[j]
                f[j] = (t + f[j + length]) % Q
                f[j + length] = (zeta * (f[j + length] - t)) % Q
        length *= 2
    return [(c * INV_128) % Q for c in f]


def base_case_multiply(a0: int, a1: int, b0: int, b1: int, gamma: int) -> tuple[int, int]:
    """FIPS 203 Algorithm 12: BaseCaseMultiply."""
    c0 = (a0 * b0 + a1 * b1 * gamma) % Q
    c1 = (a0 * b1 + a1 * b0) % Q
    return c0, c1


def multiply_ntts(f_hat: list[int], g_hat: list[int]) -> list[int]:
    """FIPS 203 Algorithm 11: MultiplyNTTs."""
    h_hat = [0] * N
    for i in range(128):
        c0, c1 = base_case_multiply(
            f_hat[2 * i], f_hat[2 * i + 1], g_hat[2 * i], g_hat[2 * i + 1], GAMMAS[i]
        )
        h_hat[2 * i] = c0
        h_hat[2 * i + 1] = c1
    return h_hat


def _poly_add(a: list[int], b: list[int]) -> list[int]:
    return [(x + y) % Q for x, y in zip(a, b)]


def _poly_sub(a: list[int], b: list[int]) -> list[int]:
    return [(x - y) % Q for x, y in zip(a, b)]


def _vec_dot_ntt(u_hat: list[list[int]], v_hat: list[list[int]]) -> list[int]:
    acc = [0] * N
    for a, b in zip(u_hat, v_hat):
        acc = _poly_add(acc, multiply_ntts(a, b))
    return acc


def _gen_matrix_a(rho: bytes, k: int, transpose: bool = False) -> list[list[list[int]]]:
    mat: list[list[list[int]]] = []
    for i in range(k):
        row: list[list[int]] = []
        for j in range(k):
            # FIPS 203 Alg 13/14: A_hat[i, j] = SampleNTT(rho || j || i)
            seed = rho + (bytes([i, j]) if transpose else bytes([j, i]))
            row.append(sample_ntt(seed))
        mat.append(row)
    return mat


def kpke_keygen(d: bytes, params: MLKEMParams) -> tuple[bytes, bytes]:
    """FIPS 203 Algorithm 13: K-PKE.KeyGen(d)."""
    if len(d) != 32:
        raise ValueError("Seed d must be 32 bytes")
    rho, sigma = hash_g(d + bytes([params.k]))
    a_hat = _gen_matrix_a(rho, params.k, transpose=False)
    nonce = 0
    s: list[list[int]] = []
    for _ in range(params.k):
        s.append(sample_poly_cbd(params.eta1, prf(params.eta1, sigma, nonce)))
        nonce += 1
    e: list[list[int]] = []
    for _ in range(params.k):
        e.append(sample_poly_cbd(params.eta1, prf(params.eta1, sigma, nonce)))
        nonce += 1
    s_hat = [ntt(p) for p in s]
    e_hat = [ntt(p) for p in e]
    t_hat = [_poly_add(_vec_dot_ntt(a_hat[i], s_hat), e_hat[i]) for i in range(params.k)]
    ek_pke = b"".join(byte_encode(12, p) for p in t_hat) + rho
    dk_pke = b"".join(byte_encode(12, p) for p in s_hat)
    return ek_pke, dk_pke


def kpke_encrypt(ek_pke: bytes, m: bytes, r: bytes, params: MLKEMParams) -> bytes:
    """FIPS 203 Algorithm 14: K-PKE.Encrypt(ek_PKE, m, r)."""
    if len(m) != 32 or len(r) != 32:
        raise ValueError("m and r must be 32 bytes each")
    t_hat = [byte_decode(12, ek_pke[384 * i : 384 * (i + 1)]) for i in range(params.k)]
    rho = ek_pke[384 * params.k : 384 * params.k + 32]
    a_hat_t = _gen_matrix_a(rho, params.k, transpose=True)
    nonce = 0
    y: list[list[int]] = []
    for _ in range(params.k):
        y.append(sample_poly_cbd(params.eta1, prf(params.eta1, r, nonce)))
        nonce += 1
    e1: list[list[int]] = []
    for _ in range(params.k):
        e1.append(sample_poly_cbd(params.eta2, prf(params.eta2, r, nonce)))
        nonce += 1
    e2 = sample_poly_cbd(params.eta2, prf(params.eta2, r, nonce))
    y_hat = [ntt(p) for p in y]
    u = [_poly_add(ntt_inv(_vec_dot_ntt(a_hat_t[i], y_hat)), e1[i]) for i in range(params.k)]
    mu = [decompress(1, bit) for bit in byte_decode(1, m)]
    v = _poly_add(_poly_add(ntt_inv(_vec_dot_ntt(t_hat, y_hat)), e2), mu)
    c1 = b"".join(byte_encode(params.du, [compress(params.du, c) for c in p]) for p in u)
    c2 = byte_encode(params.dv, [compress(params.dv, c) for c in v])
    return c1 + c2


def kpke_decrypt(dk_pke: bytes, c: bytes, params: MLKEMParams) -> bytes:
    """FIPS 203 Algorithm 15: K-PKE.Decrypt(dk_PKE, c)."""
    c1_len = 32 * params.du * params.k
    c1, c2 = c[:c1_len], c[c1_len:]
    chunk = 32 * params.du
    u = [
        [decompress(params.du, x) for x in byte_decode(params.du, c1[i * chunk : (i + 1) * chunk])]
        for i in range(params.k)
    ]
    v = [decompress(params.dv, x) for x in byte_decode(params.dv, c2)]
    s_hat = [byte_decode(12, dk_pke[384 * i : 384 * (i + 1)]) for i in range(params.k)]
    u_hat = [ntt(p) for p in u]
    w = _poly_sub(v, ntt_inv(_vec_dot_ntt(s_hat, u_hat)))
    return byte_encode(1, [compress(1, coeff) for coeff in w])


def check_encapsulation_key(ek: bytes, param_name: str = "ML-KEM-768") -> bool:
    """FIPS 203 §7.2 Encapsulation key check (type + modulus check)."""
    params = PARAM_SETS[param_name]
    if len(ek) != params.ek_bytes:
        return False
    ek_poly_bytes = ek[: 384 * params.k]
    reencoded = b"".join(
        byte_encode(12, byte_decode(12, ek_poly_bytes[384 * i : 384 * (i + 1)]))
        for i in range(params.k)
    )
    return hmac.compare_digest(reencoded, ek_poly_bytes)


def check_decapsulation_key(dk: bytes, param_name: str = "ML-KEM-768") -> bool:
    """FIPS 203 §7.3 Decapsulation key check (type + hash + ek check)."""
    params = PARAM_SETS[param_name]
    if len(dk) != params.dk_bytes:
        return False
    k384 = 384 * params.k
    ek = dk[k384 : 2 * k384 + 32]
    h = dk[2 * k384 + 32 : 2 * k384 + 64]
    if not hmac.compare_digest(hash_h(ek), h):
        return False
    return check_encapsulation_key(ek, param_name)


def mlkem_keygen_internal(
    d: bytes, z: bytes, param_name: str = "ML-KEM-768"
) -> tuple[bytes, bytes]:
    """FIPS 203 Algorithm 16: ML-KEM.KeyGen_internal(d, z)."""
    if len(d) != 32 or len(z) != 32:
        raise ValueError("d and z must be 32 bytes each")
    params = PARAM_SETS[param_name]
    ek_pke, dk_pke = kpke_keygen(d, params)
    ek = ek_pke
    dk = dk_pke + ek + hash_h(ek) + z
    return ek, dk


def mlkem_encaps_internal(
    ek: bytes, m: bytes, param_name: str = "ML-KEM-768"
) -> tuple[bytes, bytes]:
    """FIPS 203 Algorithm 17: ML-KEM.Encaps_internal(ek, m) with §7.2 input check."""
    if len(m) != 32:
        raise ValueError("m must be 32 bytes")
    if not check_encapsulation_key(ek, param_name):
        raise ValueError("Invalid encapsulation key (FIPS 203 §7.2 check failed)")
    params = PARAM_SETS[param_name]
    k_shared, r = hash_g(m + hash_h(ek))
    c = kpke_encrypt(ek, m, r, params)
    return k_shared, c


def mlkem_decaps_internal(dk: bytes, c: bytes, param_name: str = "ML-KEM-768") -> bytes:
    """FIPS 203 Algorithm 18: ML-KEM.Decaps_internal(dk, c) with §7.3 checks and implicit rejection."""
    params = PARAM_SETS[param_name]
    if len(c) != params.ct_bytes:
        raise ValueError(f"Invalid ciphertext length: expected {params.ct_bytes}, got {len(c)}")
    if not check_decapsulation_key(dk, param_name):
        raise ValueError("Invalid decapsulation key (FIPS 203 §7.3 check failed)")
    k384 = 384 * params.k
    dk_pke = dk[:k384]
    ek_pke = dk[k384 : 2 * k384 + 32]
    h = dk[2 * k384 + 32 : 2 * k384 + 64]
    z = dk[2 * k384 + 64 : 2 * k384 + 96]
    m_prime = kpke_decrypt(dk_pke, c, params)
    k_prime, r_prime = hash_g(m_prime + h)
    k_bar = hash_j(z + c)
    c_prime = kpke_encrypt(ek_pke, m_prime, r_prime, params)
    valid = hmac.compare_digest(c, c_prime)
    # Branchless byte selection over the 32-byte shared secret
    mask = 0xFF if valid else 0x00
    inv_mask = mask ^ 0xFF
    return bytes((a & mask) | (b & inv_mask) for a, b in zip(k_prime, k_bar))


def mlkem_keygen(param_name: str = "ML-KEM-768") -> tuple[bytes, bytes]:
    """FIPS 203 Algorithm 19: ML-KEM.KeyGen()."""
    return mlkem_keygen_internal(os.urandom(32), os.urandom(32), param_name)


def mlkem_encaps(ek: bytes, param_name: str = "ML-KEM-768") -> tuple[bytes, bytes]:
    """FIPS 203 Algorithm 20: ML-KEM.Encaps(ek)."""
    return mlkem_encaps_internal(ek, os.urandom(32), param_name)


def mlkem_decaps(dk: bytes, c: bytes, param_name: str = "ML-KEM-768") -> bytes:
    """FIPS 203 Algorithm 21: ML-KEM.Decaps(dk, c)."""
    return mlkem_decaps_internal(dk, c, param_name)
