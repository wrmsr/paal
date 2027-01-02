"""
Tests for follow-up compiler extensions riding on `GuardGlobal` tables, `exact_i64`, `VirtualZipIter`, and
stack-resident `RawIntList`:

- `GuardGlobal` for immutable `bytes` tables and `frozenset[int]`, plus range-driven unchecked `BytesItem`
- `TupleFloatItem` for module-level `tuple[float, ...]` tables (including `-0.0`, `NaN`, bounds elision, invalidation)
- `exact_i64` `mul` (constant and dynamic) plus 1-step `IntMask` / `rshift(>=5)` consumers
- `VirtualZipIter` + `ZipVal` for 2..4 arguments and `strict=True` / `strict=False`
- `RawIntList` `ListRepeat` (`[val] * n`) initialization and monotonic bounds-check elision
- `RawFloatList` (`list[float]`) on the shared 8-byte stack-inline buffer (`OP_MAT_FLOAT_LIST` /
  `ll_raw_float_list_mat`)
- Vault cross-process cache round-trip and arm64/amd64 cross-arch assembly
"""
import ctypes as ct
import gc
import importlib
import math
import os
import subprocess
import sys
import tempfile
import textwrap
import typing as ta

import pytest

from ... import _rt
from ... import api
from ...targets import Target
from ...utils import dataclasses as dc
from ..runtime.compiling import generate
from ..runtime.compiling import made_from
from ..runtime.compiling import plan_sites
from ..testing import check
from ..testing import drive
from ..testing import graph_of
from ..testing import hir_session


##


_SBOX: bytes = bytes(((i * 73) ^ 0x5A) & 0xFF for i in range(256))
_INT_FSET: frozenset[int] = frozenset((2, 3, 5, 7, 11, 13, 17, 19, 23, 29))
_FLOAT_TABLE: tuple[float, ...] = (
    -0.0,
    0.5,
    1.25,
    -3.75,
    float('nan'),
    float('inf'),
    -float('inf'),
    2.5,
    0.125,
    10.0,
    -20.5,
    3.141592653589793,
    1e-12,
    1e12,
    42.0,
    -99.25,
)


def _assert_cross_arch(fn: ta.Any) -> None:
    md = api.get_compiled_metadata(fn.__code__)
    assert md is not None
    _rt.set_thread_disabled(True)
    try:
        made = made_from(md)
        made = dc.replace(made, site_plans=plan_sites(fn.__code__, made.profile))
        for arch in ('arm64', 'amd64'):
            gen = generate(fn.__code__, made, target=Target(arch, 'linux'))
            assert len(gen.machine) > 0
    finally:
        _rt.set_thread_disabled(False)


def test_guard_global_bytes_frozenset_and_unchecked_bytes_item() -> None:
    """
    - Module-level `bytes` tables and `frozenset[int]` lift to `GuardGlobal`.
    - Range-proven `BytesItem` on constant `bytes` (`i & 255`) or symbolic `range(len(buf))` elides bounds checks.
    - Negative indices, OOB `IndexError`, and global rebinding invalidate cleanly.
    """

    def sbox_sum(data: bytes) -> int:
        acc = 0
        for i in range(len(data)):
            b = data[i]
            acc += _SBOX[b & 255]
        return acc + _SBOX[0]

    def sbox_checked_idx(idx: int) -> int:
        return _SBOX[idx]

    def count_in_fset(xs: list[int]) -> int:
        cnt = 0
        for x in xs:
            if x in _INT_FSET:
                cnt += 1
        return cnt

    sample = bytes(range(64))
    want_sbox = sbox_sum(sample)
    want_fset = count_in_fset(list(range(40)))

    with hir_session(direct_entries=True):
        drive(sbox_sum, [(b'abcd',), (sample,)])
        g_sb = graph_of(sbox_sum)
        assert 'GuardGlobal' in g_sb, g_sb
        assert 'BytesItem unchecked' in g_sb, g_sb
        assert sbox_sum(sample) == want_sbox
        assert _rt.get_code_state(sbox_sum.__code__)['deopts'] == 0
        _assert_cross_arch(sbox_sum)

        drive(sbox_checked_idx, [(0,), (15,), (255,)])
        assert sbox_checked_idx(-1) == _SBOX[-1]
        with pytest.raises(IndexError):
            sbox_checked_idx(256)
        with pytest.raises(IndexError):
            sbox_checked_idx(-257)

        drive(count_in_fset, [([1, 2, 3, 4],), ([5, 6, 7, 29, 30],)])
        g_fs = graph_of(count_in_fset)
        assert 'GuardGlobal' in g_fs, g_fs
        assert count_in_fset(list(range(40))) == want_fset
        assert _rt.get_code_state(count_in_fset.__code__)['deopts'] == 0

        # Global rebind invalidation for both `bytes` and `frozenset[int]`.
        orig_sbox = _SBOX
        orig_fset = _INT_FSET
        try:
            globals()['_SBOX'] = bytes([9] * 256)
            assert sbox_sum(b'abc') == 9 * 4
            globals()['_INT_FSET'] = frozenset((1, 2))
            assert count_in_fset([1, 2, 3, 5]) == 2
        finally:
            globals()['_SBOX'] = orig_sbox
            globals()['_INT_FSET'] = orig_fset

    check(sbox_sum, [(b'hello',)], [(b'',), (sample,)])
    check(sbox_checked_idx, [(0,), (5,)], [(-1,), (255,), (256,)])


