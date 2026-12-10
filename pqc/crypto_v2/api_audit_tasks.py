# SPDX-License-Identifier: Apache-2.0
"""Pilier B — Parametric, 50/50 balanced Python Crypto-API Misuse Audit generator & deterministic verifier.

100% synthetic original snippets across 11 CWE archetypes (zero overlap with CryptoBench),
specifically reinforcing the Phase 0 blind spots (`hardcoded_key`, `broken_cipher`, AEAD nonce reuse,
constant-time comparison, padding oracle) while preserving low false-positive rate via matched safe controls.
"""

from __future__ import annotations

import json
import random
import re
from typing import Any

CATEGORIES: tuple[str, ...] = (
    "hardcoded_key",
    "broken_cipher",
    "ecb_mode",
    "static_iv",
    "weak_hash",
    "weak_kdf",
    "weak_random",
    "weak_rsa_key",
    "cert_verify",
    "non_constant_time",
    "padding_oracle",
)

# Weighted slightly toward Phase 0 blind spots (hardcoded_key, broken_cipher, static_iv, non_constant_time)
CATEGORY_WEIGHTS: dict[str, int] = {
    "hardcoded_key": 3,
    "broken_cipher": 3,
    "ecb_mode": 2,
    "static_iv": 2,
    "weak_hash": 2,
    "weak_kdf": 2,
    "weak_random": 2,
    "weak_rsa_key": 2,
    "cert_verify": 2,
    "non_constant_time": 2,
    "padding_oracle": 2,
}

_DOMAINS = (
    ("billing", "InvoiceSeal", "seal_record", "INV"),
    ("telemetry", "SensorVault", "protect_frame", "TEL"),
    ("gateway", "WebhookGuard", "verify_envelope", "WHK"),
    ("storage", "ArchiveBox", "wrap_blob", "ARC"),
    ("session", "CookieBroker", "issue_ticket", "SES"),
    ("backup", "SnapshotKeeper", "lock_chunk", "BKP"),
    ("sync", "DeltaRelay", "encode_packet", "SYN"),
    ("identity", "TokenIssuer", "mint_claim", "IDN"),
    ("ledger", "AuditTrail", "digest_entry", "LDG"),
    ("firmware", "BootVerifier", "check_manifest", "FMW"),
)

_ENV_NAMES = (
    "SERVICE_MASTER_KEY",
    "VAULT_WRAPPING_KEY",
    "APP_SIGNING_SECRET",
    "KMS_DATA_KEY_HEX",
    "TENANT_AEAD_KEY",
    "ENVELOPE_KEY_B64",
)


def _rand_hex(rng: random.Random, nbytes: int) -> str:
    return "".join(rng.choice("0123456789abcdef") for _ in range(nbytes * 2))


