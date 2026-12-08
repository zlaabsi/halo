# SPDX-License-Identifier: Apache-2.0
"""Pure-Python stdlib reference implementation of X25519 (RFC 7748)."""

from __future__ import annotations

import os

P = (1 << 255) - 19
A24 = 121665
BASE_POINT = bytes([9] + [0] * 31)


def clamp_scalar(k: bytes) -> int:
    if len(k) != 32:
        raise ValueError(f"X25519 scalar must be 32 bytes, got {len(k)}")
    b = bytearray(k)
    b[0] &= 248
    b[31] &= 127
    b[31] |= 64
    return int.from_bytes(b, "little")


def decode_u_coordinate(u: bytes) -> int:
    if len(u) != 32:
        raise ValueError(f"X25519 u-coordinate must be 32 bytes, got {len(u)}")
    b = bytearray(u)
    b[31] &= 127
    return int.from_bytes(b, "little") % P


def x25519(scalar_bytes: bytes, u_bytes: bytes) -> bytes:
    """RFC 7748 §5 Montgomery ladder scalar multiplication."""
    k = clamp_scalar(scalar_bytes)
    x_1 = decode_u_coordinate(u_bytes)
    x_2, z_2 = 1, 0
    x_3, z_3 = x_1, 1
    swap = 0
    for t in range(254, -1, -1):
        k_t = (k >> t) & 1
        swap ^= k_t
        if swap:
            x_2, x_3 = x_3, x_2
            z_2, z_3 = z_3, z_2
        swap = k_t
        a = (x_2 + z_2) % P
        aa = (a * a) % P
        b = (x_2 - z_2) % P
        bb = (b * b) % P
        e = (aa - bb) % P
        c = (x_3 + z_3) % P
        d = (x_3 - z_3) % P
        da = (d * a) % P
        cb = (c * b) % P
        x_3 = pow((da + cb) % P, 2, P)
        z_3 = (x_1 * pow((da - cb) % P, 2, P)) % P
        x_2 = (aa * bb) % P
        z_2 = (e * (aa + A24 * e)) % P
    if swap:
        x_2, x_3 = x_3, x_2
        z_2, z_3 = z_3, z_2
    res = (x_2 * pow(z_2, P - 2, P)) % P
    return res.to_bytes(32, "little")


def x25519_public_key(private_key: bytes) -> bytes:
    return x25519(private_key, BASE_POINT)


def x25519_keygen() -> tuple[bytes, bytes]:
    sk = os.urandom(32)
    return sk, x25519_public_key(sk)