def test_tuple_float_item_and_invalidation() -> None:
    """
    - Module-level `tuple[float, ...]` lifts to `GuardGlobal` + `TupleFloatItem` (`unchecked` via range).
    - Preserves `-0.0` sign bit, `NaN`, `inf`, negative indices, OOB `IndexError`, and rebind invalidation.
    """

    def float_table_sum(n: int) -> float:
        acc = 0.0
        for i in range(n):
            idx = (i & 3) + 8
            acc += _FLOAT_TABLE[idx]
        return acc + _FLOAT_TABLE[1]

    def float_table_idx(idx: int) -> float:
        # Multiply by 1.0 to unbox into `TupleFloatItem` while preserving `-0.0`, `NaN`, and `+/-inf`.
        return _FLOAT_TABLE[idx] * 1.0

    want_sum = float_table_sum(32)

    with hir_session(direct_entries=True):
        drive(float_table_sum, [(8,), (16,)])
        g = graph_of(float_table_sum)
        assert 'GuardGlobal' in g, g
        assert 'TupleFloatItem unchecked' in g, g
        assert float_table_sum(32) == want_sum
        assert _rt.get_code_state(float_table_sum.__code__)['deopts'] == 0
        _assert_cross_arch(float_table_sum)

        drive(float_table_idx, [(1,), (2,), (3,)])
        g_idx = graph_of(float_table_idx)
        assert 'TupleFloatItem' in g_idx, g_idx
        neg_zero = float_table_idx(0)
        assert neg_zero == 0.0 and math.copysign(1.0, neg_zero) == -1.0
        assert math.isnan(float_table_idx(4))
        assert math.isinf(float_table_idx(5)) and float_table_idx(5) > 0
        assert math.isinf(float_table_idx(6)) and float_table_idx(6) < 0
        assert float_table_idx(-1) == _FLOAT_TABLE[-1]
        with pytest.raises(IndexError):
            float_table_idx(16)
        with pytest.raises(IndexError):
            float_table_idx(-17)

        orig_tbl = _FLOAT_TABLE
        try:
            globals()['_FLOAT_TABLE'] = tuple(float(i + 1) for i in range(16))
            assert float_table_sum(4) == (9.0 + 10.0 + 11.0 + 12.0) + 2.0
        finally:
            globals()['_FLOAT_TABLE'] = orig_tbl

    check(float_table_sum, [(8,)], [(0,), (20,)])
    check(float_table_idx, [(1,), (2,)], [(0,), (4,), (-1,), (16,)])


