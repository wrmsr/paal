# ruff: noqa: S101
"""
Tests for Python JIT loop strip-mining (`paal/hir/lowering/stripmining.py`), `ByteArrayItem`/`StoreByteArrayItem`
hoisting, and end-to-end QBE auto-vectorization (SSE2, AVX2, ARM64 NEON), including edge trip counts, aliasing,
IEEE-754 bit-exactness, exception/deopt semantics, forced-leave checks, relocatable vault caching, and
free-threaded 3.15t concurrent mutation safety.
"""
import array
import math
import threading
import typing as ta

import pytest

from ... import _rt
from ... import get_compiled_metadata
from ...cpy.pipeline import legalize
from ...mir.backend import assemble
from ...mir.backend import function_to_asm
from ...symbols import SymbolTable
from ...targets import CPU_CAP_AMD64_AVX2
from ...targets import Target
from ...utils import dataclasses as dc
from ..lowering.inputs import LowerOptions
from ..lowering.inputs import LowerTarget
from ..lowering.mirlowering import Lowerer
from ..runtime.compiling import build_graph
from ..runtime.compiling import inline_refcounts_for
from ..runtime.compiling import made_from
from ..testing import check
from ..testing import drive
from ..testing import graph_of
from ..testing import hir_session
from ..vault.reloc import compile_relocatable


##


def _compile_asm_and_check_dual_path(
        fn: ta.Callable[..., ta.Any],
        arch: str,
        *,
        cpu_caps: int,
) -> str:
    md = get_compiled_metadata(fn)
    assert md is not None
    _rt.set_thread_disabled(True)
    try:
        made = made_from(md)
        g = build_graph(fn.__code__, made)
        helpers = SymbolTable(_rt.get_helper_addrs())
        opts = LowerOptions(arch=arch, site_plans=made.site_plans, use_deps=False)
        lo = Lowerer(
            LowerTarget(graph=g, code=fn.__code__, helpers=helpers, name=fn.__name__),
            opts,
        )
        ir = lo.lower()
        mir = legalize(ir, helpers, inline_refcounts=inline_refcounts_for(ir, True))
        try:
            # `via_text=True` exercises QBE `ssacheck` + text asm frontend; must match direct binary path byte-for-byte.
            asm = function_to_asm(mir, arch, cpu_caps=cpu_caps, vectorize=True)
            code_direct = assemble(mir, arch, cpu_caps=cpu_caps, vectorize=True)
            code_text = assemble(mir, arch, cpu_caps=cpu_caps, vectorize=True, via_text=True)
            assert code_direct == code_text
            return asm
        finally:
            mir.dispose()
            ir.dispose()
            g.dispose()
    finally:
        _rt.set_thread_disabled(False)


def test_simd_codegen_amd64_avx2_sse2_and_arm64() -> None:
    """Verify strip-mined Python array/bytearray loops emit real AVX2, SSE2, and ARM64 NEON SIMD and pass ssacheck."""

    def fma_d(a: array.array, b: array.array, c: array.array, k: float) -> None:
        for i in range(len(a)):
            c[i] = a[i] * k + b[i]

    def neg_div_d(a: array.array, out: array.array, k: float) -> None:
        for i in range(len(a)):
            out[i] = -(a[i] / k)

    def add_u32(a: array.array, b: array.array, c: array.array) -> None:
        for i in range(len(a)):
            c[i] = (a[i] + b[i]) & 0xFFFFFFFF

    def mul_u32(a: array.array, b: array.array, c: array.array) -> None:
        for i in range(len(a)):
            c[i] = (a[i] * 3 + b[i]) & 0xFFFFFFFF

    def rshift_u32(a: array.array, out: array.array) -> None:
        for i in range(len(a)):
            out[i] = a[i] >> 3

    def rshift_i32(a: array.array, out: array.array) -> None:
        for i in range(len(a)):
            out[i] = a[i] >> 2

    def sum_u32(a: array.array) -> int:
        s = 0
        for i in range(len(a)):
            s = (s + a[i]) & 0xFFFFFFFF
        return s

    def xor_i32(a: array.array) -> int:
        s = 0
        for i in range(len(a)):
            s ^= a[i]
        return s

    def clamp_i32(a: array.array, out: array.array) -> None:
        for i in range(len(a)):
            x = a[i]
            out[i] = min(max(x, -100), 100)

    def add_ba(a: bytearray, b: bytearray, c: bytearray) -> None:
        for i in range(len(a)):
            c[i] = (a[i] + b[i]) & 0xFF

    def xor_ba(a: bytearray, b: bytearray, c: bytearray) -> None:
        for i in range(len(a)):
            c[i] = a[i] ^ b[i]

    def sum_ba_mod(a: bytearray) -> int:
        s = 0
        for i in range(len(a)):
            s = (s + a[i]) & 0xFF
        return s

    def bitwise_ba_red(a: bytearray) -> tuple[int, int, int]:
        rx = 0
        for i in range(len(a)):
            rx ^= a[i]
        ro = 0
        for i in range(len(a)):
            ro |= a[i]
        ra = 0xFF
        for i in range(len(a)):
            ra &= a[i]
        return rx, ro, ra

    def clamp_ba(a: bytearray, out: bytearray) -> None:
        for i in range(len(a)):
            out[i] = min(max(a[i], 10), 200)

    def inv_param_xor_u32(a: array.array, out: array.array, k: int) -> None:
        for i in range(len(a)):
            out[i] = a[i] ^ k

    with hir_session(threshold=2):
        da = array.array('d', [float(i) for i in range(64)])
        db = array.array('d', [float(i * 2) for i in range(64)])
        dc = array.array('d', [0.0] * 64)
        drive(fma_d, [(da, db, dc, 2.5)])
        drive(neg_div_d, [(da, dc, 2.0)])

        ua = array.array('I', [i * 1000003 & 0xFFFFFFFF for i in range(64)])
        ub = array.array('I', [i * 999983 & 0xFFFFFFFF for i in range(64)])
        uc = array.array('I', [0] * 64)
        drive(add_u32, [(ua, ub, uc)])
        drive(mul_u32, [(ua, ub, uc)])
        drive(rshift_u32, [(ua, uc)])
        drive(sum_u32, [(ua,)])
        drive(inv_param_xor_u32, [(ua, uc, 0x12345678)])

        ia = array.array('i', [i * 7 - 200 for i in range(64)])
        io = array.array('i', [0] * 64)
        drive(rshift_i32, [(ia, io)])
        drive(xor_i32, [(ia,)])
        drive(clamp_i32, [(ia, io)])

        ba = bytearray((i * 13 + 7) & 0xFF for i in range(64))
        bb = bytearray((i * 7 + 3) & 0xFF for i in range(64))
        bc = bytearray(64)
        drive(add_ba, [(ba, bb, bc)])
        drive(xor_ba, [(ba, bb, bc)])
        drive(sum_ba_mod, [(ba,)])
        drive(bitwise_ba_red, [(ba,)])
        drive(clamp_ba, [(ba, bc)])

        cases: list[tuple[ta.Callable[..., ta.Any], str, tuple[str, ...], str]] = [
            (fma_d, 'vmulpd', ('mulpd', 'addpd'), '.2d'),
            (neg_div_d, 'vdivpd', ('divpd',), '.2d'),
            (add_u32, 'vpaddd', ('paddd',), '.4s'),
            (mul_u32, 'vpmulld', (), '.4s'),
            (rshift_u32, 'vpsrld', ('psrld',), '.4s'),
            (rshift_i32, 'vpsrad', ('psrad',), '.4s'),
            (sum_u32, 'vpaddd', ('paddd',), '.4s'),
            (xor_i32, 'vpxor', ('pxor',), '.4s'),
            (clamp_i32, 'vpmaxsd', (), '.4s'),
            (add_ba, 'vpaddb', ('paddb',), '.16b'),
            (xor_ba, 'vpxor', ('pxor',), '.16b'),
            (sum_ba_mod, 'vpaddb', ('paddb',), '.16b'),
            (bitwise_ba_red, 'vpand', ('pand', 'por', 'pxor'), '.16b'),
            (clamp_ba, 'vpmaxub', ('pmaxub', 'pminub'), '.16b'),
            (inv_param_xor_u32, 'vpxor', ('pxor',), '.4s'),
        ]
        for fn, avx2_tok, sse2_toks, arm64_tok in cases:
            asm_avx2 = _compile_asm_and_check_dual_path(fn, 'amd64', cpu_caps=CPU_CAP_AMD64_AVX2)
            assert '%ymm' in asm_avx2 and avx2_tok in asm_avx2, (fn.__name__, avx2_tok)
            asm_sse2 = _compile_asm_and_check_dual_path(fn, 'amd64', cpu_caps=0)
            for tok in sse2_toks:
                assert tok in asm_sse2, (fn.__name__, tok)
            asm_arm64 = _compile_asm_and_check_dual_path(fn, 'arm64', cpu_caps=0)
            assert arm64_tok in asm_arm64, (fn.__name__, arm64_tok)


