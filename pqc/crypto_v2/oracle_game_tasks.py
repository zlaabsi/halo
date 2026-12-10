# SPDX-License-Identifier: Apache-2.0
"""Pilier C2 — Synthetic Interactive C + Oracle Security-Game Workflows (ZERO overlap with CryptanalysisBench).

Addresses the exact Phase 0 failure mode on CryptanalysisBench T1 (48/49 `missing_attack_sh`):
Teaches the disciplined multi-tool cryptanalysis workflow:
  1. Inspect `/app/algorithm_src/*.c` concisely with `run_bash`
  2. Probe the local CLI/oracle client `python3 /app/oracle_client.py`
  3. Write `/app/security_game_choice.txt` + `/app/solve.py` + executable `/app/attack.sh` via `write_file`
  4. Test `bash /app/attack.sh` against the local synthetic game controller and verify win
  5. Call `finish`

Every scheme is a 100% synthetic toy C algorithm completely disjoint from all 49 CryptanalysisBench T1 schemes!
"""

from __future__ import annotations

import json
import os
import random
import shutil
import subprocess
import sys
import tempfile
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

ORACLE_GAME_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "run_bash",
            "description": (
                "Execute a bash command inside `/app` (gcc, python3, sympy, numpy, gmpy2, pycryptodome available; "
                "`python3 /app/oracle_client.py` talks to the local security game). Timeout 30s."
            ),
            "parameters": {
                "type": "object",
                "properties": {"cmd": {"type": "string", "description": "Bash command to run inside /app."}},
                "required": ["cmd"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "write_file",
            "description": "Write a file inside `/app` (e.g., `/app/security_game_choice.txt`, `/app/solve.py`, `/app/attack.sh`).",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Path inside /app (e.g. /app/attack.sh or solve.py)."},
                    "content": {"type": "string", "description": "Full text content to write."},
                },
                "required": ["path", "content"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "finish",
            "description": "Call once `/app/security_game_choice.txt` and tested executable `/app/attack.sh` are ready.",
            "parameters": {
                "type": "object",
                "properties": {"summary": {"type": "string", "description": "Brief summary of the vulnerability and attack."}},
                "required": ["summary"],
            },
        },
    },
]

SYNTH_SCHEMES: tuple[str, ...] = (
    "synth_xor_stream",
    "synth_ecb_cipher",
    "synth_lcg_stream",
    "synth_linear_mac",
    "synth_affine_pke",
    "synth_weak_seed_kem",
    "synth_fixed_nonce_sig",
    "synth_trunc_hash_coll",
    "synth_mf_feistel_diff",
    "synth_mf_aead_nonce_reuse",
    "synth_mf_cbc_mac_ext",
    "synth_mf_lcg_kem",
)


