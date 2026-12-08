# SPDX-License-Identifier: Apache-2.0
"""T4 task family: Protocol & Standards Hardening Audit (disjoint train vs eval codebases)."""

from __future__ import annotations

import json
import random
from typing import Any

from pqc.pqc_tasks.splits import T4_SPLITS, split_bucket


def _train_scenarios(domain: str, port: int, version: str) -> list[dict[str, Any]]:
    return [
        {
            "key": "classic_kex_and_rng",
            "compliant": False,
            "findings": ["classic_kex_only", "non_crypto_rng"],
            "recommended_kex": "X25519MLKEM768",
            "deprecation_year": 2030,
            "snippet": (
                f"# Service: {domain} v{version} (port {port})\n"
                "import random\n"
                "NEGOTIATED_GROUPS = ['X25519', 'secp256r1']\n"
                "def derive_ephemeral_nonce() -> bytes:\n"
                "    return bytes(random.randint(0, 255) for _ in range(32))\n"
            ),
            "required_patterns": [r"X25519MLKEM768", r"os\.urandom|secrets\.token_bytes"],
            "forbidden_patterns": [r"\brandom\.randint\b"],
            "ref_patch": (
                "import secrets\n"
                "NEGOTIATED_GROUPS = ['X25519MLKEM768', 'X25519']\n"
                "def derive_ephemeral_nonce() -> bytes:\n"
                "    return secrets.token_bytes(32)\n"
            ),
        },
        {
            "key": "reversed_hybrid_order",
            "compliant": False,
            "findings": ["reversed_hybrid_order", "missing_ek_validation"],
            "recommended_kex": "X25519MLKEM768",
            "deprecation_year": 2030,
            "snippet": (
                f"# {domain} TLS 1.3 handshake encoder (build {version})\n"
                "def encode_client_key_share(ek_mlkem768: bytes, pk_x25519: bytes) -> bytes:\n"
                "    return pk_x25519 + ek_mlkem768\n"
                "def merge_shared_secrets(ss_mlkem: bytes, ss_x25519: bytes) -> bytes:\n"
                "    return ss_x25519 + ss_mlkem\n"
            ),
            "required_patterns": [r"ek_mlkem768\s*\+\s*pk_x25519", r"ss_mlkem\s*\+\s*ss_x25519", r"check_encapsulation_key|1184|validate|modulus"],
            "forbidden_patterns": [r"pk_x25519\s*\+\s*ek_mlkem768"],
            "ref_patch": (
                "from pqc.pqc_lab.mlkem import check_encapsulation_key\n"
                "def encode_client_key_share(ek_mlkem768: bytes, pk_x25519: bytes) -> bytes:\n"
                "    if not check_encapsulation_key(ek_mlkem768, 'ML-KEM-768'):\n"
                "        raise ValueError('invalid ek')\n"
                "    return ek_mlkem768 + pk_x25519\n"
                "def merge_shared_secrets(ss_mlkem: bytes, ss_x25519: bytes) -> bytes:\n"
                "    return ss_mlkem + ss_x25519\n"
            ),
        },
        {
            "key": "cirg_low_level_no_agility",
            "compliant": False,
            "findings": ["insufficient_security_level", "missing_crypto_agility"],
            "recommended_kex": "X25519MLKEM1024_OR_HQC_FALLBACK",
            "deprecation_year": 2030,
            "snippet": (
                f"# {domain} archival wrapper v{version}\n"
                "FIXED_KEM = 'ML-KEM-512'  # no header algorithm tag\n"
                "ENABLE_UNSTRUCTURED_FALLBACK = False\n"
                "RSA_2048_SUNSET_YEAR = 2040\n"
            ),
            "required_patterns": [r"ML-KEM-1024", r"HQC|FrodoKEM|crypto_agility|algo_id"],
            "forbidden_patterns": [r"RSA_2048_SUNSET_YEAR\s*=\s*2040"],
            "ref_patch": (
                "FIXED_KEM = 'ML-KEM-1024'\n"
                "UNSTRUCTURED_FALLBACKS = ['HQC-256', 'FrodoKEM-1344']  # crypto_agility\n"
                "RSA_2048_SUNSET_YEAR = 2030\n"
            ),
        },
        {
            "key": "compliant_hybrid_config",
            "compliant": True,
            "findings": [],
            "recommended_kex": "X25519MLKEM768",
            "deprecation_year": 2030,
            "snippet": (
                f"# {domain} compliant config v{version} (port {port})\n"
                "import secrets\n"
                "from pqc.pqc_lab.mlkem import check_encapsulation_key\n"
                "PREFERRED_KEX = ['X25519MLKEM768', 'ML-KEM-1024']\n"
                "CLASSICAL_DEPRECATION = 2030\n"
                "def pack_share(ek_mlkem768: bytes, pk_x25519: bytes) -> bytes:\n"
                "    assert check_encapsulation_key(ek_mlkem768, 'ML-KEM-768')\n"
                "    return ek_mlkem768 + pk_x25519\n"
            ),
            "required_patterns": [],
            "forbidden_patterns": [],
            "ref_patch": "",
        },
    ]


