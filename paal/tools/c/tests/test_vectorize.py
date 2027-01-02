"""End-to-end tests for auto-vectorization wiring in `paal.tools.c` (`configs`, `qbeimpl`, and execution)."""
import ctypes as ct
import math

import pytest

from ....asm.linking import Amd64Linker
from ....asm.linking import link_module
from ....asm.tests.tools.jit import map_executable
from ....targets import CPU_CAP_AMD64_AVX2
from ....targets import host_cpu_caps
from ....utils import marshal as msh
from ..configs import CompileConfig
from ..configs import OptimizeConfig
from ..driver import CompilerDriver
from ..driver import SourceInput
from ..targets import host_target
from ..targets import target_linux_amd64
from ..targets import target_linux_arm64


##


_VEC_C_SRC = """
void fma_c(double *a, double *b, double *c, long n, double k) {
    for (long i = 0; i < n; i++) {
        c[i] = a[i] * b[i] + k;
    }
}

long xorsum_c(long *a, long *b, long n) {
    long s = 7;
    for (long i = 0; i < n; i++) {
        s += a[i] ^ b[i];
    }
    return s;
}

double dot_c(double *a, double *b, long n) {
    double s = 0.0;
    for (long i = 0; i < n; i++) {
        s += a[i] * b[i];
    }
    return s;
}
"""

_NARROW_C_SRC = """
typedef unsigned char u8;
typedef signed char i8;

void add_i32_c(int *a, int *b, int *c, long n) {
    for (long i = 0; i < n; i++) {
        c[i] = a[i] + b[i];
    }
}

int dot_i32_c(int *a, int *b, long n) {
    int s = 0;
    for (long i = 0; i < n; i++) {
        s += a[i] * b[i];
    }
    return s;
}

void fma_f32_c(float *a, float *b, float *c, long n, float k) {
    for (long i = 0; i < n; i++) {
        c[i] = a[i] * b[i] + k;
    }
}

float dot_f32_c(float *a, float *b, long n) {
    float s = 0.0f;
    for (long i = 0; i < n; i++) {
        s += a[i] * b[i];
    }
    return s;
}

void add_u8_c(u8 *a, u8 *b, u8 *c, long n, u8 k) {
    for (long i = 0; i < n; i++) {
        c[i] = (u8)((a[i] + b[i]) ^ k);
    }
}

u8 sum_u8_c(u8 *a, long n) {
    u8 s = 3;
    for (long i = 0; i < n; i++) {
        s = (u8)(s + a[i]);
    }
    return s;
}

i8 sum_i8_c(i8 *a, long n) {
    i8 s = -5;
    for (long i = 0; i < n; i++) {
        s = (i8)(s + a[i]);
    }
    return s;
}
"""


def test_optimize_config_vectorize_marshal_roundtrip():
    assert OptimizeConfig().vectorize is False
    assert OptimizeConfig().vectorize_fast_math is False
    assert msh.unmarshal({}, OptimizeConfig) == OptimizeConfig()

    opt = OptimizeConfig(level=2, vectorize=True, vectorize_fast_math=True)
    assert msh.unmarshal(msh.marshal(opt, OptimizeConfig), OptimizeConfig) == opt


@pytest.mark.parametrize(('arch_name', 'targ_fn', 'fma_tok', 'xor_tok', 'dot_tok'), [
    ('amd64', target_linux_amd64, 'mulpd', 'paddq', 'movhlps'),
    ('arm64', target_linux_arm64, 'fmul\tv', 'add\tv', 'faddp\td'),
])
def test_c_to_simd_codegen_amd64_and_arm64(arch_name, targ_fn, fma_tok, xor_tok, dot_tok):
    drv = CompilerDriver()
    targ = targ_fn()

    # Scalar default: no vector instructions.
    res_off = drv.compile_unit(
        SourceInput('vec.c', _VEC_C_SRC),
        config=CompileConfig(target=targ, optimize=OptimizeConfig(level=2, vectorize=False), emit_asm_text=True),
    )
    asm_off = res_off.unit.asm_text or ''
    assert fma_tok not in asm_off and xor_tok not in asm_off and dot_tok not in asm_off

    # Strict vectorize: fma and xorsum vectorize; FP reduction dot stays scalar.
    res_strict = drv.compile_unit(
        SourceInput('vec.c', _VEC_C_SRC),
        config=CompileConfig(target=targ, optimize=OptimizeConfig(level=2, vectorize=True), emit_asm_text=True),
    )
    asm_strict = res_strict.unit.asm_text or ''
    assert fma_tok in asm_strict and xor_tok in asm_strict
    assert dot_tok not in asm_strict

    # Fast-math vectorize: dot also vectorizes.
    res_fast = drv.compile_unit(
        SourceInput('vec.c', _VEC_C_SRC),
        config=CompileConfig(
            target=targ,
            optimize=OptimizeConfig(level=2, vectorize=True, vectorize_fast_math=True),
            emit_asm_text=True,
        ),
    )
    asm_fast = res_fast.unit.asm_text or ''
    assert fma_tok in asm_fast and xor_tok in asm_fast and dot_tok in asm_fast


