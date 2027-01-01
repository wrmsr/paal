"""
Zero-dependency, Darwin-safe mini C11 differential fuzzer test for `paal.tools.c`.

Generates deterministic UB-free C11 test programs exercising integer/unsigned arithmetic, bitfields
(assignment, compound assignment, prefix/postfix `++`/`--`), `float`/`double` literal & cast rounding,
dense/sparse `switch` statements, `_Atomic` RMW/CAS, and structs, and verifies exact stdout parity
between `paal.tools.c` (`-O0` and `-O2`) and the host C compiler (`cc`/`gcc`/`clang`).

Gracefully skips when no host C compiler or native execution toolchain is available.
"""
import os
import platform
import random
import shutil
import stat
import subprocess
import sys

import pytest

from ....utils import dataclasses as dc
from ..configs import CompileConfig
from ..configs import LinkConfig
from ..configs import OptimizeConfig
from ..driver import CompilerDriver
from ..driver import SourceInput
from ..errors import CCompilerError
from ..link import LinkInput
from ..probe import HostToolchainProber
from ..targets import target_darwin_arm64
from ..targets import target_linux_amd64
from ..targets import target_linux_arm64


##


_SUPPORTED_HOST = (
    (sys.platform == 'linux' and platform.machine() in ('x86_64', 'amd64', 'aarch64', 'arm64'))
    or (sys.platform == 'darwin' and platform.machine() in ('x86_64', 'amd64', 'arm64'))
)


def _find_host_cc() -> str | None:
    for cand in ('clang', 'gcc', 'cc'):
        p = shutil.which(cand)
        if p is not None:
            return p
    return None


def _gen_c11_program(seed: int) -> str:
    """Generate a deterministic, UB-free C11 differential test program."""

    rng = random.Random(seed)
    i1 = rng.randint(-1000, 1000)
    i2 = rng.randint(1, 97)
    u1 = rng.randint(1, 0xFFFFFF)
    u2 = rng.randint(1, 31)
    f_lit = f'{rng.randint(1, 99)}.{rng.randint(10, 99)}f'
    bf_init = rng.randint(0, 7)
    bf_add = rng.randint(1, 30)
    sw_n = rng.randint(8, 12)
    sw_cases = '\n'.join(
        f'        case {k}: acc ^= ({k * rng.randint(3, 19)}u + (unsigned)x); break;'
        for k in range(sw_n)
    )

    return f"""
#include <stdio.h>
#include <stdint.h>
#include <stdatomic.h>

typedef struct {{
    unsigned u3 : 3;
    int s4 : 4;
    unsigned u11 : 11;
}} Bf;

static uint64_t mix64(uint64_t x) {{
    x ^= x >> 17;
    x *= 0xbf58476d1ce4e5b9ULL;
    x ^= x >> 31;
    return x;
}}

static unsigned run_switch(int n) {{
    unsigned acc = 0x12345u;
    for (int x = -1; x <= n + 1; x++) {{
        switch (x) {{
{sw_cases}
        default: acc += (unsigned)(x + 17); break;
        }}
    }}
    return acc;
}}

int main(void) {{
    int64_t a = {i1}LL;
    int64_t b = {i2}LL;
    uint64_t u = {u1}ULL;
    uint32_t sh = {u2}u;

    int64_t r1 = (a / b) * 3LL + (a % b);
    uint64_t r2 = mix64((u << (sh & 15u)) | (u >> (32u - (sh & 15u))));

    // Binary32 float literal + cast-to-double + i64->f32 rounding check.
    float f = {f_lit};
    double d = (double)f;
    uint64_t d_bits = 0;
    __builtin_memcpy(&d_bits, &d, sizeof(d_bits));
    int64_t big = (1LL << 53) + {rng.randint(1, 255)}LL;
    float fb = (float)big;
    uint32_t fb_bits = 0;
    __builtin_memcpy(&fb_bits, &fb, sizeof(fb_bits));

    // Bitfield assignment, compound assignment, and prefix/postfix increment results.
    Bf bf = {{ {bf_init}u, -3, 123u }};
    unsigned p1 = ++bf.u3;
    unsigned p2 = (bf.u3 += {bf_add}u);
    int p3 = ++bf.s4;
    int p4 = (bf.s4 = -25);
    unsigned p5 = bf.u11++;

    // C11 _Atomic RMW and CAS.
    _Atomic uint64_t at = {u1}ULL;
    uint64_t old_a = atomic_fetch_add(&at, 19ULL);
    uint64_t exp = old_a + 19ULL;
    int cas_ok = atomic_compare_exchange_strong(&at, &exp, exp ^ 0x55AAULL);
    uint64_t at_final = atomic_load(&at);

    unsigned sw = run_switch({sw_n});
    printf(
        "%lld %llu %llu %u | %u %u %d %d %u %u %d %u | %llu %d %llu | %u\\n",
        (long long)r1,
        (unsigned long long)r2,
        (unsigned long long)d_bits,
        (unsigned)fb_bits,
        p1, p2, p3, p4, p5,
        (unsigned)bf.u3, (int)bf.s4, (unsigned)bf.u11,
        (unsigned long long)old_a, cas_ok, (unsigned long long)at_final,
        sw
    );
    return 0;
}}
"""