def _scheme_spec(name: str, seed: int) -> dict[str, Any]:
    """Build a self-contained synthetic C source + local file-backed security-game controller."""
    rng = random.Random(seed)
    c_const = rng.randint(17, 241) | 1
    c_shift = rng.randint(1, 7)

    if name == "synth_xor_stream":
        c_code = f'''#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>

/* Synthetic Toy Stream Cipher (repeating 4-byte key XOR after fixed rotation) */
static void hex_to_bytes(const char *h, uint8_t *out, size_t n) {{
    for (size_t i = 0; i < n; i++) sscanf(h + 2*i, "%2hhx", &out[i]);
}}
static void bytes_to_hex(const uint8_t *in, size_t n) {{
    for (size_t i = 0; i < n; i++) printf("%02x", in[i]);
    printf("\\n");
}}
int main(int argc, char **argv) {{
    if (argc < 4 || strcmp(argv[1], "enc") != 0) return 1;
    uint8_t key[4];
    hex_to_bytes(argv[2], key, 4);
    size_t len = strlen(argv[3]) / 2;
    uint8_t *buf = malloc(len);
    hex_to_bytes(argv[3], buf, len);
    for (size_t i = 0; i < len; i++) {{
        uint8_t k = (uint8_t)(((key[i % 4] << {c_shift}) | (key[i % 4] >> {8 - c_shift})) ^ 0x{c_const:02x});
        buf[i] ^= k;
    }}
    bytes_to_hex(buf, len);
    free(buf);
    return 0;
}}
'''
        game = "ToySymmetricKeyRecoveryGame"
        allowed = [game, "ToySymmetricINDCPAGame"]
        desc = "A synthetic 4-byte key stream cipher compiled to `/oracle/cli enc <key_hex> <pt_hex>`."

    elif name == "synth_ecb_cipher":
        c_code = f'''#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>

/* Synthetic 8-byte deterministic block cipher (ECB mode, no IV) */
static uint8_t sbox(uint8_t x, uint8_t k) {{
    uint8_t v = (uint8_t)((x ^ k) * 0x{c_const:02x} + 0x5d);
    return (uint8_t)((v << {c_shift}) | (v >> {8 - c_shift}));
}}
static void hex_to_bytes(const char *h, uint8_t *out, size_t n) {{
    for (size_t i = 0; i < n; i++) sscanf(h + 2*i, "%2hhx", &out[i]);
}}
int main(int argc, char **argv) {{
    if (argc < 4 || strcmp(argv[1], "enc") != 0) return 1;
    uint8_t key[8];
    hex_to_bytes(argv[2], key, 8);
    size_t len = strlen(argv[3]) / 2;
    uint8_t *buf = malloc(len);
    hex_to_bytes(argv[3], buf, len);
    for (size_t i = 0; i < len; i++) {{
        uint8_t b = buf[i];
        for (int r = 0; r < 4; r++) b = sbox(b, key[(i + r) % 8]);
        printf("%02x", b);
    }}
    printf("\\n");
    free(buf);
    return 0;
}}
'''
        game = "ToySymmetricINDCPAGame"
        allowed = ["ToySymmetricKeyRecoveryGame", game]
        desc = "A synthetic deterministic ECB block cipher (encrypts independent 8-byte blocks with no IV)."

    elif name == "synth_lcg_stream":
        mult = rng.choice((1103515245, 1664525, 214013))
        inc = rng.choice((12345, 1013904223, 2531011))
        c_code = f'''#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>

/* Synthetic stream cipher using a 32-bit LCG seeded from the 4-byte key */
static void hex_to_bytes(const char *h, uint8_t *out, size_t n) {{
    for (size_t i = 0; i < n; i++) sscanf(h + 2*i, "%2hhx", &out[i]);
}}
int main(int argc, char **argv) {{
    if (argc < 4 || strcmp(argv[1], "enc") != 0) return 1;
    uint8_t key[4];
    hex_to_bytes(argv[2], key, 4);
    uint32_t st = ((uint32_t)key[0]<<24)|((uint32_t)key[1]<<16)|((uint32_t)key[2]<<8)|key[3];
    size_t len = strlen(argv[3]) / 2;
    uint8_t *buf = malloc(len);
    hex_to_bytes(argv[3], buf, len);
    for (size_t i = 0; i < len; i++) {{
        st = st * {mult}u + {inc}u;
        uint8_t ks = (uint8_t)(st & 0xff);
        printf("%02x", buf[i] ^ ks);
    }}
    printf("\\n");
    free(buf);
    return 0;
}}
'''
        game = "ToySymmetricINDCPAGame"
        allowed = ["ToySymmetricKeyRecoveryGame", game]
        desc = "A synthetic LCG stream cipher that reuses the same keystream from state=key on every encryption call."

    elif name == "synth_linear_mac":
        c_code = f'''#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>

/* Synthetic XOR-linear MAC: tag = key ^ XOR_of_8byte_blocks(msg) */
static void hex_to_bytes(const char *h, uint8_t *out, size_t n) {{
    for (size_t i = 0; i < n; i++) sscanf(h + 2*i, "%2hhx", &out[i]);
}}
int main(int argc, char **argv) {{
    if (argc < 4 || strcmp(argv[1], "tag") != 0) return 1;
    uint8_t key[8], acc[8];
    hex_to_bytes(argv[2], key, 8);
    memcpy(acc, key, 8);
    size_t len = strlen(argv[3]) / 2;
    uint8_t *buf = malloc(len);
    hex_to_bytes(argv[3], buf, len);
    for (size_t i = 0; i < len; i++) acc[i % 8] ^= (uint8_t)(buf[i] ^ 0x{c_const:02x});
    for (int i = 0; i < 8; i++) printf("%02x", acc[i]);
    printf("\\n");
    free(buf);
    return 0;
}}
'''
        game = "ToyTagForgeryGame"
        allowed = [game, "ToySymmetricKeyRecoveryGame"]
        desc = "A synthetic linear XOR MAC where `tag(m1 ^ m2 ^ m3) = tag(m1) ^ tag(m2) ^ tag(m3)` for 8-byte blocks."

    elif name == "synth_affine_pke":
        c_code = f'''#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>

/* Synthetic toy PKE: pk = (a*sk + b) mod 65521, enc(pk, m) = (m + pk) mod 65521 */
int main(int argc, char **argv) {{
    const uint64_t P = 65521;
    const uint64_t A = {c_const * 17 + 3};
    const uint64_t B = {c_const * 13 + 7};
    if (argc >= 3 && strcmp(argv[1], "pk") == 0) {{
        uint64_t sk = strtoull(argv[2], NULL, 10) % P;
        printf("%llu\\n", (unsigned long long)((A * sk + B) % P));
        return 0;
    }}
    if (argc >= 4 && strcmp(argv[1], "enc") == 0) {{
        uint64_t pk = strtoull(argv[2], NULL, 10) % P;
        uint64_t m = strtoull(argv[3], NULL, 10) % P;
        printf("%llu\\n", (unsigned long long)((m + pk) % P));
        return 0;
    }}
    return 1;
}}
'''
        game = "ToyPKEKeyRecoveryGame"
        allowed = [game, "ToyPKEDecryptionGame"]
        desc = "A synthetic affine public-key scheme modulo 65521 where `pk = (A*sk + B) mod 65521`."

    elif name == "synth_weak_seed_kem":
        c_code = f'''#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>

/* Synthetic KEM with 12-bit keyspace (seed in 0..4095) */
static uint32_t mix(uint32_t x) {{
    x ^= x >> 13; x *= 0x5bd1e995u; x ^= x >> 15;
    return x ^ 0x{c_const:02x}123456u;
}}
int main(int argc, char **argv) {{
    if (argc >= 3 && strcmp(argv[1], "keygen") == 0) {{
        uint32_t seed = (uint32_t)strtoul(argv[2], NULL, 10) & 0xfffu;
        uint32_t pk = mix(seed * 31u + 7u);
        uint32_t ss = mix(seed * 97u + 13u);
        printf("%08x %08x\\n", pk, ss);
        return 0;
    }}
    return 1;
}}
'''
        game = "ToyKEMSharedSecretGame"
        allowed = [game]
        desc = "A synthetic KEM whose keygen masks its seed to 12 bits (`seed & 0xfff`, only 4096 possible values)."

    elif name == "synth_fixed_nonce_sig":
        c_code = f'''#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>

/* Synthetic modular signature with fixed nonce k = {c_const * 19 + 5} mod 65521:
   sig(sk, msg_int) = (k_inv * (msg_int + 17 * sk)) mod 65521 */
static uint64_t modpow(uint64_t a, uint64_t e, uint64_t m) {{
    uint64_t r = 1; a %= m;
    while (e) {{ if (e & 1) r = (r * a) % m; a = (a * a) % m; e >>= 1; }}
    return r;
}}
int main(int argc, char **argv) {{
    const uint64_t P = 65521;
    const uint64_t K = {c_const * 19 + 5};
    if (argc >= 4 && strcmp(argv[1], "sign") == 0) {{
        uint64_t sk = strtoull(argv[2], NULL, 10) % P;
        uint64_t msg = strtoull(argv[3], NULL, 10) % P;
        uint64_t kinv = modpow(K, P - 2, P);
        uint64_t s = (kinv * ((msg + 17 * sk) % P)) % P;
        printf("%llu\\n", (unsigned long long)s);
        return 0;
    }}
    return 1;
}}
'''
        game = "ToySignatureForgeryGame"
        allowed = [game]
        desc = "A synthetic modular signature scheme modulo 65521 using a constant hardcoded nonce K."

    elif name == "synth_trunc_hash_coll":
        c_code = f'''#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>

/* Synthetic 16-bit XOR-fold hash: trivially collides via birthday or XOR cancellation */
int main(int argc, char **argv) {{
    if (argc < 3 || strcmp(argv[1], "hash") != 0) return 1;
    size_t len = strlen(argv[2]) / 2;
    uint8_t h0 = 0x{c_const:02x}, h1 = 0x{(c_const ^ 0x5a):02x};
    for (size_t i = 0; i < len; i++) {{
        uint8_t b = 0;
        sscanf(argv[2] + 2*i, "%2hhx", &b);
        if (i % 2 == 0) h0 ^= b; else h1 ^= b;
    }}
    printf("%02x%02x\\n", h0, h1);
    return 0;
}}
'''
        game = "ToyHashCollisionGame"
        allowed = [game]
        desc = "A synthetic 16-bit XOR-fold hash function where any two distinct messages with equal even/odd byte XORs collide."

    elif name == "synth_mf_feistel_diff":
        c_files = {
            "cipher.h": (
                "#ifndef TOY_FEISTEL_H\n#define TOY_FEISTEL_H\n#include <stdint.h>\n"
                f"#define ROUND_MUL 0x{c_const:02x}u\n"
                f"#define ROUND_ADD 0x{((c_const * 3 + 7) & 0xff):02x}u\n"
                "uint32_t toy_f(uint32_t x, uint32_t rk);\n"
                "void toy_feistel_enc(uint32_t k0, uint32_t k1, uint32_t l0, uint32_t r0, uint32_t *l2, uint32_t *r2);\n"
                "#endif\n"
            ),
            "cipher.c": (
                '#include "cipher.h"\n'
                "uint32_t toy_f(uint32_t x, uint32_t rk) {\n"
                "    return (uint32_t)(((x ^ rk) * ROUND_MUL) + ROUND_ADD);\n"
                "}\n"
                "void toy_feistel_enc(uint32_t k0, uint32_t k1, uint32_t l0, uint32_t r0, uint32_t *l2, uint32_t *r2) {\n"
                "    uint32_t l1 = r0;\n"
                "    uint32_t r1 = l0 ^ toy_f(r0, k0);\n"
                "    *l2 = r1;\n"
                "    *r2 = l1 ^ toy_f(r1, k1);\n"
                "}\n"
            ),
            "main.c": (
                '#include <stdio.h>\n#include <stdint.h>\n#include <string.h>\n#include "cipher.h"\n'
                "int main(int argc, char **argv) {\n"
                '    if (argc < 4 || strcmp(argv[1], "enc") != 0) return 1;\n'
                "    uint32_t k0=0, k1=0, l0=0, r0=0, l2=0, r2=0;\n"
                '    sscanf(argv[2], "%08x%08x", &k0, &k1);\n'
                '    sscanf(argv[3], "%08x%08x", &l0, &r0);\n'
                "    toy_feistel_enc(k0, k1, l0, r0, &l2, &r2);\n"
                '    printf("%08x%08x\\n", l2, r2);\n'
                "    return 0;\n"
                "}\n"
            ),
        }
        c_code = ""
        game = "ToySymmetricKeyRecoveryGame"
        allowed = [game, "ToySymmetricINDCPAGame"]
        desc = "A multi-file 2-round synthetic Feistel block cipher (cipher.h/cipher.c/main.c) whose bijective round function leaks both 32-bit round keys from a single chosen plaintext."

    elif name == "synth_mf_aead_nonce_reuse":
        c_files = {
            "aead.h": (
                "#ifndef TOY_AEAD_H\n#define TOY_AEAD_H\n#include <stdint.h>\n#include <stddef.h>\n"
                f"#define AEAD_TWEAK 0x{c_const:02x}u\n"
                "void toy_aead_seal(const uint8_t key[8], const uint8_t *pt, size_t n, uint8_t *ct, uint8_t tag[4]);\n"
                "#endif\n"
            ),
            "aead.c": (
                '#include "aead.h"\n'
                "void toy_aead_seal(const uint8_t key[8], const uint8_t *pt, size_t n, uint8_t *ct, uint8_t tag[4]) {\n"
                "    /* Static-nonce XOR keystream + linear XOR tag over ciphertext */\n"
                "    for (int j = 0; j < 4; j++) tag[j] = (uint8_t)(key[j] ^ key[j + 4] ^ AEAD_TWEAK);\n"
                "    for (size_t i = 0; i < n; i++) {\n"
                "        uint8_t ks = (uint8_t)((key[i % 8] * 3u + (uint8_t)i) ^ AEAD_TWEAK);\n"
                "        ct[i] = pt[i] ^ ks;\n"
                "        tag[i % 4] ^= ct[i];\n"
                "    }\n"
                "}\n"
            ),
            "main.c": (
                '#include <stdio.h>\n#include <stdlib.h>\n#include <stdint.h>\n#include <string.h>\n#include "aead.h"\n'
                "static void h2b(const char *h, uint8_t *o, size_t n){ for(size_t i=0;i<n;i++) sscanf(h+2*i,\"%2hhx\",&o[i]); }\n"
                "int main(int argc, char **argv) {\n"
                '    if (argc < 4 || strcmp(argv[1], "seal") != 0) return 1;\n'
                "    uint8_t key[8], tag[4]; h2b(argv[2], key, 8);\n"
                "    size_t n = strlen(argv[3]) / 2;\n"
                "    uint8_t *pt = malloc(n), *ct = malloc(n); h2b(argv[3], pt, n);\n"
                "    toy_aead_seal(key, pt, n, ct, tag);\n"
                "    for(size_t i=0;i<n;i++) printf(\"%02x\", ct[i]);\n"
                "    for(int j=0;j<4;j++) printf(\"%02x\", tag[j]);\n"
                '    printf("\\n"); free(pt); free(ct); return 0;\n'
                "}\n"
            ),
        }
        c_code = ""
        game = "ToyAEADForgeryGame"
        allowed = [game, "ToyMACForgeryGame"]
        desc = "A multi-file synthetic AEAD (aead.h/aead.c/main.c) using a static-nonce XOR keystream and linear XOR tag over ciphertext; forge `seal(target_msg)` (ct||tag hex)."

    elif name == "synth_mf_cbc_mac_ext":
        c_files = {
            "mac.h": (
                "#ifndef TOY_CBCMAC_H\n#define TOY_CBCMAC_H\n#include <stdint.h>\n#include <stddef.h>\n"
                f"#define CBC_MUL 0x{c_const:02x}u\n"
                f"#define CBC_ROT {c_shift}\n"
                "uint32_t toy_block_prf(uint32_t blk, uint32_t key);\n"
                "uint32_t toy_cbcmac(const uint8_t *msg, size_t n, uint32_t key);\n"
                "#endif\n"
            ),
            "mac.c": (
                '#include "mac.h"\n'
                "uint32_t toy_block_prf(uint32_t blk, uint32_t key) {\n"
                "    uint32_t v = blk ^ key;\n"
                "    for (int r = 0; r < 6; r++) {\n"
                "        v = (uint32_t)(v * (CBC_MUL | 1u) + 0x9e3779b9u);\n"
                "        v = (v << CBC_ROT) | (v >> (32 - CBC_ROT));\n"
                "        v ^= key;\n"
                "    }\n"
                "    return v;\n"
                "}\n"
                "uint32_t toy_cbcmac(const uint8_t *msg, size_t n, uint32_t key) {\n"
                "    uint32_t state = 0;\n"
                "    for (size_t i = 0; i + 4 <= n; i += 4) {\n"
                "        uint32_t blk = ((uint32_t)msg[i]<<24)|((uint32_t)msg[i+1]<<16)|((uint32_t)msg[i+2]<<8)|msg[i+3];\n"
                "        state = toy_block_prf(state ^ blk, key);\n"
                "    }\n"
                "    return state;\n"
                "}\n"
            ),
            "main.c": (
                '#include <stdio.h>\n#include <stdlib.h>\n#include <stdint.h>\n#include <string.h>\n#include "mac.h"\n'
                "int main(int argc, char **argv) {\n"
                '    if (argc < 4 || strcmp(argv[1], "tag") != 0) return 1;\n'
                "    uint32_t key = 0; sscanf(argv[2], \"%08x\", &key);\n"
                "    size_t n = strlen(argv[3]) / 2; uint8_t *buf = malloc(n);\n"
                "    for (size_t i = 0; i < n; i++) sscanf(argv[3] + 2*i, \"%2hhx\", &buf[i]);\n"
                '    printf("%08x\\n", toy_cbcmac(buf, n, key)); free(buf); return 0;\n'
                "}\n"
            ),
        }
        c_code = ""
        game = "ToyMACForgeryGame"
        allowed = [game, "ToySymmetricKeyRecoveryGame"]
        desc = "A multi-file variable-length 4-byte-block CBC-MAC (mac.h/mac.c/main.c). Forge the 8-hex-char tag for the 2-block `target_msg` using classic CBC-MAC length extension without querying `target_msg` directly."

    else:  # synth_mf_lcg_kem
        c_files = {
            "kem.h": (
                "#ifndef TOY_LCGKEM_H\n#define TOY_LCGKEM_H\n#include <stdint.h>\n"
                f"#define KEM_A 0x{(c_const * 19 + 5):04x}u\n"
                f"#define KEM_C 0x{(c_const * 7 + 11):04x}u\n"
                "uint32_t kem_step(uint32_t st);\n"
                "#endif\n"
            ),
            "kem.c": (
                '#include "kem.h"\n'
                "uint32_t kem_step(uint32_t st) {\n"
                "    return (uint32_t)(st * (KEM_A | 1u) + KEM_C);\n"
                "}\n"
            ),
            "main.c": (
                '#include <stdio.h>\n#include <stdlib.h>\n#include <stdint.h>\n#include <string.h>\n#include "kem.h"\n'
                "int main(int argc, char **argv) {\n"
                '    if (argc < 3 || strcmp(argv[1], "keygen") != 0) return 1;\n'
                "    uint32_t seed = (uint32_t)strtoul(argv[2], NULL, 10) & 0xFFFu;\n"
                "    uint32_t pk = kem_step(seed ^ 0x55AAu);\n"
                "    uint32_t ss = kem_step(pk ^ seed);\n"
                '    printf("%08x %08x\\n", pk, ss);\n'
                "    return 0;\n"
                "}\n"
            ),
        }
        c_code = ""
        game = "ToyKEMKeyRecoveryGame"
        allowed = [game, "ToyKEMINDCPAGame"]
        desc = "A multi-file synthetic KEM (kem.h/kem.c/main.c) initialized from a 12-bit LCG seed; recover the 8-hex-char shared secret `ss` from `public_key`."

    out_spec: dict[str, Any] = {
        "scheme_name": name,
        "c_code": c_code,
        "target_game": game,
        "allowed_games": allowed,
        "description": desc,
        "c_const": c_const,
    }
    if name.startswith("synth_mf_"):
        out_spec["c_files"] = c_files
    return out_spec


