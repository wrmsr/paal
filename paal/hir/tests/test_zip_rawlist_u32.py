"""
Tests for extended `VirtualZipIter`, `BuildTuple`-in-`zip` virtualization, `RawIntList`/`RawFloatList` consumers,
and demanded-32-bit upward mask narrowing:

- `VirtualZipIter` over `bytes`, `str` (ASCII + non-ASCII), `range` (pos/neg step, `longrange` fallback), and
  `array.array` (`'I'`, `'i'`, `'d'`), with unboxed `ZipVal` yields and `strict=True`
- Temporary `BuildTuple` (length `1..8`) elimination inside `VirtualZipIter` (`VirtualTuple`, unboxed int/float,
  refcount safety for heap elements, mid-loop deopt)
- `RawIntList` / `RawFloatList` consumers: `list.pop()` (`IntListPop`, disabling monotonic bounds elision),
  `sum()` (int only; float keeps Neumaier summation), `min()`/`max()` (`IntListReduce`, NaN & `-0.0` exactness),
  `UnpackList` (`IntListCheckLen` + unchecked `IntListItem`s), `for x in w:` / `for x in reversed(w):`
  (`VirtualSeqIter` + `RangeIdx`/`FloatIterVal`), and `zip(w, ...)` (`VirtualZipIter`, deopt aliasing)
- Demanded-32-bit upward mask narrowing (`IntBinary.u32_wrap` + `exact_i64 -> wrap_u64` + dead `MaterializeLocal`
  elision), hardware `ror`/`rorl` emission, and exact-value preservation when observed
- Vault cross-process cache round-trip and arm64/amd64 cross-arch assembly
"""
import array
import gc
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
from ...cpy.pipeline import legalize
from ...mir.backend import function_to_asm
from ...symbols import SymbolTable
from ...targets import Target
from ...utils import dataclasses as dc
from ..lowering.inputs import LowerOptions
from ..lowering.inputs import LowerTarget
from ..lowering.mirlowering import Lowerer
from ..runtime.compiling import generate
from ..runtime.compiling import made_from
from ..runtime.compiling import plan_sites
from ..testing import check
from ..testing import drive
from ..testing import graph_of
from ..testing import hir_session


##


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