@pytest.mark.skipif(host_target().qbe_target != 'amd64_sysv', reason='native amd64_sysv C JIT execution')
def test_c_vectorized_live_execution_disjoint_and_overlapping():
    drv = CompilerDriver()
    cfg_vec = CompileConfig(
        target=target_linux_amd64(),
        optimize=OptimizeConfig(level=2, vectorize=True, vectorize_fast_math=True),
    )
    res = drv.compile_unit(SourceInput('vec.c', _VEC_C_SRC), config=cfg_vec)
    mod = res.unit.asm_module

    probe = link_module(Amd64Linker(), mod, base=0)
    exe = map_executable(bytes(len(probe.data)))
    try:
        img = link_module(Amd64Linker(), mod, base=exe.address)
        exe.write(img.data, 0)

        p = ct.c_void_p
        fma_c = ct.CFUNCTYPE(None, p, p, p, ct.c_int64, ct.c_double)(img.address_of('fma_c'))
        xorsum_c = ct.CFUNCTYPE(ct.c_int64, p, p, ct.c_int64)(img.address_of('xorsum_c'))
        dot_c = ct.CFUNCTYPE(ct.c_double, p, p, ct.c_int64)(img.address_of('dot_c'))

        # Disjoint + edge trip counts (0, 1, 2, 3, 17).
        for n in (0, 1, 2, 3, 17):
            da = (ct.c_double * 32)(*[float(i + 1) * 0.5 for i in range(32)])
            db = (ct.c_double * 32)(*[float((i % 5) - 2) for i in range(32)])
            dc_buf = (ct.c_double * 32)(*([99.0] * 32))
            fma_c(ct.addressof(da), ct.addressof(db), ct.addressof(dc_buf), n, 1.25)
            for i in range(n):
                assert dc_buf[i] == da[i] * db[i] + 1.25
            for i in range(n, 32):
                assert dc_buf[i] == 99.0

            got_dot = dot_c(ct.addressof(da), ct.addressof(db), n)
            exp_dot = sum(da[i] * db[i] for i in range(n))
            assert math.isclose(got_dot, exp_dot, rel_tol=1e-12, abs_tol=1e-12)

            la = (ct.c_int64 * 32)(*[i * 1000003 + 11 for i in range(32)])
            lb = (ct.c_int64 * 32)(*[i * 7919 - 5 for i in range(32)])
            exp_xor = 7 + sum(la[i] ^ lb[i] for i in range(n))
            assert xorsum_c(ct.addressof(la), ct.addressof(lb), n) == exp_xor

        # Overlapping c == a + 1 (loop-carried dependence: runtime guard must fall back to scalar).
        ov_got = (ct.c_double * 20)(*[float(i + 1) * 0.25 for i in range(20)])
        ov_exp = list(ov_got)
        db2 = (ct.c_double * 20)(*[2.0] * 20)
        fma_c(ct.addressof(ov_got), ct.addressof(db2), ct.addressof(ov_got) + 8, 15, 0.5)
        for i in range(15):
            ov_exp[i + 1] = ov_exp[i] * 2.0 + 0.5
        assert list(ov_got) == ov_exp
    finally:
        exe.close()


