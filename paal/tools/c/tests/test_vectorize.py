"""End-to-end tests for auto-vectorization wiring in `paal.tools.c` (`configs`, `qbeimpl`, and execution)."""
import ctypes as ct
import math

import pytest

from ....asm.linking import Amd64Linker
from ....asm.linking import link_module
from ....asm.tests.tools.jit import map_executable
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