def test_exact_i64_mul_and_mask_rshift_consumers() -> None:
    """
    - `exact_i64` supports both constant and dynamic `mul` (fast `mag < 1<<31` and cold `ll_mul_i64_ovf`).
    - 1-step `IntMask(BoxInt(exact_i64), mask)` and `rshift(exact_i64, k >= 5)` consume `exact_i64` directly.
    - True i64 overflows (`INT64_MIN * -1`, `(1<<62) * 8`) deopt cleanly to exact Python arbitrary-precision ints.
    """

    def mul_const_rshift_loop(n: int, seed: int) -> int:
        x = seed & 0x7FFFFFFF
        acc = 0
        for _ in range(n):
            prod = x * 2654435761
            acc = (acc + (prod >> 32)) & 0xFFFFFFFF
            x = (prod + 1) & 0x7FFFFFFF
        return acc

    def mul_const_i64_ovf(x: int) -> int:
        v = x + 0
        p = v * 2654435761
        return (p >> 32) + (p & 0xFFFFFFFF)

    def mul_dyn_hi_lo(a: int, b: int) -> int:
        # Unbox `a` and `b` via `+ 0` so `IntArithObj mul` receives unboxed `Rep.INT` leaves and fuses to
        # `exact_i64`, consumed directly by 1-step `rshift(32)` and `IntMask(0xFFFFFFFF)`.
        x = a + 0
        y = b + 0
        p = x * y
        return (p >> 32) + (p & 0xFFFFFFFF)

    def mul_neg_const(a: int) -> int:
        return (a * -1000000007) >> 5

    want_loop = mul_const_rshift_loop(50, 123456789)

    with hir_session(direct_entries=True):
        drive(mul_const_rshift_loop, [(10, 12345), (20, 67890)])
        g_loop = graph_of(mul_const_rshift_loop)
        assert 'IntWideChain exact_i64' in g_loop, g_loop
        assert 'mul' in g_loop, g_loop
        assert mul_const_rshift_loop(50, 123456789) == want_loop
        assert _rt.get_code_state(mul_const_rshift_loop.__code__)['deopts'] == 0
        _assert_cross_arch(mul_const_rshift_loop)

        drive(mul_dyn_hi_lo, [(0x7FFFFFFF, 0x7FFFFFFF), (1 << 40, 1 << 20)])
        g_dyn = graph_of(mul_dyn_hi_lo)
        assert 'IntWideChain exact_i64' in g_dyn, g_dyn
        assert 'mul' in g_dyn, g_dyn
        _assert_cross_arch(mul_dyn_hi_lo)

        # Fast-path 32x32, slow-path > 1<<31 without overflow, negative, and true i64 overflow deopt.
        for a, b in (
            (0x7FFFFFFF, 0x7FFFFFFF),
            (1 << 40, 1 << 20),
            (-(1 << 40), 1 << 20),
            (1 << 62, 8),
            (-(1 << 63), -1),
            ((1 << 63) - 1, 2),
        ):
            assert mul_dyn_hi_lo(a, b) == ((a * b) >> 32) + ((a * b) & 0xFFFFFFFF)

        drive(mul_const_i64_ovf, [(0x7FFFFFFF,), (1 << 30,)])
        assert 'IntWideChain exact_i64' in graph_of(mul_const_i64_ovf)
        # 0xFFFFFFFF * 2654435761 > INT64_MAX: must deopt cleanly via exact const-mul range check.
        want_ovf = ((0xFFFFFFFF * 2654435761) >> 32) + ((0xFFFFFFFF * 2654435761) & 0xFFFFFFFF)
        assert mul_const_i64_ovf(0xFFFFFFFF) == want_ovf

        drive(mul_neg_const, [(1000000000,), (-2000000000,)])
        assert mul_neg_const(1 << 33) == ((1 << 33) * -1000000007) >> 5
        assert mul_neg_const(1 << 50) == ((1 << 50) * -1000000007) >> 5

    check(
        mul_const_rshift_loop,
        [(10, 12345), (15, 0xDEADBEEF)],
        [(0, 1), (25, 0xFFFFFFFF)],
    )
    check(
        mul_dyn_hi_lo,
        [(0x12345678, 0x23456789)],
        [(1 << 40, 1 << 20), (1 << 62, 8), (-(1 << 63), -1), (0, -5)],
    )


