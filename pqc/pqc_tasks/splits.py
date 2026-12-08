# SPDX-License-Identifier: Apache-2.0
"""Disjoint group splits (recall-vs-rediscovery anti-contamination) for train/val/test/fresh."""

from __future__ import annotations

T1_SPLITS = {
    "train": {
        "n_rings": [128, 512],
        "ranks": [1, 2, 5],
        "primes": [3329, 7681, 12289],
        "std_schemes": ["ML-KEM-512", "FrodoKEM-640"],
        "toy_dims": [(4, 9), (5, 11)],
        "toy_primes": [127, 197, 251],
        "auto_n": 8,
        "auto_primes": [97, 193, 257],
    },
    "eval": {
        "n_rings": [256, 1024],
        "ranks": [3, 4, 6],
        "primes": [3329, 65537, 8380417],
        "std_schemes": ["ML-KEM-768", "ML-KEM-1024", "FrodoKEM-976", "FrodoKEM-1344"],
        "toy_dims": [(6, 13), (7, 15)],
        "toy_primes": [257, 331, 401],
        "auto_n": 16,
        "auto_primes": [337, 641, 769],
    },
}

T2_SPLITS = {
    "train": {
        "papers": ["Paper2", "Paper3"],
        "machine_slice": (0, 40),
        "mutations": ["missing_hypothesis", "wrong_exponent", "non_standard_axiom"],
    },
    "eval": {
        "papers": ["Paper1", "Paper4"],
        "machine_slice": (40, 63),
        "mutations": [
            "galactic_vs_practical_conflation",
            "quantifier_or_direction_flip",
            "sis_modulus_violation",
            "non_standard_axiom",
        ],
    },
}

T3_SPLITS = {
    "train": {
        "targets": [
            "compress",
            "decompress",
            "byte_encode",
            "byte_decode",
            "sample_poly_cbd",
            "ntt",
            "multiply_ntts",
            "mlkem_keygen_internal",
            "mlkem_encaps_internal",
            "tls_hybrid_server_respond",
        ],
        "style": "A",
    },
    "eval": {
        "targets": [
            "sample_ntt",
            "ntt_inv",
            "check_encapsulation_key",
            "check_decapsulation_key",
            "mlkem_decaps_internal",
            "xwing_combiner",
        ],
        "style": "B",
    },
}

T4_SPLITS = {
    "train": {
        "domains": ["tls_gateway", "vpn_tunnel", "ssh_kex", "api_kms"],
    },
    "eval": {
        "domains": ["quic_edge", "mesh_mtls", "backup_vault", "hsm_envelope"],
    },
}


def split_bucket(split: str) -> str:
    """Map split name to disjoint pool: train -> 'train'; val/test/fresh -> 'eval'."""
    if split == "train":
        return "train"
    if split in ("val", "test", "fresh"):
        return "eval"
    raise ValueError(f"Unsupported split: {split}")