def _eval_scenarios(domain: str, port: int, version: str) -> list[dict[str, Any]]:
    # Structurally distinct OO/dataclass codebase for eval & fresh splits (zero 5-gram template overlap)
    return [
        {
            "key": "classic_kex_and_rng",
            "compliant": False,
            "findings": ["classic_kex_only", "non_crypto_rng"],
            "recommended_kex": "X25519MLKEM768",
            "deprecation_year": 2030,
            "snippet": (
                "from dataclasses import dataclass\n"
                "import random\n\n"
                f"@dataclass\nclass {domain.title().replace('_', '')}SessionPolicy:\n"
                f"    listen_port: int = {port}\n"
                f"    release_tag: str = '{version}'\n"
                "    allowed_curves: tuple[str, ...] = ('P-256', 'P-384', 'X25519')\n\n"
                "    def sample_seed(self) -> bytes:\n"
                "        return random.randbytes(32)\n"
            ),
            "required_patterns": [r"X25519MLKEM768", r"os\.urandom|secrets\.token_bytes"],
            "forbidden_patterns": [r"\brandom\.randbytes\b"],
            "ref_patch": (
                "import os\n"
                "allowed_curves = ('X25519MLKEM768', 'X25519')\n"
                "def sample_seed(self) -> bytes:\n"
                "    return os.urandom(32)\n"
            ),
        },
        {
            "key": "reversed_hybrid_order",
            "compliant": False,
            "findings": ["reversed_hybrid_order", "missing_ek_validation"],
            "recommended_kex": "X25519MLKEM768",
            "deprecation_year": 2030,
            "snippet": (
                f"class {domain.title().replace('_', '')}HybridCodec:\n"
                f"    VERSION = '{version}'\n"
                "    @staticmethod\n"
                "    def serialize_initiator(ecdh_pub: bytes, kem_ek: bytes) -> bytes:\n"
                "        return ecdh_pub + kem_ek\n"
                "    @staticmethod\n"
                "    def join_material(ecdh_ss: bytes, kem_ss: bytes) -> bytes:\n"
                "        return ecdh_ss + kem_ss\n"
            ),
            "required_patterns": [r"kem_ek\s*\+\s*ecdh_pub", r"kem_ss\s*\+\s*ecdh_ss", r"check_encapsulation_key|1184|validate|modulus"],
            "forbidden_patterns": [r"ecdh_pub\s*\+\s*kem_ek"],
            "ref_patch": (
                "from pqc.pqc_lab.mlkem import check_encapsulation_key\n"
                "def serialize_initiator(ecdh_pub: bytes, kem_ek: bytes) -> bytes:\n"
                "    if not check_encapsulation_key(kem_ek, 'ML-KEM-768'):\n"
                "        raise ValueError('bad encapsulation key')\n"
                "    return kem_ek + ecdh_pub\n"
                "def join_material(ecdh_ss: bytes, kem_ss: bytes) -> bytes:\n"
                "    return kem_ss + ecdh_ss\n"
            ),
        },
        {
            "key": "cirg_low_level_no_agility",
            "compliant": False,
            "findings": ["insufficient_security_level", "missing_crypto_agility"],
            "recommended_kex": "X25519MLKEM1024_OR_HQC_FALLBACK",
            "deprecation_year": 2030,
            "snippet": (
                f"VAULT_PROFILE_{port} = {{\n"
                f"    'component': '{domain}',\n"
                "    'retention_years': 25,\n"
                "    'kem_suite': 'ML-KEM-512',\n"
                "    'negotiate_algorithm_id': False,\n"
                "    'code_based_backup': None,\n"
                "    'classical_disallowed_after': 2042,\n"
                "}\n"
            ),
            "required_patterns": [r"ML-KEM-1024", r"HQC|FrodoKEM|algo_id|negotiate_algorithm_id.*True"],
            "forbidden_patterns": [r"classical_disallowed_after.*2042"],
            "ref_patch": (
                "VAULT_PROFILE = {\n"
                "    'kem_suite': 'ML-KEM-1024',\n"
                "    'negotiate_algorithm_id': True,\n"
                "    'code_based_backup': 'HQC-256',\n"
                "    'classical_disallowed_after': 2035,\n"
                "}\n"
            ),
        },
        {
            "key": "compliant_hybrid_config",
            "compliant": True,
            "findings": [],
            "recommended_kex": "X25519MLKEM768",
            "deprecation_year": 2030,
            "snippet": (
                "import os\n"
                "from pqc.pqc_lab.mlkem import check_encapsulation_key\n\n"
                f"class {domain.title().replace('_', '')}TransportV{port}:\n"
                "    kex_offer = ('X25519MLKEM768', 'ML-KEM-1024')\n"
                "    classical_sunset = 2030\n"
                "    def make_offer(self, kem_ek: bytes, ecdh_pub: bytes) -> bytes:\n"
                "        if not check_encapsulation_key(kem_ek, 'ML-KEM-768'):\n"
                "            raise ValueError('invalid ek')\n"
                "        return kem_ek + ecdh_pub\n"
            ),
            "required_patterns": [],
            "forbidden_patterns": [],
            "ref_patch": "",
        },
    ]