def test_virtual_zip_iter_3_4_args_and_strict() -> None:
    """
    - `VirtualZipIter` + `ZipVal` support 3-arg and 4-arg `zip(...)` over `list`/`tuple`/polymorphic seqs.
    - `strict=True` virtualizes with zero deopts on equal lengths and raises exact CPython `ValueError` messages
      on every shorter/longer mismatch position; `strict=False` stops at shortest without raising.
    - Zero refcount leaks when earlier fetched refs are closed on shorter later sequences.
    """

    def zip3_poly(a: ta.Any, b: ta.Any, c: ta.Any) -> int:
        tot = 0
        for x, y, z in zip(a, b, c):
            tot += x * 100 + y * 10 + z
        return tot

    def zip4_strict(a: list[int], b: tuple[int, ...], c: list[int], d: tuple[int, ...]) -> int:
        tot = 0
        for w, x, y, z in zip(a, b, c, d, strict=True):
            tot += w + x * 2 + y * 3 + z * 4
        return tot

    def zip3_strict_poly(a: ta.Any, b: ta.Any, c: ta.Any) -> int:
        tot = 0
        for x, y, z in zip(a, b, c, strict=True):
            tot += x + y + z
        return tot

    def zip2_strict_false(a: list[int], b: list[int]) -> int:
        tot = 0
        for x, y in zip(a, b, strict=False):
            tot += x + y
        return tot

    with hir_session(direct_entries=True):
        drive(zip3_poly, [([1, 2], (3, 4), [5, 6]), ((7, 8), [9, 10], (11, 12))])
        g3 = graph_of(zip3_poly)
        assert 'VirtualZipIter' in g3 and 'ZipVal' in g3 and 'ZipVal [2]' in g3, g3
        assert 'Call 3' not in g3, g3
        assert (api.get_compiled_metadata(zip3_poly.__code__) or {}).get('frameless_offset') is not None
        assert zip3_poly([1, 2, 3], (4, 5), [6, 7, 8, 9]) == (100 + 40 + 6) + (200 + 50 + 7)
        assert zip3_poly([1, 2, 3], (4, 5, 6), [7]) == (100 + 40 + 7)
        assert zip3_poly([], [1], [2]) == 0
        _assert_cross_arch(zip3_poly)

        drive(zip4_strict, [([1, 2], (3, 4), [5, 6], (7, 8)), ([9], (10,), [11], (12,))])
        g4 = graph_of(zip4_strict)
        assert 'VirtualZipIter' in g4 and 'strict' in g4, g4
        assert 'ZipVal [2]' in g4 and 'ZipVal [3]' in g4, g4
        assert zip4_strict([1, 2, 3], (4, 5, 6), [7, 8, 9], (10, 11, 12)) == (
            (1 + 8 + 21 + 40) + (2 + 10 + 24 + 44) + (3 + 12 + 27 + 48)
        )
        assert _rt.get_code_state(zip4_strict.__code__)['deopts'] == 0
        _assert_cross_arch(zip4_strict)

        # Exact CPython ValueError messages on every mismatch position.
        with pytest.raises(ValueError, match=r'argument 2 is shorter than argument 1'):
            zip4_strict([1, 2], (3,), [5, 6], (7, 8))
        with pytest.raises(ValueError, match=r'argument 3 is shorter than arguments 1-2'):
            zip4_strict([1, 2], (3, 4), [5], (7, 8))
        with pytest.raises(ValueError, match=r'argument 4 is shorter than arguments 1-3'):
            zip4_strict([1, 2], (3, 4), [5, 6], (7,))
        with pytest.raises(ValueError, match=r'argument 2 is longer than argument 1'):
            zip4_strict([1], (3, 4), [5], (7,))
        with pytest.raises(ValueError, match=r'argument 3 is longer than arguments 1-2'):
            zip4_strict([1], (3,), [5, 6], (7,))
        with pytest.raises(ValueError, match=r'argument 4 is longer than arguments 1-3'):
            zip4_strict([1], (3,), [5], (7, 8))
        with pytest.raises(ValueError, match=r'argument 2 is longer than argument 1'):
            zip4_strict([], (1,), [], ())
        with pytest.raises(ValueError, match=r'argument 2 is shorter than argument 1'):
            zip4_strict([1], (), [1], (1,))

        drive(zip3_strict_poly, [([1, 2], (3, 4), [5, 6]), ((7,), [8], (9,))])
        g3s = graph_of(zip3_strict_poly)
        assert 'VirtualZipIter' in g3s and 'strict' in g3s, g3s
        assert zip3_strict_poly((1, 2), [3, 4], (5, 6)) == 21
        assert _rt.get_code_state(zip3_strict_poly.__code__)['deopts'] == 0
        with pytest.raises(ValueError, match=r'argument 3 is longer than arguments 1-2'):
            zip3_strict_poly((1,), [2], [3, 4])

        drive(zip2_strict_false, [([1, 2], [3, 4]), ([5], [6])])
        g2f = graph_of(zip2_strict_false)
        assert 'VirtualZipIter' in g2f and 'strict' not in g2f, g2f
        assert zip2_strict_false([1, 2, 3], [10]) == 11

        # Refcount leak test with 4-arg zip when arg 4 is shorter (closes refs 0, 1, 2 cleanly).
        alive = 0

        class _T:
            def __init__(self, v: int) -> None:
                nonlocal alive
                self.v = v
                alive += 1

            def __del__(self) -> None:
                nonlocal alive
                alive -= 1

        def zip4_tracked(a: list[ta.Any], b: list[ta.Any], c: list[ta.Any], d: list[ta.Any]) -> int:
            s = 0
            for w, x, y, z in zip(a, b, c, d):
                s += w.v + x.v + y.v + z.v
            return s

        drive(zip4_tracked, [([_T(1), _T(2)], [_T(3), _T(4)], [_T(5), _T(6)], [_T(7), _T(8)])] * 3)
        assert 'VirtualZipIter' in graph_of(zip4_tracked)
        gc.collect()
        base = alive
        for _ in range(10):
            assert zip4_tracked(
                [_T(1), _T(2), _T(3)],
                [_T(10), _T(20), _T(30)],
                [_T(100), _T(200), _T(300)],
                [_T(1000)],
            ) == 1111
        gc.collect()
        assert alive == base

    check(
        zip4_strict,
        [([1, 2], (3, 4), [5, 6], (7, 8))],
        [
            ([], (), [], ()),
            ([1, 2], (3,), [5, 6], (7, 8)),
            ([1], (3, 4), [5], (7,)),
            ([1, 2], (3, 4), [5, 6], (7,)),
        ],
    )
    check(
        zip3_poly,
        [([1, 2], (3, 4), [5, 6])],
        [([1, 2, 3], (4,), [5, 6]), ([1], (2, 3), [4, 5]), ([1, 2.5], (3, 4), [5, 6])],
    )