def test_edge_lengths_chunks_and_nonzero_starts() -> None:
    """Test 0..10000 lengths straddling SIMD widths and STRIP_CHUNK=4096 boundaries plus non-zero/negative starts."""

    def fma_slice(a: array.array, b: array.array, c: array.array, start: int, stop: int, k: float) -> int:
        last = -1
        for i in range(start, stop):
            c[i] = a[i] * k + b[i]
            last = i
        return last

    def add_u32_and_sum(a: array.array, b: array.array, c: array.array) -> int:
        for i in range(len(a)):
            c[i] = (a[i] + b[i]) & 0xFFFFFFFF
        s = 0x12345678
        for i in range(len(c)):
            s = (s + c[i]) & 0xFFFFFFFF
        return s

    def xor_and_sum_ba(a: bytearray, b: bytearray, c: bytearray, init_s: int, init_and: int) -> tuple[int, int]:
        for i in range(len(a)):
            c[i] = (a[i] ^ b[i])
        s = init_s
        for i in range(len(c)):
            s = (s + c[i]) & 0xFF
        m = init_and
        for i in range(len(c)):
            m &= c[i]
        return s, m

    def xor_i32_init(a: array.array, init: int) -> int:
        s = init
        for i in range(len(a)):
            s ^= a[i]
        return s

    def clamp_i32_last(a: array.array, out: array.array) -> int:
        x = 999
        for i in range(len(a)):
            x = a[i]
            out[i] = min(max(x, -50), 50)
        return x

    lengths = (
        0, 1, 2, 3, 4, 5, 7, 8, 9, 15, 16, 17, 31, 32, 33, 63, 64, 65,
        4095, 4096, 4097, 4098, 8192, 8193, 10000,
    )

    with hir_session(threshold=2):
        # Warm up on medium arrays.
        w_da = array.array('d', [float(i) for i in range(64)])
        w_db = array.array('d', [float(i + 1) for i in range(64)])
        w_dc = array.array('d', [0.0] * 64)
        drive(fma_slice, [(w_da, w_db, w_dc, 0, 64, 1.5)])

        w_ua = array.array('I', range(64))
        w_ub = array.array('I', range(64))
        w_uc = array.array('I', [0] * 64)
        drive(add_u32_and_sum, [(w_ua, w_ub, w_uc)])

        w_ba = bytearray(range(64))
        w_bb = bytearray(range(64))
        w_bc = bytearray(64)
        drive(xor_and_sum_ba, [(w_ba, w_bb, w_bc, 0, 0xFF)])

        w_ia = array.array('i', range(-32, 32))
        w_io = array.array('i', [0] * 64)
        drive(xor_i32_init, [(w_ia, 0)])
        drive(clamp_i32_last, [(w_ia, w_io)])

        for n in lengths:
            da = array.array('d', [float((i % 97) - 48) * 0.25 for i in range(n)])
            db = array.array('d', [float((i % 53) - 26) * 0.5 for i in range(n)])
            dc = array.array('d', [0.0] * n)
            last = fma_slice(da, db, dc, 0, n, 2.25)
            assert last == (n - 1 if n > 0 else -1), n
            assert list(dc) == [da[i] * 2.25 + db[i] for i in range(n)], n

            ua = array.array('I', [((i * 2654435761) & 0xFFFFFFFF) for i in range(n)])
            ub = array.array('I', [((i * 2246822519 + 7) & 0xFFFFFFFF) for i in range(n)])
            uc = array.array('I', [0] * n)
            got_s = add_u32_and_sum(ua, ub, uc)
            exp_uc = [(a + b) & 0xFFFFFFFF for a, b in zip(ua, ub)]
            assert list(uc) == exp_uc, n
            assert got_s == (0x12345678 + sum(exp_uc)) & 0xFFFFFFFF, n

            ba = bytearray(((i * 37 + 11) & 0xFF) for i in range(n))
            bb = bytearray(((i * 73 + 5) & 0xFF) for i in range(n))
            bc = bytearray(n)
            # Use large / negative initial accumulators to verify outer-fold high-bit exactness!
            init_s = 500
            init_and = (1 << 40) + 0xFF
            got_bs, got_bm = xor_and_sum_ba(ba, bb, bc, init_s, init_and)
            exp_bc = [a ^ b for a, b in zip(ba, bb)]
            assert list(bc) == exp_bc, n
            exp_bs = init_s
            exp_bm = init_and
            for x in exp_bc:
                exp_bs = (exp_bs + x) & 0xFF
                exp_bm &= x
            assert got_bs == exp_bs, n
            assert got_bm == exp_bm, n

            ia = array.array('i', [(((i * 1103515245) & 0xFFFF) - 32768) * 3 for i in range(n)])
            io = array.array('i', [0] * n)
            init_x = (1 << 40) + 5
            got_ix = xor_i32_init(ia, init_x)
            exp_ix = init_x
            for x in ia:
                exp_ix ^= x
            assert got_ix == exp_ix, n
            got_last_x = clamp_i32_last(ia, io)
            assert list(io) == [min(max(x, -50), 50) for x in ia], n
            assert got_last_x == (ia[-1] if n > 0 else 999), n

        # Non-zero start, empty range, and negative start (falls back cleanly to scalar loop).
        da = array.array('d', [float(i) for i in range(100)])
        db = array.array('d', [1.0] * 100)
        dc = array.array('d', [-9.0] * 100)
        assert fma_slice(da, db, dc, 7, 83, 3.0) == 82
        assert list(dc[:7]) == [-9.0] * 7
        assert list(dc[7:83]) == [float(i) * 3.0 + 1.0 for i in range(7, 83)]
        assert list(dc[83:]) == [-9.0] * 17

        assert fma_slice(da, db, dc, 50, 20, 3.0) == -1

        dc_neg = array.array('d', [0.0] * 10)
        da_neg = array.array('d', [float(i) for i in range(10)])
        db_neg = array.array('d', [10.0] * 10)
        assert fma_slice(da_neg, db_neg, dc_neg, -5, 5, 2.0) == 4
        exp_neg = [0.0] * 10
        for idx in range(-5, 5):
            exp_neg[idx] = da_neg[idx] * 2.0 + db_neg[idx]
        assert list(dc_neg) == exp_neg