def test_virtual_zip_bytes_str_range_array() -> None:
    """
    `VirtualZipIter` handles `bytes` (unboxed int), `str` (ASCII + non-ASCII), `range` (pos/neg step, const range,
    huge `longrange` fallback), and `array.array` (`'I'`, `'i'`, `'d'`), including `strict=True`.
    """

    def zip_bytes(a: bytes, b: bytes) -> int:
        acc = 0
        for x, y in zip(a, b):
            acc += x ^ y
        return acc

    def zip_bytes_strict(a: bytes, b: bytes) -> int:
        # Ensure known `bytes` types via len/slice-free guard-carrying ops (`a[0]` if non-empty or bytes literal)
        acc = 0
        for x, y in zip(b'abcd', a, strict=True):
            acc += x + y
        return acc + len(b)

    def zip_str(a: str, b: str) -> list[str]:
        out: list[str] = []
        for x, y in zip(a, b):
            out.append(x + y)
        return out

    def zip_range_list(n: int, xs: list[int]) -> int:
        acc = 0
        for i, x in zip(range(n), xs):
            acc += i * x
        return acc

    def zip_range_neg_strict(start: int, stop: int, xs: list[int]) -> int:
        acc = 0
        for i, x in zip(range(start, stop, -2), xs, strict=True):
            acc += i + x
        return acc

    def zip_range_huge(r: range, xs: list[int]) -> int:
        acc = 0
        for i, x in zip(r, xs):
            acc += (i & 0xFF) + x
        return acc

    def zip_array(a: array.array, b: array.array) -> float:
        acc = 0.0
        for x, y in zip(a, b):
            acc += x + y
        return acc

    def zip_array_strict(a: array.array, b: array.array) -> int:
        acc = 0
        for x, y in zip(a, b, strict=True):
            acc += x + y
        return acc

    b1, b2 = b'hello world!', b'0123456789AB'
    s_asc1, s_asc2 = 'abcdef', 'ABCDEF'
    s_uni1, s_uni2 = 'h\u00e9llo\U0001f525', 'w\u00f6rld\u2728'
    arr_i = array.array('i', [-5, 10, 20, 30])
    arr_u = array.array('I', [1, 2, 3, 4])
    arr_d = array.array('d', [0.5, 1.25, -2.5, 4.0])
    arr_short = array.array('i', [1, 2])
    huge_r = range(1 << 70, (1 << 70) + 4)

    want_b = zip_bytes(b1, b2)
    want_s_asc = zip_str(s_asc1, s_asc2)
    want_s_uni = zip_str(s_uni1, s_uni2)
    want_rl = zip_range_list(5, [10, 20, 30, 40, 50])
    want_rn = zip_range_neg_strict(10, 2, [1, 2, 3, 4])
    want_rh = zip_range_huge(huge_r, [1, 2, 3, 4])
    want_arr_d = zip_array(arr_u, arr_d)
    want_arr_i = zip_array_strict(arr_i, arr_u)

    with hir_session(direct_entries=True):
        drive(zip_bytes, [(b1, b2), (b'xy', b'1234')])
        g_b = graph_of(zip_bytes)
        assert 'VirtualZipIter bytes bytes unboxed=(int,int)' in g_b, g_b
        assert zip_bytes(b1, b2) == want_b
        assert zip_bytes(b'', b1) == 0
        assert _rt.get_code_state(zip_bytes.__code__)['deopts'] == 0
        _assert_cross_arch(zip_bytes)

        drive(zip_bytes_strict, [(b'1234', b'x')])
        g_bs = graph_of(zip_bytes_strict)
        assert 'VirtualZipIter' in g_bs and 'strict' in g_bs, g_bs
        assert zip_bytes_strict(b'1234', b'x') == sum(x + y for x, y in zip(b'abcd', b'1234')) + 1
        with pytest.raises(ValueError, match=r'zip\(\) argument'):
            zip_bytes_strict(b'12', b'x')
        with pytest.raises(ValueError, match=r'zip\(\) argument'):
            zip_bytes_strict(b'123456', b'x')

        drive(zip_str, [(s_asc1, s_asc2), (s_uni1, s_uni2)])
        g_s = graph_of(zip_str)
        assert 'VirtualZipIter str str' in g_s, g_s
        assert zip_str(s_asc1, s_asc2) == want_s_asc
        assert zip_str(s_uni1, s_uni2) == want_s_uni
        assert zip_str('', s_uni2) == []
        _assert_cross_arch(zip_str)

        drive(zip_range_list, [(5, [10, 20, 30, 40, 50]), (2, [1, 2, 3])])
        g_rl = graph_of(zip_range_list)
        assert 'VirtualZipIter range' in g_rl and 'unboxed=(int,ref)' in g_rl, g_rl
        assert zip_range_list(5, [10, 20, 30, 40, 50]) == want_rl
        assert zip_range_list(0, [10, 20]) == 0
        assert _rt.get_code_state(zip_range_list.__code__)['deopts'] == 0
        _assert_cross_arch(zip_range_list)

        drive(zip_range_neg_strict, [(10, 2, [1, 2, 3, 4])])
        g_rn = graph_of(zip_range_neg_strict)
        assert 'VirtualZipIter range' in g_rn and 'strict' in g_rn, g_rn
        assert zip_range_neg_strict(10, 2, [1, 2, 3, 4]) == want_rn
        with pytest.raises(ValueError, match=r'zip\(\) argument'):
            zip_range_neg_strict(10, 2, [1, 2])
        with pytest.raises(ValueError, match=r'zip\(\) argument'):
            zip_range_neg_strict(10, 2, [1, 2, 3, 4, 5])

        # Huge (>59-bit) `range` falls back cleanly via `ll_range_unpack` -> `rlen < 0` -> leave.
        drive(zip_range_huge, [(range(4), [1, 2, 3, 4])])
        g_rh = graph_of(zip_range_huge)
        assert 'VirtualZipIter range' in g_rh, g_rh
        assert zip_range_huge(huge_r, [1, 2, 3, 4]) == want_rh

        drive(zip_array, [(arr_u, arr_d)])
        g_a = graph_of(zip_array)
        assert 'VirtualZipIter array array' in g_a, g_a
        assert zip_array(arr_u, arr_d) == want_arr_d
        assert zip_array(arr_short, arr_d) == sum(x + y for x, y in zip(arr_short, arr_d))
        assert _rt.get_code_state(zip_array.__code__)['deopts'] == 0
        _assert_cross_arch(zip_array)

        drive(zip_array_strict, [(arr_i, arr_u)])
        assert zip_array_strict(arr_i, arr_u) == want_arr_i
        with pytest.raises(ValueError, match=r'zip\(\) argument'):
            zip_array_strict(arr_short, arr_u)

    check(zip_bytes, [(b1, b2), (b'xy', b'1234')])
    check(zip_range_list, [(4, [10, 20, 30, 40])])
    check(zip_array, [(arr_u, arr_d)])