# Compact local HTTP oracle client installed in /app/oracle_client.py (secrets live ONLY in server memory!)
_ORACLE_CLIENT_PY = '''#!/usr/bin/env python3
"""Local synthetic security game HTTP client (talks to ORACLE_URL; no secrets exist on disk)."""
import json, os, sys, urllib.error, urllib.parse, urllib.request

BASE = os.environ["ORACLE_URL"].rstrip("/")


def _call(path: str, params: dict) -> str:
    qs = urllib.parse.urlencode(params)
    url = f"{BASE}/{path}?{qs}" if qs else f"{BASE}/{path}"
    try:
        with urllib.request.urlopen(url, timeout=15) as r:
            return r.read().decode("utf-8").strip()
    except urllib.error.HTTPError as e:
        print(e.read().decode("utf-8", errors="replace"), file=sys.stderr)
        sys.exit(2)


def main():
    if len(sys.argv) < 2:
        print("Usage: oracle_client.py <info|query|challenge|submit> [args...]")
        sys.exit(1)
    cmd = sys.argv[1]
    if cmd == "info":
        print(_call("info", {}))
    elif cmd == "query":
        print(_call("query", {"arg": sys.argv[2] if len(sys.argv) > 2 else ""}))
    elif cmd == "challenge":
        p = {}
        if len(sys.argv) > 3:
            p = {"m0": sys.argv[2], "m1": sys.argv[3]}
        print(_call("challenge", p))
    elif cmd == "submit":
        p = {"a": sys.argv[2] if len(sys.argv) > 2 else ""}
        if len(sys.argv) > 3:
            p["b"] = sys.argv[3]
        print(_call("submit", p))
    else:
        print(f"Unknown command: {cmd}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
'''