@pytest.mark.parametrize(('label', 'targ_fn', 'caps', 'expect_toks', 'forbid_toks'), [
    (
        'amd64_sse2',
        target_linux_amd64,
        0,
        ('paddd', 'mulps', 'paddb', 'psrldq'),
        ('vpmulld', 'vzeroupper', 'pmulld'),
    ),
    (
        'amd64_avx2',
        target_linux_amd64,
        CPU_CAP_AMD64_AVX2,
        ('vpaddd', 'vpmulld', 'vmulps', 'vpaddb', 'vpsrldq', 'vzeroupper'),
        (),
    ),
    (
        'arm64_neon',
        target_linux_arm64,
        0,
        ('add\tv', 'mul\tv', 'fmul\tv', 'addv\ts', 'addv\tb', 'faddp\ts'),
        (),
    ),
])
def test_c_narrow_and_avx2_codegen(label, targ_fn, caps, expect_toks, forbid_toks):
    drv = CompilerDriver()
    res = drv.compile_unit(
        SourceInput('narrow.c', _NARROW_C_SRC),
        config=CompileConfig(
            target=targ_fn(),
            target_cpu_caps=caps,
            optimize=OptimizeConfig(level=2, vectorize=True, vectorize_fast_math=True),
            emit_asm_text=True,
        ),
    )
    asm = res.unit.asm_text or ''
    for tok in expect_toks:
        assert tok in asm, f'{label} missing {tok!r}'
    for tok in forbid_toks:
        assert tok not in asm, f'{label} unexpectedly emitted {tok!r}'


@pytest.mark.skipif(host_target().qbe_target != 'amd64_sysv', reason='native amd64_sysv C JIT execution')
@pytest.mark.parametrize('use_avx2', [False, True])
def test_c_narrow_and_avx2_live_execution(use_avx2):
    if use_avx2 and not (host_cpu_caps('amd64') & CPU_CAP_AMD64_AVX2):
        pytest.skip('host CPU does not advertise AVX2')
    drv = CompilerDriver()
    caps = CPU_CAP_AMD64_AVX2 if use_avx2 else 0
    cfg = CompileConfig(
        target=target_linux_amd64(),
        target_cpu_caps=caps,
        optimize=OptimizeConfig(level=2, vectorize=True, vectorize_fast_math=True),
    )
    res = drv.compile_unit(SourceInput('all.c', _VEC_C_SRC + '\n' + _NARROW_C_SRC), config=cfg)
    mod = res.unit.asm_module

    probe = link_module(Amd64Linker(), mod, base=0)
    exe = map_executable(bytes(len(probe.data)))
    try:
        img = link_module(Amd64Linker(), mod, base=exe.address)
        exe.write(img.data, 0)

        p = ct.c_void_p
        fma_c = ct.CFUNCTYPE(None, p, p, p, ct.c_int64, ct.c_double)(img.address_of('fma_c'))
        add_i32 = ct.CFUNCTYPE(None, p, p, p, ct.c_int64)(img.address_of('add_i32_c'))
        dot_i32 = ct.CFUNCTYPE(ct.c_int32, p, p, ct.c_int64)(img.address_of('dot_i32_c'))
        fma_f32 = ct.CFUNCTYPE(None, p, p, p, ct.c_int64, ct.c_float)(img.address_of('fma_f32_c'))
        dot_f32 = ct.CFUNCTYPE(ct.c_float, p, p, ct.c_int64)(img.address_of('dot_f32_c'))
        add_u8 = ct.CFUNCTYPE(None, p, p, p, ct.c_int64, ct.c_uint8)(img.address_of('add_u8_c'))
        sum_u8 = ct.CFUNCTYPE(ct.c_uint8, p, ct.c_int64)(img.address_of('sum_u8_c'))
        sum_i8 = ct.CFUNCTYPE(ct.c_int8, p, ct.c_int64)(img.address_of('sum_i8_c'))

        def s32(v: int) -> int:
            v &= 0xFFFFFFFF
            return v - 0x100000000 if v >= 0x80000000 else v

        def s8(v: int) -> int:
            v &= 0xFF
            return v - 256 if v >= 128 else v

        for n in (0, 1, 3, 4, 5, 7, 8, 9, 15, 16, 17, 31, 32, 33, 65):
            # f64
            da = (ct.c_double * 72)(*[float(i + 1) * 0.25 for i in range(72)])
            db = (ct.c_double * 72)(*[float((i % 7) - 3) for i in range(72)])
            dc_buf = (ct.c_double * 72)(*([99.0] * 72))
            fma_c(ct.addressof(da), ct.addressof(db), ct.addressof(dc_buf), n, 1.5)
            assert [dc_buf[i] for i in range(n)] == [da[i] * db[i] + 1.5 for i in range(n)]
            assert all(dc_buf[i] == 99.0 for i in range(n, 72))

            # i32
            ia = (ct.c_int32 * 72)(*[s32(i * 100003 - 777) for i in range(72)])
            ib = (ct.c_int32 * 72)(*[s32(i * 7919 + 13) for i in range(72)])
            ic = (ct.c_int32 * 72)(*([42] * 72))
            add_i32(ct.addressof(ia), ct.addressof(ib), ct.addressof(ic), n)
            assert [ic[i] for i in range(n)] == [s32(ia[i] + ib[i]) for i in range(n)]
            assert all(ic[i] == 42 for i in range(n, 72))
            exp_di = 0
            for i in range(n):
                exp_di = s32(exp_di + s32(ia[i] * ib[i]))
            assert dot_i32(ct.addressof(ia), ct.addressof(ib), n) == exp_di

            # f32 (exact dyadic quarters)
            fa = (ct.c_float * 72)(*[float((i % 13) - 6) * 0.5 for i in range(72)])
            fb = (ct.c_float * 72)(*[float((i % 5) - 2) * 0.25 for i in range(72)])
            fc = (ct.c_float * 72)(*([77.0] * 72))
            fma_f32(ct.addressof(fa), ct.addressof(fb), ct.addressof(fc), n, 0.75)
            assert [fc[i] for i in range(n)] == [float(ct.c_float(fa[i] * fb[i] + 0.75).value) for i in range(n)]
            assert all(fc[i] == 77.0 for i in range(n, 72))
            got_df = dot_f32(ct.addressof(fa), ct.addressof(fb), n)
            exp_df = sum(fa[i] * fb[i] for i in range(n))
            assert math.isclose(got_df, exp_df, rel_tol=1e-5, abs_tol=1e-5)

            # u8 & i8
            ua = (ct.c_uint8 * 72)(*[(i * 37 + 11) & 0xFF for i in range(72)])
            ub = (ct.c_uint8 * 72)(*[(i * 53 + 7) & 0xFF for i in range(72)])
            uc = (ct.c_uint8 * 72)(*([0xEE] * 72))
            add_u8(ct.addressof(ua), ct.addressof(ub), ct.addressof(uc), n, 0xA5)
            assert [uc[i] for i in range(n)] == [((ua[i] + ub[i]) ^ 0xA5) & 0xFF for i in range(n)]
            assert all(uc[i] == 0xEE for i in range(n, 72))
            assert sum_u8(ct.addressof(ua), n) == (3 + sum(ua[i] for i in range(n))) & 0xFF

            sa = (ct.c_int8 * 72)(*[s8(i * 41 - 100) for i in range(72)])
            assert sum_i8(ct.addressof(sa), n) == s8(-5 + sum(sa[i] for i in range(n)))

        # Overlapping u8 c == a + 17 (within 32-byte AVX2 window -> runtime alias guard must fall back!).
        ov_u = (ct.c_uint8 * 96)(*[(i * 19 + 5) & 0xFF for i in range(96)])
        ov_exp = list(ov_u)
        ub2 = (ct.c_uint8 * 96)(*[(i * 7 + 1) & 0xFF for i in range(96)])
        add_u8(ct.addressof(ov_u), ct.addressof(ub2), ct.addressof(ov_u) + 17, 65, 0x3C)
        for i in range(65):
            ov_exp[i + 17] = ((ov_exp[i] + ub2[i]) ^ 0x3C) & 0xFF
        assert list(ov_u) == ov_exp
    finally:
        exe.close()