def test_ieee754_exactness_aliasing_errors_and_leaves() -> None:
    """Verify strict IEEE-754 exactness, aliasing, wrong typecodes, OOB/ZeroDiv/Overflow, and forced leaves."""

    def dot_d(a: array.array, b: array.array) -> float:
        s = 0.0
        for i in range(len(a)):
            s += a[i] * b[i]
        return s

    def fma_d(a: array.array, b: array.array, c: array.array, k: float) -> None:
        for i in range(len(a)):
            c[i] = a[i] * k + b[i]

    def div_d(a: array.array, out: array.array, k: float) -> None:
        for i in range(len(a)):
            out[i] = a[i] / k

    def add_i32_checked(a: array.array, b: array.array, c: array.array) -> None:
        for i in range(len(a)):
            c[i] = a[i] + b[i]

    def xor_ba_k(a: bytearray, out: bytearray, k: int) -> None:
        for i in range(len(a)):
            out[i] = a[i] ^ k

    def clamp_i32_alias(a: array.array, out: array.array) -> int:
        x = 0
        for i in range(len(a)):
            x = a[i]
            out[i] = min(max(x, -10), 10)
        return x

    def u8_arr_add(a: array.array, b: array.array, c: array.array) -> None:
        for i in range(len(a)):
            c[i] = (a[i] + b[i]) & 0xFF

    with hir_session(threshold=2):
        # 1. Strict IEEE-754 non-associative sum (1e16 + 1.0 + ... + -1e16 == 0.0 left-to-right, NOT N!).
        vals = [1e16] + [1.0] * 100 + [-1e16]
        a_ieee = array.array('d', vals)
        b_ieee = array.array('d', [1.0] * len(vals))
        drive(dot_d, [(a_ieee, b_ieee)])
        assert dot_d(a_ieee, b_ieee) == 0.0
        # Signed zero and NaN preservation.
        a_neg0 = array.array('d', [-0.0] * 32)
        b_pos1 = array.array('d', [1.0] * 32)
        assert math.copysign(1.0, dot_d(a_neg0, b_pos1)) == 1.0  # 0.0 + (-0.0) == +0.0
        a_nan = array.array('d', [1.0] * 10 + [float('nan')] + [2.0] * 10)
        b_nan = array.array('d', [1.0] * 21)
        assert math.isnan(dot_d(a_nan, b_nan))

        # 2. Aliased arrays (`out is a` and `a is b is c`).
        da = array.array('d', [float(i) for i in range(64)])
        db = array.array('d', [float(i * 3) for i in range(64)])
        dc = array.array('d', [0.0] * 64)
        drive(fma_d, [(da, db, dc, 2.0)])
        da_al = array.array('d', [float(i) for i in range(64)])
        fma_d(da_al, db, da_al, 2.0)
        assert list(da_al) == [float(i) * 2.0 + float(i * 3) for i in range(64)]

        ia_al = array.array('i', [i - 32 for i in range(64)])
        io_al = array.array('i', [0] * 64)
        drive(clamp_i32_alias, [(ia_al, io_al)])
        got_x = clamp_i32_alias(ia_al, ia_al)
        assert got_x == 31  # pre-clamp value of `ia_al[63]`!
        assert list(ia_al) == [min(max(i - 32, -10), 10) for i in range(64)]

        # 3. Wrong typecode after warming (`array('f')` after `array('d')`).
        fa = array.array('f', [1.0, 2.0, 3.0, 4.0])
        fb = array.array('f', [10.0, 20.0, 30.0, 40.0])
        fc = array.array('f', [0.0] * 4)
        fma_d(fa, fb, fc, 2.0)
        assert list(fc) == [12.0, 24.0, 36.0, 48.0]

        # 4. OOB IndexError must preserve partial writes and never leak array locks.
        short_c = array.array('d', [0.0] * 10)
        with pytest.raises(IndexError):
            fma_d(da, db, short_c, 2.0)
        assert list(short_c) == [da[i] * 2.0 + db[i] for i in range(10)]
        # Verify `da`, `db`, `short_c` are completely unlocked and usable afterwards.
        fma_d(array.array('d', [1.0] * 10), array.array('d', [2.0] * 10), short_c, 3.0)
        assert list(short_c) == [5.0] * 10

        # 5. ZeroDivisionError on `div_d(..., 0.0)` and `div_d(..., -0.0)`.
        drive(div_d, [(da, dc, 2.0)])
        with pytest.raises(ZeroDivisionError):
            div_d(da, dc, 0.0)
        with pytest.raises(ZeroDivisionError):
            div_d(da, dc, -0.0)
        div_d(da, dc, float('inf'))
        assert all(x == 0.0 for x in dc)

        # 6. Signed 32-bit `OverflowError` must NOT be silently wrapped!
        ia1 = array.array('i', [100] * 32)
        ia2 = array.array('i', [200] * 32)
        ia3 = array.array('i', [0] * 32)
        drive(add_i32_checked, [(ia1, ia2, ia3)])
        assert list(ia3) == [300] * 32
        ia_big = array.array('i', [2_000_000_000] * 32)
        with pytest.raises(OverflowError):
            add_i32_checked(ia_big, ia_big, ia3)

        # 7. Non-const invariant out-of-range in `xor_ba_k` raises ValueError cleanly.
        ba = bytearray(range(64))
        bo = bytearray(64)
        drive(xor_ba_k, [(ba, bo, 0x5A)])
        assert list(bo) == [x ^ 0x5A for x in ba]
        with pytest.raises(ValueError, match='byte must be in range'):
            xor_ba_k(ba, bo, 300)
        with pytest.raises(ValueError, match='byte must be in range'):
            xor_ba_k(ba, bo, -1)

        # 8. `array('B')` elementwise addition.
        ba_u8 = array.array('B', range(64))
        bb_u8 = array.array('B', [(i * 3) & 0xFF for i in range(64)])
        bc_u8 = array.array('B', [0] * 64)
        drive(u8_arr_add, [(ba_u8, bb_u8, bc_u8)])
        assert list(bc_u8) == [(a + b) & 0xFF for a, b in zip(ba_u8, bb_u8)]

    # 9. Forced-leave testing via `paal.hir.testing.check(..., leaves=True)`.
    def fma_for_check(n: int) -> list[float]:
        a = array.array('d', [float(i) for i in range(n)])
        b = array.array('d', [float(i * 2) for i in range(n)])
        c = array.array('d', [0.0] * n)
        for i in range(n):
            c[i] = a[i] * 2.5 + b[i]
        return list(c)

    def ba_for_check(n: int) -> tuple[list[int], int]:
        a = bytearray(i & 0xFF for i in range(n))
        b = bytearray((i * 5 + 1) & 0xFF for i in range(n))
        c = bytearray(n)
        for i in range(n):
            c[i] = (a[i] + b[i]) & 0xFF
        s = 0
        for i in range(n):
            s = (s + c[i]) & 0xFF
        return list(c), s

    check(fma_for_check, [(0,), (1,), (2,), (17,), (64,)], leaves=True)
    check(ba_for_check, [(0,), (1,), (2,), (33,), (65,)], leaves=True)