def test_raw_int_list_repeat_and_bounds_elision() -> None:
    """
    - `[val] * n` and `n * [val]` (`ListRepeat`) unbox to `BuildIntList repeat` with zero seed list allocation.
    - Monotonic bounds analysis marks `IntListItem` / `IntListStore` `unchecked` for `range(n)` and `range(len(a))`.
    - Handles `n <= 0`, inline `<= 64`, heap spill `> 64`, ping-pong reuse with varying `n`, and OOB unwind.
    """

    def sieve_sum(n: int) -> int:
        buf = [1] * n
        for i in range(n):
            buf[i] = (buf[i] + i * 3) & 0xFFFFFFFF
        tot = 0
        for i in range(len(buf)):
            tot += buf[i]
        return tot

    def repeat_dynamic_fill(x: int, n: int) -> int:
        buf = [x + 1] * n
        if n > 0:
            buf[0] += 10
            return buf[0] + buf[n - 1] + len(buf)
        return len(buf)

    def repeat_ping_pong(rounds: int, n: int) -> int:
        acc = 0
        for r in range(rounds):
            buf = [r] * (n + (r & 1) * 80)
            for i in range(len(buf)):
                buf[i] += i
            acc += buf[len(buf) - 1]
        return acc

    def repeat_oob(n: int, idx: int) -> int:
        buf = [0] * n
        return buf[idx]

    want_inline = sieve_sum(40)
    want_spill = sieve_sum(200)
    want_pp = repeat_ping_pong(6, 20)

    with hir_session(direct_entries=True):
        drive(sieve_sum, [(20,), (40,)])
        g_sv = graph_of(sieve_sum)
        assert 'BuildIntList slot=0 repeat' in g_sv, g_sv
        assert 'ListRepeat' not in g_sv, g_sv
        assert 'IntListStore unchecked' in g_sv, g_sv
        assert 'IntListItem unchecked' in g_sv, g_sv
        assert sieve_sum(40) == want_inline
        assert sieve_sum(200) == want_spill
        assert sieve_sum(0) == 0
        assert sieve_sum(-5) == 0
        assert _rt.get_code_state(sieve_sum.__code__)['deopts'] == 0
        _assert_cross_arch(sieve_sum)

        drive(repeat_dynamic_fill, [(5, 10), (7, 20)])
        g_df = graph_of(repeat_dynamic_fill)
        assert 'BuildIntList' in g_df and 'repeat' in g_df, g_df
        assert repeat_dynamic_fill(5, 100) == 16 + 6 + 100
        assert repeat_dynamic_fill(5, 0) == 0
        assert repeat_dynamic_fill(5, -3) == 0

        drive(repeat_ping_pong, [(4, 16), (6, 20)])
        g_pp = graph_of(repeat_ping_pong)
        assert 'BuildIntList slot=0/1 repeat' in g_pp, g_pp
        assert repeat_ping_pong(6, 20) == want_pp
        assert _rt.get_code_state(repeat_ping_pong.__code__)['deopts'] == 0
        _assert_cross_arch(repeat_ping_pong)

        drive(repeat_oob, [(100, 5), (100, 99)])
        assert 'BuildIntList' in graph_of(repeat_oob)
        with pytest.raises(IndexError):
            repeat_oob(100, 100)

    check(sieve_sum, [(12,)], [(0,), (-3,), (80,)])
    check(repeat_dynamic_fill, [(4, 10)], [(9, 0), (9, -2), (9, 80)])
    check(repeat_ping_pong, [(3, 10)], [(4, 20)])