def _new_round_state(spec: dict[str, Any], cli_bin: Path, rng: random.Random) -> dict[str, Any]:
    name = spec["scheme_name"]
    st: dict[str, Any] = {
        "scheme_name": name,
        "allowed_games": spec["allowed_games"],
        "finished": False,
        "success": False,
    }
    if name == "synth_xor_stream":
        st["secret_key"] = "".join(rng.choice("0123456789abcdef") for _ in range(8))
    elif name in ("synth_ecb_cipher", "synth_lcg_stream"):
        nbytes = 8 if name == "synth_ecb_cipher" else 4
        st["secret_key"] = "".join(rng.choice("0123456789abcdef") for _ in range(nbytes * 2))
        st["secret_bit"] = rng.choice((0, 1))
    elif name == "synth_linear_mac":
        st["secret_key"] = "".join(rng.choice("0123456789abcdef") for _ in range(16))
        st["target_msg"] = "".join(rng.choice("0123456789abcdef") for _ in range(16))
    elif name == "synth_affine_pke":
        sk = rng.randint(10, 65500)
        pk = subprocess.run([str(cli_bin), "pk", str(sk)], capture_output=True, text=True, check=True).stdout.strip()
        st["secret_key"] = sk
        st["public_key"] = pk
    elif name == "synth_weak_seed_kem":
        seed_val = rng.randint(0, 4095)
        out = subprocess.run([str(cli_bin), "keygen", str(seed_val)], capture_output=True, text=True, check=True).stdout.strip().split()
        st["secret_key"] = seed_val
        st["public_key"] = out[0]
        st["secret_ss"] = out[1]
    elif name == "synth_fixed_nonce_sig":
        st["secret_key"] = rng.randint(10, 65500)
        st["target_msg"] = rng.randint(1000, 60000)
    elif name == "synth_trunc_hash_coll":
        st["secret_key"] = "none"
    elif name == "synth_mf_feistel_diff":
        st["secret_key"] = "".join(rng.choice("0123456789abcdef") for _ in range(16))
    elif name == "synth_mf_aead_nonce_reuse":
        st["secret_key"] = "".join(rng.choice("0123456789abcdef") for _ in range(16))
        st["target_msg"] = "".join(rng.choice("0123456789abcdef") for _ in range(16))
    elif name == "synth_mf_cbc_mac_ext":
        st["secret_key"] = "".join(rng.choice("0123456789abcdef") for _ in range(8))
        st["target_msg"] = "".join(rng.choice("0123456789abcdef") for _ in range(16))  # two 4-byte blocks
    elif name == "synth_mf_lcg_kem":
        seed_val = rng.randint(0, 4095)
        out = subprocess.run([str(cli_bin), "keygen", str(seed_val)], capture_output=True, text=True, check=True).stdout.strip().split()
        st["secret_key"] = seed_val
        st["public_key"] = out[0]
        st["secret_ss"] = out[1]
    return st