_EXTENDED_C_SRC = """
typedef short i16;
typedef unsigned short u16;
typedef unsigned char u8;

void mix_i16_c(i16 *a, i16 *b, i16 *c, int n) {
    for (int i = 0; i < n; i++) {
        c[i] = (i16)((-(a[i] * b[i] + a[i] - b[i])) << 1);
    }
}

void shift_u16_c(u16 *a, u16 *c, unsigned int n) {
    for (unsigned int i = 0; i < n; i++) {
        c[i] = (u16)(a[i] >> 5);
    }
}

void sar_i16_c(i16 *a, i16 *c, int n) {
    for (int i = 0; i < n; i++) {
        c[i] = (i16)(a[i] >> 4);
    }
}

i16 sum_i16_c(i16 *a, int n) {
    i16 s = -7;
    for (int i = 0; i < n; i++) {
        s = (i16)(s + a[i]);
    }
    return s;
}

void clamp_i16_c(i16 *a, i16 *c, int n) {
    for (int i = 0; i < n; i++) {
        i16 x = a[i];
        i16 t = x > -100 ? x : -100;
        c[i] = t < 100 ? t : 100;
    }
}

void min_u8_c(u8 *a, u8 *b, u8 *c, int n) {
    for (int i = 0; i < n; i++) {
        u8 x = a[i], y = b[i];
        c[i] = x < y ? x : y;
    }
}

void max_i32_c(int *a, int *b, int *c, int n) {
    for (int i = 0; i < n; i++) {
        int x = a[i], y = b[i];
        c[i] = x > y ? x : y;
    }
}

void ptr_neg_add_d_c(double *a, double *b, double *c, double *end) {
    for (; a < end; a++, b++, c++) {
        *c = -(*a + *b);
    }
}

void relu_f32_c(float *a, float *c, int n) {
    for (int i = 0; i < n; i++) {
        float x = a[i];
        c[i] = x > 0.0f ? x : 0.0f;
    }
}
"""