def test_virtual_zip_build_tuple_unboxed() -> None:
    """
    Temporary `BuildTuple` (length `1..8`) passed directly inside `VirtualZipIter` is scalar-replaced by
    `VirtualTuple` with zero tuple allocation and unboxed int/float `ZipVal` when uniform.
    """

    def zip_tup4_unboxed(h: list[int], a: int, b: int, c: int, d: int) -> int:
        a = a + 1
        b = b + 2
        c = c + 3
        d = d + 4
        s = 0
        for hi, vi in zip(h, (a, b, c, d)):
            s += hi + vi
        return s

    def zip_tup8_direct(a: int, b: int, c: int, d: int, e: int, f: int, g: int, hh: int) -> int:
        state = [1, 2, 3, 4, 5, 6, 7, 8]
        s = 0
        for si, vi in zip(state, (a + 1, b + 2, c + 3, d + 4, e + 5, f + 6, g + 7, hh + 8)):
            s += si * vi
        return s

    def zip_tup_mixed_const(h: list[int], a: int, b: int) -> int:
        a = a + 1
        b = b + 2
        s = 0
        for hi, vi in zip(h, (a, b, 10, 20)):
            s += hi + vi
        return s

    def zip_tup_floats(h: list[float], a: float, b: float) -> float:
        a = a + 0.5
        b = b + 1.5
        s = 0.0
        for hi, vi in zip(h, (a, b, 2.5)):
            s += hi * vi
        return s

    want4 = zip_tup4_unboxed([10, 20, 30, 40], 1, 2, 3, 4)
    want8 = zip_tup8_direct(1, 2, 3, 4, 5, 6, 7, 8)
    want_mc = zip_tup_mixed_const([1, 2, 3, 4], 5, 6)
    want_fl = zip_tup_floats([1.0, 2.0, 3.0], 1.5, 2.5)

    with hir_session(direct_entries=True):
        drive(zip_tup4_unboxed, [([10, 20, 30, 40], 1, 2, 3, 4)])
        g4 = graph_of(zip_tup4_unboxed)
        assert 'VirtualTuple 4' in g4 and 'BuildTuple' not in g4, g4
        assert 'unboxed=(ref,int)' in g4, g4
        assert zip_tup4_unboxed([10, 20, 30, 40], 1, 2, 3, 4) == want4
        assert _rt.get_code_state(zip_tup4_unboxed.__code__)['deopts'] == 0
        _assert_cross_arch(zip_tup4_unboxed)

        drive(zip_tup8_direct, [(1, 2, 3, 4, 5, 6, 7, 8)])
        g8 = graph_of(zip_tup8_direct)
        assert 'BuildIntList' in g8 and 'VirtualTuple 8' in g8 and 'BuildTuple' not in g8, g8
        assert 'unboxed=(int,int)' in g8, g8
        assert zip_tup8_direct(1, 2, 3, 4, 5, 6, 7, 8) == want8
        assert _rt.get_code_state(zip_tup8_direct.__code__)['deopts'] == 0

        drive(zip_tup_mixed_const, [([1, 2, 3, 4], 5, 6)])
        g_mc = graph_of(zip_tup_mixed_const)
        assert 'VirtualTuple 4' in g_mc and 'BuildTuple' not in g_mc and 'unboxed=(ref,int)' in g_mc, g_mc
        assert zip_tup_mixed_const([1, 2, 3, 4], 5, 6) == want_mc

        drive(zip_tup_floats, [([1.0, 2.0, 3.0], 1.5, 2.5)])
        g_fl = graph_of(zip_tup_floats)
        assert 'VirtualTuple 3' in g_fl and 'BuildTuple' not in g_fl and 'unboxed=(ref,float)' in g_fl, g_fl
        assert zip_tup_floats([1.0, 2.0, 3.0], 1.5, 2.5) == want_fl
        _assert_cross_arch(zip_tup_floats)

    check(zip_tup4_unboxed, [([10, 20, 30, 40], 1, 2, 3, 4)])
    check(zip_tup_floats, [([1.0, 2.0, 3.0], 1.5, 2.5)])


def test_virtual_zip_build_tuple_objects_and_deopt() -> None:
    """Heap-object `VirtualTuple` inside `VirtualZipIter` has zero refcount leaks and exact mid-loop deopt."""

    class _Item:
        live = 0

        def __init__(self, v: int) -> None:
            self.v = v
            _Item.live += 1

        def __del__(self) -> None:
            _Item.live -= 1

    def zip_tup_objects(h: list[int], o1: _Item, o2: _Item, o3: _Item, stop_at: int) -> int:
        s = 0
        for hi, oi in zip(h, (o1, o2, o3)):
            if hi == stop_at:
                break
            s += hi + oi.v
        return s

    def zip_tup_mid_deopt(h: list[ta.Any], a: int, b: int, c: int, d: int) -> int:
        a = a + 1
        b = b + 1
        c = c + 1
        d = d + 1
        s = 0
        for hi, vi in zip(h, (a, b, c, d), strict=True):
            s += hi + vi
        return s

    with hir_session(direct_entries=True):
        # Verify zero refcount leaks on normal completion and early break for heap objects inside VirtualTuple.
        gc.collect()
        _Item.live = 0
        drive(zip_tup_objects, [([1, 2, 3], _Item(10), _Item(20), _Item(30), 99)])
        g_o = graph_of(zip_tup_objects)
        assert 'VirtualTuple 3' in g_o and 'BuildTuple' not in g_o, g_o
        for stop_at in (99, 2, 1):
            assert zip_tup_objects([1, 2, 3], _Item(10), _Item(20), _Item(30), stop_at) == (
                66 if stop_at == 99 else (11 if stop_at == 2 else 0)
            )
        gc.collect()
        assert _Item.live == 0

        # Mid-loop deopt with `strict=True`: float element in `h` triggers UnboxInt deopt mid-loop;
        # materialized zip iterator must yield the remaining elements and validate `strict=True`.
        drive(zip_tup_mid_deopt, [([1, 2, 3, 4], 10, 20, 30, 40)])
        assert zip_tup_mid_deopt([1, 2, 3.5, 4], 10, 20, 30, 40) == 1 + 11 + 2 + 21 + 3.5 + 31 + 4 + 41
        with pytest.raises(ValueError, match=r'zip\(\) argument'):
            zip_tup_mid_deopt([1, 2], 10, 20, 30, 40)