def test_raw_float_list_inline_repeat_spill_pingpong_and_deopt() -> None:
    """
    - `RawFloatList` (`list[float]`) unboxes `[1.5, ...]`, `[] + append(float)`, and `[0.0] * n` onto the shared
      8-byte stack-inline buffer (`BuildIntList float`, `IntListItem float`, `IntListStore float`,
      `IntListAppend float`).
    - Preserves `-0.0` sign bit, `NaN`, `inf`, heap spill > 64, 2-slot ping-pong, deopt materialization via
      `OP_MAT_FLOAT_LIST` / `ll_raw_float_list_mat`, OOB unwind, and OOM cleanup.
    """

    def float_repeat_kernel(n: int) -> float:
        buf = [0.0] * n
        for i in range(n):
            buf[i] = float(i) * 0.5 + 1.25
        tot = 0.0
        for i in range(len(buf)):
            tot += buf[i]
        return tot

    def float_append_and_specials(n: int, nan_v: float) -> tuple[float, float, float, int]:
        xs: list[float] = []
        xs.append(-0.0)
        xs.append(nan_v * 1.0)
        for i in range(n):
            xs.append(float(i) * 0.25)
        return xs[0], xs[1], xs[-1], len(xs)

    def float_ping_pong(rounds: int, n: int) -> float:
        acc = 0.0
        for r in range(rounds):
            buf = [float(r) * 0.5] * n
            for i in range(n):
                buf[i] = buf[i] + float(i) * 0.125
            acc += buf[n - 1]
        return acc

    class _Idx(int):
        pass

    def float_deopt_inspect(n: int, trigger: ta.Any) -> float:
        buf = [1.5, 2.5]
        for i in range(n):
            buf.append(float(i) + 0.25)
        # Deopt on `_Idx` (int subclass) fails `GuardType int`, materializing `buf: list[float]` via
        # `OP_MAT_FLOAT_LIST` so CPython reads `buf[k] + buf[0]` from the materialized Python list.
        k = trigger + 1
        return buf[k] + buf[0]

    want_rep_40 = float_repeat_kernel(40)
    want_rep_150 = float_repeat_kernel(150)
    want_pp = float_ping_pong(6, 80)

    with hir_session(direct_entries=True):
        drive(float_repeat_kernel, [(16,), (40,)])
        g_rep = graph_of(float_repeat_kernel)
        assert 'BuildIntList float slot=0 repeat' in g_rep, g_rep
        assert 'IntListStore float unchecked' in g_rep, g_rep
        assert 'IntListItem float unchecked' in g_rep, g_rep
        assert float_repeat_kernel(40) == want_rep_40
        assert float_repeat_kernel(150) == want_rep_150
        assert float_repeat_kernel(0) == 0.0
        assert _rt.get_code_state(float_repeat_kernel.__code__)['deopts'] == 0
        _assert_cross_arch(float_repeat_kernel)

        drive(float_append_and_specials, [(10, float('nan')), (20, float('nan'))])
        g_app = graph_of(float_append_and_specials)
        assert 'BuildIntList float' in g_app and 'IntListAppend float' in g_app, g_app
        z0, nan1, last_v, ln = float_append_and_specials(100, float('nan'))
        assert z0 == 0.0 and math.copysign(1.0, z0) == -1.0
        assert math.isnan(nan1)
        assert last_v == 99.0 * 0.25
        assert ln == 102
        _assert_cross_arch(float_append_and_specials)

        drive(float_ping_pong, [(4, 20), (5, 30)])
        g_pp = graph_of(float_ping_pong)
        assert 'BuildIntList float slot=0/1 repeat' in g_pp, g_pp
        assert float_ping_pong(6, 80) == want_pp
        assert _rt.get_code_state(float_ping_pong.__code__)['deopts'] == 0

        drive(float_deopt_inspect, [(10, 0), (20, 1)])
        g_di = graph_of(float_deopt_inspect)
        assert 'BuildIntList float' in g_di, g_di
        # Trigger deopt after heap spill (> 64 elements) via `_Idx` subclass, exercising `OP_MAT_FLOAT_LIST`.
        deopts_before = _rt.get_code_state(float_deopt_inspect.__code__)['deopts']
        assert float_deopt_inspect(80, _Idx(0)) == 4.0
        assert float_deopt_inspect(80, _Idx(79)) == (78.25 + 1.5)
        assert _rt.get_code_state(float_deopt_inspect.__code__)['deopts'] > deopts_before
        with pytest.raises(IndexError):
            float_deopt_inspect(80, 999)

    check(float_repeat_kernel, [(16,)], [(0,), (-2,), (80,)])
    check(float_ping_pong, [(3, 12)], [(4, 70)])

    # Direct OOM fault-injection check on `ll_raw_float_list_mat` partial PyList cleanup.
    try:
        testcapi = importlib.import_module('_testcapi')
    except ImportError:
        return
    if not (hasattr(testcapi, 'set_nomemory') and hasattr(testcapi, 'remove_mem_hooks')):
        return

    from ...llpy.stubs import resolve_stub

    addr = resolve_stub('ll_raw_float_list_mat', _rt.get_helper_addrs())
    assert addr is not None
    fn = ct.PYFUNCTYPE(ct.c_uint64, ct.c_void_p)(addr)

    buf = (ct.c_uint64 * 67)()
    data_ptr = ct.addressof(buf) + 24
    buf[0] = data_ptr
    buf[1] = 4
    buf[2] = 64
    f_view = ct.cast(data_ptr, ct.POINTER(ct.c_double))
    f_view[0] = -0.0
    f_view[1] = 1.5
    f_view[2] = 2.75
    f_view[3] = 3.125
    hdr_addr = ct.addressof(buf)
    py_decref = ct.pythonapi.Py_DecRef
    py_decref.argtypes = [ct.c_void_p]
    py_decref.restype = None

    saw_oom = False
    saw_ok = False
    for k in range(10):
        testcapi.set_nomemory(k, 1)
        try:
            res = fn(hdr_addr)
        except (MemoryError, ct.ArgumentError):
            res = 0
        finally:
            testcapi.remove_mem_hooks()
        if res == 0:
            ct.pythonapi.PyErr_Clear()
            saw_oom = True
        else:
            py_decref(ct.c_void_p(res & ~0x3))
            saw_ok = True
    assert saw_oom and saw_ok