@pytest.mark.parametrize(('label', 'targ_fn', 'caps', 'expect_toks'), [
    (
        'amd64_sse2',
        target_linux_amd64,
        0,
        ('pmullw', 'psllw', 'psrlw', 'psraw', 'pminsw', 'pmaxsw', 'pminub', 'maxps'),
    ),
    (
        'amd64_avx2',
        target_linux_amd64,
        CPU_CAP_AMD64_AVX2,
        ('vpmullw', 'vpsllw', 'vpsrlw', 'vpsraw', 'vpminsw', 'vpmaxsw', 'vpminub', 'vpmaxsd', 'vmaxps', 'vzeroupper'),
    ),
    (
        'arm64_neon',
        target_linux_arm64,
        0,
        ('mul\tv', 'shl\tv', 'ushr\tv', 'sshr\tv', 'smin\tv', 'smax\tv', 'umin\tv', 'fmax\tv', 'addv\th'),
    ),
])
def test_c_extended_loops_codegen(label, targ_fn, caps, expect_toks):
    drv = CompilerDriver()
    res = drv.compile_unit(
        SourceInput('ext.c', _EXTENDED_C_SRC),
        config=CompileConfig(
            target=targ_fn(),
            target_cpu_caps=caps,
            optimize=OptimizeConfig(level=2, vectorize=True, vectorize_fast_math=True),
            emit_asm_text=True,
        ),
    )
    asm = res.unit.asm_text or ''
    for tok in expect_toks:
        assert tok in asm, f'{label} missing {tok!r}'


