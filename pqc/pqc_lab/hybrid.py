# SPDX-License-Identifier: Apache-2.0
"""Hybrid Post-Quantum Key Exchange: TLS X25519MLKEM768 (RFC 10024) & X-Wing KEM."""

from __future__ import annotations

import hashlib
import os

from pqc.pqc_lab.mlkem import (
    PARAM_SETS,
    check_encapsulation_key,
    mlkem_decaps_internal,
    mlkem_encaps_internal,
    mlkem_keygen_internal,
)
from pqc.pqc_lab.x25519 import x25519, x25519_public_key

MLKEM768_EK_LEN = PARAM_SETS["ML-KEM-768"].ek_bytes  # 1184
MLKEM768_DK_LEN = PARAM_SETS["ML-KEM-768"].dk_bytes  # 2400
MLKEM768_CT_LEN = PARAM_SETS["ML-KEM-768"].ct_bytes  # 1088
X25519_LEN = 32

# TLS X25519MLKEM768 wire lengths (draft-ietf-tls-ecdhe-mlkem / RFC 10024)
TLS_CLIENT_SHARE_LEN = MLKEM768_EK_LEN + X25519_LEN  # 1216
TLS_SERVER_SHARE_LEN = MLKEM768_CT_LEN + X25519_LEN  # 1120
TLS_SHARED_SECRET_LEN = 64

# X-Wing label: "\.//^\" = 0x5c 0x2e 0x2f 0x2f 0x5e 0x5c
XWING_LABEL = b"\\.//^\\"


def tls_hybrid_client_keygen(
    mlkem_d: bytes | None = None,
    mlkem_z: bytes | None = None,
    x25519_sk: bytes | None = None,
) -> tuple[bytes, bytes]:
    """Generate (client_share, client_state) for TLS X25519MLKEM768.

    Wire order per RFC 10024: client_share = ek_MLKEM768 (1184B) || pk_X25519 (32B).
    """
    d = mlkem_d if mlkem_d is not None else os.urandom(32)
    z = mlkem_z if mlkem_z is not None else os.urandom(32)
    sk_x = x25519_sk if x25519_sk is not None else os.urandom(32)
    ek_m, dk_m = mlkem_keygen_internal(d, z, "ML-KEM-768")
    pk_x = x25519_public_key(sk_x)
    client_share = ek_m + pk_x
    client_state = dk_m + sk_x
    return client_share, client_state


def tls_hybrid_server_respond(
    client_share: bytes,
    mlkem_m: bytes | None = None,
    x25519_sk: bytes | None = None,
) -> tuple[bytes, bytes]:
    """Server side of TLS X25519MLKEM768.

    Wire order: server_share = ct_MLKEM768 (1088B) || pk_X25519 (32B).
    Shared secret: ss_MLKEM768 (32B) || ss_X25519 (32B).
    """
    if len(client_share) != TLS_CLIENT_SHARE_LEN:
        raise ValueError(f"Expected {TLS_CLIENT_SHARE_LEN}-byte client share, got {len(client_share)}")
    ek_m = client_share[:MLKEM768_EK_LEN]
    pk_x_client = client_share[MLKEM768_EK_LEN:]
    if not check_encapsulation_key(ek_m, "ML-KEM-768"):
        raise ValueError("Invalid ML-KEM-768 encapsulation key in client share")
    m = mlkem_m if mlkem_m is not None else os.urandom(32)
    sk_x = x25519_sk if x25519_sk is not None else os.urandom(32)
    ss_m, ct_m = mlkem_encaps_internal(ek_m, m, "ML-KEM-768")
    pk_x_server = x25519_public_key(sk_x)
    ss_x = x25519(sk_x, pk_x_client)
    if ss_x == b"\x00" * 32:
        raise ValueError("All-zero X25519 shared secret rejected")
    return ct_m + pk_x_server, ss_m + ss_x