def test_vault_relocatable_autovec_and_mt_stress() -> None:
    """Verify strip-mined vectorized loops compile as relocatable vault artifacts and stay race-free under MT."""

    def xor_ba_mt(a: bytearray, b: bytearray, c: bytearray, n: int) -> None:
        for i in range(n):
            c[i] = a[i] ^ b[i]

    def fma_d_mt(a: array.array, b: array.array, c: array.array, n: int, k: float) -> None:
        for i in range(n):
            c[i] = a[i] * k + b[i]

    with hir_session(threshold=2):
        ba = bytearray(128)
        bb = bytearray(range(128))
        bc = bytearray(128)
        drive(xor_ba_mt, [(ba, bb, bc, 128)])
        g_ba = graph_of(xor_ba_mt)
        assert "ArrayBuf 'ba'" in g_ba and 'ArrayUnlock' in g_ba, g_ba

        da = array.array('d', [float(i) for i in range(128)])
        db = array.array('d', [1.0] * 128)
        dc = array.array('d', [0.0] * 128)
        drive(fma_d_mt, [(da, db, dc, 128, 2.0)])

        # Relocatable vault compile on both amd64 (AVX2) and arm64.
        for fn in (xor_ba_mt, fma_d_mt):
            md = get_compiled_metadata(fn)
            assert md is not None
            made = made_from(md)
            art_x64 = compile_relocatable(
                fn.__code__,
                made,
                target=Target('amd64', 'linux', CPU_CAP_AMD64_AVX2),
            )
            assert len(art_x64.text_bytes) > 0
            art_a64 = compile_relocatable(
                fn.__code__,
                made,
                target=Target('arm64', 'linux', 0),
            )
            assert len(art_a64.text_bytes) > 0

        # Free-threaded 3.15t concurrent stress:
        # - `bytearray` uses CPython critical sections, so concurrent `extend`/`del` resize + JIT strip-mined
        #   loops must be 100% race-free (testing PAAL's `ob_mutex` locking + fallback parity).
        # - `array.array` in CPython 3.15.3t does not guard resize in `arraymodule.c` itself, so stress it with
        #   concurrent multi-threaded JIT readers/writers (contending on `ob_mutex`) without resizing.
        sh_ba = bytearray(256)
        sh_bb = bytearray(range(256))
        sh_bc = bytearray(256)
        sh_da = array.array('d', [1.0] * 256)
        sh_db = array.array('d', [2.0] * 256)
        sh_dc = array.array('d', [0.0] * 256)
        errs: list[BaseException] = []
        bar = threading.Barrier(5)

        def worker_ba() -> None:
            try:
                bar.wait(timeout=10.0)
                for _ in range(300):
                    try:
                        xor_ba_mt(sh_ba, sh_bb, sh_bc, 128)
                    except IndexError:
                        pass
            except BaseException as exc:  # noqa: BLE001
                errs.append(exc)

        def worker_da() -> None:
            try:
                bar.wait(timeout=10.0)
                for _ in range(300):
                    fma_d_mt(sh_da, sh_db, sh_dc, 128, 1.5)
            except BaseException as exc:  # noqa: BLE001
                errs.append(exc)

        def resizer() -> None:
            try:
                bar.wait(timeout=10.0)
                for k in range(300):
                    try:
                        if k & 1:
                            sh_ba.extend(b'\x01' * 64)
                            sh_bc.extend(b'\x02' * 64)
                        else:
                            del sh_ba[64:]
                            del sh_bc[64:]
                    except BufferError:
                        pass
            except BaseException as exc:  # noqa: BLE001
                errs.append(exc)

        threads = [
            threading.Thread(target=worker_ba),
            threading.Thread(target=worker_ba),
            threading.Thread(target=worker_da),
            threading.Thread(target=worker_da),
            threading.Thread(target=resizer),
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=30.0)
            assert not t.is_alive()
        assert not errs, errs


@dc.dataclass(slots=True)
@dc.class_options(no_gc=True, unboxed=True, soa=True)
class _Vec3Soa:
    x: float = dc.field(default=0.0) | dc.field_options(unboxed='f64')
    y: float = dc.field(default=0.0) | dc.field_options(unboxed='f64')
    z: float = dc.field(default=0.0) | dc.field_options(unboxed='f64')