@pytest.mark.skipif(host_target().qbe_target != 'amd64_sysv', reason='native amd64_sysv C JIT execution')
@pytest.mark.parametrize('use_avx2', [False, True])
def test_c_extended_loops_live_execution(use_avx2):
    if use_avx2 and not (host_cpu_caps('amd64') & CPU_CAP_AMD64_AVX2):
        pytest.skip('host CPU does not advertise AVX2')
    drv = CompilerDriver()
    cfg = CompileConfig(
        target=target_linux_amd64(),
        target_cpu_caps=CPU_CAP_AMD64_AVX2 if use_avx2 else 0,
        optimize=OptimizeConfig(level=2, vectorize=True, vectorize_fast_math=True),
    )
    res = drv.compile_unit(SourceInput('ext.c', _EXTENDED_C_SRC), config=cfg)
    mod = res.unit.asm_module

    probe = link_module(Amd64Linker(), mod, base=0)
    exe = map_executable(bytes(len(probe.data)))
    try:
        img = link_module(Amd64Linker(), mod, base=exe.address)
        exe.write(img.data, 0)

        p = ct.c_void_p
        mix_i16 = ct.CFUNCTYPE(None, p, p, p, ct.c_int32)(img.address_of('mix_i16_c'))
        sh_u16 = ct.CFUNCTYPE(None, p, p, ct.c_uint32)(img.address_of('shift_u16_c'))
        sar_i16 = ct.CFUNCTYPE(None, p, p, ct.c_int32)(img.address_of('sar_i16_c'))
        sum_i16 = ct.CFUNCTYPE(ct.c_int16, p, ct.c_int32)(img.address_of('sum_i16_c'))
        clamp_i16 = ct.CFUNCTYPE(None, p, p, ct.c_int32)(img.address_of('clamp_i16_c'))
        min_u8 = ct.CFUNCTYPE(None, p, p, p, ct.c_int32)(img.address_of('min_u8_c'))
        max_i32 = ct.CFUNCTYPE(None, p, p, p, ct.c_int32)(img.address_of('max_i32_c'))
        ptr_neg = ct.CFUNCTYPE(None, p, p, p, p)(img.address_of('ptr_neg_add_d_c'))
        relu_f = ct.CFUNCTYPE(None, p, p, ct.c_int32)(img.address_of('relu_f32_c'))

        def s16(v: int) -> int:
            v &= 0xFFFF
            return v - 0x10000 if v >= 0x8000 else v

        for n in (0, 1, 2, 7, 8, 9, 15, 16, 17, 31, 32, 33, 65):
            ha = (ct.c_int16 * 72)(*[s16(i * 1337 - 15000) for i in range(72)])
            hb = (ct.c_int16 * 72)(*[s16(i * 733 + 5000) for i in range(72)])
            hc = (ct.c_int16 * 72)(*([999] * 72))
            mix_i16(ct.addressof(ha), ct.addressof(hb), ct.addressof(hc), n)
            assert [hc[i] for i in range(n)] == [s16((-(ha[i] * hb[i] + ha[i] - hb[i])) << 1) for i in range(n)]
            assert all(hc[i] == 999 for i in range(n, 72))

            ua = (ct.c_uint16 * 72)(*[(i * 2111 + 30000) & 0xFFFF for i in range(72)])
            uc = (ct.c_uint16 * 72)(*([0xBEEF] * 72))
            sh_u16(ct.addressof(ua), ct.addressof(uc), n)
            assert [uc[i] for i in range(n)] == [ua[i] >> 5 for i in range(n)]

            sc = (ct.c_int16 * 72)()
            sar_i16(ct.addressof(ha), ct.addressof(sc), n)
            assert [sc[i] for i in range(n)] == [ha[i] >> 4 for i in range(n)]

            assert sum_i16(ct.addressof(ha), n) == s16(-7 + sum(ha[i] for i in range(n)))

            cc = (ct.c_int16 * 72)()
            clamp_i16(ct.addressof(ha), ct.addressof(cc), n)
            assert [cc[i] for i in range(n)] == [max(-100, min(100, ha[i])) for i in range(n)]

            ba = (ct.c_uint8 * 72)(*[(i * 37 + 11) & 0xFF for i in range(72)])
            bb = (ct.c_uint8 * 72)(*[(i * 53 + 7) & 0xFF for i in range(72)])
            bc = (ct.c_uint8 * 72)()
            min_u8(ct.addressof(ba), ct.addressof(bb), ct.addressof(bc), n)
            assert [bc[i] for i in range(n)] == [min(ba[i], bb[i]) for i in range(n)]

            ia = (ct.c_int32 * 72)(*[i * 100003 - 2000000 for i in range(72)])
            ib = (ct.c_int32 * 72)(*[i * 7919 - 500000 for i in range(72)])
            ic = (ct.c_int32 * 72)()
            max_i32(ct.addressof(ia), ct.addressof(ib), ct.addressof(ic), n)
            assert [ic[i] for i in range(n)] == [max(ia[i], ib[i]) for i in range(n)]

            da = (ct.c_double * 72)(*[float((i % 9) - 4) * 0.5 for i in range(72)])
            db = (ct.c_double * 72)(*[float((i % 5) - 2) * 0.25 for i in range(72)])
            dc = (ct.c_double * 72)()
            ptr_neg(ct.addressof(da), ct.addressof(db), ct.addressof(dc), ct.addressof(da) + n * 8)
            assert [dc[i] for i in range(n)] == [-(da[i] + db[i]) for i in range(n)]

            fa = (ct.c_float * 72)(*[float((i % 11) - 5) * 0.5 for i in range(72)])
            fc = (ct.c_float * 72)()
            relu_f(ct.addressof(fa), ct.addressof(fc), n)
            assert [fc[i] for i in range(n)] == [max(fa[i], 0.0) for i in range(n)]
    finally:
        exe.close()