def test_vault_roundtrip_extended_features() -> None:
    """
    `GuardGlobal bytes`, `TupleFloatItem`, `exact_i64 mul`, 3-arg `strict=True` `VirtualZipIter`, `BuildIntList repeat`,
    and `RawFloatList` cache and reload cleanly across processes via Vault.
    """

    mod_src = textwrap.dedent("""
        SBOX = bytes(((i * 73) ^ 0x5A) & 0xFF for i in range(256))
        FTBL = tuple(float(i) * 0.25 + 0.5 for i in range(32))

        def kernel(xs, ys, zs, n):
            ibuf = [1] * n
            fbuf = [0.0] * n
            for i in range(n):
                p = (ibuf[i] + SBOX[i & 255]) * 2654435761
                ibuf[i] = (p >> 32) & 0xFFFFFFFF
                fbuf[i] = FTBL[i & 31] + float(ibuf[i] & 255)
            zsum = 0
            for a, b, c in zip(xs, ys, zs, strict=True):
                zsum += a + b + c
            return zsum + ibuf[n - 1] + int(fbuf[n - 1])
    """)

    runner = textwrap.dedent("""
        import sys
        import paal
        from paal.hir.vault import CacheConfig, register_engine
        from paal.testing import wait_jit_idle

        mod_dir, cache_dir, phase = sys.argv[1], sys.argv[2], sys.argv[3]
        sys.path.insert(0, mod_dir)
        import vmod

        want = vmod.kernel([1, 2, 3], (4, 5, 6), [7, 8, 9], 80)
        cfg = CacheConfig(cache_dir=cache_dir, read_only=(phase == 'reload'))
        eng = register_engine(cfg, name='hir-ext-vault')
        paal.install(engine='hir-ext-vault', threshold=2, direct_entries=True)
        try:
            for _ in range(14 if phase == 'train' else 6):
                assert vmod.kernel([1, 2, 3], (4, 5, 6), [7, 8, 9], 80) == want
                assert wait_jit_idle(timeout=60.0)
            assert vmod.kernel([1, 2, 3], (4, 5, 6), [7, 8, 9], 80) == want
            try:
                vmod.kernel([1, 2], (4, 5, 6), [7, 8, 9], 10)
            except ValueError as e:
                assert 'longer' in str(e), str(e)
            else:
                raise AssertionError('expected ValueError')
            if phase == 'reload':
                md = paal.get_compiled_metadata(vmod.kernel.__code__) or {}
                assert md.get('from_disk_cache'), (md, eng.stats.snapshot())
                assert not eng._cache_errors, eng._cache_errors  # noqa: SLF001
        finally:
            paal.uninstall()
            eng.close()
    """)

    with tempfile.TemporaryDirectory() as td:
        mod_dir = f'{td}/mod'
        cache_dir = f'{td}/cache'
        os.makedirs(mod_dir, exist_ok=True)
        with open(f'{mod_dir}/vmod.py', 'w') as f:
            f.write(mod_src)
        for phase in ('train', 'reload'):
            res = subprocess.run(  # noqa: S603
                [sys.executable, '-W', 'ignore', '-c', runner, mod_dir, cache_dir, phase],
                capture_output=True,
                text=True,
                timeout=180,
                check=False,
            )
            assert res.returncode == 0, (phase, res.returncode, res.stdout[-1000:], res.stderr[-2000:])