@pytest.mark.skipif(not _SUPPORTED_HOST, reason='requires Linux or Darwin amd64/arm64 host')
def test_mini_c11_differential_fuzz(tmp_path) -> None:
    """Differential-fuzz `paal.tools.c` (`-O0` and `-O2`) against the host C compiler across 8 seeds."""

    host_cc = _find_host_cc()
    if host_cc is None:
        pytest.skip('no host C compiler (clang/gcc/cc) found')

    bundle = HostToolchainProber().probe()
    drv = CompilerDriver(verify_ir=True)
    vfs = bundle.build_vfs()

    for seed in range(100, 108):
        src = _gen_c11_program(seed)
        c_path = os.path.join(str(tmp_path), f'fuzz_{seed}.c')
        ref_exe = os.path.join(str(tmp_path), f'ref_{seed}')
        with open(c_path, 'w', encoding='utf-8') as f:
            f.write(src)

        r_cc = subprocess.run(
            [host_cc, '-std=c11', '-O2', c_path, '-o', ref_exe],
            capture_output=True,
            text=True,
            check=False,
        )
        if r_cc.returncode != 0:
            pytest.skip(f'host compiler {host_cc} could not compile C11 test: {r_cc.stderr[:200]}')

        ref_run = subprocess.run([ref_exe], capture_output=True, text=True, check=True, timeout=10)

        for opt_level in (0, 2):
            ccfg = CompileConfig(
                target=bundle.target,
                preprocess=bundle.preprocess,
                optimize=OptimizeConfig(level=opt_level),
            )
            compiled = drv.compile_unit(SourceInput(f'fuzz_{seed}.c', src), config=ccfg, vfs=vfs)
            lcfg: LinkConfig = dc.replace(bundle.effective_link)
            linked = drv.link_units(
                [LinkInput(f'fuzz_{seed}.o', raw_bytes=compiled.object_bytes)],
                config=lcfg,
                vfs=vfs,
            )
            paal_exe = os.path.join(str(tmp_path), f'paal_{seed}_O{opt_level}')
            with open(paal_exe, 'wb') as f:
                f.write(linked.data)
            os.chmod(paal_exe, os.stat(paal_exe).st_mode | stat.S_IXUSR)

            got_run = subprocess.run([paal_exe], capture_output=True, text=True, check=True, timeout=10)
            assert got_run.stdout == ref_run.stdout, (
                f'seed={seed} O{opt_level} mismatch:\n  ref={ref_run.stdout!r}\n  got={got_run.stdout!r}'
            )


