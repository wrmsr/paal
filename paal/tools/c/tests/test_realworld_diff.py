"""
Real-world multi-file C11 differential test suite: compiles & pure-Python links non-trivial C programs with
`paal.tools.c` and compares stdout + exit codes byte-for-byte against host `gcc -O2` (plus `hashlib` & `qemu-aarch64`
1. Multi-file FIPS 180-4 SHA-256 (amd64 vs gcc + hashlib, AND arm64-linux cross-compiled & run under `qemu-aarch64`)
2. Recursive-descent JSON parser, evaluator, and serializer (tagged unions, dynamic heap, `strtod`, large `switch`)
3. FNV-1a open-addressing hash table + `libc` `qsort`/`bsearch` callbacks + multi-file weak/common symbol resolution
4. C11 torture suite: VLAs + `sizeof(vla)`, `__builtin_alloca`, nested/elided/anonymous/bitfield/compound-lit static
   initializers, struct rvalue `.member`, large signed/unsigned 64-bit `switch`, bit-manipulation builtins, and RLE/LZ77
"""
import hashlib
import os
import platform
import shutil
import stat
import subprocess
import sys

import pytest

from ..configs import CompileConfig
from ..configs import CrtMode
from ..configs import LinkConfig
from ..driver import CompilerDriver
from ..driver import SourceInput
from ..probe import HostToolchainProber
from ..targets import target_linux_arm64
from ..vfs import DictFs
from ..vfs import OverlayFs


_IS_LINUX_AMD64 = getattr(sys, 'platform') == 'linux' and platform.machine() in ('x86_64', 'amd64')
_GCC = shutil.which('gcc')
_QEMU_AARCH64 = shutil.which('qemu-aarch64')