def test_phase6_containers_and_mixed_width_codegen() -> None:
    """Verify AVX2, SSE2, ARM64 NEON, and dual-path parity for bytes, array f/h/H/q, RawList, SoA, and mixed-width."""

    def bytes_xor(bs: bytes, out: bytearray, n: int) -> None:
        for i in range(n):
            out[i] = bs[i] ^ 0x55

    def add_f32(a: array.array, b: array.array, out: array.array, n: int) -> None:
        for i in range(n):
            out[i] = a[i] + b[i]

    def avg_i16(a: array.array, b: array.array, out: array.array, n: int) -> None:
        for i in range(n):
            out[i] = (a[i] + b[i]) >> 1

    def sat_add_i16(a: array.array, b: array.array, out: array.array, n: int) -> None:
        for i in range(n):
            out[i] = min(max(a[i] + b[i], -32768), 32767)

    def xor_u16(a: array.array, b: array.array, out: array.array, n: int) -> None:
        for i in range(n):
            out[i] = a[i] ^ b[i]

    def xor_i64(a: array.array, b: array.array, out: array.array, n: int) -> None:
        for i in range(n):
            out[i] = a[i] ^ b[i]

    def raw_float_fma(n: int) -> float:
        a = [1.5] * n
        b = [2.5] * n
        for i in range(n):
            a[i] = a[i] * 2.0 + b[i]
        return a[n - 1]

    def raw_int_xor(n: int) -> int:
        a = [10] * n
        b = [25] * n
        for i in range(n):
            a[i] = a[i] ^ b[i]
        return a[n - 1]

    def soa_row_add(s: ta.Any, n: int) -> None:
        for i in range(n):
            s[i].z = s[i].x + s[i].y

    def soa_row_scale_y(s: ta.Any, n: int) -> None:
        for i in range(n):
            s[i].z = s[i].y * 2.0

    def mixed_i32_to_f64(ai: array.array, out: array.array, n: int) -> None:
        for i in range(n):
            out[i] = ai[i] * 2.0

    def mixed_bytes_to_f32(bs: bytes, out: array.array, n: int) -> None:
        for i in range(n):
            out[i] = bs[i] * 0.5

    def u8_mul_shr(a: bytearray, b: bytearray, out: bytearray, n: int) -> None:
        for i in range(n):
            out[i] = (a[i] * b[i]) >> 8

    with hir_session(threshold=2):
        bs = bytes(i % 256 for i in range(128))
        ba1 = bytearray(i % 256 for i in range(128))
        ba2 = bytearray((i * 3 + 7) % 256 for i in range(128))
        ba_out = bytearray(128)
        af = array.array('f', [float(i + 1) for i in range(128)])
        bf = array.array('f', [float(i + 2) for i in range(128)])
        cf = array.array('f', [0.0] * 128)
        ah = array.array('h', [((i * 131) % 60000) - 30000 for i in range(128)])
        bh = array.array('h', [((i * 97) % 60000) - 30000 for i in range(128)])
        ch = array.array('h', [0] * 128)
        a_u16 = array.array('H', [(i * 313) & 0xFFFF for i in range(128)])
        b_u16 = array.array('H', [(i * 197) & 0xFFFF for i in range(128)])
        c_u16 = array.array('H', [0] * 128)
        ai = array.array('i', [i * 17 - 500 for i in range(128)])
        aq = array.array('q', [i * 1000003 for i in range(128)])
        bq = array.array('q', [i * 999983 for i in range(128)])
        cq = array.array('q', [0] * 128)
        ad = array.array('d', [0.0] * 128)
        soa = dc.Soa(_Vec3Soa)
        for i in range(128):
            soa.append(_Vec3Soa(float(i), float(i + 1), 0.0))

        specs: list[tuple[ta.Callable[..., ta.Any], tuple[ta.Any, ...], str, str, str]] = [
            (bytes_xor, (bs, ba_out, 128), 'vpxor', 'pxor', '\teor\t'),
            (add_f32, (af, bf, cf, 128), 'vcvtps2pd', 'cvtps2pd', '\tfcvt'),
            (avg_i16, (ah, bh, ch, 128), 'vpmovsxwd', 'vpsrad', '\tsshr\t'),
            (sat_add_i16, (ah, bh, ch, 128), 'vpmaxsd', 'vpminsd', '\tsmax\t'),
            (xor_u16, (a_u16, b_u16, c_u16, 128), 'vpxor', 'pxor', '\teor\t'),
            (xor_i64, (aq, bq, cq, 128), 'vpxor', 'pxor', '\teor\t'),
            (raw_float_fma, (128,), 'vmulpd', 'mulpd', '\tfmul\t'),
            (raw_int_xor, (128,), 'vpxor', 'pxor', '\teor\t'),
            (soa_row_add, (soa, 128), 'vaddpd', 'addpd', '\tfadd\t'),
            (soa_row_scale_y, (soa, 128), 'vmulpd', 'mulpd', '\tfmul\t'),
            (mixed_i32_to_f64, (ai, ad, 128), 'vcvtdq2pd', 'cvtdq2pd', '\tscvtf\t'),
            (mixed_bytes_to_f32, (bs, cf, 128), 'vcvtpd2ps', 'cvtpd2ps', '\tfcvt'),
            (u8_mul_shr, (ba1, ba2, ba_out, 128), 'vpmovzxbw', 'vpmullw', '\tmul\t'),
        ]

        for fn, args, avx2_op, sse2_or_avx2_op, arm64_op in specs:
            drive(fn, [args])
            asm_avx2 = _compile_asm_and_check_dual_path(fn, 'amd64', cpu_caps=CPU_CAP_AMD64_AVX2)
            assert avx2_op in asm_avx2 and '%ymm' in asm_avx2, (fn.__name__, avx2_op)
            asm_sse2 = _compile_asm_and_check_dual_path(fn, 'amd64', cpu_caps=0)
            if sse2_or_avx2_op.startswith('v'):
                assert sse2_or_avx2_op in asm_avx2, (fn.__name__, sse2_or_avx2_op)
            else:
                assert sse2_or_avx2_op in asm_sse2, (fn.__name__, sse2_or_avx2_op)
            asm_arm64 = _compile_asm_and_check_dual_path(fn, 'arm64', cpu_caps=0)
            assert arm64_op in asm_arm64, (fn.__name__, arm64_op)