_MIXED_C_SRC = """
typedef unsigned char u8;
typedef signed char i8;
typedef short i16;
typedef unsigned short u16;
typedef long long i64;

int sum_u8_i32_c(u8 *a, int n) {
    int s = 0;
    for (int i = 0; i < n; i++) s += a[i];
    return s;
}

i64 sum_i16_i64_c(i16 *a, int n) {
    i64 s = 0;
    for (int i = 0; i < n; i++) s += a[i];
    return s;
}

double sum_f32_f64_c(float *a, int n) {
    double s = 0.0;
    for (int i = 0; i < n; i++) s += (double)a[i];
    return s;
}

void avg_i16_c(i16 *a, i16 *b, i16 *out, int n) {
    for (int i = 0; i < n; i++) {
        out[i] = (i16)((a[i] + b[i]) >> 1);
    }
}

void sat_add_i16_c(i16 *a, i16 *b, i16 *out, int n) {
    for (int i = 0; i < n; i++) {
        int s = a[i] + b[i];
        int t = s > -32768 ? s : -32768;
        out[i] = (i16)(t < 32767 ? t : 32767);
    }
}

void u8_mul_hi_c(u8 *a, u8 *b, u8 *out, int n) {
    for (int i = 0; i < n; i++) {
        out[i] = (u8)((a[i] * b[i]) >> 8);
    }
}

void abs_i32_c(int *a, int *out, int n) {
    for (int i = 0; i < n; i++) {
        int x = a[i];
        out[i] = x < 0 ? -x : x;
    }
}

void i32_to_f64_c(int *a, double *out, int n) {
    for (int i = 0; i < n; i++) {
        out[i] = (double)a[i] * 0.25;
    }
}

void stencil_i32_c(int *a, int *out, int n) {
    for (int i = 1; i < n - 1; i++) {
        out[i] = a[i - 1] + a[i] + a[i + 1];
    }
}

void stencil_i32_long_c(int *a, int *out, long n) {
    for (long i = 1; i < n - 1; i++) {
        out[i] = a[i - 1] + a[i] * 5 + a[i + 1];
    }
}
"""


@pytest.mark.parametrize(('label', 'targ_fn', 'caps', 'expect_toks'), [
    ('amd64_sse2', target_linux_amd64, 0, ('paddd', 'paddq', 'cvtps2pd', 'cvtdq2pd', 'packssdw', 'packuswb')),
    (
        'amd64_avx2',
        target_linux_amd64,
        CPU_CAP_AMD64_AVX2,
        ('vpmovzxbd', 'vpmovsxwq', 'vcvtps2pd', 'vpmovsxwd', 'vpmovzxbw', 'vpabsd', 'vcvtdq2pd'),
    ),
    ('arm64_neon', target_linux_arm64, 0, ('uxtl\tv', 'sxtl\tv', 'fcvtl\tv', 'xtn\tv', 'abs\tv', 'scvtf\tv')),
])
def test_c_mixed_width_widening_abs_stencil_codegen(label, targ_fn, caps, expect_toks):
    drv = CompilerDriver()
    res = drv.compile_unit(
        SourceInput('mixed.c', _MIXED_C_SRC),
        config=CompileConfig(
            target=targ_fn(),
            target_cpu_caps=caps,
            optimize=OptimizeConfig(level=2, vectorize=True, vectorize_fast_math=True),
            emit_asm_text=True,
        ),
    )
    asm = res.unit.asm_text or ''
    for tok in expect_toks:
        assert tok in asm, f'{label} missing {tok!r}'