def test_mini_c11_abi_cafe_cross_target() -> None:
    """Zero-dep Darwin-safe randomized C11 composite ABI codegen sweep across AMD64, Linux ARM64, and Darwin ARM64."""

    rng = random.Random(51001)
    prims = (
        ('signed char', 1),
        ('unsigned char', 1),
        ('short', 2),
        ('int', 4),
        ('unsigned int', 4),
        ('long long', 8),
        ('float', 4),
        ('double', 8),
    )
    decls = []
    funcs = []
    for idx in range(24):
        tname = f'T{idx}'
        is_union = rng.random() < 0.25
        is_packed = (not is_union) and (rng.random() < 0.25)
        fields = []
        for fi in range(rng.randint(1, 4)):
            pty, palign = rng.choice(prims)
            if (not is_union) and rng.random() < 0.15 and pty in ('int', 'unsigned int'):
                fields.append(f'{pty} f{fi} : {rng.randint(1, 15)};')
            elif rng.random() < 0.20:
                fields.append(f'{pty} f{fi}[{rng.randint(1, 3)}];')
            else:
                al = ''
                if (not is_packed) and (not is_union) and rng.random() < 0.20:
                    choices = [a for a in (4, 8, 16) if a >= palign]
                    al = f'_Alignas({rng.choice(choices)}) '
                fields.append(f'{al}{pty} f{fi};')
        kw = 'union' if is_union else 'struct'
        attr = ' __attribute__((packed))' if is_packed else ''
        decls.append(f'typedef {kw}{attr} {{ {" ".join(fields)} }} {tname};')
        funcs.append(
            f'{tname} id_{tname}(long long p0, {tname} v, long long tail) {{ (void)p0; (void)tail; return v; }}',
        )

    src = '\n'.join(decls) + '\n' + '\n'.join(funcs) + '\n'
    drv = CompilerDriver(verify_ir=True)
    for targ in (target_linux_amd64(), target_linux_arm64(), target_darwin_arm64()):
        res = drv.compile_unit(
            SourceInput('abi_cafe.c', src),
            config=CompileConfig(target=targ, optimize=OptimizeConfig(level=2)),
        )
        assert len(res.object_bytes) > 0


def test_mini_c11_frontend_crash_fuzz() -> None:
    """Zero-dep Darwin-safe frontend/preprocessor/parser/layout mutation fuzzer: only CCompilerError is allowed."""

    drv = CompilerDriver(verify_ir=True)
    cfg = CompileConfig(target=target_linux_amd64(), optimize=OptimizeConfig(level=1))

    hostile_seeds = (
        'struct S { struct S x; }; int f(void) { return sizeof(struct S); }\n',
        'int a[-5];\n',
        'int a[1000000000000000000LL];\n',
        'struct B { int x : -3; };\n',
        'int f(void) { return __builtin_clz(); }\n',
        'int f(void) { return __builtin_memcpy(); }\n',
        'int f(void) { return __atomic_load_n(); }\n',
        '#define P(a, b) a ## b\n#if P(1, x)\nint x;\n#endif\n',
        '#if 0 ? (1 / 0) : 1\nint ok = 1;\n#endif\n',
        'typedef int T; T f(T x) { return x + 1; }\n',
    )
    tokens = (
        'int', 'struct', 'union', 'enum', 'const', 'volatile', '_Alignas(16)', '(', ')', '{', '}', '[', ']', ';', ',',
        ':', '0', '-1', '1x', 'a', 'b', '*', '&', '++', '+=', '?', '#if', '#define', '##',
        '__builtin_ctz', '__atomic_fetch_add', 'sizeof', '_Generic', 'return',
    )
    rng = random.Random(51002)
    cases = list(hostile_seeds)
    for _ in range(140):
        base = rng.choice(hostile_seeds)
        if rng.random() < 0.5:
            # Mutate a real seed
            pos = rng.randrange(len(base))
            mut = base[:pos] + rng.choice(tokens) + ' ' + base[pos:]
        else:
            mut = ' '.join(rng.choice(tokens) for _ in range(rng.randint(2, 16))) + '\n'
        cases.append(mut)

    for idx, src in enumerate(cases):
        try:
            drv.compile_unit(SourceInput(f'mut_{idx}.c', src), config=cfg)
        except CCompilerError:
            pass