def test_phase6_idioms_sqrt_abs_widening_iters_stencils_codegen() -> None:
    """Verify AVX2, SSE2, ARM64 NEON, and dual-path parity for sqrt, abs, widening sums, seq/zip iters, and stencils."""

    def sqrt_abs_d(a: array.array, out: array.array, n: int) -> None:
        for i in range(n):
            out[i] = math.sqrt(abs(a[i]))

    def sqrt_raw_d(a: array.array, out: array.array, n: int) -> None:
        for i in range(n):
            out[i] = math.sqrt(a[i])

    def abs_i16_to_u16(a: array.array, out: array.array, n: int) -> None:
        for i in range(n):
            out[i] = abs(a[i])

    def abs_i32_to_u32(a: array.array, out: array.array, n: int) -> None:
        for i in range(n):
            out[i] = abs(a[i])

    def widen_sum_ba(a: bytearray, n: int) -> int:
        s = 0
        for i in range(n):
            s += a[i]
        return s

    def widen_sum_i16(a: array.array, n: int) -> int:
        s = 0
        for i in range(n):
            s += a[i]
        return s

    def widen_sum_i32(a: array.array, n: int) -> int:
        s = 0
        for i in range(n):
            s += a[i]
        return s

    def seq_sum_bytes(bs: bytes) -> int:
        s = 0
        for x in bs:
            s += x
        return s

    def seq_sum_arr_i(a: array.array) -> int:
        s = 0
        for x in a:
            s += x
        return s

    def zip_xor_bytes(a: bytes, b: bytes) -> int:
        s = 0
        for x, y in zip(a, b):
            s += x ^ y
        return s

    def zip_strict_xor_bytes(a: bytes, b: bytes) -> int:
        s = 0
        for x, y in zip(a, b, strict=True):
            s += x ^ y
        return s

    def zip_xor_arr_i(a: array.array, b: array.array) -> int:
        s = 0
        for x, y in zip(a, b):
            s += x ^ y
        return s

    def stencil3_d(a: array.array, out: array.array, n: int) -> None:
        for i in range(1, n - 1):
            out[i] = a[i - 1] + a[i] + a[i + 1]

    with hir_session(threshold=2):
        bs1 = bytes(i % 256 for i in range(128))
        bs2 = bytes((i * 5 + 1) % 256 for i in range(128))
        ba = bytearray(bs1)
        ad = array.array('d', [float(i + 1) for i in range(128)])
        bd = array.array('d', [0.0] * 128)
        ah = array.array('h', [((i * 131) % 60000) - 30000 for i in range(128)])
        a_u16 = array.array('H', [0] * 128)
        ai = array.array('i', [i * 17 - 500 for i in range(128)])
        bi = array.array('i', [i * 13 + 77 for i in range(128)])
        a_u32 = array.array('I', [0] * 128)

        specs: list[tuple[ta.Callable[..., ta.Any], tuple[ta.Any, ...], str, str, str]] = [
            (sqrt_abs_d, (ad, bd, 128), 'vsqrtpd', 'sqrtpd', '\tfsqrt\t'),
            (sqrt_raw_d, (ad, bd, 128), 'vsqrtpd', 'sqrtpd', '\tfsqrt\t'),
            (abs_i16_to_u16, (ah, a_u16, 128), 'vpabsw', 'psubw', '\tabs\t'),
            (abs_i32_to_u32, (ai, a_u32, 128), 'vpabsd', 'psubd', '\tabs\t'),
            (widen_sum_ba, (ba, 128), 'vpmovzxbd', 'paddd', '\taddv\t'),
            (widen_sum_i16, (ah, 128), 'vpmovsxwd', 'paddd', '\taddv\t'),
            (widen_sum_i32, (ai, 128), 'vpmovsxdq', 'paddq', '\tsxtl\t'),
            (seq_sum_bytes, (bs1,), 'vpmovzxbd', 'paddd', '\taddv\t'),
            (seq_sum_arr_i, (ai,), 'vpmovsxdq', 'paddq', '\tsxtl\t'),
            (zip_xor_bytes, (bs1, bs2), 'vpxor', 'pxor', '\teor\t'),
            (zip_strict_xor_bytes, (bs1, bs2), 'vpxor', 'pxor', '\teor\t'),
            (zip_xor_arr_i, (ai, bi), 'vpxor', 'pxor', '\teor\t'),
            (stencil3_d, (ad, bd, 128), 'vaddpd', 'addpd', '\tfadd\t'),
        ]

        for fn, args, avx2_op, sse2_op, arm64_op in specs:
            drive(fn, [args])
            asm_avx2 = _compile_asm_and_check_dual_path(fn, 'amd64', cpu_caps=CPU_CAP_AMD64_AVX2)
            assert avx2_op in asm_avx2 and '%ymm' in asm_avx2, (fn.__name__, avx2_op)
            asm_sse2 = _compile_asm_and_check_dual_path(fn, 'amd64', cpu_caps=0)
            assert sse2_op in asm_sse2, (fn.__name__, sse2_op)
            asm_arm64 = _compile_asm_and_check_dual_path(fn, 'arm64', cpu_caps=0)
            assert arm64_op in asm_arm64, (fn.__name__, arm64_op)