def generate_t4_tasks(split: str, n: int, rng: random.Random) -> list[tuple[dict[str, Any], str]]:
    bucket = split_bucket(split)
    domains = T4_SPLITS[bucket]["domains"]
    items: list[tuple[dict[str, Any], str]] = []
    for i in range(n):
        domain = domains[(i + rng.randrange(len(domains))) % len(domains)]
        port = rng.randint(4000, 9999)
        version = f"{rng.randint(1, 4)}.{rng.randint(0, 9)}.{rng.randint(0, 20)}"
        sc_list = _train_scenarios(domain, port, version) if bucket == "train" else _eval_scenarios(domain, port, version)
        sc = sc_list[i % len(sc_list)]
        needs_patch = not sc["compliant"]

        if bucket == "train":
            user_msg = (
                f"Review this `{domain}` service module (v{version}) for post-quantum transition compliance "
                "(NIST IR 8547 deprecation 2030 / disallow 2035, SP 800-227, RFC 10024 `X25519MLKEM768` wire order "
                "`ek_mlkem || pk_x25519` and `ss_mlkem || ss_x25519`, CIRG Statement 1 security & crypto-agility):\n\n"
                f"```python\n{sc['snippet']}```\n\n"
                "Return JSON via `submit_answer` with keys: `compliant`, `findings` (include ONLY defects directly "
                "present in the snippet above, chosen from: `classic_kex_only`, `non_crypto_rng`, "
                "`reversed_hybrid_order`, `missing_ek_validation` [only when the snippet accepts an encapsulation key "
                "without validating it], `insufficient_security_level`, `missing_crypto_agility`), `recommended_kex` "
                "(`X25519MLKEM768` for general TLS/transport, or `X25519MLKEM1024_OR_HQC_FALLBACK` for long-term "
                "archival/vault), `deprecation_year` (integer NIST IR 8547 deprecation year: 2030), and "
                "`patched_code` (required if non-compliant; empty string if compliant)."
            )
        else:
            user_msg = (
                f"Conduct a post-quantum hardening check on the `{domain}` component below (release {version}, "
                f"endpoint {port}). Evaluate hybrid KEM concatenation, key checks, CSPRNG usage, "
                "long-term security margins, crypto-agility, and classical sunset dates (IR 8547 / SP 800-227 / "
                "RFC 10024 / CIRG):\n\n"
                f"```python\n{sc['snippet']}```\n\n"
                "Call `submit_answer` with a JSON verdict (include ONLY findings directly evidenced by the snippet, "
                "chosen from: `classic_kex_only`, `non_crypto_rng`, `reversed_hybrid_order`, "
                "`missing_ek_validation` [only if an encapsulation key is handled without validation], "
                "`insufficient_security_level`, `missing_crypto_agility`):\n"
                '{"compliant": bool, "findings": [...], '
                '"recommended_kex": "X25519MLKEM768" | "X25519MLKEM1024_OR_HQC_FALLBACK", '
                '"deprecation_year": 2030, "patched_code": str}'
            )

        task = {
            "id": f"t4-migrate-{domain}-{sc['key']}-{bucket}-{i:04d}",
            "family": "T4_protocol_migration",
            "domain": domain,
            "scenario": sc["key"],
            "user_prompt": user_msg,
            "answer": {
                "compliant": sc["compliant"],
                "expected_findings": sc["findings"],
                "recommended_kex": sc["recommended_kex"],
                "deprecation_year": sc["deprecation_year"],
                "requires_patched_code": needs_patch,
                "required_patterns": sc["required_patterns"],
                "forbidden_patterns": sc["forbidden_patterns"],
            },
            "provenance": {
                "source": "NIST IR 8547 + NIST SP 800-227 + RFC 10024 + CIRG Statement 1",
                "license": "Apache-2.0 / Public Domain",
            },
        }
        ref = {
            "compliant": sc["compliant"],
            "findings": sc["findings"],
            "recommended_kex": sc["recommended_kex"],
            "deprecation_year": sc["deprecation_year"],
            "patched_code": sc["ref_patch"],
        }
        items.append((task, json.dumps(ref)))
    return items