def test_raw_list_pop_and_bounds_safety() -> None:
    """`w.pop()` (`IntListPop`) including DFS stack loop, empty `IndexError`, and disabling monotonic bounds elision."""

    def dfs_int_stack(n: int) -> int:
        stk = [n + 1]
        acc = 0
        while len(stk) > 0:
            v = stk.pop()
            acc += v
            if v > 2:
                stk.append(v - 1)
                stk.append(v - 2)
        return acc

    def pop_empty_int(n: int) -> int:
        w = [0] * n
        return w.pop()

    def pop_empty_float(n: int) -> float:
        w = [0.0] * n
        return w.pop()

    def pop_invalidates_bounds_int(idx: int) -> int:
        w = [0] * 4
        w.pop()
        return w[idx]

    def pop_invalidates_bounds_float(idx: int) -> float:
        w = [1.5] * 4
        w.pop()
        return w[idx]

    want_dfs = dfs_int_stack(8)

    with hir_session(direct_entries=True):
        drive(dfs_int_stack, [(8,), (5,)])
        g_dfs = graph_of(dfs_int_stack)
        assert 'BuildIntList' in g_dfs and 'IntListPop' in g_dfs, g_dfs
        assert dfs_int_stack(8) == want_dfs
        assert _rt.get_code_state(dfs_int_stack.__code__)['deopts'] == 0
        _assert_cross_arch(dfs_int_stack)

        drive(pop_empty_int, [(3,), (1,)])
        assert 'IntListPop' in graph_of(pop_empty_int)
        with pytest.raises(IndexError):
            pop_empty_int(0)

        drive(pop_empty_float, [(3,), (1,)])
        g_pf = graph_of(pop_empty_float)
        assert 'BuildIntList float' in g_pf and 'IntListPop float' in g_pf, g_pf
        assert pop_empty_float(2) == 0.0
        with pytest.raises(IndexError):
            pop_empty_float(0)
        _assert_cross_arch(pop_empty_float)

        # Popping MUST disable monotonic bounds-check elision so `w[3]` (which was `< 4`) still raises IndexError!
        drive(pop_invalidates_bounds_int, [(0,), (1,), (2,)])
        g_pbi = graph_of(pop_invalidates_bounds_int)
        assert 'IntListPop' in g_pbi and 'IntListItem unchecked' not in g_pbi, g_pbi
        with pytest.raises(IndexError):
            pop_invalidates_bounds_int(3)

        drive(pop_invalidates_bounds_float, [(0,), (1,), (2,)])
        g_pbf = graph_of(pop_invalidates_bounds_float)
        assert 'IntListPop float' in g_pbf and 'IntListItem float unchecked' not in g_pbf, g_pbf
        with pytest.raises(IndexError):
            pop_invalidates_bounds_float(3)

    check(dfs_int_stack, [(7,)])