def tls_hybrid_client_finish(client_state: bytes, server_share: bytes) -> bytes:
    """Client side completion of TLS X25519MLKEM768."""
    if len(client_state) != MLKEM768_DK_LEN + X25519_LEN:
        raise ValueError("Invalid client state length")
    if len(server_share) != TLS_SERVER_SHARE_LEN:
        raise ValueError(f"Expected {TLS_SERVER_SHARE_LEN}-byte server share, got {len(server_share)}")
    dk_m = client_state[:MLKEM768_DK_LEN]
    sk_x = client_state[MLKEM768_DK_LEN:]
    ct_m = server_share[:MLKEM768_CT_LEN]
    pk_x_server = server_share[MLKEM768_CT_LEN:]
    ss_m = mlkem_decaps_internal(dk_m, ct_m, "ML-KEM-768")
    ss_x = x25519(sk_x, pk_x_server)
    if ss_x == b"\x00" * 32:
        raise ValueError("All-zero X25519 shared secret rejected")
    return ss_m + ss_x


def xwing_combiner(ss_m: bytes, ss_x: bytes, ct_x: bytes, pk_x: bytes) -> bytes:
    """X-Wing combiner: SHA3-256(ss_M || ss_X || ct_X || pk_X || XWING_LABEL)."""
    if not (len(ss_m) == len(ss_x) == len(ct_x) == len(pk_x) == 32):
        raise ValueError("All X-Wing combiner inputs must be 32 bytes")
    return hashlib.sha3_256(ss_m + ss_x + ct_x + pk_x + XWING_LABEL).digest()


def xwing_expand_decapsulation_key(sk: bytes) -> tuple[bytes, bytes, bytes, bytes]:
    """Expand 32-byte X-Wing seed via SHAKE256(sk, 96) -> (dk_M, ek_M, sk_X, pk_X)."""
    if len(sk) != 32:
        raise ValueError("X-Wing seed sk must be 32 bytes")
    expanded = hashlib.shake_256(sk).digest(96)
    ek_m, dk_m = mlkem_keygen_internal(expanded[:32], expanded[32:64], "ML-KEM-768")
    sk_x = expanded[64:96]
    pk_x = x25519_public_key(sk_x)
    return dk_m, ek_m, sk_x, pk_x


def xwing_keygen_derand(sk: bytes) -> tuple[bytes, bytes]:
    """Deterministic X-Wing KeyGen from 32-byte seed sk -> (pk = ek_M || pk_X, sk)."""
    _, ek_m, _, pk_x = xwing_expand_decapsulation_key(sk)
    return ek_m + pk_x, sk


def xwing_encaps_derand(pk: bytes, eseed: bytes) -> tuple[bytes, bytes]:
    """Deterministic X-Wing Encaps from 64-byte eseed -> (ss, ct = ct_M || ct_X)."""
    if len(pk) != TLS_CLIENT_SHARE_LEN or len(eseed) != 64:
        raise ValueError("Expected 1216-byte pk and 64-byte eseed")
    ek_m, pk_x = pk[:MLKEM768_EK_LEN], pk[MLKEM768_EK_LEN:]
    ek_x_sk = eseed[32:64]
    ct_x = x25519_public_key(ek_x_sk)
    ss_x = x25519(ek_x_sk, pk_x)
    ss_m, ct_m = mlkem_encaps_internal(ek_m, eseed[:32], "ML-KEM-768")
    ss = xwing_combiner(ss_m, ss_x, ct_x, pk_x)
    return ss, ct_m + ct_x


def xwing_decaps(ct: bytes, sk: bytes) -> bytes:
    """X-Wing Decaps(ct, sk) -> 32-byte combined shared secret."""
    if len(ct) != TLS_SERVER_SHARE_LEN or len(sk) != 32:
        raise ValueError("Expected 1120-byte ct and 32-byte sk")
    dk_m, _, sk_x, pk_x = xwing_expand_decapsulation_key(sk)
    ct_m, ct_x = ct[:MLKEM768_CT_LEN], ct[MLKEM768_CT_LEN:]
    ss_m = mlkem_decaps_internal(dk_m, ct_m, "ML-KEM-768")
    ss_x = x25519(sk_x, ct_x)
    return xwing_combiner(ss_m, ss_x, ct_x, pk_x)
