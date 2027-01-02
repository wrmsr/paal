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