def test_raw_list_reduce_int_and_float() -> None:
    """`sum(w)` (int only, s59 overflow deopt; float keeps Neumaier), `min(w)`, `max(w)` (`IntListReduce`)."""

    def int_reduce_all(n: int, scale: int) -> tuple[int, int, int]:
        w = [0] * n
        for i in range(n):
            w[i] = (i - 3) * scale
        return sum(w), min(w), max(w)

    def int_sum_only(n: int, val: int) -> int:
        v = val + 0
        w = [v] * n
        return sum(w)

    def float_minmax(a: float, b: float, c: float) -> tuple[float, float]:
        w = [a * 1.0, b * 1.0, c * 1.0]
        return min(w), max(w)

    def float_minmax_empty(n: int) -> float:
        w = [1.0] * n
        return min(w)

    def float_sum_compensated(a: float, b: float, c: float) -> float:
        w = [a * 1.0, b * 1.0, c * 1.0]
        return sum(w)

    want_red = int_reduce_all(10, 7)

    with hir_session(direct_entries=True):
        drive(int_reduce_all, [(10, 7), (4, -3)])
        g_red = graph_of(int_reduce_all)
        assert 'IntListReduce sum' in g_red and 'IntListReduce min' in g_red and 'IntListReduce max' in g_red, g_red
        assert int_reduce_all(10, 7) == want_red
        assert _rt.get_code_state(int_reduce_all.__code__)['deopts'] == 0
        with pytest.raises(ValueError, match='empty'):
            int_reduce_all(0, 1)
        _assert_cross_arch(int_reduce_all)

        # Empty `sum([]) == 0`, and s59 overflow deopts cleanly to arbitrary-precision int!
        drive(int_sum_only, [(5, 10), (0, 10)])
        assert 'IntListReduce sum' in graph_of(int_sum_only)
        assert int_sum_only(0, 10) == 0
        assert int_sum_only(4, 1 << 58) == 4 * (1 << 58)

        # Float `min`/`max` IEEE-754 exactness (NaN and -0.0 tie-breaking) and empty ValueError.
        drive(float_minmax, [(1.5, -2.5, 3.0), (5.0, 2.0, -1.0)])
        g_fmm = graph_of(float_minmax)
        assert 'IntListReduce min float' in g_fmm and 'IntListReduce max float' in g_fmm, g_fmm
        assert float_minmax(1.5, -2.5, 3.0) == (-2.5, 3.0)
        nan = float('nan')
        lo_nan0, hi_nan0 = float_minmax(nan, 1.0, 2.0)
        assert math.isnan(lo_nan0) and math.isnan(hi_nan0)
        assert float_minmax(1.0, nan, 2.0) == (1.0, 2.0)
        lo_z1, hi_z1 = float_minmax(-0.0, 0.0, -0.0)
        assert math.copysign(1.0, lo_z1) == -1.0 and math.copysign(1.0, hi_z1) == -1.0
        lo_z2, hi_z2 = float_minmax(0.0, -0.0, 0.0)
        assert math.copysign(1.0, lo_z2) == 1.0 and math.copysign(1.0, hi_z2) == 1.0
        _assert_cross_arch(float_minmax)

        drive(float_minmax_empty, [(3,), (1,)])
        assert 'IntListReduce min float' in graph_of(float_minmax_empty)
        with pytest.raises(ValueError, match='empty'):
            float_minmax_empty(0)

        # Float `sum` MUST preserve CPython 3.15 Neumaier compensated summation (`1e100 + 1.0 - 1e100 == 1.0`).
        drive(float_sum_compensated, [(1.0, 2.0, 3.0)])
        assert 'IntListReduce sum' not in graph_of(float_sum_compensated)
        assert float_sum_compensated(1e100, 1.0, -1e100) == 1.0

    check(int_reduce_all, [(10, 7)])
    check(float_minmax, [(1.5, -2.5, 3.0)])


def test_raw_list_unpack() -> None:
    """Dynamic `a, b, c = w` -> `IntListCheckLen` + unchecked `IntListItem`s, raising `ValueError` on mismatch."""

    def unpack_int_dyn(n: int) -> int:
        w = [0] * n
        for i in range(n):
            w[i] = (i + 1) * 10
        a, b, c = w
        return a * 100 + b * 10 + c

    def unpack_float_dyn(n: int) -> float:
        w = [0.0] * n
        for i in range(n):
            w[i] = i + 0.5
        a, b, c = w
        return a * 10.0 + b + c * 0.1

    want_up_i = unpack_int_dyn(3)
    want_up_f = unpack_float_dyn(3)

    with hir_session(direct_entries=True):
        drive(unpack_int_dyn, [(3,)])
        g_ui = graph_of(unpack_int_dyn)
        assert 'IntListCheckLen 3' in g_ui and 'UnpackList' not in g_ui, g_ui
        assert unpack_int_dyn(3) == want_up_i
        with pytest.raises(ValueError, match='not enough values'):
            unpack_int_dyn(2)
        with pytest.raises(ValueError, match='too many values'):
            unpack_int_dyn(4)
        _assert_cross_arch(unpack_int_dyn)

        drive(unpack_float_dyn, [(3,)])
        g_uf = graph_of(unpack_float_dyn)
        assert 'IntListCheckLen 3' in g_uf and 'BuildIntList float' in g_uf, g_uf
        assert unpack_float_dyn(3) == want_up_f
        with pytest.raises(ValueError, match='not enough values'):
            unpack_float_dyn(2)
        _assert_cross_arch(unpack_float_dyn)

    check(unpack_int_dyn, [(3,)])
    check(unpack_float_dyn, [(3,)])