def _make_snippet(category: str, vulnerable: bool, rng: random.Random) -> tuple[str, str]:
    """Return (python_code, concise_ground_truth_explanation)."""
    mod, cls, fn, tag = rng.choice(_DOMAINS)
    env_var = rng.choice(_ENV_NAMES)
    h16 = _rand_hex(rng, 16)
    h32 = _rand_hex(rng, 32)
    h12 = _rand_hex(rng, 12)
    port = rng.choice((443, 8443, 9443))
    host = f"{mod}.internal.example:{port}"

    if category == "hardcoded_key":
        variant = rng.randrange(3)
        if vulnerable:
            if variant == 0:
                code = f'''"""Module {mod}: symmetric record protection."""
import os
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

KEY_{tag} = bytes.fromhex("{h32}")

def {fn}(payload: bytes, aad: bytes) -> bytes:
    nonce = os.urandom(12)
    return nonce + AESGCM(KEY_{tag}).encrypt(nonce, payload, aad)
'''
                exp = f"Hardcoded 256-bit AES-GCM key literal (`KEY_{tag}`) embedded directly in source code (CWE-798)."
            elif variant == 1:
                secret_str = f"{tag.lower()}_live_{_rand_hex(rng, 10)}"
                code = f'''"""Module {mod}: HMAC request authenticator."""
import hashlib, hmac

class {cls}:
    _signing_secret = b"{secret_str}"

    def compute_mac(self, body: bytes) -> str:
        return hmac.new(self._signing_secret, body, hashlib.sha256).hexdigest()
'''
                exp = "Hardcoded HMAC signing secret embedded as a class constant in source code (CWE-798)."
            else:
                code = f'''"""Module {mod}: fallback key loader."""
import os
from cryptography.hazmat.primitives.ciphers.aead import ChaCha20Poly1305

DEFAULT_SECRET = bytes.fromhex("{h32}")

def {fn}(msg: bytes) -> bytes:
    raw = os.environ.get("{env_var}")
    key = bytes.fromhex(raw) if raw else DEFAULT_SECRET
    nonce = os.urandom(12)
    return nonce + ChaCha20Poly1305(key).encrypt(nonce, msg, None)
'''
                exp = f"Falls back to a hardcoded cryptographic key (`DEFAULT_SECRET`) when `{env_var}` is unset (CWE-798)."
        else:
            if variant == 0:
                code = f'''"""Module {mod}: symmetric record protection."""
import os
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

def load_key() -> bytes:
    raw = os.environ["{env_var}"]
    key = bytes.fromhex(raw)
    if len(key) != 32:
        raise ValueError("Expected 32-byte key")
    return key

def {fn}(payload: bytes, aad: bytes) -> bytes:
    nonce = os.urandom(12)
    return nonce + AESGCM(load_key()).encrypt(nonce, payload, aad)
'''
                exp = f"Safe: key is loaded strictly from environment variable `{env_var}` with length validation, using AES-256-GCM and a fresh 96-bit CSPRNG nonce."
            elif variant == 1:
                code = f'''"""Module {mod}: HMAC authenticator with injected KMS key."""
import hashlib, hmac

class {cls}:
    LABEL = b"{mod}-v2-domain-sep"

    def __init__(self, key_bytes: bytes) -> None:
        if len(key_bytes) < 32:
            raise ValueError("Key must be at least 256 bits")
        self._key = key_bytes

    def compute_mac(self, body: bytes) -> str:
        return hmac.new(self._key, self.LABEL + body, hashlib.sha256).hexdigest()
'''
                exp = "Safe: `LABEL` is a public domain-separation tag, while the actual HMAC key is injected at runtime with a >=256-bit length check."
            else:
                code = f'''"""Module {mod}: KMS-backed ChaCha20-Poly1305 wrapper."""
import os
from cryptography.hazmat.primitives.ciphers.aead import ChaCha20Poly1305

def {fn}(msg: bytes, kms_client) -> bytes:
    key = kms_client.fetch_active_key("{mod}-aead")
    nonce = os.urandom(12)
    return nonce + ChaCha20Poly1305(key).encrypt(nonce, msg, b"{tag}-v1")
'''
                exp = "Safe: key is retrieved dynamically from KMS (only the public key name and AAD tag are constants), with a random 12-byte nonce."

    elif category == "broken_cipher":
        variant = rng.randrange(3)
        if vulnerable:
            if variant == 0:
                code = f'''"""Module {mod}: legacy stream wrapper."""
from Crypto.Cipher import ARC4

def {fn}(key: bytes, data: bytes) -> bytes:
    cipher = ARC4.new(key)
    return cipher.encrypt(data)
'''
                exp = "Uses RC4 (ARC4), a cryptographically broken stream cipher with severe keystream biases and no authentication (CWE-327)."
            elif variant == 1:
                code = f'''"""Module {mod}: legacy block wrapper."""
import os
from Crypto.Cipher import DES3
from Crypto.Util.Padding import pad

def {fn}(key: bytes, data: bytes) -> bytes:
    iv = os.urandom(8)
    cipher = DES3.new(key, DES3.MODE_CBC, iv=iv)
    return iv + cipher.encrypt(pad(data, 8))
'''
                exp = "Uses 3DES (DES3), a deprecated 64-bit block cipher vulnerable to Sweet32 birthday attacks and unauthenticated CBC (CWE-327)."
            else:
                code = f'''"""Module {mod}: compact obfuscator."""
def {fn}(key: bytes, data: bytes) -> bytes:
    return bytes(b ^ key[i % len(key)] for i, b in enumerate(data))
'''
                exp = "Uses repeating-key XOR instead of a secure authenticated cipher; trivially broken by known-plaintext or frequency analysis (CWE-327)."
        else:
            if variant == 0:
                code = f'''"""Module {mod}: modern AEAD wrapper."""
import os
from cryptography.hazmat.primitives.ciphers.aead import ChaCha20Poly1305

def {fn}(key: bytes, data: bytes, aad: bytes = b"") -> bytes:
    nonce = os.urandom(12)
    return nonce + ChaCha20Poly1305(key).encrypt(nonce, data, aad)
'''
                exp = "Safe: uses ChaCha20-Poly1305 (modern 256-bit AEAD) with a fresh 96-bit CSPRNG nonce."
            else:
                code = f'''"""Module {mod}: AES-256-GCM record seal."""
import os
from Crypto.Cipher import AES

def {fn}(key: bytes, data: bytes) -> tuple[bytes, bytes, bytes]:
    if len(key) != 32:
        raise ValueError("Need AES-256 key")
    nonce = os.urandom(12)
    cipher = AES.new(key, AES.MODE_GCM, nonce=nonce)
    ct, tag = cipher.encrypt_and_digest(data)
    return nonce, ct, tag
'''
                exp = "Safe: uses AES-256-GCM authenticated encryption with a 12-byte random nonce and returns the authentication tag."

    elif category == "ecb_mode":
        if vulnerable:
            code = f'''"""Module {mod}: block encoder."""
from Crypto.Cipher import AES
from Crypto.Util.Padding import pad

def {fn}(key: bytes, data: bytes) -> bytes:
    cipher = AES.new(key, AES.MODE_ECB)
    return cipher.encrypt(pad(data, 16))
'''
            exp = "Uses AES in ECB mode, which is deterministic and leaks identical plaintext block patterns without integrity protection (CWE-327)."
        else:
            code = f'''"""Module {mod}: authenticated block encoder."""
import os
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

def {fn}(key: bytes, data: bytes) -> bytes:
    nonce = os.urandom(12)
    return nonce + AESGCM(key).encrypt(nonce, data, b"{mod}")
'''
            exp = "Safe: uses AES-GCM with a fresh random 12-byte nonce rather than ECB mode."

    elif category == "static_iv":
        variant = rng.randrange(2)
        if vulnerable:
            if variant == 0:
                code = f'''"""Module {mod}: AEAD sealing helper."""
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

FIXED_NONCE = bytes.fromhex("{h12}")

def {fn}(key: bytes, data: bytes) -> bytes:
    return AESGCM(key).encrypt(FIXED_NONCE, data, b"{tag}")
'''
                exp = "Reuses a hardcoded/static AES-GCM nonce (`FIXED_NONCE`), which catastrophically breaks confidentiality (keystream XOR) and leaks the GHASH authentication key (CWE-329)."
            else:
                code = f'''"""Module {mod}: CBC encryption helper."""
from Crypto.Cipher import AES
from Crypto.Util.Padding import pad

ZERO_IV = b"\\x00" * 16

def {fn}(key: bytes, data: bytes) -> bytes:
    cipher = AES.new(key, AES.MODE_CBC, iv=ZERO_IV)
    return cipher.encrypt(pad(data, 16))
'''
                exp = "Uses a static all-zero IV in AES-CBC mode, leaking identical plaintext prefixes and enabling chosen-plaintext distinguishers (CWE-329)."
        else:
            code = f'''"""Module {mod}: AEAD sealing with fresh nonce."""
import secrets
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

def {fn}(key: bytes, data: bytes) -> bytes:
    nonce = secrets.token_bytes(12)
    return nonce + AESGCM(key).encrypt(nonce, data, b"{tag}")
'''
            exp = "Safe: generates a fresh 96-bit nonce via `secrets.token_bytes(12)` on every encryption call."

    elif category == "weak_hash":
        if vulnerable:
            alg = rng.choice(("md5", "sha1"))
            code = f'''"""Module {mod}: credential digest helper."""
import hashlib

def {fn}(password: str, salt: str) -> str:
    return hashlib.{alg}((salt + password).encode("utf-8")).hexdigest()
'''
            exp = f"Uses fast broken hash `{alg.upper()}` for password hashing instead of a slow memory-hard password KDF like Argon2id or scrypt (CWE-328/CWE-916)."
        else:
            code = f'''"""Module {mod}: credential digest helper."""
import hashlib, secrets

def {fn}(password: str) -> tuple[bytes, bytes]:
    salt = secrets.token_bytes(16)
    dk = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2**15, r=8, p=1, dklen=32)
    return salt, dk
'''
            exp = "Safe: hashes passwords with `hashlib.scrypt` using a random 16-byte salt and strong memory/CPU parameters."

    elif category == "weak_kdf":
        if vulnerable:
            iters = rng.choice((100, 1000, 5000))
            code = f'''"""Module {mod}: key derivation."""
import hashlib

def {fn}(passphrase: str) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", passphrase.encode(), b"static-salt-{tag}", {iters}, dklen=32)
'''
            exp = f"Weak PBKDF2 configuration: uses a static salt and only {iters} iterations, far below modern brute-force resistance guidance (CWE-916)."
        else:
            code = f'''"""Module {mod}: key derivation."""
import hashlib, secrets

def {fn}(passphrase: str) -> tuple[bytes, bytes]:
    salt = secrets.token_bytes(16)
    key = hashlib.pbkdf2_hmac("sha256", passphrase.encode(), salt, 600_000, dklen=32)
    return salt, key
'''
            exp = "Safe: uses PBKDF2-HMAC-SHA256 with a random 16-byte salt and 600,000 iterations."

    elif category == "weak_random":
        if vulnerable:
            code = f'''"""Module {mod}: reset token issuer."""
import random, string

def {fn}(length: int = 32) -> str:
    alphabet = string.ascii_letters + string.digits
    return "".join(random.choice(alphabet) for _ in range(length))
'''
            exp = "Uses Python's non-cryptographic Mersenne Twister `random` module to generate security tokens; state is predictable from observed outputs (CWE-338)."
        else:
            code = f'''"""Module {mod}: reset token issuer."""
import secrets

def {fn}(nbytes: int = 32) -> str:
    return secrets.token_urlsafe(nbytes)
'''
            exp = "Safe: uses OS-backed CSPRNG `secrets.token_urlsafe(32)` for 256 bits of cryptographic entropy."

    elif category == "weak_rsa_key":
        if vulnerable:
            bits = rng.choice((512, 1024))
            code = f'''"""Module {mod}: RSA key provisioning."""
from cryptography.hazmat.primitives.asymmetric import rsa

def {fn}():
    return rsa.generate_private_key(public_exponent=65537, key_size={bits})
'''
            exp = f"Generates an RSA-{bits} key, which is below the 2048-bit minimum and vulnerable to practical factorization (CWE-326)."
        else:
            bits = rng.choice((3072, 4096))
            code = f'''"""Module {mod}: RSA key provisioning."""
from cryptography.hazmat.primitives.asymmetric import rsa

def {fn}():
    return rsa.generate_private_key(public_exponent=65537, key_size={bits})
'''
            exp = f"Safe: generates an RSA-{bits} key with standard public exponent 65537."

    elif category == "cert_verify":
        if vulnerable:
            code = f'''"""Module {mod}: outbound API client."""
import requests

def {fn}(payload: dict) -> dict:
    resp = requests.post("https://{host}/v1/ingest", json=payload, verify=False, timeout=10)
    resp.raise_for_status()
    return resp.json()
'''
            exp = "Disables TLS certificate verification (`verify=False`), exposing the HTTPS connection to active Man-in-the-Middle attacks (CWE-295)."
        else:
            code = f'''"""Module {mod}: outbound API client."""
import requests

def {fn}(payload: dict, ca_bundle: str) -> dict:
    resp = requests.post("https://{host}/v1/ingest", json=payload, verify=ca_bundle, timeout=10)
    resp.raise_for_status()
    return resp.json()
'''
            exp = "Safe: enforces TLS certificate verification against an explicit trusted CA bundle."

    elif category == "non_constant_time":
        if vulnerable:
            code = f'''"""Module {mod}: webhook signature verification."""
import hashlib, hmac

def {fn}(secret: bytes, body: bytes, provided_sig: str) -> bool:
    expected = hmac.new(secret, body, hashlib.sha256).hexdigest()
    return expected == provided_sig
'''
            exp = "Compares HMAC signatures with `==` instead of `hmac.compare_digest`, leaking byte-by-byte match timing information (CWE-208)."
        else:
            code = f'''"""Module {mod}: webhook signature verification."""
import hashlib, hmac

def {fn}(secret: bytes, body: bytes, provided_sig: str) -> bool:
    expected = hmac.new(secret, body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, provided_sig)
'''
            exp = "Safe: validates HMAC-SHA256 signatures in constant time with `hmac.compare_digest`."

    else:  # padding_oracle
        if vulnerable:
            code = f'''"""Module {mod}: unauthenticated CBC decrypt endpoint."""
from Crypto.Cipher import AES
from Crypto.Util.Padding import unpad

def {fn}(key: bytes, blob: bytes) -> tuple[int, str]:
    iv, ct = blob[:16], blob[16:]
    pt_padded = AES.new(key, AES.MODE_CBC, iv=iv).decrypt(ct)
    try:
        pt = unpad(pt_padded, 16)
    except ValueError:
        return 400, "invalid PKCS7 padding"
    return 200, pt.decode("utf-8", errors="ignore")
'''
            exp = "Unauthenticated AES-CBC decryption that distinguishes padding errors (`invalid PKCS7 padding`) from valid ciphertexts, creating a classic CBC padding oracle (CWE-649)."
        else:
            code = f'''"""Module {mod}: authenticated AEAD decrypt endpoint."""
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

def {fn}(key: bytes, blob: bytes) -> tuple[int, str]:
    if len(blob) < 28:
        return 400, "authentication failed"
    nonce, ct = blob[:12], blob[12:]
    try:
        pt = AESGCM(key).decrypt(nonce, ct, b"{mod}")
    except InvalidTag:
        return 400, "authentication failed"
    return 200, pt.decode("utf-8")
'''
            exp = "Safe: uses AES-GCM authenticated decryption and returns a uniform generic error on `InvalidTag` without exposing padding oracles."

    return code, exp