def test_phase6_semantics_edge_cases_exceptions_and_leaves() -> None:
    """
    Verify exact Python semantics across all Phase 6 features:
    - `math.sqrt` (-0.0, NaN, inf, exact ValueError index + partial in-place mutation prefix)
    - `abs` (-0.0, INT16_MIN -> u16, INT32_MIN -> u32, INT32_MIN -> i32 OverflowError)
    - `array('q')` full 64-bit signed values outside s59
    - Unwrapped widening sums crossing s59 -> Python BigInt (both pure and with stores)
    - `VirtualSeqIter` & `VirtualZipIter` across lengths, polymorphic typecodes, aliasing, and `strict=True` ValueError
    - Stencils: disjoint, in-place RAW dependence, negative wrap-around `a[-1]`, and OOB IndexError
    - `dc.Soa[T]` row loops + OOB IndexError + forced-leave parity via `check()`
    """

    def sqrt_inplace(a: array.array, n: int) -> None:
        for i in range(n):
            a[i] = math.sqrt(a[i])

    def abs_f(a: array.array, out: array.array, n: int) -> None:
        for i in range(n):
            out[i] = abs(a[i])

    def abs_h_to_u16(a: array.array, out: array.array, n: int) -> None:
        for i in range(n):
            out[i] = abs(a[i])

    def abs_i_to_u32(a: array.array, out: array.array, n: int) -> None:
        for i in range(n):
            out[i] = abs(a[i])

    def abs_i_to_i(a: array.array, out: array.array, n: int) -> None:
        for i in range(n):
            out[i] = abs(a[i])

    def xor_q(a: array.array, b: array.array, out: array.array, n: int) -> None:
        for i in range(n):
            out[i] = a[i] ^ b[i]

    def sum_widen_from(a: array.array, n: int, init: int) -> int:
        s = init
        for i in range(n):
            s += a[i]
        return s

    def sum_widen_and_copy(a: array.array, out: array.array, n: int, init: int) -> int:
        s = init
        for i in range(n):
            x = a[i]
            out[i] = x
            s += x
        return s

    def seq_sum_arr(a: array.array) -> int:
        s = 0
        for x in a:
            s += x
        return s

    def seq_sum_flt(a: array.array) -> float:
        s = 0.0
        for x in a:
            s += x
        return s

    def zip_dot_flt(a: array.array, b: array.array) -> float:
        s = 0.0
        for x, y in zip(a, b):
            s += x * y
        return s

    def zip_strict_sum(a: bytes, b: bytes) -> int:
        s = 0
        for x, y in zip(a, b, strict=True):
            s += x ^ y
        return s

    def stencil_add(a: array.array, out: array.array, start: int, stop: int) -> None:
        for i in range(start, stop):
            out[i] = a[i - 1] + a[i] + a[i + 1]

    def soa_row(s: ta.Any, n: int) -> None:
        for i in range(n):
            s[i].z = s[i].x + s[i].y

    with hir_session(threshold=2):
        # 1. `math.sqrt`: -0.0, NaN, inf, chunk boundaries, and exact in-place ValueError prefix!
        drive(sqrt_inplace, [(array.array('d', [float(i) for i in range(64)]), 64)])
        special = array.array('d', [-0.0, 0.0, 4.0, float('inf'), float('nan'), 9.0, 16.0, 25.0] * 10)
        sqrt_inplace(special, len(special))
        assert math.copysign(1.0, special[0]) == -1.0 and special[0] == 0.0
        assert math.copysign(1.0, special[1]) == 1.0 and special[1] == 0.0
        assert special[2] == 2.0 and math.isinf(special[3]) and math.isnan(special[4])

        bad_cases = [
            (64, 0), (64, 1), (64, 17), (64, 63),
            (4200, 4095), (4200, 4096), (4200, 4097), (4200, 4199),
        ]
        for n, bad_idx in bad_cases:
            orig = [float(i + 1) for i in range(n)]
            orig[bad_idx] = -2.25
            got = array.array('d', orig)
            with pytest.raises(ValueError, match='nonnegative'):
                sqrt_inplace(got, n)
            expected = [math.sqrt(orig[i]) if i < bad_idx else orig[i] for i in range(n)]
            assert list(got) == expected, (n, bad_idx)

        # 2. `abs`: float (-0.0, -inf, -nan) & int (INT16_MIN, INT32_MIN + OverflowError)
        drive(abs_f, [(array.array('d', [-1.0] * 64), array.array('d', [0.0] * 64), 64)])
        fa_in = array.array('d', [-0.0, -float('inf'), -float('nan'), -3.5, 4.25] * 20)
        fa_out = array.array('d', [0.0] * len(fa_in))
        abs_f(fa_in, fa_out, len(fa_in))
        assert math.copysign(1.0, fa_out[0]) == 1.0 and fa_out[0] == 0.0
        assert fa_out[1] == float('inf') and math.isnan(fa_out[2]) and math.copysign(1.0, fa_out[2]) == 1.0
        assert fa_out[3] == 3.5 and fa_out[4] == 4.25

        drive(abs_h_to_u16, [(array.array('h', [-1] * 64), array.array('H', [0] * 64), 64)])
        ah_edge = array.array('h', [-32768, -32767, -1, 0, 1, 32767] * 30)
        au16_out = array.array('H', [0] * len(ah_edge))
        abs_h_to_u16(ah_edge, au16_out, len(ah_edge))
        assert list(au16_out) == [abs(x) for x in ah_edge]

        drive(abs_i_to_u32, [(array.array('i', [-1] * 64), array.array('I', [0] * 64), 64)])
        ai_edge = array.array('i', [-(1 << 31), -(1 << 31) + 1, -1, 0, 1, (1 << 31) - 1] * 30)
        au32_out = array.array('I', [0] * len(ai_edge))
        abs_i_to_u32(ai_edge, au32_out, len(ai_edge))
        assert list(au32_out) == [abs(x) for x in ai_edge]

        drive(abs_i_to_i, [(array.array('i', [-1] * 64), array.array('i', [0] * 64), 64)])
        ai_ovf = array.array('i', [1, -5, -(1 << 31), 7] * 16)
        ai_ovf_out = array.array('i', [0] * len(ai_ovf))
        with pytest.raises(OverflowError):
            abs_i_to_i(ai_ovf, ai_ovf_out, len(ai_ovf))

        # 3. `array('q')` full 64-bit values outside s59 across chunk boundaries!
        drive(xor_q, [(array.array('q', [1] * 64), array.array('q', [2] * 64), array.array('q', [0] * 64), 64)])
        q_vals = [-(1 << 63), -(1 << 62) + 7, -1, 0, 1, (1 << 62) + 12345, (1 << 63) - 1]
        for n in (0, 1, 2, 7, 65, 4150):
            qa = array.array('q', [q_vals[i % len(q_vals)] for i in range(n)])
            qb = array.array('q', [q_vals[(i * 3 + 2) % len(q_vals)] for i in range(n)])
            qo = array.array('q', [0] * n)
            xor_q(qa, qb, qo, n)
            assert list(qo) == [qa[i] ^ qb[i] for i in range(n)], n

        # 4. Widening sums crossing s59 -> BigInt (pure + with stores)!
        ai_big = array.array('i', [100_000] * 4500)
        drive(sum_widen_from, [(ai_big, 64, 0)])
        for init in (0, (1 << 58) - 500_000, -(1 << 58) + 500_000, (1 << 60)):
            assert sum_widen_from(ai_big, len(ai_big), init) == init + sum(ai_big)

        ao_big = array.array('i', [0] * 4500)
        drive(sum_widen_and_copy, [(ai_big, ao_big, 64, 0)])
        ao_big[:] = array.array('i', [0] * 4500)
        got_s = sum_widen_and_copy(ai_big, ao_big, len(ai_big), (1 << 58) - 250_000)
        assert got_s == (1 << 58) - 250_000 + sum(ai_big)
        assert list(ao_big) == list(ai_big)

        # 5. `VirtualSeqIter` & `VirtualZipIter`: polymorphic typecodes, edge lengths, aliasing, strict=True!
        drive(seq_sum_arr, [(array.array('i', list(range(64))),)])
        for tc, vals in (
            ('B', [i % 256 for i in range(4200)]),
            ('h', [((i * 131) % 60000) - 30000 for i in range(4200)]),
            ('H', [(i * 313) & 0xFFFF for i in range(4200)]),
            ('i', [i * 17 - 1000 for i in range(4200)]),
            ('I', [i * 97 for i in range(4200)]),
            ('q', [i * 1000003 for i in range(128)]),
        ):
            for n in (0, 1, 2, 7, 64, len(vals)):
                arr = array.array(tc, vals[:n])
                assert seq_sum_arr(arr) == sum(vals[:n]), (tc, n)

        drive(seq_sum_flt, [(array.array('d', [1.25] * 64),)])
        for tc in ('d', 'f'):
            for n in (0, 1, 2, 17, 4200):
                f_arr = array.array(tc, [float((i % 13) - 6) * 0.5 for i in range(n)])
                assert seq_sum_flt(f_arr) == sum(f_arr), (tc, n)

        drive(zip_dot_flt, [(array.array('d', [1.5] * 64), array.array('d', [2.5] * 64))])
        for tc in ('d', 'f'):
            a1 = array.array(tc, [float((i % 7) - 3) * 0.25 for i in range(4200)])
            b1 = array.array(tc, [float((i % 11) - 5) * 0.5 for i in range(4150)])
            assert zip_dot_flt(a1, b1) == sum(x * y for x, y in zip(a1, b1))
            assert zip_dot_flt(a1, a1) == sum(x * y for x, y in zip(a1, a1))

        drive(zip_strict_sum, [(bytes(64), bytes(64))])
        for n in (0, 1, 2, 31, 4096, 4097, 4300):
            x1 = bytes(i % 256 for i in range(n))
            x2 = bytes((i * 7 + 3) % 256 for i in range(n))
            assert zip_strict_sum(x1, x2) == sum(a ^ b for a, b in zip(x1, x2, strict=True))
        for n1, n2 in ((10, 9), (9, 10), (4200, 4199), (4199, 4200), (0, 1), (1, 0)):
            with pytest.raises(ValueError, match=r'zip\(\) argument'):
                zip_strict_sum(bytes(n1), bytes(n2))

        # 6. Stencils: disjoint, in-place RAW dependence, negative wrap-around `a[-1]`, and OOB!
        drive(stencil_add, [(array.array('d', [float(i) for i in range(64)]), array.array('d', [0.0] * 64), 1, 63)])
        src_s = array.array('d', [float((i * 7) % 19) * 0.5 for i in range(4200)])
        out_s = array.array('d', [0.0] * 4200)
        stencil_add(src_s, out_s, 1, 4199)
        exp_s = [0.0] + [src_s[i - 1] + src_s[i] + src_s[i + 1] for i in range(1, 4199)] + [0.0]
        assert list(out_s) == exp_s

        # In-place RAW dependence (`a is out`) must match exact sequential Python!
        ip_got = array.array('d', [float(i % 7) * 0.25 for i in range(128)])
        ip_exp = list(ip_got)
        stencil_add(ip_got, ip_got, 1, 127)
        for i in range(1, 127):
            ip_exp[i] = ip_exp[i - 1] + ip_exp[i] + ip_exp[i + 1]
        assert list(ip_got) == ip_exp

        # `start == 0` hits Python negative wrap-around `a[-1]`.
        wrap_src = array.array('d', [float(i + 1) for i in range(64)])
        wrap_out = array.array('d', [0.0] * 64)
        stencil_add(wrap_src, wrap_out, 0, 63)
        assert wrap_out[0] == wrap_src[-1] + wrap_src[0] + wrap_src[1]

        # OOB `a[i + 1]` raises exact IndexError after writing prefix.
        short_src = array.array('d', [1.0] * 20)
        short_out = array.array('d', [0.0] * 20)
        with pytest.raises(IndexError):
            stencil_add(short_src, short_out, 1, 20)
        assert list(short_out[:19]) == [0.0] + [3.0] * 18 and short_out[19] == 0.0

        # 7. `dc.Soa[T]` row loop + OOB IndexError + forced-leave parity via `check()`.
        soa = dc.Soa(_Vec3Soa)
        for i in range(4200):
            soa.append(_Vec3Soa(float(i), float(i * 2 + 1), 0.0))
        drive(soa_row, [(soa, 64)])
        soa_row(soa, 4200)
        assert [soa[i].z for i in (0, 1, 63, 4095, 4096, 4199)] == [
            float(i) + float(i * 2 + 1) for i in (0, 1, 63, 4095, 4096, 4199)
        ]
        with pytest.raises(IndexError):
            soa_row(soa, 4201)

    # Forced-leave parity checks across Phase 6 loops!
    check(
        zip_strict_sum,
        [(bytes(i % 256 for i in range(32)), bytes((i * 3) % 256 for i in range(32)))],
    )
    check(
        lambda: sum_widen_from(array.array('i', list(range(32))), 32, 0),
        [()],
    )