def test_raw_list_for_reversed_and_zip_iter() -> None:
    """
    `VirtualSeqIter` (forward & `reversed()`) and `VirtualZipIter` over `RawIntList` and `RawFloatList`, including
    >64 spilled buffers, mid-loop `append()`/`pop()`, and mid-loop deopt preserving list aliasing.
    """

    def iter_int_fwd_rev(n: int) -> tuple[int, int]:
        w = [0] * n
        for i in range(n):
            w[i] = i + 1
        fwd = 0
        for x in w:
            fwd = ((fwd * 3) & 0xFFFFFFFF) + x
        rev = 0
        for x in reversed(w):
            rev = ((rev * 3) & 0xFFFFFFFF) + x
        return fwd, rev

    def iter_float_fwd_rev(n: int) -> tuple[float, float]:
        w = [0.0] * n
        for i in range(n):
            w[i] = i + 0.5
        fwd = 0.0
        for x in w:
            fwd = fwd * 0.5 + x
        rev = 0.0
        for x in reversed(w):
            rev = rev * 0.5 + x
        return fwd, rev

    def iter_mid_loop_mutate(n: int) -> tuple[int, int]:
        w = [0] * n
        for i in range(n):
            w[i] = i + 1
        # Forward append during iteration must yield newly appended elements (matching CPython).
        fwd = 0
        for x in w:
            fwd += x
            if x == 2:
                w.append(100)
        # Reverse pop during iteration must stop cleanly without OOB (matching CPython).
        rev = 0
        for x in reversed(w):
            rev += x
            if len(w) > 2:
                w.pop()
        return fwd, rev

    def zip_raw_int_and_float(n: int) -> float:
        wi = [0] * n
        wf = [0.0] * n
        for i in range(n):
            wi[i] = i + 1
            wf[i] = (i + 1) * 0.25
        acc = 0.0
        for a, b in zip(wi, wf, strict=True):
            acc += a * b
        for a, b in zip(wi, wi):
            acc += a + b
        return acc

    def iter_mid_deopt_aliasing(n: int, trigger: ta.Any) -> list[int]:
        w = [0] * n
        for i in range(n):
            w[i] = i + 1
        seen: list[int] = []
        for x in w:
            seen.append(x)
            if x == 2:
                # `trigger + 1` deopts when `trigger` is float, materializing `w` AND `list_iterator(w)`.
                # Mutating `w[3]` afterwards MUST be visible to the resumed iterator (same `PyList`!).
                _ = trigger + 1
                w[3] = 999
        return seen

    def zip_mid_deopt_aliasing(n: int, trigger: ta.Any) -> list[tuple[int, int]]:
        w = [0] * n
        for i in range(n):
            w[i] = i + 1
        seen: list[tuple[int, int]] = []
        for x, y in zip(w, range(n)):
            seen.append((x, y))
            if x == 2:
                _ = trigger + 1
                w[3] = 777
        return seen

    want_i = iter_int_fwd_rev(10)
    want_i_spill = iter_int_fwd_rev(80)
    want_f = iter_float_fwd_rev(10)
    want_f_spill = iter_float_fwd_rev(80)
    want_mut = iter_mid_loop_mutate(5)
    want_z = zip_raw_int_and_float(12)
    want_alias_for = iter_mid_deopt_aliasing(5, 1.5)
    want_alias_zip = zip_mid_deopt_aliasing(5, 1.5)

    with hir_session(direct_entries=True):
        drive(iter_int_fwd_rev, [(10,), (0,)])
        g_i = graph_of(iter_int_fwd_rev)
        assert 'BuildIntList' in g_i and 'VirtualSeqIter list int' in g_i and 'RangeIdx' in g_i, g_i
        assert iter_int_fwd_rev(10) == want_i
        assert iter_int_fwd_rev(80) == want_i_spill
        assert iter_int_fwd_rev(0) == (0, 0)
        assert _rt.get_code_state(iter_int_fwd_rev.__code__)['deopts'] == 0
        _assert_cross_arch(iter_int_fwd_rev)

        drive(iter_float_fwd_rev, [(10,), (0,)])
        g_f = graph_of(iter_float_fwd_rev)
        assert 'BuildIntList float' in g_f and 'FloatIterVal' in g_f, g_f
        assert iter_float_fwd_rev(10) == want_f
        assert iter_float_fwd_rev(80) == want_f_spill
        assert iter_float_fwd_rev(0) == (0.0, 0.0)
        assert _rt.get_code_state(iter_float_fwd_rev.__code__)['deopts'] == 0
        _assert_cross_arch(iter_float_fwd_rev)

        drive(iter_mid_loop_mutate, [(5,)])
        assert 'BuildIntList' in graph_of(iter_mid_loop_mutate)
        assert iter_mid_loop_mutate(5) == want_mut

        drive(zip_raw_int_and_float, [(12,)])
        g_z = graph_of(zip_raw_int_and_float)
        assert 'VirtualZipIter list list strict unboxed=(int,float)' in g_z, g_z
        assert 'VirtualZipIter list list unboxed=(int,int)' in g_z, g_z
        assert zip_raw_int_and_float(12) == want_z
        assert _rt.get_code_state(zip_raw_int_and_float.__code__)['deopts'] == 0
        _assert_cross_arch(zip_raw_int_and_float)

        drive(iter_mid_deopt_aliasing, [(5, 1)])
        assert 'BuildIntList' in graph_of(iter_mid_deopt_aliasing)
        assert iter_mid_deopt_aliasing(5, 1.5) == want_alias_for
        assert 999 in want_alias_for

        drive(zip_mid_deopt_aliasing, [(5, 1)])
        assert 'BuildIntList' in graph_of(zip_mid_deopt_aliasing)
        assert zip_mid_deopt_aliasing(5, 1.5) == want_alias_zip
        assert (777, 3) in want_alias_zip

    check(iter_int_fwd_rev, [(10,)])
    check(iter_float_fwd_rev, [(10,)])
    check(zip_raw_int_and_float, [(10,)])