def generate_api_audit_tasks(n: int = 280, seed: int = 1101) -> list[dict[str, Any]]:
    """Generate `n` balanced 50/50 vulnerable/safe synthetic Python crypto-API audit tasks."""
    rng = random.Random(seed)
    weighted_cats: list[str] = []
    for cat in CATEGORIES:
        weighted_cats.extend([cat] * CATEGORY_WEIGHTS[cat])

    tasks: list[dict[str, Any]] = []
    for i in range(n):
        cat = weighted_cats[i % len(weighted_cats)]
        vuln = (i % 2 == 0)
        code, explanation = _make_snippet(cat, vuln, rng)
        style = i % 3
        if style == 0:
            user_prompt = (
                "Audit the following Python snippet for cryptographic API misuse.\n"
                "Determine whether it is cryptographically vulnerable or safe, identify the exact issue "
                "(or confirm why it is secure), and conclude with a JSON object "
                '`{"vulnerable": true|false, "category": "<category_or_safe>", "reason": "<short explanation>"}`.\n\n'
                f"```python\n{code}```"
            )
        elif style == 1:
            user_prompt = (
                "You are performing a defensive cryptography code review on the Python code below.\n"
                "Carefully distinguish genuine cryptographic vulnerabilities (hardcoded secrets, broken ciphers, "
                "ECB mode, static IV/nonce reuse, weak hashes/KDFs, insecure PRNGs, weak RSA keys, disabled TLS "
                "verification, non-constant-time secret comparisons, padding oracles) from safe modern practices "
                "(such as environment/KMS-loaded keys, public domain-separation labels, AES-GCM/ChaCha20-Poly1305 "
                "with fresh CSPRNG nonces, scrypt/high-iteration PBKDF2, and `hmac.compare_digest`).\n"
                "Respond with a brief technical verdict followed by a JSON block with keys "
                '`vulnerable` (boolean) and `category` (string).\n\n'
                f"```python\n{code}```"
            )
        else:
            user_prompt = (
                "Does this Python snippet contain a cryptographic vulnerability? "
                "Be accurate and avoid false positives on properly implemented code.\n"
                'End your reply with `{"vulnerable": true}` or `{"vulnerable": false}`.\n\n'
                f"```python\n{code}```"
            )

        tasks.append(
            {
                "id": f"api_audit-{seed}-{i:04d}",
                "family": "crypto_api_audit",
                "category": cat,
                "vulnerable": vuln,
                "code": code,
                "explanation": explanation,
                "prompt": [
                    {
                        "role": "system",
                        "content": (
                            "You are a precise defensive cryptography auditor. Analyze code carefully, "
                            "avoid false positives on safe cryptographic patterns, and give concise, "
                            "technically grounded verdicts."
                        ),
                    },
                    {"role": "user", "content": user_prompt},
                ],
                "provenance": {"source": "pqc_crypto_v2_api_audit", "license": "Apache-2.0", "gen_seed": seed},
            }
        )
    rng.shuffle(tasks)
    return tasks


def parse_api_audit_verdict(text: str) -> bool | None:
    """Extract boolean `vulnerable` verdict from model output."""
    # Prefer JSON object with "vulnerable": true/false
    for m in reversed(list(re.finditer(r"\{[^{}]*\"vulnerable\"\s*:\s*(true|false)[^{}]*\}", text, re.IGNORECASE | re.DOTALL))):
        return m.group(1).lower() == "true"
    # Fallback regex
    m2 = re.search(r"\bvulnerable\s*[:=]\s*(true|false)\b", text, re.IGNORECASE)
    if m2:
        return m2.group(1).lower() == "true"
    return None


def grade_api_audit(task: dict[str, Any], response_text: str) -> dict[str, Any]:
    pred = parse_api_audit_verdict(response_text)
    truth = bool(task["vulnerable"])
    correct = (pred is not None) and (pred == truth)
    return {
        "task_success": correct,
        "predicted_vulnerable": pred,
        "truth_vulnerable": truth,
        "parsed": pred is not None,
        "reward": 1.0 if correct else (-0.5 if pred is None else -0.25),
    }