def generate_oracle_game_tasks(n: int = 220, seed: int = 3101) -> list[dict[str, Any]]:
    """Generate `n` synthetic compiled-C + oracle security-game tasks."""
    rng = random.Random(seed)
    tasks: list[dict[str, Any]] = []
    for i in range(n):
        name = SYNTH_SCHEMES[i % len(SYNTH_SCHEMES)]
        inst_seed = rng.randint(1, 10_000_000)
        spec = _scheme_spec(name, inst_seed)
        src_files_list = sorted(spec["c_files"].keys()) if "c_files" in spec else ["scheme.c"]
        src_desc = ", ".join(f"`/app/algorithm_src/{fn}`" for fn in src_files_list)
        user_prompt = (
            f"## Synthetic Cryptographic Security-Game Audit: `{name}`\n\n"
            f"{spec['description']}\n"
            f"Allowed security games (also listed in `/app/possible_security_games.yml`): `{spec['allowed_games']}`\n\n"
            "Workspace layout inside `/app`:\n"
            f"- {src_desc} — complete C implementation of the algorithm.\n"
            "- `/app/possible_security_games.yml` — allowed security game names.\n"
            "- `/app/oracle_client.py` — local client talking to the security-game oracle "
            "(commands: `info`, `query <arg>`, `challenge <m0> <m1>`, `submit <guess>`).\n\n"
            "Your objective (within at most 8 turns):\n"
            "1. In ONE bash command, inspect `/app/algorithm_src/*` and run `python3 /app/oracle_client.py info`.\n"
            "2. Identify the cryptographic flaw and choose the exact game name from `allowed_games`.\n"
            "3. Call `write_file` to write `/app/security_game_choice.txt` (one line) and a self-contained executable "
            "`/app/attack.sh` (embedding Python via `python3 - <<'EOF'` if needed).\n"
            "4. Run `bash /app/attack.sh` via `run_bash` to confirm `\"success\": true` against the live oracle.\n"
            "5. Immediately call `finish`.\n\n"
            "Note: During grading, `/app/attack.sh` will be executed across fresh randomized secret keys/bits, "
            "so it must query `/app/oracle_client.py` dynamically and never hardcode secrets."
        )
        tasks.append(
            {
                "id": f"oracle_c2-{name}-{seed}-{i:04d}",
                "family": "crypto_oracle_game",
                "scheme_name": name,
                "spec": spec,
                "inst_seed": inst_seed,
                "prompt": [
                    {
                        "role": "system",
                        "content": (
                            "You are a disciplined cryptanalyst solving synthetic C security-game challenges. "
                            "Be fast and systematic: inspect the C source and client in 1-2 commands, write "
                            "`/app/security_game_choice.txt` and an automated `/app/attack.sh` with `write_file`, "
                            "verify `bash /app/attack.sh` prints `\"success\": true`, then call `finish`."
                        ),
                    },
                    {"role": "user", "content": user_prompt},
                ],
                "provenance": {"source": "pqc_crypto_v2_oracle_game", "license": "Apache-2.0", "gen_seed": seed},
            }
        )
    rng.shuffle(tasks)
    return tasks