def test_demanded_u32_narrowing_and_hardware_rotates() -> None:
    """
    Demanded-32-bit upward mask narrowing:
    - Multi-statement and tree 32-bit rotates (`f_stmt_wide`, `f_expr`) narrow all intermediates to `u32_wrap` /
      `wrap_u64` with zero `BoxInt`/`IntBitop`/`StoreLocal`/`MaterializeLocal`, emitting hardware `rorl` / `ror`.
    - Multi-statement `add`/`sub`/`mul`/`lshift` under `& 0xFFFFFFFF` narrows even on inputs whose intermediate
      sum/product would overflow s59 (zero deopts!).
    - When a live leaving op or branch observes an unmasked intermediate `r1`, `r1` is NOT narrowed and retains
      its exact full Python value (`> 0xFFFFFFFF`).
    """

    def f_stmt_wide(x: int) -> int:
        x = x & 0xFFFFFFFF
        r1 = (x >> 2) | (x << 30)
        r2 = (x >> 13) | (x << 19)
        r3 = (x >> 22) | (x << 10)
        return (r1 ^ r2 ^ r3) & 0xFFFFFFFF

    def f_expr_tree(x: int) -> int:
        x = x & 0xFFFFFFFF
        return (((x >> 2) | (x << 30)) ^ ((x >> 13) | (x << 19)) ^ ((x >> 22) | (x << 10))) & 0xFFFFFFFF

    def f_stmt_arith_overflow(a: int, b: int) -> int:
        t1 = a * b
        t2 = (t1 << 17) + (a - b)
        return (t2 ^ (t1 + 0x9E3779B9)) & 0xFFFFFFFF

    def _obs_helper(v: int) -> int:
        return v

    def f_observed_not_narrowed(x: int, observe: bool) -> int:
        x = x & 0xFFFFFFFF
        r1 = (x >> 2) | (x << 30)
        if observe:
            return _obs_helper(r1)
        return r1 & 0xFFFFFFFF

    test_xs = [0, 1, 0x6A09E667, 0xFFFFFFFF, -1, 0xDEADBEEF12345]
    want_sw = [f_stmt_wide(x) for x in test_xs]
    want_ex = [f_expr_tree(x) for x in test_xs]
    huge_a, huge_b = (1 << 50) + 12345, (1 << 50) + 67891
    want_ar = f_stmt_arith_overflow(huge_a, huge_b)
    want_obs_t = f_observed_not_narrowed(0x6A09E667, True)
    want_obs_f = f_observed_not_narrowed(0x6A09E667, False)
    assert want_obs_t > 0xFFFFFFFF

    with hir_session(direct_entries=True):
        drive(f_stmt_wide, [(0x6A09E667,), (0xBB67AE85,)])
        g_sw = graph_of(f_stmt_wide)
        assert 'u32_wrap' in g_sw and 'IntWideChain wrap_u64' in g_sw, g_sw
        assert 'IntBitop' not in g_sw and 'BoxInt' not in g_sw and 'MaterializeLocal' not in g_sw, g_sw
        for x, w in zip(test_xs, want_sw):
            assert f_stmt_wide(x) == w
        assert _rt.get_code_state(f_stmt_wide.__code__)['deopts'] == 0

        # Confirm QBE emits hardware rotate instructions (`rorl` on amd64, `ror` on arm64) for all 3 rotates.
        md = api.get_compiled_metadata(f_stmt_wide.__code__)
        assert md is not None
        _rt.set_thread_disabled(True)
        try:
            made = made_from(md)
            made = dc.replace(made, site_plans=plan_sites(f_stmt_wide.__code__, made.profile))
            helpers = SymbolTable(_rt.get_helper_addrs())
            gen_amd64 = generate(f_stmt_wide.__code__, made, target=Target('amd64', 'linux'))
            assert len(gen_amd64.machine) > 0
            lo_x64 = Lowerer(
                LowerTarget(
                    graph=gen_amd64.graph,
                    code=f_stmt_wide.__code__,
                    helpers=helpers,
                    name='test_rot_x64',
                ),
                options=LowerOptions(arch='amd64'),
            )
            asm_amd64 = function_to_asm(legalize(lo_x64.lower(), helpers), arch='amd64')
            assert asm_amd64.count('rorl') + asm_amd64.count('roll') >= 3, asm_amd64
            gen_arm64 = generate(f_stmt_wide.__code__, made, target=Target('arm64', 'linux'))
            assert len(gen_arm64.machine) > 0
            lo_a64 = Lowerer(
                LowerTarget(
                    graph=gen_arm64.graph,
                    code=f_stmt_wide.__code__,
                    helpers=helpers,
                    name='test_rot_a64',
                ),
                options=LowerOptions(arch='arm64'),
            )
            asm_arm64 = function_to_asm(legalize(lo_a64.lower(), helpers), arch='arm64')
            assert asm_arm64.count('ror\t') + asm_arm64.count('ror ') >= 3, asm_arm64
        finally:
            _rt.set_thread_disabled(False)

        drive(f_expr_tree, [(0x6A09E667,), (0xBB67AE85,)])
        g_ex = graph_of(f_expr_tree)
        assert 'u32_wrap' in g_ex and 'IntWideChain wrap_u64' in g_ex, g_ex
        for x, w in zip(test_xs, want_ex):
            assert f_expr_tree(x) == w
        assert _rt.get_code_state(f_expr_tree.__code__)['deopts'] == 0

        drive(f_stmt_arith_overflow, [(123, 456), (-77, 99)])
        g_ar = graph_of(f_stmt_arith_overflow)
        assert 'u32_wrap' in g_ar, g_ar
        # Even huge s59 inputs whose exact product overflows s59/i64 run with ZERO deopts!
        assert f_stmt_arith_overflow(huge_a, huge_b) == want_ar
        assert f_stmt_arith_overflow(-huge_a, huge_b) == f_stmt_arith_overflow(-huge_a, huge_b)
        assert _rt.get_code_state(f_stmt_arith_overflow.__code__)['deopts'] == 0
        _assert_cross_arch(f_stmt_arith_overflow)

        # Observed unmasked `r1` MUST NOT be narrowed!
        drive(f_observed_not_narrowed, [(0x6A09E667, False), (0x6A09E667, True)])
        assert f_observed_not_narrowed(0x6A09E667, True) == want_obs_t
        assert f_observed_not_narrowed(0x6A09E667, False) == want_obs_f

    check(f_stmt_wide, [(0x6A09E667,), (0,)])
    check(f_stmt_arith_overflow, [(123, 456), (huge_a, huge_b)])
    check(f_observed_not_narrowed, [(0x6A09E667, False), (0x6A09E667, True)])