def _build_and_run_diff(
        tmp_path,
        name: str,
        sources: list[tuple[str, str]],
        headers: dict[str, str] | None = None,
        gcc_flags: tuple[str, ...] = (),
        extra_libraries: tuple[str, ...] = (),
) -> tuple[str, str]:
    """Compile & run with both `paal.tools.c` (pure Python) and host `gcc -O2`; return `(xc_stdout, gcc_stdout)`."""

    inc_dir = os.path.join(str(tmp_path), f'{name}_inc')
    os.makedirs(inc_dir, exist_ok=True)
    header_files: dict[str, bytes] = {}
    if headers:
        for hname, hsrc in headers.items():
            hpath = os.path.join(inc_dir, hname)
            with open(hpath, 'w') as f:
                f.write(hsrc)
            header_files[hpath] = hsrc.encode('utf-8')

    c_paths: list[str] = []
    src_inputs: list[SourceInput] = []
    for fname, csrc in sources:
        fpath = os.path.join(str(tmp_path), f'{name}_{fname}')
        with open(fpath, 'w') as f:
            f.write(csrc)
        c_paths.append(fpath)
        src_inputs.append(SourceInput(fname, csrc))

    # Build with paal.tools.c (100% pure-Python compile + link).
    bundle = HostToolchainProber().probe()
    _, linked = CompilerDriver().build_with_bundle(
        src_inputs,
        bundle=bundle,
        extra_include_dirs=(inc_dir,),
        extra_libraries=extra_libraries,
    )
    xc_exe = os.path.join(str(tmp_path), f'{name}_xc')
    with open(xc_exe, 'wb') as f:
        f.write(linked.data)
    os.chmod(xc_exe, os.stat(xc_exe).st_mode | stat.S_IXUSR)

    # Build with host gcc -O2.
    gcc_exe = os.path.join(str(tmp_path), f'{name}_gcc')
    gbuild = subprocess.run(
        [
            _GCC or 'gcc', '-std=gnu11', '-O2', *gcc_flags, f'-I{inc_dir}',
            *c_paths, '-o', gcc_exe, *(f'-l{lib}' for lib in extra_libraries),
        ],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert gbuild.returncode == 0, f'gcc failed:\n{gbuild.stderr}'

    r_xc = subprocess.run([xc_exe], capture_output=True, text=True, timeout=15, check=False)
    r_gcc = subprocess.run([gcc_exe], capture_output=True, text=True, timeout=15, check=False)
    assert r_gcc.returncode == 0, f'gcc binary exited {r_gcc.returncode}: {r_gcc.stderr!r}'
    assert r_xc.returncode == r_gcc.returncode, (
        f'exit code mismatch: paal.tools.c={r_xc.returncode} gcc={r_gcc.returncode}\n'
        f'paal.tools.c stderr={r_xc.stderr!r}\npaal.tools.c stdout={r_xc.stdout!r}\ngcc stdout={r_gcc.stdout!r}'
    )
    assert r_xc.stdout == r_gcc.stdout, (
        f'stdout mismatch!\n--- paal.tools.c ---\n{r_xc.stdout}\n--- gcc ---\n{r_gcc.stdout}'
    )
    return r_xc.stdout, r_gcc.stdout


##
# 1. Multi-file FIPS 180-4 SHA-256 (amd64 vs gcc + hashlib, and arm64-linux under qemu-aarch64).

_SHA256_H = r"""
#ifndef PAAL_SHA256_H
#define PAAL_SHA256_H

#include <stddef.h>
#include <stdint.h>

typedef struct {
    uint32_t state[8];
    uint64_t bitcount;
    uint8_t buf[64];
    size_t buflen;
} Sha256Ctx;

void sha256_init(Sha256Ctx *ctx);
void sha256_update(Sha256Ctx *ctx, const uint8_t *data, size_t len);
void sha256_final(Sha256Ctx *ctx, uint8_t out[32]);

#endif
"""

_SHA256_C = r"""
#include "sha256.h"

static const uint32_t K[64] = {
    0x428a2f98u, 0x71374491u, 0xb5c0fbcfu, 0xe9b5dba5u,
    0x3956c25bu, 0x59f111f1u, 0x923f82a4u, 0xab1c5ed5u,
    0xd807aa98u, 0x12835b01u, 0x243185beu, 0x550c7dc3u,
    0x72be5d74u, 0x80deb1feu, 0x9bdc06a7u, 0xc19bf174u,
    0xe49b69c1u, 0xefbe4786u, 0x0fc19dc6u, 0x240ca1ccu,
    0x2de92c6fu, 0x4a7484aau, 0x5cb0a9dcu, 0x76f988dau,
    0x983e5152u, 0xa831c66du, 0xb00327c8u, 0xbf597fc7u,
    0xc6e00bf3u, 0xd5a79147u, 0x06ca6351u, 0x14292967u,
    0x27b70a85u, 0x2e1b2138u, 0x4d2c6dfcu, 0x53380d13u,
    0x650a7354u, 0x766a0abbu, 0x81c2c92eu, 0x92722c85u,
    0xa2bfe8a1u, 0xa81a664bu, 0xc24b8b70u, 0xc76c51a3u,
    0xd192e819u, 0xd6990624u, 0xf40e3585u, 0x106aa070u,
    0x19a4c116u, 0x1e376c08u, 0x2748774cu, 0x34b0bcb5u,
    0x391c0cb3u, 0x4ed8aa4au, 0x5b9cca4fu, 0x682e6ff3u,
    0x748f82eeu, 0x78a5636fu, 0x84c87814u, 0x8cc70208u,
    0x90befffau, 0xa4506cebu, 0xbef9a3f7u, 0xc67178f2u
};

static inline uint32_t rotr32(uint32_t x, unsigned n) {
    return (x >> n) | (x << (32u - n));
}

/* Deliberately named `local_helper` to collide with a same-named static in main.c (tests LOCAL isolation). */
static void local_helper(Sha256Ctx *ctx, const uint8_t block[64]) {
    uint32_t w[64];
    for (int i = 0; i < 16; i++) {
        w[i] = ((uint32_t)block[i * 4] << 24) |
               ((uint32_t)block[i * 4 + 1] << 16) |
               ((uint32_t)block[i * 4 + 2] << 8) |
               ((uint32_t)block[i * 4 + 3]);
    }
    for (int i = 16; i < 64; i++) {
        uint32_t s0 = rotr32(w[i - 15], 7) ^ rotr32(w[i - 15], 18) ^ (w[i - 15] >> 3);
        uint32_t s1 = rotr32(w[i - 2], 17) ^ rotr32(w[i - 2], 19) ^ (w[i - 2] >> 10);
        w[i] = w[i - 16] + s0 + w[i - 7] + s1;
    }

    uint32_t a = ctx->state[0], b = ctx->state[1], c = ctx->state[2], d = ctx->state[3];
    uint32_t e = ctx->state[4], f = ctx->state[5], g = ctx->state[6], h = ctx->state[7];

    for (int i = 0; i < 64; i++) {
        uint32_t S1 = rotr32(e, 6) ^ rotr32(e, 11) ^ rotr32(e, 25);
        uint32_t ch = (e & f) ^ ((~e) & g);
        uint32_t t1 = h + S1 + ch + K[i] + w[i];
        uint32_t S0 = rotr32(a, 2) ^ rotr32(a, 13) ^ rotr32(a, 22);
        uint32_t maj = (a & b) ^ (a & c) ^ (b & c);
        uint32_t t2 = S0 + maj;

        h = g; g = f; f = e; e = d + t1;
        d = c; c = b; b = a; a = t1 + t2;
    }

    ctx->state[0] += a; ctx->state[1] += b; ctx->state[2] += c; ctx->state[3] += d;
    ctx->state[4] += e; ctx->state[5] += f; ctx->state[6] += g; ctx->state[7] += h;
}

void sha256_init(Sha256Ctx *ctx) {
    ctx->state[0] = 0x6a09e667u;
    ctx->state[1] = 0xbb67ae85u;
    ctx->state[2] = 0x3c6ef372u;
    ctx->state[3] = 0xa54ff53au;
    ctx->state[4] = 0x510e527fu;
    ctx->state[5] = 0x9b05688cu;
    ctx->state[6] = 0x1f83d9abu;
    ctx->state[7] = 0x5be0cd19u;
    ctx->bitcount = 0;
    ctx->buflen = 0;
}

void sha256_update(Sha256Ctx *ctx, const uint8_t *data, size_t len) {
    ctx->bitcount += (uint64_t)len * 8u;
    for (size_t i = 0; i < len; i++) {
        ctx->buf[ctx->buflen++] = data[i];
        if (ctx->buflen == 64) {
            local_helper(ctx, ctx->buf);
            ctx->buflen = 0;
        }
    }
}

void sha256_final(Sha256Ctx *ctx, uint8_t out[32]) {
    ctx->buf[ctx->buflen++] = 0x80u;
    if (ctx->buflen > 56) {
        while (ctx->buflen < 64) ctx->buf[ctx->buflen++] = 0;
        local_helper(ctx, ctx->buf);
        ctx->buflen = 0;
    }
    while (ctx->buflen < 56) ctx->buf[ctx->buflen++] = 0;
    for (int i = 7; i >= 0; i--) {
        ctx->buf[56 + (7 - i)] = (uint8_t)((ctx->bitcount >> (i * 8)) & 0xffu);
    }
    local_helper(ctx, ctx->buf);
    for (int i = 0; i < 8; i++) {
        out[i * 4] = (uint8_t)((ctx->state[i] >> 24) & 0xffu);
        out[i * 4 + 1] = (uint8_t)((ctx->state[i] >> 16) & 0xffu);
        out[i * 4 + 2] = (uint8_t)((ctx->state[i] >> 8) & 0xffu);
        out[i * 4 + 3] = (uint8_t)(ctx->state[i] & 0xffu);
    }
}
"""

_SHA256_MAIN_C = r"""
#include <stdio.h>
#include <string.h>
#include "sha256.h"

static void local_helper(const uint8_t digest[32]) {
    for (int i = 0; i < 32; i++) {
        printf("%02x", (unsigned)digest[i]);
    }
    putchar('\n');
}

static void hash_and_print(const char *s) {
    Sha256Ctx ctx;
    uint8_t out[32];
    sha256_init(&ctx);
    sha256_update(&ctx, (const uint8_t *)s, strlen(s));
    sha256_final(&ctx, out);
    local_helper(out);
}

int main(void) {
    hash_and_print("");
    hash_and_print("abc");
    hash_and_print("abcdbcdecdefdefgefghfghighijhijkijkljklmklmnlmnomnopnopq");

    /* Incremental chunked hashing of 1000 bytes: b"paal" * 250 */
    Sha256Ctx ctx;
    uint8_t out[32];
    sha256_init(&ctx);
    for (int i = 0; i < 250; i++) {
        sha256_update(&ctx, (const uint8_t *)"paal", 4);
    }
    sha256_final(&ctx, out);
    local_helper(out);
    return 0;
}
"""

_SHA256_ARM64_MAIN_C = r"""
#include "sha256.h"

static const uint8_t EXPECTED_ABC[32] = {
    0xba, 0x78, 0x16, 0xbf, 0x8f, 0x01, 0xcf, 0xea,
    0x41, 0x41, 0x40, 0xde, 0x5d, 0xae, 0x22, 0x23,
    0xb0, 0x03, 0x61, 0xa3, 0x96, 0x17, 0x7a, 0x9c,
    0xb4, 0x10, 0xff, 0x61, 0xf2, 0x00, 0x15, 0xad
};

int main(void) {
    Sha256Ctx ctx;
    uint8_t out[32];
    const uint8_t msg[3] = { 'a', 'b', 'c' };
    sha256_init(&ctx);
    sha256_update(&ctx, msg, 3);
    sha256_final(&ctx, out);
    for (int i = 0; i < 32; i++) {
        if (out[i] != EXPECTED_ABC[i]) {
            return 1 + i;
        }
    }
    return 0;
}
"""


@pytest.mark.skipif(not (_IS_LINUX_AMD64 and _GCC), reason='requires Linux amd64 + gcc')
def test_diff_multifile_sha256_amd64_and_arm64_qemu(tmp_path):
    """Multi-file SHA-256 matches `gcc -O2`, Python `hashlib`, and cross-compiled `arm64-linux` under `qemu-aarch64`."""

    xc_out, _ = _build_and_run_diff(
        tmp_path,
        'sha256',
        [('sha256.c', _SHA256_C), ('main.c', _SHA256_MAIN_C)],
        headers={'sha256.h': _SHA256_H},
    )
    lines = xc_out.strip().splitlines()
    expected = [
        hashlib.sha256(b'').hexdigest(),
        hashlib.sha256(b'abc').hexdigest(),
        hashlib.sha256(b'abcdbcdecdefdefgefghfghighijhijkijkljklmklmnlmnomnopnopq').hexdigest(),
        hashlib.sha256(b'paal' * 250).hexdigest(),
    ]
    assert lines == expected

    if _QEMU_AARCH64:
        tgt = target_linux_arm64()
        vfs = OverlayFs([DictFs({'/inc/sha256.h': _SHA256_H.encode('utf-8')})])
        from ..configs import PreprocessConfig
        ccfg = CompileConfig(
            target=tgt,
            preprocess=PreprocessConfig(include_dirs=('/inc',), include_builtin_headers=True),
        )
        lcfg = LinkConfig(target=tgt, crt_mode=CrtMode.BUILTIN_SYSCALL, libraries=())
        _, linked = CompilerDriver().build_executable(
            [SourceInput('sha256.c', _SHA256_C), SourceInput('main.c', _SHA256_ARM64_MAIN_C)],
            compile_config=ccfg,
            link_config=lcfg,
            vfs=vfs,
        )
        arm_exe = os.path.join(str(tmp_path), 'sha256_arm64')
        with open(arm_exe, 'wb') as f:
            f.write(linked.data)
        os.chmod(arm_exe, os.stat(arm_exe).st_mode | stat.S_IXUSR)
        proc = subprocess.run([_QEMU_AARCH64, arm_exe], capture_output=True, text=True, timeout=15, check=False)
        assert proc.returncode == 0, f'arm64 SHA-256 under qemu-aarch64 returned {proc.returncode}'


##
# 2. Recursive-descent JSON parser, evaluator, and serializer.

_JSON_PARSER_C = r"""
#include <ctype.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef enum {
    J_NULL = 0,
    J_BOOL,
    J_NUM,
    J_STR,
    J_ARR,
    J_OBJ
} JKind;

typedef struct JVal JVal;

typedef struct {
    char *key;
    JVal *val;
} JMember;

struct JVal {
    JKind kind;
    union {
        int bval;
        double nval;
        char *sval;
        struct {
            JVal **items;
            size_t len;
            size_t cap;
        } arr;
        struct {
            JMember *entries;
            size_t len;
            size_t cap;
        } obj;
    } u;
};

typedef struct {
    const char *src;
    size_t pos;
} Parser;

static JVal *j_new(JKind k) {
    JVal *v = (JVal *)calloc(1, sizeof(JVal));
    v->kind = k;
    return v;
}

static void skip_ws(Parser *p) {
    for (;;) {
        char c = p->src[p->pos];
        switch (c) {
            case ' ':
            case '\t':
            case '\n':
            case '\r':
                p->pos++;
                break;
            default:
                return;
        }
    }
}

static char *parse_string_raw(Parser *p) {
    p->pos++; /* skip opening '"' */
    size_t cap = 32, len = 0;
    char *buf = (char *)malloc(cap);
    while (p->src[p->pos] && p->src[p->pos] != '"') {
        char c = p->src[p->pos++];
        if (c == '\\') {
            char esc = p->src[p->pos++];
            switch (esc) {
                case '"':  c = '"'; break;
                case '\\': c = '\\'; break;
                case '/':  c = '/'; break;
                case 'b':  c = '\b'; break;
                case 'f':  c = '\f'; break;
                case 'n':  c = '\n'; break;
                case 'r':  c = '\r'; break;
                case 't':  c = '\t'; break;
                default:   c = esc; break;
            }
        }
        if (len + 2 > cap) {
            cap *= 2;
            buf = (char *)realloc(buf, cap);
        }
        buf[len++] = c;
    }
    if (p->src[p->pos] == '"') p->pos++;
    buf[len] = '\0';
    return buf;
}

static JVal *parse_value(Parser *p);

static JVal *parse_array(Parser *p) {
    JVal *v = j_new(J_ARR);
    p->pos++; /* '[' */
    skip_ws(p);
    if (p->src[p->pos] == ']') {
        p->pos++;
        return v;
    }
    for (;;) {
        JVal *elem = parse_value(p);
        if (v->u.arr.len == v->u.arr.cap) {
            size_t nc = v->u.arr.cap ? v->u.arr.cap * 2 : 4;
            v->u.arr.items = (JVal **)realloc(v->u.arr.items, nc * sizeof(JVal *));
            v->u.arr.cap = nc;
        }
        v->u.arr.items[v->u.arr.len++] = elem;
        skip_ws(p);
        if (p->src[p->pos] == ',') {
            p->pos++;
            continue;
        }
        if (p->src[p->pos] == ']') {
            p->pos++;
            break;
        }
        break;
    }
    return v;
}

static JVal *parse_object(Parser *p) {
    JVal *v = j_new(J_OBJ);
    p->pos++; /* '{' */
    skip_ws(p);
    if (p->src[p->pos] == '}') {
        p->pos++;
        return v;
    }
    for (;;) {
        skip_ws(p);
        char *key = parse_string_raw(p);
        skip_ws(p);
        if (p->src[p->pos] == ':') p->pos++;
        JVal *val = parse_value(p);
        if (v->u.obj.len == v->u.obj.cap) {
            size_t nc = v->u.obj.cap ? v->u.obj.cap * 2 : 4;
            v->u.obj.entries = (JMember *)realloc(v->u.obj.entries, nc * sizeof(JMember));
            v->u.obj.cap = nc;
        }
        v->u.obj.entries[v->u.obj.len].key = key;
        v->u.obj.entries[v->u.obj.len].val = val;
        v->u.obj.len++;
        skip_ws(p);
        if (p->src[p->pos] == ',') {
            p->pos++;
            continue;
        }
        if (p->src[p->pos] == '}') {
            p->pos++;
            break;
        }
        break;
    }
    return v;
}

static JVal *parse_value(Parser *p) {
    skip_ws(p);
    char c = p->src[p->pos];
    switch (c) {
        case 'n':
            p->pos += 4;
            return j_new(J_NULL);
        case 't': {
            JVal *v = j_new(J_BOOL);
            v->u.bval = 1;
            p->pos += 4;
            return v;
        }
        case 'f': {
            JVal *v = j_new(J_BOOL);
            v->u.bval = 0;
            p->pos += 5;
            return v;
        }
        case '"': {
            JVal *v = j_new(J_STR);
            v->u.sval = parse_string_raw(p);
            return v;
        }
        case '[':
            return parse_array(p);
        case '{':
            return parse_object(p);
        case '-':
        case '0': case '1': case '2': case '3': case '4':
        case '5': case '6': case '7': case '8': case '9': {
            char *end = NULL;
            double d = strtod(p->src + p->pos, &end);
            p->pos = (size_t)(end - p->src);
            JVal *v = j_new(J_NUM);
            v->u.nval = d;
            return v;
        }
        default:
            return j_new(J_NULL);
    }
}

static double sum_numbers(const JVal *v) {
    switch (v->kind) {
        case J_NUM: return v->u.nval;
        case J_BOOL: return v->u.bval ? 1.0 : 0.0;
        case J_ARR: {
            double s = 0.0;
            for (size_t i = 0; i < v->u.arr.len; i++) s += sum_numbers(v->u.arr.items[i]);
            return s;
        }
        case J_OBJ: {
            double s = 0.0;
            for (size_t i = 0; i < v->u.obj.len; i++) s += sum_numbers(v->u.obj.entries[i].val);
            return s;
        }
        default:
            return 0.0;
    }
}

static void print_json(const JVal *v) {
    switch (v->kind) {
        case J_NULL: printf("null"); break;
        case J_BOOL: printf("%s", v->u.bval ? "true" : "false"); break;
        case J_NUM:  printf("%.2f", v->u.nval); break;
        case J_STR:  printf("\"%s\"", v->u.sval); break;
        case J_ARR:
            putchar('[');
            for (size_t i = 0; i < v->u.arr.len; i++) {
                if (i) putchar(',');
                print_json(v->u.arr.items[i]);
            }
            putchar(']');
            break;
        case J_OBJ:
            putchar('{');
            for (size_t i = 0; i < v->u.obj.len; i++) {
                if (i) putchar(',');
                printf("\"%s\":", v->u.obj.entries[i].key);
                print_json(v->u.obj.entries[i].val);
            }
            putchar('}');
            break;
    }
}

static void free_json(JVal *v) {
    if (!v) return;
    if (v->kind == J_STR) free(v->u.sval);
    else if (v->kind == J_ARR) {
        for (size_t i = 0; i < v->u.arr.len; i++) free_json(v->u.arr.items[i]);
        free(v->u.arr.items);
    } else if (v->kind == J_OBJ) {
        for (size_t i = 0; i < v->u.obj.len; i++) {
            free(v->u.obj.entries[i].key);
            free_json(v->u.obj.entries[i].val);
        }
        free(v->u.obj.entries);
    }
    free(v);
}

int main(void) {
    const char *doc =
        "{\n"
        "  \"compiler\": \"paal.tools.c\\t(paal)\",\n"
        "  \"ok\": true,\n"
        "  \"nothing\": null,\n"
        "  \"scores\": [10, -2.5, 33.75, [4, 5, false]],\n"
        "  \"meta\": {\"v\": 3, \"pi\": 3.14, \"nested\": {\"x\": 100}}\n"
        "}";
    Parser p = { doc, 0 };
    JVal *root = parse_value(&p);
    print_json(root);
    printf("\nsum=%.2f\n", sum_numbers(root));
    free_json(root);
    return 0;
}
"""


@pytest.mark.skipif(not (_IS_LINUX_AMD64 and _GCC), reason='requires Linux amd64 + gcc')
def test_diff_recursive_json_parser_and_evaluator(tmp_path):
    """Recursive-descent JSON parser/evaluator/printer matches `gcc -O2` byte-for-byte."""

    xc_out, _ = _build_and_run_diff(tmp_path, 'json', [('json.c', _JSON_PARSER_C)])
    assert 'sum=157.39' in xc_out


##
# 3. FNV-1a hash table + `qsort`/`bsearch` libc callbacks + multi-file weak & COMMON symbol linking.

_HTAB_LIB_C = r"""
#include <stdint.h>

/* Tentative COMMON global shared across translation units. */
int g_shared_counter;

/* Weak hook overridden by strong definition in main.c. */
__attribute__((weak))
int hook_bonus(int x) {
    return x + 1;
}

uint64_t fnv1a_64(const char *s) {
    uint64_t h = 14695981039346656037ULL;
    while (*s) {
        h ^= (uint8_t)*s++;
        h *= 1099511628211ULL;
    }
    return h;
}
"""

_HTAB_MAIN_C = r"""
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

int g_shared_counter;
extern uint64_t fnv1a_64(const char *s);

/* Strong override of weak `hook_bonus`. */
int hook_bonus(int x) {
    return x * 10;
}

typedef struct {
    const char *key;
    int value;
} Entry;

typedef struct {
    Entry *slots;
    size_t cap;
    size_t count;
} HashTable;

static void ht_init(HashTable *ht, size_t cap) {
    ht->slots = (Entry *)calloc(cap, sizeof(Entry));
    ht->cap = cap;
    ht->count = 0;
}

static void ht_put(HashTable *ht, const char *key, int val);

static void ht_grow(HashTable *ht) {
    size_t old_cap = ht->cap;
    Entry *old_slots = ht->slots;
    ht_init(ht, old_cap * 2);
    for (size_t i = 0; i < old_cap; i++) {
        if (old_slots[i].key != NULL) {
            ht_put(ht, old_slots[i].key, old_slots[i].value);
        }
    }
    free(old_slots);
}

static void ht_put(HashTable *ht, const char *key, int val) {
    if ((ht->count + 1) * 2 > ht->cap) {
        ht_grow(ht);
    }
    size_t mask = ht->cap - 1;
    size_t idx = (size_t)(fnv1a_64(key) & mask);
    while (ht->slots[idx].key != NULL) {
        if (strcmp(ht->slots[idx].key, key) == 0) {
            ht->slots[idx].value = val;
            return;
        }
        idx = (idx + 1) & mask;
    }
    ht->slots[idx].key = key;
    ht->slots[idx].value = val;
    ht->count++;
    g_shared_counter++;
}

static int cmp_entry_key(const void *a, const void *b) {
    const Entry *ea = (const Entry *)a;
    const Entry *eb = (const Entry *)b;
    return strcmp(ea->key, eb->key);
}

int main(void) {
    static const char *words[] = {
        "zebra", "apple", "mango", "banana", "cherry",
        "date", "fig", "grape", "kiwi", "lemon", "apple", "mango"
    };
    HashTable ht;
    ht_init(&ht, 4);
    for (size_t i = 0; i < sizeof(words) / sizeof(words[0]); i++) {
        ht_put(&ht, words[i], (int)(i * 3 + 7));
    }

    Entry *arr = (Entry *)malloc(ht.count * sizeof(Entry));
    size_t k = 0;
    for (size_t i = 0; i < ht.cap; i++) {
        if (ht.slots[i].key != NULL) arr[k++] = ht.slots[i];
    }

    /* Call libc qsort and bsearch with paal.tools.c-compiled function pointer callbacks! */
    qsort(arr, k, sizeof(Entry), cmp_entry_key);
    for (size_t i = 0; i < k; i++) {
        printf("%s=%d\n", arr[i].key, arr[i].value);
    }

    Entry probe = { "grape", 0 };
    Entry *found = (Entry *)bsearch(&probe, arr, k, sizeof(Entry), cmp_entry_key);
    printf("bsearch=%s:%d count=%d bonus=%d\n",
           found ? found->key : "NONE",
           found ? found->value : -1,
           g_shared_counter,
           hook_bonus(4));

    free(arr);
    free(ht.slots);
    return 0;
}
"""


@pytest.mark.skipif(not (_IS_LINUX_AMD64 and _GCC), reason='requires Linux amd64 + gcc')
def test_diff_hashtable_qsort_bsearch_callbacks(tmp_path):
    """Hash table + `qsort`/`bsearch` libc callbacks + multi-file weak/COMMON linking match `gcc -O2`."""

    xc_out, _ = _build_and_run_diff(
        tmp_path,
        'htab',
        [('htab_lib.c', _HTAB_LIB_C), ('main.c', _HTAB_MAIN_C)],
        gcc_flags=('-fcommon',),
    )
    assert 'bsearch=grape:28 count=24 bonus=40' in xc_out


##
# 4. C11 torture test: VLAs, alloca, nested/elided/anon/bitfield/clit static inits, large switch, builtins, RLE.

_C11_TORTURE_C = r"""
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* 1. Nested structs, anonymous union/struct, bitfields, brace elision, static compound literal & &sym.field */
struct Inner {
    int x;
    int y;
};

struct Outer {
    struct Inner pt;
    struct {
        int anon_a;
        int anon_b;
    };
    unsigned mode : 3;
    unsigned prio : 5;
    unsigned flag : 1;
};

static struct Outer g_outer = {
    .pt.x = 11,
    .pt.y = 22,
    .anon_a = 33,
    .anon_b = 44,
    .mode = 5,
    .prio = 19,
    .flag = 1,
};

static int g_matrix[][3] = { 1, 2, 3, 4, 5, 6 };
static struct Outer g_elided = { 100, 200, 300, 400, 3, 7, 1 };
static int *g_clit_ptr = (int[]){ 10, 20, 30, 40 };
static int *g_field_ptr = &g_outer.pt.y;
static int *g_elem_ptr = &g_matrix[1][2];

/* 2. Small (<= 16B) and large (> 16B) struct returns + struct-valued ternary + rvalue `.member` */
struct Small { int a; int b; };
struct Big { long v[5]; };

static struct Small make_small(int x) {
    struct Small s = { x, x * 2 };
    return s;
}

static struct Big make_big(long seed) {
    struct Big b = { { seed, seed + 1, seed + 2, seed + 3, seed + 4 } };
    return b;
}

/* 3. C99/C11 VLA + 2D VLA + runtime sizeof(vla) + __builtin_alloca */
static int test_vla(int n) {
    int arr[n];
    int mat[n][4];
    size_t sz1 = sizeof(arr);
    size_t sz2 = sizeof(mat);
    for (int i = 0; i < n; i++) {
        arr[i] = (i + 1) * 3;
        for (int j = 0; j < 4; j++) {
            mat[i][j] = i * 10 + j;
        }
    }
    int *dyn = (int *)__builtin_alloca((size_t)n * sizeof(int));
    int sum = 0;
    for (int i = 0; i < n; i++) {
        dyn[i] = arr[i] + mat[i][i % 4];
        sum += dyn[i];
    }
    return sum + (int)sz1 + (int)sz2;
}

/* 4. Large 24-case signed & 64-bit unsigned switches (exercises O(log N) binary-search lowering) */
static int big_switch_signed(int x) {
    switch (x) {
        case -100: return 1;
        case -50:  return 2;
        case -10:  return 3;
        case -1:   return 4;
        case 0:    return 5;
        case 1:    return 6;
        case 2:    return 7;
        case 3:    return 8;
        case 5:    return 9;
        case 8:    return 10;
        case 13:   return 11;
        case 21:   return 12;
        case 34:   return 13;
        case 55:   return 14;
        case 89:   return 15;
        case 144:  return 16;
        case 233:  return 17;
        case 377:  return 18;
        case 610:  return 19;
        case 987:  return 20;
        default:   return -9;
    }
}

static int big_switch_u64(uint64_t x) {
    switch (x) {
        case 0ULL: return 10;
        case 1ULL: return 20;
        case 42ULL: return 30;
        case 1000ULL: return 40;
        case 0x100000000ULL: return 50;
        case 0x200000000ULL: return 60;
        case 0x7fffffffffffffffULL: return 70;
        case 0x8000000000000000ULL: return 80;
        case 0xffffffffffffffffULL: return 90;
        default: return -1;
    }
}

/* 5. Simple RLE compressor + decompressor round-trip */
static size_t rle_encode(const uint8_t *in, size_t n, uint8_t *out) {
    size_t o = 0, i = 0;
    while (i < n) {
        uint8_t b = in[i];
        size_t run = 1;
        while (i + run < n && in[i + run] == b && run < 255) run++;
        out[o++] = (uint8_t)run;
        out[o++] = b;
        i += run;
    }
    return o;
}

static size_t rle_decode(const uint8_t *in, size_t n, uint8_t *out) {
    size_t o = 0;
    for (size_t i = 0; i + 1 < n; i += 2) {
        uint8_t cnt = in[i], val = in[i + 1];
        for (uint8_t k = 0; k < cnt; k++) out[o++] = val;
    }
    return o;
}

int main(void) {
    printf("func=%s\n", __func__);
    printf("outer=%d,%d,%d,%d,%u,%u,%u\n",
           g_outer.pt.x, g_outer.pt.y, g_outer.anon_a, g_outer.anon_b,
           g_outer.mode, g_outer.prio, g_outer.flag);
    printf("elided=%d,%d,%d,%d,%u,%u,%u mat=%d,%d\n",
           g_elided.pt.x, g_elided.pt.y, g_elided.anon_a, g_elided.anon_b,
           g_elided.mode, g_elided.prio, g_elided.flag,
           g_matrix[0][2], g_matrix[1][1]);
    printf("ptrs=%d,%d,%d\n", g_clit_ptr[2], *g_field_ptr, *g_elem_ptr);

    /* Local brace elision + nested designator */
    int loc_mat[2][3] = { 9, 8, 7, 6, 5, 4 };
    struct Outer loc_o = { .pt.x = 77, .anon_b = 88, .prio = 12 };
    printf("loc=%d,%d,%d,%d,%u\n", loc_mat[0][1], loc_mat[1][2], loc_o.pt.x, loc_o.anon_b, loc_o.prio);

    /* Struct rvalue member access & ternary */
    int c1 = 1, c0 = 0;
    struct Small s1 = { 10, 20 }, s2 = { 30, 40 };
    printf("rval=%d,%d,%ld\n",
           (c1 ? s1 : s2).a,
           (c0 ? make_small(3) : make_small(9)).b,
           make_big(100).v[4]);

    /* VLAs */
    printf("vla=%d,%d\n", test_vla(5), test_vla(12));

    /* Switches */
    int sw_sum = 0;
    int probes[] = { -100, -99, -10, -1, 0, 1, 7, 13, 55, 144, 610, 987, 999 };
    for (size_t i = 0; i < sizeof(probes) / sizeof(probes[0]); i++) {
        sw_sum = sw_sum * 3 + big_switch_signed(probes[i]);
    }
    uint64_t u_probes[] = {
        0ULL, 42ULL, 43ULL, 0x100000000ULL,
        0x7fffffffffffffffULL, 0x8000000000000000ULL, 0xffffffffffffffffULL
    };
    int usw_sum = 0;
    for (size_t i = 0; i < sizeof(u_probes) / sizeof(u_probes[0]); i++) {
        usw_sum += big_switch_u64(u_probes[i]);
    }
    printf("sw=%d usw=%d\n", sw_sum, usw_sum);

    /* Builtins */
    printf("builtins=%04x,%08x,%016llx,%d,%d,%d,%d,%d,%d,%d\n",
           (unsigned)__builtin_bswap16(0x1234u),
           __builtin_bswap32(0x12345678u),
           (unsigned long long)__builtin_bswap64(0x0102030405060708ULL),
           __builtin_clz(0x00100000u),
           __builtin_ctz(0x00100000u),
           __builtin_popcount(0x55aaff01u),
           __builtin_clzl(0x0000100000000000UL),
           __builtin_ctzl(0x0000100000000000UL),
           __builtin_popcountl(0x0123456789abcdefUL),
           __builtin_choose_expr(sizeof(long) == 8, 64, 32));

    /* RLE round-trip */
    const uint8_t raw[] = "AAAAABBBCCCCCCDDDDDDDDDDEFFFFFFFFF";
    uint8_t enc[128], dec[128];
    size_t elen = rle_encode(raw, sizeof(raw) - 1, enc);
    size_t dlen = rle_decode(enc, elen, dec);
    printf("rle=%zu,%zu,%d\n", elen, dlen, memcmp(raw, dec, dlen));
    return 0;
}
"""


@pytest.mark.skipif(not (_IS_LINUX_AMD64 and _GCC), reason='requires Linux amd64 + gcc')
def test_diff_c11_torture_vla_inits_switch_builtins_rle(tmp_path):
    """C11 torture suite (VLAs, alloca, nested/elided/bitfield/anon static inits, switches, builtins) matches `gcc`."""

    xc_out, _ = _build_and_run_diff(tmp_path, 'torture', [('torture.c', _C11_TORTURE_C)])
    assert 'func=main' in xc_out
    assert 'rle=12,34,0' in xc_out


##
# 5. CPython-style threaded-code bytecode VM (GNU computed goto `&&label` + `goto *ptr`) + `setjmp`/`longjmp`.

_VM_COMPUTED_GOTO_C = r"""
#include <setjmp.h>
#include <stdint.h>
#include <stdio.h>

enum Op {
    OP_HALT = 0,
    OP_PUSH,
    OP_ADD,
    OP_SUB,
    OP_MUL,
    OP_DIV,
    OP_DUP,
    OP_LOAD,
    OP_STORE,
    OP_JLT
};

typedef struct {
    jmp_buf err_env;
    int err_code;
} VmTrap;

static long vm_run(const int *code, VmTrap *trap) {
    static const void * const dispatch[] = {
        &&L_HALT, &&L_PUSH, &&L_ADD, &&L_SUB, &&L_MUL,
        &&L_DIV,  &&L_DUP,  &&L_LOAD, &&L_STORE, &&L_JLT
    };
    long stack[64];
    long locals[16] = { 0 };
    int sp = 0;
    const int *ip = code;

    goto *dispatch[*ip++];

L_PUSH:
    stack[sp++] = *ip++;
    goto *dispatch[*ip++];
L_ADD: {
    long b = stack[--sp], a = stack[--sp];
    stack[sp++] = a + b;
    goto *dispatch[*ip++];
}
L_SUB: {
    long b = stack[--sp], a = stack[--sp];
    stack[sp++] = a - b;
    goto *dispatch[*ip++];
}
L_MUL: {
    long b = stack[--sp], a = stack[--sp];
    stack[sp++] = a * b;
    goto *dispatch[*ip++];
}
L_DIV: {
    long b = stack[--sp], a = stack[--sp];
    if (b == 0) {
        trap->err_code = 42;
        longjmp(trap->err_env, 1);
    }
    stack[sp++] = a / b;
    goto *dispatch[*ip++];
}
L_DUP:
    stack[sp] = stack[sp - 1];
    sp++;
    goto *dispatch[*ip++];
L_LOAD:
    stack[sp++] = locals[*ip++];
    goto *dispatch[*ip++];
L_STORE:
    locals[*ip++] = stack[--sp];
    goto *dispatch[*ip++];
L_JLT: {
    int target = *ip++;
    long b = stack[--sp], a = stack[--sp];
    if (a < b) {
        ip = code + target;
    }
    goto *dispatch[*ip++];
}
L_HALT:
    return sp > 0 ? stack[sp - 1] : 0;
}

int main(void) {
    /* Bytecode program 1: sum i = 1..50 -> 1275, then multiply by 3 -> 3825 */
    const int prog_sum[] = {
        /* 0: */ OP_PUSH, 0, OP_STORE, 0,      /* local[0] = sum = 0 */
        /* 4: */ OP_PUSH, 1, OP_STORE, 1,      /* local[1] = i = 1 */
        /* 8: loop: */
        OP_LOAD, 0, OP_LOAD, 1, OP_ADD, OP_STORE, 0,   /* sum += i */
        OP_LOAD, 1, OP_PUSH, 1, OP_ADD, OP_DUP, OP_STORE, 1, /* i++ (leave new i on stack) */
        OP_PUSH, 51, OP_JLT, 8,                        /* if i < 51 goto 8 */
        OP_LOAD, 0, OP_PUSH, 3, OP_MUL,
        OP_HALT
    };

    /* Bytecode program 2: divide by zero trap caught via setjmp/longjmp */
    const int prog_div0[] = {
        OP_PUSH, 100, OP_PUSH, 0, OP_DIV, OP_HALT
    };

    VmTrap trap;
    trap.err_code = 0;
    volatile int caught = 0;
    volatile long res1 = 0;
    if (setjmp(trap.err_env) == 0) {
        res1 = vm_run(prog_sum, &trap);
        vm_run(prog_div0, &trap);
    } else {
        caught = trap.err_code;
    }
    printf("vm=%ld trap=%d\n", (long)res1, (int)caught);
    return 0;
}
"""


@pytest.mark.skipif(not (_IS_LINUX_AMD64 and _GCC), reason='requires Linux amd64 + gcc')
def test_diff_threaded_bytecode_vm_computed_goto_and_setjmp(tmp_path):
    """Computed-goto threaded bytecode VM + `setjmp`/`longjmp` exception trap matches `gcc -O2`."""

    xc_out, _ = _build_and_run_diff(tmp_path, 'vm', [('vm.c', _VM_COMPUTED_GOTO_C)])
    assert xc_out.strip() == 'vm=3825 trap=42'


##
# 6. Direct C11 `_Atomic` operators (`++`, `+=`, `|=`, struct/array members) across 4 threads + CLI workflow.

_DIRECT_ATOMIC_C = r"""
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>

typedef struct {
    _Atomic long total;
    _Atomic(unsigned int) mask;
    _Atomic int post_sum;
} SharedState;

static SharedState g_state;
static _Atomic int g_arr[4];

static void *worker(void *arg) {
    int tid = *(int *)arg;
    for (int i = 0; i < 4000; i++) {
        ++g_state.total;
        g_state.total += 2;
        g_state.post_sum++;
        g_arr[tid] += 1;
    }
    g_state.mask |= (1u << (unsigned)tid);
    return NULL;
}

int main(void) {
    g_state.total = 100;
    g_state.mask = 0u;
    g_state.post_sum = 0;
    for (int i = 0; i < 4; i++) g_arr[i] = 0;

    pthread_t th[4];
    int ids[4] = { 0, 1, 2, 3 };
    for (int i = 0; i < 4; i++) pthread_create(&th[i], NULL, worker, &ids[i]);
    for (int i = 0; i < 4; i++) pthread_join(th[i], NULL);

    /* Direct atomic read + decrement + _Generic strips _Atomic */
    long t = --g_state.total;
    int gen_ok = _Generic(g_state.post_sum, int: 1, default: 0);
    printf("total=%ld post=%d mask=%u arr=%d,%d,%d,%d gen=%d\n",
           t, (int)g_state.post_sum, (unsigned)g_state.mask,
           (int)g_arr[0], (int)g_arr[1], (int)g_arr[2], (int)g_arr[3], gen_ok);
    return 0;
}
"""


@pytest.mark.skipif(not (_IS_LINUX_AMD64 and _GCC), reason='requires Linux amd64 + gcc')
def test_direct_c11_atomic_operators_and_cli_shared_lib(tmp_path):
    """Direct C11 `_Atomic` operators (`++`, `+=`, `|=`, `--`) across 4 pthreads + `python -m paal.tools.c` CLI."""

    bundle = HostToolchainProber().probe()
    _, linked = CompilerDriver().build_with_bundle(
        [SourceInput('direct_atomic.c', _DIRECT_ATOMIC_C)],
        bundle=bundle,
        extra_libraries=('pthread',),
    )
    exe = os.path.join(str(tmp_path), 'direct_atomic')
    with open(exe, 'wb') as f:
        f.write(linked.data)
    os.chmod(exe, os.stat(exe).st_mode | stat.S_IXUSR)
    proc = subprocess.run([exe], capture_output=True, text=True, timeout=15, check=False)
    assert proc.returncode == 0, f'rc={proc.returncode} stderr={proc.stderr!r}'
    # 100 + 4 * 4000 * 3 - 1 = 48099; post = 16000; mask = 0b1111 = 15
    assert proc.stdout.strip() == 'total=48099 post=16000 mask=15 arr=4000,4000,4000,4000 gen=1'

    # Verify CLI `python -m paal.tools.c probe` -> JSON bundle -> `build --output-kind shared_lib` -> `ctypes.CDLL`!
    bundle_json = os.path.join(str(tmp_path), 'host.json')
    p_probe = subprocess.run(
        [sys.executable, '-m', 'paal.tools.c', 'probe', '-o', bundle_json],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert p_probe.returncode == 0, p_probe.stderr

    lib_c = os.path.join(str(tmp_path), 'cli_lib.c')
    with open(lib_c, 'w') as f:
        f.write('int cli_square(int x) { return x * x; }\n')
    lib_so = os.path.join(str(tmp_path), 'libcli.so')
    p_build = subprocess.run(
        [
            sys.executable, '-m', 'paal.tools.c', 'build',
            '--bundle', bundle_json,
            '--output-kind', 'shared_lib',
            '--soname', 'libcli.so',
            '-o', lib_so,
            lib_c,
        ],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert p_build.returncode == 0, p_build.stderr

    import ctypes
    lib = ctypes.CDLL(lib_so)
    lib.cli_square.argtypes = [ctypes.c_int]
    lib.cli_square.restype = ctypes.c_int
    assert lib.cli_square(13) == 169


##
# 7. ABI differential test: `va_list` param + `va_copy` + `vsnprintf` + `-lm` + `errno` + mixed int/SSE struct ABI.

_ABI_VARARGS_LIBM_C = r"""
#include <errno.h>
#include <math.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static size_t (*g_strlen)(const char *) = strlen;

static double vsum_doubles(int n, va_list ap) {
    va_list ap2;
    va_copy(ap2, ap);
    double s1 = 0.0, s2 = 0.0;
    for (int i = 0; i < n; i++) s1 += va_arg(ap, double);
    for (int i = 0; i < n; i++) s2 += va_arg(ap2, double);
    va_end(ap2);
    return s1 + s2;
}

static double sum_doubles(int n, ...) {
    va_list ap;
    va_start(ap, n);
    double r = vsum_doubles(n, ap);
    va_end(ap);
    return r;
}

static int my_vfmt(char *buf, size_t n, const char *fmt, va_list ap) {
    return vsnprintf(buf, n, fmt, ap);
}

static int my_fmt(char *buf, size_t n, const char *fmt, ...) {
    va_list ap;
    va_start(ap, fmt);
    int r = my_vfmt(buf, n, fmt, ap);
    va_end(ap);
    return r;
}

struct Mixed {
    int tag;
    double val;
};

struct Float3 {
    float x, y, z;
};

static struct Mixed transform_mixed(struct Mixed m, double scale) {
    struct Mixed out = { m.tag + 10, m.val * scale };
    return out;
}

static struct Float3 add_f3(struct Float3 a, struct Float3 b) {
    struct Float3 out = { a.x + b.x, a.y + b.y, a.z + b.z };
    return out;
}

int main(void) {
    errno = 0;
    double sq = sqrt(2.0);
    double pw = pow(2.0, 10.0);
    double sn = sin(0.5);
    strtol("999999999999999999999999999999", NULL, 10);
    int err = errno;

    char buf[128];
    my_fmt(buf, sizeof(buf), "len=%zu sum=%.2f", g_strlen("hello!"), sum_doubles(3, 1.5, 2.25, 3.75));
    struct Mixed m = transform_mixed((struct Mixed){ 7, 2.5 }, 4.0);
    struct Float3 f = add_f3((struct Float3){ 1.0f, 2.0f, 3.0f }, (struct Float3){ 0.5f, 1.5f, 2.5f });

    fprintf(stdout, "%s m=%d,%.2f f=%.1f,%.1f,%.1f math=%.4f,%.1f,%.4f err=%d\n",
            buf, m.tag, m.val, f.x, f.y, f.z, sq, pw, sn, err == ERANGE ? 1 : 0);
    fflush(stdout);
    return 0;
}
"""


@pytest.mark.skipif(not (_IS_LINUX_AMD64 and _GCC), reason='requires Linux amd64 + gcc')
def test_diff_va_list_param_libm_errno_and_mixed_struct_abi(tmp_path):
    """`va_list` params + `va_copy` + `vsnprintf` + `-lm` + `errno` + mixed int/SSE struct ABI match `gcc -O2 -lm`."""

    xc_out, _ = _build_and_run_diff(
        tmp_path,
        'abi_varargs',
        [('abi.c', _ABI_VARARGS_LIBM_C)],
        extra_libraries=('m',),
    )
    assert xc_out == 'len=6 sum=15.00 m=17,10.00 f=1.5,3.5,5.5 math=1.4142,1024.0,0.4794 err=1\n'


##
# 8. 36-header POSIX/Linux system test: sigaction, mmap, pipe/poll, inet_pton/ntop, opendir, dlopen/dlsym on .so!

_POSIX_36_HEADERS_C = r"""
#define _GNU_SOURCE
#include <alloca.h>
#include <arpa/inet.h>
#include <assert.h>
#include <ctype.h>
#include <dirent.h>
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <float.h>
#include <inttypes.h>
#include <limits.h>
#include <locale.h>
#include <math.h>
#include <netinet/in.h>
#include <poll.h>
#include <pthread.h>
#include <setjmp.h>
#include <signal.h>
#include <stdarg.h>
#include <stdatomic.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/time.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>
#include <wchar.h>
#include <wctype.h>

static volatile sig_atomic_t g_got_sig = 0;

static void on_usr1(int sig) {
    g_got_sig = sig;
}

int main(int argc, char **argv) {
    struct sigaction sa;
    memset(&sa, 0, sizeof(sa));
    sa.sa_handler = on_usr1;
    sigemptyset(&sa.sa_mask);
    assert(sigaction(SIGUSR1, &sa, NULL) == 0);
    assert(raise(SIGUSR1) == 0);
    assert(g_got_sig == SIGUSR1);

    int *page = (int *)mmap(NULL, 4096, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    assert(page != MAP_FAILED);
    page[0] = 12345;
    page[1023] = 67890;
    int msum = page[0] + page[1023];
    assert(munmap(page, 4096) == 0);

    int fds[2];
    assert(pipe(fds) == 0);
    assert(write(fds[1], "posix-ok", 8) == 8);
    struct pollfd pfd = { .fd = fds[0], .events = POLLIN, .revents = 0 };
    assert(poll(&pfd, 1, 1000) == 1);
    assert((pfd.revents & POLLIN) != 0);
    char rbuf[16] = { 0 };
    assert(read(fds[0], rbuf, 8) == 8);
    close(fds[0]);
    close(fds[1]);

    struct in_addr ina;
    assert(inet_pton(AF_INET, "127.0.0.1", &ina) == 1);
    char ipbuf[INET_ADDRSTRLEN];
    assert(inet_ntop(AF_INET, &ina, ipbuf, sizeof(ipbuf)) != NULL);
    uint16_t net16 = htons(0x1234u);
    uint32_t net32 = htonl(0x12345678u);

    struct timespec ts;
    assert(clock_gettime(CLOCK_MONOTONIC, &ts) == 0);
    DIR *d = opendir("/tmp");
    assert(d != NULL);
    closedir(d);

    struct S24 { long a, b, c; };
    struct S24 arr[5];
    ptrdiff_t pd = &arr[1] - &arr[4];
    char *stk = (char *)alloca(32);
    strcpy(stk, "alloca-ok");

    int dl_res = -1;
    if (argc > 1) {
        void *handle = dlopen(argv[1], RTLD_NOW);
        assert(handle != NULL);
        typedef int (*plugin_fn)(int, int);
        plugin_fn fn = (plugin_fn)dlsym(handle, "plugin_compute");
        assert(fn != NULL);
        dl_res = fn(19, 23);
        assert(dlclose(handle) == 0);
    }

    printf("sig=%d msum=%d pipe=%s ip=%s net=%04x,%08x pd=%td stk=%s ts=%d dl=%d\n",
           (int)g_got_sig, msum, rbuf, ipbuf, (unsigned)net16, net32, pd, stk, ts.tv_sec >= 0 ? 1 : 0, dl_res);
    return 0;
}
"""


@pytest.mark.skipif(not (_IS_LINUX_AMD64 and _GCC), reason='requires Linux amd64 + gcc')
def test_36_posix_headers_and_dlopen_xc_plugin(tmp_path):
    """
    Compile & link a 36-header POSIX/Linux app (`sigaction`, `mmap`, `pipe`/`poll`, `inet_*`, `alloca`, `dlopen`),
    plus an `paal.tools.c`-built `.so` plugin loaded via `dlopen`/`dlsym` by the `paal.tools.c`-built executable!
    """

    bundle = HostToolchainProber().probe()
    drv = CompilerDriver()

    # 1. Build an paal.tools.c shared-library plugin.
    plugin_src = 'int plugin_compute(int a, int b) { return (a + b) * 10; }\n'
    _, plugin_out = drv.build_shared_library(
        [SourceInput('plugin.c', plugin_src)],
        bundle=bundle,
        soname='libplugin.so',
    )
    plugin_so = os.path.join(str(tmp_path), 'libplugin.so')
    with open(plugin_so, 'wb') as f:
        f.write(plugin_out.data)

    # 2. Build the 36-header POSIX executable with paal.tools.c and pass `plugin_so` as argv[1].
    _, exe_out = drv.build_with_bundle(
        [SourceInput('posix36.c', _POSIX_36_HEADERS_C)],
        bundle=bundle,
        extra_libraries=('m', 'pthread', 'dl'),
    )
    exe = os.path.join(str(tmp_path), 'posix36')
    with open(exe, 'wb') as f:
        f.write(exe_out.data)
    os.chmod(exe, os.stat(exe).st_mode | stat.S_IXUSR)

    proc = subprocess.run([exe, plugin_so], capture_output=True, text=True, timeout=15, check=False)
    assert proc.returncode == 0, f'rc={proc.returncode} stderr={proc.stderr!r}'
    expected_out = (
        'sig=10 msum=80235 pipe=posix-ok ip=127.0.0.1 net=3412,78563412 pd=-3 stk=alloca-ok ts=1 dl=420\n'
    )
    assert proc.stdout == expected_out


##
# 9. Multi-file Thompson NFA Regex Compiler & Matcher (amd64 vs gcc -O2 AND arm64-linux under qemu-aarch64!).

_REGEX_H = r"""
#ifndef PAAL_REGEX_H
#define PAAL_REGEX_H

#include <stddef.h>

typedef enum {
    NFA_CHAR = 0,
    NFA_ANY,
    NFA_SPLIT,
    NFA_MATCH
} NfaKind;

typedef struct {
    NfaKind kind;
    char ch;
    int out1;
    int out2;
} NfaState;

typedef struct {
    NfaState states[256];
    int nstates;
    int start;
} NfaProg;

int nfa_compile(NfaProg *prog, const char *pattern);
int nfa_match(const NfaProg *prog, const char *text);

#endif
"""

_REGEX_C = r"""
#include "regex.h"

typedef struct {
    int start;
    int patch_list[64];
    int npatch;
} Frag;

static int add_state(NfaProg *p, NfaKind k, char c, int o1, int o2) {
    int idx = p->nstates++;
    p->states[idx].kind = k;
    p->states[idx].ch = c;
    p->states[idx].out1 = o1;
    p->states[idx].out2 = o2;
    return idx;
}

static void patch_frag(NfaProg *p, const Frag *f, int target) {
    for (int i = 0; i < f->npatch; i++) {
        int slot = f->patch_list[i];
        int st = slot >> 1;
        if (slot & 1) p->states[st].out2 = target;
        else p->states[st].out1 = target;
    }
}

static Frag concat_frags(NfaProg *p, Frag a, Frag b) {
    patch_frag(p, &a, b.start);
    b.start = a.start;
    return b;
}

static Frag alt_frags(NfaProg *p, Frag a, Frag b) {
    int s = add_state(p, NFA_SPLIT, 0, a.start, b.start);
    Frag out;
    out.start = s;
    out.npatch = 0;
    for (int i = 0; i < a.npatch; i++) out.patch_list[out.npatch++] = a.patch_list[i];
    for (int i = 0; i < b.npatch; i++) out.patch_list[out.npatch++] = b.patch_list[i];
    return out;
}

typedef struct {
    NfaProg *prog;
    const char *pat;
    size_t pos;
} ReParser;

static Frag parse_alt(ReParser *rp);

static Frag parse_atom(ReParser *rp) {
    char c = rp->pat[rp->pos++];
    if (c == '(') {
        Frag inner = parse_alt(rp);
        if (rp->pat[rp->pos] == ')') rp->pos++;
        return inner;
    }
    int s = add_state(rp->prog, c == '.' ? NFA_ANY : NFA_CHAR, c, -1, -1);
    Frag f;
    f.start = s;
    f.patch_list[0] = s << 1;
    f.npatch = 1;
    return f;
}

static Frag parse_repeat(ReParser *rp) {
    Frag f = parse_atom(rp);
    for (;;) {
        char op = rp->pat[rp->pos];
        if (op == '*') {
            rp->pos++;
            int s = add_state(rp->prog, NFA_SPLIT, 0, f.start, -1);
            patch_frag(rp->prog, &f, s);
            f.start = s;
            f.patch_list[0] = (s << 1) | 1;
            f.npatch = 1;
        } else if (op == '+') {
            rp->pos++;
            int s = add_state(rp->prog, NFA_SPLIT, 0, f.start, -1);
            patch_frag(rp->prog, &f, s);
            f.patch_list[0] = (s << 1) | 1;
            f.npatch = 1;
        } else if (op == '?') {
            rp->pos++;
            int s = add_state(rp->prog, NFA_SPLIT, 0, f.start, -1);
            f.start = s;
            f.patch_list[f.npatch++] = (s << 1) | 1;
        } else {
            break;
        }
    }
    return f;
}

static Frag parse_concat(ReParser *rp) {
    Frag f = parse_repeat(rp);
    while (rp->pat[rp->pos] && rp->pat[rp->pos] != '|' && rp->pat[rp->pos] != ')') {
        Frag rhs = parse_repeat(rp);
        f = concat_frags(rp->prog, f, rhs);
    }
    return f;
}

static Frag parse_alt(ReParser *rp) {
    Frag f = parse_concat(rp);
    while (rp->pat[rp->pos] == '|') {
        rp->pos++;
        Frag rhs = parse_concat(rp);
        f = alt_frags(rp->prog, f, rhs);
    }
    return f;
}

int nfa_compile(NfaProg *prog, const char *pattern) {
    prog->nstates = 0;
    ReParser rp = { prog, pattern, 0 };
    Frag root = parse_alt(&rp);
    int m = add_state(prog, NFA_MATCH, 0, -1, -1);
    patch_frag(prog, &root, m);
    prog->start = root.start;
    return 0;
}

static void add_closure(const NfaProg *prog, int st, unsigned char *visited, int *list, int *len) {
    if (st < 0 || visited[st]) return;
    visited[st] = 1;
    if (prog->states[st].kind == NFA_SPLIT) {
        add_closure(prog, prog->states[st].out1, visited, list, len);
        add_closure(prog, prog->states[st].out2, visited, list, len);
        return;
    }
    list[(*len)++] = st;
}

int nfa_match(const NfaProg *prog, const char *text) {
    int cur[256], nxt[256];
    unsigned char vis[256];
    int clen = 0;
    for (int i = 0; i < prog->nstates; i++) vis[i] = 0;
    add_closure(prog, prog->start, vis, cur, &clen);

    for (size_t i = 0; text[i]; i++) {
        char c = text[i];
        int nlen = 0;
        for (int k = 0; k < prog->nstates; k++) vis[k] = 0;
        for (int j = 0; j < clen; j++) {
            const NfaState *st = &prog->states[cur[j]];
            if (st->kind == NFA_ANY || (st->kind == NFA_CHAR && st->ch == c)) {
                add_closure(prog, st->out1, vis, nxt, &nlen);
            }
        }
        clen = nlen;
        for (int j = 0; j < clen; j++) cur[j] = nxt[j];
    }

    for (int j = 0; j < clen; j++) {
        if (prog->states[cur[j]].kind == NFA_MATCH) return 1;
    }
    return 0;
}
"""

_REGEX_MAIN_C = r"""
#include <stdio.h>
#include "regex.h"

int main(void) {
    static const struct {
        const char *pat;
        const char *text;
    } cases[] = {
        { "a(b|c)+d", "abcbcd" },
        { "a(b|c)+d", "ad" },
        { "a(b|c)*d", "ad" },
        { "(paal|qbe)+-c11?", "paalqbe-c1" },
        { "(paal|qbe)+-c11?", "paalqbe-c11" },
        { "(paal|qbe)+-c11?", "paal-c111" },
        { "a.*z", "a12345z" },
        { "a.*z", "a12345y" },
        { "((a|b)(c|d))+", "acbdadbc" },
        { "((a|b)(c|d))+", "acbdx" },
    };
    NfaProg prog;
    int mask = 0;
    for (size_t i = 0; i < sizeof(cases) / sizeof(cases[0]); i++) {
        nfa_compile(&prog, cases[i].pat);
        int m = nfa_match(&prog, cases[i].text);
        printf("%zu:%d ", i, m);
        mask |= (m << (int)i);
    }
    printf("mask=0x%x\n", mask);
    return 0;
}
"""

_REGEX_ARM64_MAIN_C = r"""
#include "regex.h"

int main(void) {
    NfaProg prog;
    nfa_compile(&prog, "(paal|qbe)+-c11?");
    if (!nfa_match(&prog, "paalqbe-c11")) return 1;
    if (!nfa_match(&prog, "qbe-c1")) return 2;
    if (nfa_match(&prog, "paal-c111")) return 3;
    return 0;
}
"""


@pytest.mark.skipif(not (_IS_LINUX_AMD64 and _GCC), reason='requires Linux amd64 + gcc')
def test_diff_multifile_thompson_nfa_regex_amd64_and_arm64_qemu(tmp_path):
    """Multi-file Thompson NFA regex compiler/matcher matches `gcc -O2` and runs on `arm64-linux` under QEMU."""

    xc_out, _ = _build_and_run_diff(
        tmp_path,
        'regex',
        [('regex.c', _REGEX_C), ('main.c', _REGEX_MAIN_C)],
        headers={'regex.h': _REGEX_H},
    )
    assert 'mask=0x15d' in xc_out

    if _QEMU_AARCH64:
        tgt = target_linux_arm64()
        vfs = OverlayFs([DictFs({'/inc/regex.h': _REGEX_H.encode('utf-8')})])
        from ..configs import PreprocessConfig
        ccfg = CompileConfig(
            target=tgt,
            preprocess=PreprocessConfig(include_dirs=('/inc',), include_builtin_headers=True),
        )
        lcfg = LinkConfig(target=tgt, crt_mode=CrtMode.BUILTIN_SYSCALL, libraries=())
        _, linked = CompilerDriver().build_executable(
            [SourceInput('regex.c', _REGEX_C), SourceInput('main.c', _REGEX_ARM64_MAIN_C)],
            compile_config=ccfg,
            link_config=lcfg,
            vfs=vfs,
        )
        arm_exe = os.path.join(str(tmp_path), 'regex_arm64')
        with open(arm_exe, 'wb') as f:
            f.write(linked.data)
        os.chmod(arm_exe, os.stat(arm_exe).st_mode | stat.S_IXUSR)
        proc = subprocess.run([_QEMU_AARCH64, arm_exe], capture_output=True, text=True, timeout=15, check=False)
        assert proc.returncode == 0, f'arm64 regex under qemu-aarch64 returned {proc.returncode}'