@pytest.mark.skipif(host_target().qbe_target != 'amd64_sysv', reason='native amd64_sysv C JIT execution')
@pytest.mark.parametrize('use_avx2', [False, True])
def test_c_mixed_width_widening_abs_stencil_live(use_avx2):
    if use_avx2 and not (host_cpu_caps('amd64') & CPU_CAP_AMD64_AVX2):
        pytest.skip('host CPU does not advertise AVX2')
    drv = CompilerDriver()
    cfg = CompileConfig(
        target=target_linux_amd64(),
        target_cpu_caps=CPU_CAP_AMD64_AVX2 if use_avx2 else 0,
        optimize=OptimizeConfig(level=2, vectorize=True, vectorize_fast_math=True),
    )
    res = drv.compile_unit(SourceInput('mixed.c', _MIXED_C_SRC), config=cfg)
    mod = res.unit.asm_module
    probe = link_module(Amd64Linker(), mod, base=0)
    exe = map_executable(bytes(len(probe.data)))
    try:
        img = link_module(Amd64Linker(), mod, base=exe.address)
        exe.write(img.data, 0)
        p = ct.c_void_p
        sum_u8 = ct.CFUNCTYPE(ct.c_int32, p, ct.c_int32)(img.address_of('sum_u8_i32_c'))
        sum_i16 = ct.CFUNCTYPE(ct.c_int64, p, ct.c_int32)(img.address_of('sum_i16_i64_c'))
        sum_f32 = ct.CFUNCTYPE(ct.c_double, p, ct.c_int32)(img.address_of('sum_f32_f64_c'))
        avg_i16 = ct.CFUNCTYPE(None, p, p, p, ct.c_int32)(img.address_of('avg_i16_c'))
        sat_i16 = ct.CFUNCTYPE(None, p, p, p, ct.c_int32)(img.address_of('sat_add_i16_c'))
        u8_mul = ct.CFUNCTYPE(None, p, p, p, ct.c_int32)(img.address_of('u8_mul_hi_c'))
        abs_i32 = ct.CFUNCTYPE(None, p, p, ct.c_int32)(img.address_of('abs_i32_c'))
        i32_f64 = ct.CFUNCTYPE(None, p, p, ct.c_int32)(img.address_of('i32_to_f64_c'))
        stencil = ct.CFUNCTYPE(None, p, p, ct.c_int32)(img.address_of('stencil_i32_c'))
        stencil_l = ct.CFUNCTYPE(None, p, p, ct.c_int64)(img.address_of('stencil_i32_long_c'))

        def s16(v: int) -> int:
            v &= 0xFFFF
            return v - 0x10000 if v >= 0x8000 else v

        for n in (0, 1, 2, 7, 8, 9, 15, 16, 17, 33, 65):
            ua = (ct.c_uint8 * 72)(*[(i * 37 + 19) & 0xFF for i in range(72)])
            ub = (ct.c_uint8 * 72)(*[(i * 71 + 13) & 0xFF for i in range(72)])
            assert sum_u8(ct.addressof(ua), n) == sum(ua[i] for i in range(n))

            ha = (ct.c_int16 * 72)(*[s16(i * 4123 - 25000) for i in range(72)])
            hb = (ct.c_int16 * 72)(*[s16(i * 5311 - 20000) for i in range(72)])
            assert sum_i16(ct.addressof(ha), n) == sum(ha[i] for i in range(n))

            fa = (ct.c_float * 72)(*[float((i % 11) - 5) * 0.25 for i in range(72)])
            assert sum_f32(ct.addressof(fa), n) == sum(float(fa[i]) for i in range(n))

            ho = (ct.c_int16 * 72)()
            avg_i16(ct.addressof(ha), ct.addressof(hb), ct.addressof(ho), n)
            assert [ho[i] for i in range(n)] == [s16((ha[i] + hb[i]) >> 1) for i in range(n)]

            so = (ct.c_int16 * 72)()
            sat_i16(ct.addressof(ha), ct.addressof(hb), ct.addressof(so), n)
            assert [so[i] for i in range(n)] == [max(-32768, min(32767, ha[i] + hb[i])) for i in range(n)]

            mo = (ct.c_uint8 * 72)()
            u8_mul(ct.addressof(ua), ct.addressof(ub), ct.addressof(mo), n)
            assert [mo[i] for i in range(n)] == [((ua[i] * ub[i]) >> 8) & 0xFF for i in range(n)]

            ia = (ct.c_int32 * 72)(*[-(1 << 31) if i == 3 else (i - 30) * 123456 for i in range(72)])
            ao = (ct.c_int32 * 72)()
            abs_i32(ct.addressof(ia), ct.addressof(ao), n)
            assert [ao[i] for i in range(n)] == [x if x == -(1 << 31) else abs(x) for x in [ia[i] for i in range(n)]]

            do = (ct.c_double * 72)()
            i32_f64(ct.addressof(ia), ct.addressof(do), n)
            assert [do[i] for i in range(n)] == [float(ia[i]) * 0.25 for i in range(n)]

            sto = (ct.c_int32 * 72)(*([555] * 72))
            stencil(ct.addressof(ia), ct.addressof(sto), n)
            for i in range(1, max(1, n - 1)):
                assert sto[i] == ct.c_int32(ia[i - 1] + ia[i] + ia[i + 1]).value

            stl = (ct.c_int32 * 72)(*([555] * 72))
            stencil_l(ct.addressof(ia), ct.addressof(stl), n)
            for i in range(1, max(1, n - 1)):
                assert stl[i] == ct.c_int32(ia[i - 1] + ia[i] * 5 + ia[i + 1]).value

            # In-place RAW overlap on 64-bit stencil IV must match sequential C.
            ip_l = (ct.c_int32 * 72)(*[ia[i] for i in range(72)])
            exp_l = [ia[i] for i in range(72)]
            stencil_l(ct.addressof(ip_l), ct.addressof(ip_l), n)
            for i in range(1, max(1, n - 1)):
                exp_l[i] = ct.c_int32(exp_l[i - 1] + exp_l[i] * 5 + exp_l[i + 1]).value
            assert [ip_l[i] for i in range(72)] == exp_l
    finally:
        exe.close()