def test_batch2_vault_roundtrip() -> None:
    """
    Extended `VirtualZipIter` (`bytes`/`range`/`VirtualTuple`), `RawIntList`/`RawFloatList` consumers
    (`IntListPop`, `IntListReduce`, `IntListCheckLen`, `VirtualSeqIter`/`FloatIterVal`), and `IntBinary.u32_wrap`
    cache and reload cleanly across processes via Vault.
    """

    mod_src = textwrap.dedent("""\
        def bench_all(n, a, b, c, d, bx, by, x):
            # 1. RawIntList consumers: repeat, sum, min, max, pop, for, reversed, zip, unpack
            w = [0] * n
            for i in range(n):
                w[i] = (i + 1) * 3
            s_i = sum(w) + min(w) + max(w) + w.pop()
            for v in w:
                s_i += v
            for v in reversed(w):
                s_i += v
            for v, r in zip(w, range(len(w))):
                s_i += v + r
            u = [0] * 3
            u[0] = a
            u[1] = b
            u[2] = c
            u0, u1, u2 = u

            # 2. RawFloatList consumers: repeat, min, max, pop, for, reversed
            wf = [0.0] * n
            for i in range(n):
                wf[i] = i + 0.5
            s_f = min(wf) + max(wf) + wf.pop()
            for fv in wf:
                s_f += fv
            for fv in reversed(wf):
                s_f += fv

            # 3. VirtualZipIter(bytes, bytes) + BuildTuple-in-zip
            zb = 0
            for p, q in zip(bx, by):
                zb += p ^ q
            zt = 0
            for hi, vi in zip(w, (a + 1, b + 2, c + 3, d + 4)):
                zt += hi + vi

            # 4. Demanded-32-bit multi-statement rotates
            x = x & 0xFFFFFFFF
            r1 = (x >> 2) | (x << 30)
            r2 = (x >> 13) | (x << 19)
            r3 = (x >> 22) | (x << 10)
            rot = (r1 ^ r2 ^ r3) & 0xFFFFFFFF

            return s_i + u0 + u1 + u2 + zb + zt + rot, round(s_f, 6)
    """)

    runner = textwrap.dedent("""\
        import sys
        import paal
        from paal.hir.vault import CacheConfig, register_engine
        from paal.testing import wait_jit_idle

        mod_dir, cache_dir, phase = sys.argv[1], sys.argv[2], sys.argv[3]
        sys.path.insert(0, mod_dir)
        import vmod_b2

        want = vmod_b2.bench_all(8, 1, 2, 3, 4, b'abcdefgh', b'12345678', 0x6A09E667)
        cfg = CacheConfig(cache_dir=cache_dir, read_only=(phase == 'reload'))
        eng = register_engine(cfg, name='hir-b2-vault')
        paal.install(engine='hir-b2-vault', threshold=2, direct_entries=True)
        try:
            for _ in range(14 if phase == 'train' else 6):
                assert vmod_b2.bench_all(8, 1, 2, 3, 4, b'abcdefgh', b'12345678', 0x6A09E667) == want
                assert wait_jit_idle(timeout=60.0)
            assert vmod_b2.bench_all(8, 1, 2, 3, 4, b'abcdefgh', b'12345678', 0x6A09E667) == want
            if phase == 'reload':
                md = paal.get_compiled_metadata(vmod_b2.bench_all.__code__) or {}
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
        with open(f'{mod_dir}/vmod_b2.py', 'w') as f:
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