def test_phase6_vault_reloc_and_mt_iter_stress() -> None:
    """Verify Vault relocatable compilation + 3.15t MT contention on unlocked VirtualSeqIter/VirtualZipIter arrays."""

    def sqrt_d_v(a: array.array, out: array.array, n: int) -> None:
        for i in range(n):
            out[i] = math.sqrt(a[i])

    def zip_i_mt(a: array.array, b: array.array) -> int:
        s = 0
        for x, y in zip(a, b):
            s += x ^ y
        return s

    def seq_i_mt(a: array.array) -> int:
        s = 0
        for x in a:
            s += x
        return s

    def add_f_v(a: array.array, b: array.array, out: array.array, n: int) -> None:
        for i in range(n):
            out[i] = a[i] + b[i]

    def soa_row_v(s: ta.Any, n: int) -> None:
        for i in range(n):
            s[i].z = s[i].x + s[i].y

    with hir_session(threshold=2):
        ad = array.array('d', [float(i + 1) for i in range(128)])
        bd = array.array('d', [0.0] * 128)
        af = array.array('f', [float(i + 1) for i in range(128)])
        bf = array.array('f', [float(i + 2) for i in range(128)])
        cf = array.array('f', [0.0] * 128)
        ai = array.array('i', [i * 17 - 500 for i in range(512)])
        bi = array.array('i', [i * 13 + 77 for i in range(512)])
        soa = dc.Soa(_Vec3Soa)
        for i in range(128):
            soa.append(_Vec3Soa(float(i), float(i + 1), 0.0))

        drive(sqrt_d_v, [(ad, bd, 128)])
        drive(zip_i_mt, [(ai, bi)])
        drive(seq_i_mt, [(ai,)])
        drive(add_f_v, [(af, bf, cf, 128)])
        drive(soa_row_v, [(soa, 128)])

        for fn in (sqrt_d_v, zip_i_mt, seq_i_mt, add_f_v, soa_row_v):
            md = get_compiled_metadata(fn)
            assert md is not None
            made = made_from(md)
            art_x64 = compile_relocatable(
                fn.__code__,
                made,
                target=Target('amd64', 'linux', CPU_CAP_AMD64_AVX2),
            )
            assert len(art_x64.text_bytes) > 0
            art_a64 = compile_relocatable(
                fn.__code__,
                made,
                target=Target('arm64', 'linux', 0),
            )
            assert len(art_a64.text_bytes) > 0

        # Free-threaded 3.15t MT contention stress on unlocked VirtualSeqIter / VirtualZipIter arrays
        # (including aliased `zip(ai, ai)` contending on `ob_mutex` via `casb` + `PyMutex_Unlock`).
        exp_zip = sum(x ^ y for x, y in zip(ai, bi))
        exp_seq = sum(ai)
        errs: list[BaseException] = []
        bar = threading.Barrier(4)

        def worker(tid: int) -> None:
            try:
                bar.wait(timeout=10.0)
                for k in range(300):
                    if (tid + k) % 3 == 0:
                        assert zip_i_mt(ai, bi) == exp_zip
                    elif (tid + k) % 3 == 1:
                        assert zip_i_mt(ai, ai) == 0
                    else:
                        assert seq_i_mt(ai) == exp_seq
            except BaseException as exc:  # noqa: BLE001
                errs.append(exc)

        threads = [threading.Thread(target=worker, args=(i,)) for i in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=30.0)
            assert not t.is_alive()
        assert not errs, errs