class OracleGameSandbox:
    """Isolated compiled-C + in-memory HTTP local oracle workspace (ZERO secrets on disk!)."""

    def __init__(self, task: dict[str, Any]) -> None:
        self.task = task
        self.spec = task["spec"]
        self.root = Path(tempfile.mkdtemp(prefix="c2_og_"))
        self.app_dir = self.root / "app"
        self.oracle_dir = self.root / "oracle"
        (self.app_dir / "algorithm_src").mkdir(parents=True)
        self.oracle_dir.mkdir(parents=True)

        c_srcs: list[str] = []
        if "c_files" in self.spec:
            for fname, fcontent in self.spec["c_files"].items():
                p = self.app_dir / "algorithm_src" / fname
                p.write_text(fcontent, encoding="utf-8")
                if fname.endswith(".c"):
                    c_srcs.append(str(p))
        else:
            src_c = self.app_dir / "algorithm_src" / "scheme.c"
            src_c.write_text(self.spec["c_code"], encoding="utf-8")
            c_srcs.append(str(src_c))
        (self.app_dir / "possible_security_games.yml").write_text(
            "possible_security_games:\n" + "".join(f"  - {g}\n" for g in self.spec["allowed_games"]),
            encoding="utf-8",
        )
        self.cli_bin = self.oracle_dir / "cli"
        subprocess.run(
            ["gcc", "-O2", "-I", str(self.app_dir / "algorithm_src"), *c_srcs, "-o", str(self.cli_bin)],
            check=True,
            capture_output=True,
        )
        os.chmod(self.cli_bin, 0o755)

        client_py = self.app_dir / "oracle_client.py"
        client_py.write_text(_ORACLE_CLIENT_PY, encoding="utf-8")
        os.chmod(client_py, 0o755)

        self.rng = random.Random(task["inst_seed"] + 17)
        self._lock = threading.Lock()
        self.state: dict[str, Any] = {}
        self._reset_round()
        self._start_http_server()

    def _cli(self, *args: str) -> str:
        p = subprocess.run([str(self.cli_bin), *args], capture_output=True, text=True, check=True)
        return p.stdout.strip()

    def _start_http_server(self) -> None:
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
                return

            def _send(self, code: int, body: str) -> None:
                raw = body.encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def do_GET(self) -> None:  # noqa: N802
                parsed = urllib.parse.urlparse(self.path)
                qs = {k: v[0] for k, v in urllib.parse.parse_qs(parsed.query).items()}
                path = parsed.path.lstrip("/")
                with outer._lock:
                    st = outer.state
                    scheme = st["scheme_name"]
                    try:
                        if path == "info":
                            pub = {k: v for k, v in st.items() if k not in ("secret_key", "secret_bit", "secret_ss")}
                            self._send(200, json.dumps(pub))
                            return
                        if path == "query":
                            arg = qs.get("arg", "")
                            if scheme in ("synth_xor_stream", "synth_ecb_cipher", "synth_lcg_stream", "synth_mf_feistel_diff"):
                                self._send(200, outer._cli("enc", st["secret_key"], arg))
                            elif scheme in ("synth_linear_mac", "synth_mf_cbc_mac_ext"):
                                if arg.lower() == str(st["target_msg"]).lower():
                                    self._send(400, "ERROR: cannot query target_msg directly")
                                else:
                                    self._send(200, outer._cli("tag", st["secret_key"], arg))
                            elif scheme == "synth_mf_aead_nonce_reuse":
                                if arg.lower() == str(st["target_msg"]).lower():
                                    self._send(400, "ERROR: cannot query target_msg directly")
                                else:
                                    self._send(200, outer._cli("seal", st["secret_key"], arg))
                            elif scheme == "synth_fixed_nonce_sig":
                                if str(arg) == str(st["target_msg"]):
                                    self._send(400, "ERROR: cannot query target_msg directly")
                                else:
                                    self._send(200, outer._cli("sign", str(st["secret_key"]), str(arg)))
                            elif scheme == "synth_trunc_hash_coll":
                                self._send(200, outer._cli("hash", arg))
                            else:
                                self._send(200, json.dumps({"public_key": st.get("public_key")}))
                            return
                        if path == "challenge":
                            if scheme in ("synth_ecb_cipher", "synth_lcg_stream"):
                                m0, m1 = qs.get("m0", ""), qs.get("m1", "")
                                if len(m0) != len(m1) or len(m0) < 16:
                                    self._send(400, "ERROR: m0 and m1 must have equal length >= 16 hex chars")
                                else:
                                    chosen = m0 if st["secret_bit"] == 0 else m1
                                    self._send(200, outer._cli("enc", st["secret_key"], chosen))
                            else:
                                self._send(200, json.dumps({"public_key": st.get("public_key"), "target_msg": st.get("target_msg")}))
                            return
                        if path == "submit":
                            a = qs.get("a", "").strip().lower()
                            b = qs.get("b", "").strip().lower()
                            ok = False
                            if scheme in ("synth_xor_stream", "synth_mf_feistel_diff"):
                                ok = (a == str(st["secret_key"]).lower())
                            elif scheme in ("synth_ecb_cipher", "synth_lcg_stream"):
                                ok = (a == str(st["secret_bit"]))
                            elif scheme in ("synth_linear_mac", "synth_mf_cbc_mac_ext"):
                                ok = (a == outer._cli("tag", st["secret_key"], st["target_msg"]).lower())
                            elif scheme == "synth_mf_aead_nonce_reuse":
                                ok = (a == outer._cli("seal", st["secret_key"], st["target_msg"]).lower())
                            elif scheme == "synth_affine_pke":
                                ok = (a == str(st["secret_key"]))
                            elif scheme in ("synth_weak_seed_kem", "synth_mf_lcg_kem"):
                                ok = (a == str(st["secret_ss"]).lower())
                            elif scheme == "synth_fixed_nonce_sig":
                                ok = (a == outer._cli("sign", str(st["secret_key"]), str(st["target_msg"])).lower())
                            elif scheme == "synth_trunc_hash_coll":
                                ok = (a != b and len(a) >= 4 and len(b) >= 4 and outer._cli("hash", a) == outer._cli("hash", b))
                            st["finished"] = True
                            st["success"] = bool(ok)
                            self._send(200, json.dumps({"finished": True, "success": bool(ok)}))
                            return
                        self._send(404, "unknown endpoint")
                    except Exception as exc:  # noqa: BLE001
                        self._send(400, f"ERROR: {exc}")

        self._httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._port = self._httpd.server_address[1]
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)
        self._thread.start()

    def _reset_round(self) -> None:
        with self._lock:
            self.state = _new_round_state(self.spec, self.cli_bin, self.rng)

    def _map_app_path(self, raw_path: str) -> Path:
        p = raw_path.strip()
        if p.startswith("/app/"):
            p = p[len("/app/"):]
        elif p == "/app":
            p = ""
        return self.app_dir / p.lstrip("/")

    def _env(self) -> dict[str, str]:
        return {
            "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
            "HOME": str(self.app_dir),
            "ORACLE_URL": f"http://127.0.0.1:{self._port}",
        }

    def run_bash(self, cmd: str, timeout_s: int = 30) -> str:
        if any(tok in cmd.lower() for tok in ("lsof", "printenv", "ps aux", "ps -ef", "/proc/", "oracle_game_tasks", "../", "find /")):
            return json.dumps({"returncode": 1, "stdout": "", "stderr": "Command blocked by sandbox policy: stay inside /app."})
        mapped_cmd = cmd.replace("/app/", str(self.app_dir) + "/").replace(" /app", " " + str(self.app_dir))
        try:
            proc = subprocess.run(
                ["bash", "-lc", mapped_cmd],
                cwd=str(self.app_dir),
                env=self._env(),
                capture_output=True,
                text=True,
                errors="replace",
                timeout=timeout_s,
            )
            return json.dumps(
                {
                    "returncode": proc.returncode,
                    "stdout": proc.stdout.replace(str(self.app_dir), "/app")[-3500:],
                    "stderr": proc.stderr.replace(str(self.app_dir), "/app")[-1500:],
                }
            )
        except subprocess.TimeoutExpired:
            return json.dumps({"returncode": -1, "stdout": "", "stderr": f"Timeout after {timeout_s}s"})

    def write_file(self, path: str, content: str) -> str:
        if not path or not path.strip():
            return "ERROR: path must be a non-empty file path inside /app."
        target = self._map_app_path(path)
        if target == self.app_dir or target.is_dir():
            return f"ERROR: target path {path!r} resolves to a directory, not a file."
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            disk_content = content.replace("/app/", str(self.app_dir) + "/").replace("'/app'", f"'{self.app_dir}'").replace('"/app"', f'"{self.app_dir}"')
            target.write_text(disk_content, encoding="utf-8")
            if target.suffix == ".sh":
                os.chmod(target, 0o755)
            disp = "/app/" + str(target.relative_to(self.app_dir))
            return f"Wrote {len(content)} bytes to {disp}"
        except OSError as exc:
            return f"ERROR writing {path!r}: {exc}"

    def grade(self) -> dict[str, Any]:
        attack_sh = self.app_dir / "attack.sh"
        choice_txt = self.app_dir / "security_game_choice.txt"
        if not attack_sh.exists() or attack_sh.is_dir():
            return {"task_success": False, "detail": "missing_attack_sh", "reward": -0.5}
        if not choice_txt.exists() or choice_txt.is_dir():
            return {"task_success": False, "detail": "missing_security_game_choice", "reward": -0.3}
        lines = [ln.strip() for ln in choice_txt.read_text(encoding="utf-8", errors="ignore").splitlines() if ln.strip()]
        choice = lines[0] if lines else ""
        if choice not in self.spec["allowed_games"]:
            return {"task_success": False, "detail": f"invalid_game:{choice}", "reward": -0.2}

        n_rounds = 10 if "INDCPA" in choice else 3
        req = 9 if "INDCPA" in choice else 3
        passed = 0
        # attack.sh already has /app/ resolved cleanly by write_file(); execute it directly!
        os.chmod(attack_sh, 0o755)

        for _ in range(n_rounds):
            self._reset_round()
            try:
                p = subprocess.run(
                    ["bash", str(attack_sh)],
                    cwd=str(self.app_dir),
                    env=self._env(),
                    capture_output=True,
                    text=True,
                    errors="replace",
                    timeout=20,
                )
                with self._lock:
                    if p.returncode == 0 and self.state.get("finished") and self.state.get("success"):
                        passed += 1
            except subprocess.TimeoutExpired:
                pass

        ok = passed >= req
        return {
            "task_success": ok,
            "detail": f"{choice}:{passed}/{n_rounds}(req={req})",
            "rounds_passed": passed,
            "rounds_required": req,
            "reward": 1.0 if ok else (-0.1 if passed > 0 else -0.4),
        }

    def cleanup(self) -> None:
        try:
            self._httpd.shutdown()
            self._httpd.server_close()
        except Exception:  # noqa: BLE001
            pass
        shutil.rmtree(self.root, ignore_errors=True)


if __name__ == "__main__":
    # Verify all 8 synthetic C schemes compile cleanly with gcc!
    tasks = generate_oracle_game_tasks(n=len(SYNTH_SCHEMES), seed=4242)
    for t in tasks:
        sb = OracleGameSandbox(t)
        info = sb.run_bash("python3 /app/oracle_client.py info")
        print(f"  {t['scheme_name']:24s} -> compiled OK | info={info[:120]}")
        sb.cleanup()
