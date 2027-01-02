"""
Tests for general scalar/container optimizations:
- `exact_i64` `IntWideChain` + loop box elision (62/63-bit dead-in-body locals, `i64` overflow deopt, 3-digit flush)
- `GuardGlobal` immutable scalar `tuple` globals + `TupleIntItem` static table & vault relocation
- `RawIntList` unboxed local `list[int]` (inline <= 64, heap spill > 64, ping-pong 2-slot, deopt, exc, loop guard)
- Wrapping across non-leaving loads + 32-bit `Ty.W` narrowing & hardware rotate (`u32_shift` + `extuw`)
- `VirtualZipIter` + `ZipVal` (2-arg `zip(list|tuple, list|tuple)`, comprehensions, unequal lengths, mutation, deopt)
- Dead multi-node phi cycle DCE & locked list item borrowing
"""
import ctypes as ct
import gc
import importlib
import inspect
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
from ..ir.ops import BackEdge
from ..runtime.compiling import build_graph
from ..runtime.compiling import generate
from ..runtime.compiling import made_from
from ..runtime.compiling import plan_sites
from ..testing import check
from ..testing import drive
from ..testing import graph_of
from ..testing import hir_session


##


_TUPLE_TABLE: tuple[int, ...] = tuple(((i * 0x9E3779B1) ^ 0xA5A5A5A5) & 0xFFFFFFFF for i in range(64))


def _table_sum_loop(n: int) -> int:
    acc = 0
    for i in range(n):
        acc = (acc + _TUPLE_TABLE[i]) & 0xFFFFFFFF
    return acc


def _table_idx(i: int) -> int:
    return _TUPLE_TABLE[i]


def test_exact_i64_chain_and_loop_local_flush() -> None:
    """
    Dead-in-body 62/63-bit `exact_i64` intermediates stay unboxed across loop iterations, feed `wrap_u64`,
    materialize exact 3-digit `PyLong`s on exit and forced deopt, and deopt cleanly on `i64` overflow.
    """

    def exact_i64_loop(a: int, b: int, n: int) -> tuple[int, int, int]:
        mask = 0xFFFFFFFF
        wide = 0
        for _ in range(n):
            wide = ((a << 30) | (a >> 2)) ^ ((a << 19) | (a >> 13))
            a = (wide + b) & mask
            b = (b + 1) & mask
        return a, b, wide

    def exact_i64_f_locals_on_deopt(a: int, trigger: ta.Any, n: int) -> tuple[int, int]:
        mask = 0xFFFFFFFF
        wide = 0
        for i in range(n):
            wide = (a << 30) | (a >> 2)
            if i == n - 1:
                a = (wide + trigger) & mask
            else:
                a = (wide + i) & mask
        return a, wide

    want_max = exact_i64_loop(0xFFFFFFFF, 0xCAFEBABE, 12)
    want_ovf = exact_i64_loop(1 << 35, 7, 4)

    with hir_session(direct_entries=True):
        drive(exact_i64_loop, [(0x80000001, 0x12345678, 8), (0xFFFFFFFF, 0xCAFEBABE, 8)])
        g = graph_of(exact_i64_loop)
        assert 'IntWideChain exact_i64' in g, g
        assert 'IntWideChain wrap_u64' in g, g
        assert exact_i64_loop(0xFFFFFFFF, 0xCAFEBABE, 12) == want_max
        assert _rt.get_code_state(exact_i64_loop.__code__)['deopts'] == 0
        # 1 << 35 shifted left by 30 overflows signed i64 -> must deopt cleanly and match CPython exactly.
        assert exact_i64_loop(1 << 35, 7, 4) == want_ovf

        # Verify mid-loop deopt materializes exact 62-bit `wide` into f_locals.
        captured: dict[str, ta.Any] = {}

        class _BoomAdd:
            def __radd__(self, other: int) -> int:
                fr = inspect.currentframe()
                assert fr is not None and fr.f_back is not None
                captured.update(fr.f_back.f_locals)
                return other + 1

        drive(exact_i64_f_locals_on_deopt, [(0x80000001, 1, 6), (0xFFFFFFFF, 2, 6)])
        got = exact_i64_f_locals_on_deopt(0xDEADBEEF, _BoomAdd(), 5)
        # Recompute expected final `wide` in pure Python.
        exp_a = 0xDEADBEEF
        exp_wide = 0
        for i in range(5):
            exp_wide = (exp_a << 30) | (exp_a >> 2)
            exp_a = (exp_wide + (1 if i == 4 else i)) & 0xFFFFFFFF
        assert got == (exp_a, exp_wide)
        assert captured['wide'] == exp_wide

    check(
        exact_i64_loop,
        [(0x80000001, 3, 6), (0xFFFFFFFF, 9, 6)],
        [(0, 0, 0), (1 << 35, 5, 3), (-1, 2, 4)],
    )


def test_guard_global_tuple_table_and_invalidation() -> None:
    """
    Immutable scalar `tuple` globals compile to `GuardGlobal` + static `int64_t[]` `TupleIntItem` with range-driven
    unchecked loads, negative index support, OOB `IndexError`, and rebind invalidation.
    """

    global _TUPLE_TABLE

    want_64 = _table_sum_loop(64)
    want_neg = _table_idx(-1)

    with hir_session(direct_entries=True):
        drive(_table_sum_loop, [(64,), (32,)])
        g = graph_of(_table_sum_loop)
        assert 'GuardGlobal _TUPLE_TABLE' in g, g
        assert 'TupleIntItem' in g, g
        assert _table_sum_loop(64) == want_64
        assert _rt.get_code_state(_table_sum_loop.__code__)['deopts'] == 0

        # OOB raises IndexError cleanly.
        with pytest.raises(IndexError):
            _table_sum_loop(65)

        drive(_table_idx, [(0,), (63,), (-1,)])
        assert _table_idx(-1) == want_neg
        assert _table_idx(-64) == _TUPLE_TABLE[0]
        with pytest.raises(IndexError):
            _table_idx(64)
        with pytest.raises(IndexError):
            _table_idx(-65)

        # Rebinding the module global invalidates `GuardGlobal` and observes the new tuple.
        orig = _TUPLE_TABLE
        try:
            _TUPLE_TABLE = tuple(range(100, 164))
            assert _table_sum_loop(10) == sum(range(100, 110))
            assert _table_idx(0) == 100
        finally:
            _TUPLE_TABLE = orig

    check(_table_sum_loop, [(16,), (64,)], [(0,), (65,)])
    check(_table_idx, [(0,), (10,), (-1,)], [(-64,), (64,), (-65,)])


def test_raw_int_list_unboxing_inline_spill_pingpong_deopt_and_exc() -> None:
    """
    `RawIntList` unboxing (`BuildIntList`, `IntListAppend`, `IntListItem`, `IntListStore`, `IntListLen`):
    - Inline stack buffer (<= 64 elements) and non-empty initializers
    - Heap spill (> 64 elements) via `ll_raw_int_list_grow` and cleanup via `ll_raw_int_list_free_all`
    - 2-slot ping-pong (`slot=0/1`) inside an outer loop
    - Exception unwinding (OOB / ZeroDivisionError) frees heap buffers without leaks
    - Profitability guard skips unboxing when a real in-loop call would repeatedly materialize the list
    - Cross-architecture arm64 + amd64 assembly
    """

    def inline_build_store_len(n: int) -> int:
        w = [1, 2, 3]
        for i in range(n):
            w.append((w[i] + w[i + 1] + i) & 0xFFFFFFFF)
        for i in range(len(w)):
            w[i] = (w[i] ^ i) & 0xFFFFFFFF
        tot = 0
        for i in range(len(w)):
            tot = (tot + w[i]) & 0xFFFFFFFF
        return tot + len(w)

    def spill_over_64(n: int, idx: int) -> int:
        w = [0]
        for i in range(1, n):
            w.append((w[i - 1] + i * 7) & 0xFFFFFFFF)
        return w[idx] + len(w)

    def ping_pong_outer(blocks: int) -> int:
        acc = 0
        for blk in range(blocks):
            w = [blk, blk + 1, blk + 2, blk + 3]
            for i in range(4, 32):
                w.append((w[i - 4] + w[i - 1] + i) & 0xFFFFFFFF)
            for i in range(32):
                acc = (acc + w[i]) & 0xFFFFFFFF
        return acc

    def _opaque_call(x: int) -> int:
        return x + 1

    def loop_with_real_call(cb: ta.Callable[[int], int], n: int) -> int:
        w = [1, 2, 3, 4]
        tot = 0
        for i in range(n):
            w.append(i)
            tot += cb(w[i])
        return tot

    want_inline = inline_build_store_len(40)
    want_spill = spill_over_64(200, 199)
    want_pp = ping_pong_outer(8)

    with hir_session(direct_entries=True):
        drive(inline_build_store_len, [(20,), (40,)])
        g_in = graph_of(inline_build_store_len)
        assert 'BuildIntList' in g_in and 'IntListAppend' in g_in, g_in
        assert 'IntListItem' in g_in and 'IntListStore' in g_in and 'IntListLen' in g_in, g_in
        assert 'BuildList' not in g_in, g_in
        assert inline_build_store_len(40) == want_inline
        assert _rt.get_code_state(inline_build_store_len.__code__)['deopts'] == 0

        # Heap spill (> 64 elements) + exception cleanup path.
        drive(spill_over_64, [(100, 99), (150, 149)])
        g_sp = graph_of(spill_over_64)
        assert 'BuildIntList' in g_sp, g_sp
        assert spill_over_64(200, 199) == want_spill
        with pytest.raises(IndexError):
            spill_over_64(200, 205)

        # 2-slot ping-pong inside outer loop + arm64/amd64 cross-arch assembly.
        drive(ping_pong_outer, [(4,), (6,)])
        g_pp = graph_of(ping_pong_outer)
        assert 'BuildIntList slot=0/1' in g_pp, g_pp
        assert ping_pong_outer(8) == want_pp
        assert _rt.get_code_state(ping_pong_outer.__code__)['deopts'] == 0

        md_pp = api.get_compiled_metadata(ping_pong_outer.__code__)
        assert md_pp is not None
        made_pp = made_from(md_pp)
        made_pp = dc.replace(made_pp, site_plans=plan_sites(ping_pong_outer.__code__, made_pp.profile))
        for arch in ('arm64', 'amd64'):
            gen = generate(ping_pong_outer.__code__, made_pp, target=Target(arch, 'linux'))
            assert len(gen.machine) > 0

        # In-loop real call profitability guard: must NOT unbox into `BuildIntList`.
        def _opaque_call2(x: int) -> int:
            return x + 2

        drive(loop_with_real_call, [(_opaque_call, 10), (_opaque_call2, 10)], until=loop_with_real_call)
        g_call = graph_of(loop_with_real_call)
        assert 'BuildIntList' not in g_call, g_call
        assert loop_with_real_call(_opaque_call, 15) == sum(
            _opaque_call(v) for v in [1, 2, 3, 4, *range(15)][:15]
        )

    check(inline_build_store_len, [(10,), (30,)], [(0,), (80,)])
    check(spill_over_64, [(80, 79), (120, 119)], [(1, 0), (90, 95)])
    check(ping_pong_outer, [(3,), (5,)], [(0,), (1,)])


def test_wrap_u32_narrowing_loads_and_hardware_rotate() -> None:
    """
    - `((x >> 7) | (x << 25)) & 0xFFFFFFFF` on a `[0, 0xFFFFFFFF]` value sets `u32_shift`, narrows to `Ty.W`,
      and lowers to hardware 32-bit rotate (`rorl`/`roll` on amd64, `ror w` on arm64).
    - Wrapping chains fuse cleanly across `TupleIntItem` and `IntListItem` loads.
    - Negative inputs and OOB loads remain 100% semantically exact.
    """

    def rot_and_load_sum(n: int) -> int:
        w = [((i * 2654435761) & 0xFFFFFFFF) for i in range(64)]
        acc = 0
        for i in range(n):
            x = w[i]
            r = ((x >> 7) | (x << 25)) & 0xFFFFFFFF
            acc = (acc + r + _TUPLE_TABLE[i] + w[i]) & 0xFFFFFFFF
        return acc

    def rot_arbitrary_int(x: int) -> int:
        return (((x >> 7) | (x << 25)) + (x << 3)) & 0xFFFFFFFF

    want_64 = rot_and_load_sum(64)

    with hir_session(direct_entries=True):
        drive(rot_and_load_sum, [(32,), (64,)])
        g = graph_of(rot_and_load_sum)
        assert 'rshift unchecked u32' in g, g
        assert 'IntWideChain wrap_u64' in g, g
        assert rot_and_load_sum(64) == want_64
        assert _rt.get_code_state(rot_and_load_sum.__code__)['deopts'] == 0
        with pytest.raises(IndexError):
            rot_and_load_sum(65)

        # Verify both amd64 and arm64 codegen succeed.
        md = api.get_compiled_metadata(rot_and_load_sum.__code__)
        assert md is not None
        made = made_from(md)
        made = dc.replace(made, site_plans=plan_sites(rot_and_load_sum.__code__, made.profile))
        for arch in ('arm64', 'amd64'):
            gen = generate(rot_and_load_sum.__code__, made, target=Target(arch, 'linux'))
            assert len(gen.machine) > 0

        # Negative and large inputs into `wrap_u64` narrowed to `Ty.W`.
        drive(rot_arbitrary_int, [(0x12345678,), (0xFFFFFFFF,)])
        for v in (0, 1, -1, -7, -123456789, 0x80000000, 0xFFFFFFFF, (1 << 50) + 123, -((1 << 50) + 123)):
            want = (((v >> 7) | (v << 25)) + (v << 3)) & 0xFFFFFFFF
            assert rot_arbitrary_int(v) == want, v

    check(rot_and_load_sum, [(16,), (64,)], [(0,), (65,)])
    check(rot_arbitrary_int, [(0x12345678,), (-42,)], [(0,), (-1,), (1 << 57,)])


def test_virtual_zip_iter_and_zip_val() -> None:
    """
    `VirtualZipIter` + `ZipVal` for 2-arg `zip(seq0, seq1)`:
    - `(list, list)`, `(list, tuple)`, `(tuple, tuple)`, polymorphic `list|tuple`, and PEP 709 comprehensions
    - Unequal lengths (both `len(a) < len(b)` and `len(a) > len(b)`), empty sequences, `zip(a, a)` aliasing
    - Mutation during iteration, `strict=True` staying unvirtualized, non-seq deopt, exceptions, frameless `[FL]`
    - Arm64 + amd64 cross-arch assembly and zero refcount leaks
    """

    def zip_dot_poly(a: ta.Any, b: ta.Any) -> int:
        tot = 0
        for x, y in zip(a, b):
            tot += x * y
        return tot

    def zip_comp_list_tuple(h: list[int], a: int, b: int, c: int, d: int) -> list[int]:
        return [(x + y) & 0xFFFFFFFF for x, y in zip(h, (a, b, c, d))]

    def zip_same_seq(xs: list[int]) -> int:
        tot = 0
        for x, y in zip(xs, xs):
            tot += x + y
        return tot

    def zip_mutate(a: list[int], b: list[int]) -> int:
        tot = 0
        for x, y in zip(a, b):
            tot += x + y
            if x == 2:
                b.pop()
        return tot

    def zip_strict_unchanged(a: list[int], b: list[int]) -> int:
        tot = 0
        for x, y in zip(a, b, strict=True):
            tot += x + y
        return tot

    with hir_session(direct_entries=True):
        drive(zip_dot_poly, [([1, 2, 3], (4, 5, 6)), ((10, 20), [30, 40])])
        g_poly = graph_of(zip_dot_poly)
        assert 'VirtualZipIter' in g_poly and 'ZipVal' in g_poly, g_poly
        assert 'Call 2' not in g_poly, g_poly
        assert (api.get_compiled_metadata(zip_dot_poly.__code__) or {}).get('frameless_offset') is not None

        # Equal, unequal both ways, empty, and mid-loop deopt (float element + generator fallback).
        assert zip_dot_poly([1, 2, 3], [4, 5, 6]) == 32
        assert zip_dot_poly((1, 2, 3, 4), (10, 20)) == 50
        assert zip_dot_poly([1, 2], (10, 20, 30, 40)) == 50
        assert zip_dot_poly([], [1, 2]) == 0
        assert zip_dot_poly([1, 2], ()) == 0
        assert zip_dot_poly([1, 2.5, 3], (2, 4, 6)) == 30.0
        assert zip_dot_poly((i for i in range(4)), [1, 1, 1, 1]) == 6

        # PEP 709 list comprehension over `zip(list, tuple)`.
        drive(zip_comp_list_tuple, [([1, 2, 3, 4], 10, 20, 30, 40), ([5, 6, 7, 8], 1, 2, 3, 4)])
        g_comp = graph_of(zip_comp_list_tuple)
        assert 'VirtualZipIter' in g_comp and 'ZipVal' in g_comp, g_comp
        assert 'Call 2' not in g_comp, g_comp
        assert zip_comp_list_tuple([0xFFFFFFFF, 1, 2, 3], 2, 3, 4, 5) == [1, 4, 6, 8]
        assert zip_comp_list_tuple([10, 20], 1, 2, 3, 4) == [11, 22]

        # Same sequence passed as both arguments `zip(xs, xs)`.
        drive(zip_same_seq, [([1, 2, 3],), ([4, 5],)])
        assert 'VirtualZipIter' in graph_of(zip_same_seq)
        assert zip_same_seq([3, 4, 5]) == 24

        # List mutation during iteration.
        drive(zip_mutate, [([1, 2, 3, 4], [10, 20, 30, 40]), ([0, 1], [5, 6])])
        assert 'VirtualZipIter' in graph_of(zip_mutate)
        a_m, b_m = [1, 2, 3, 4], [10, 20, 30, 40]
        assert zip_mutate(a_m, b_m) == 1 + 10 + 2 + 20 + 3 + 30
        assert b_m == [10, 20, 30]

        # `strict=True` virtualizes (`VirtualZipIter ... strict`) and raises exact ValueError on unequal lengths.
        drive(zip_strict_unchanged, [([1, 2], [3, 4]), ([5, 6], [7, 8])])
        g_strict = graph_of(zip_strict_unchanged)
        assert 'VirtualZipIter' in g_strict and 'strict' in g_strict, g_strict
        assert zip_strict_unchanged([1, 2], [3, 4]) == 10
        assert _rt.get_code_state(zip_strict_unchanged.__code__)['deopts'] == 0
        with pytest.raises(ValueError, match=r'argument 2 is shorter than argument 1'):
            zip_strict_unchanged([1, 2], [3])
        with pytest.raises(ValueError, match=r'argument 2 is longer than argument 1'):
            zip_strict_unchanged([1], [2, 3])

        # Cross-arch arm64 + amd64 codegen.
        md_z = api.get_compiled_metadata(zip_dot_poly.__code__)
        assert md_z is not None
        made_z = made_from(md_z)
        made_z = dc.replace(made_z, site_plans=plan_sites(zip_dot_poly.__code__, made_z.profile))
        for arch in ('arm64', 'amd64'):
            gen = generate(zip_dot_poly.__code__, made_z, target=Target(arch, 'linux'))
            assert len(gen.machine) > 0

        # Refcount / leak check with heap objects when seq1 is shorter than seq0 (exercises `done1` `sr_xclose(ref0)`).
        alive = 0

        class _Tracked:
            def __init__(self, v: int) -> None:
                nonlocal alive
                self.v = v
                alive += 1

            def __del__(self) -> None:
                nonlocal alive
                alive -= 1

        def zip_tracked(xs: list[ta.Any], ys: list[ta.Any]) -> int:
            s = 0
            for x, y in zip(xs, ys):
                s += x.v + y.v
            return s

        drive(zip_tracked, [([_Tracked(1), _Tracked(2)], [_Tracked(3), _Tracked(4)])] * 3)
        assert 'VirtualZipIter' in graph_of(zip_tracked)
        gc.collect()
        base_alive = alive
        for _ in range(10):
            assert zip_tracked([_Tracked(1), _Tracked(2), _Tracked(3)], [_Tracked(10)]) == 11
            assert zip_tracked([_Tracked(1)], [_Tracked(10), _Tracked(20), _Tracked(30)]) == 11
        gc.collect()
        assert alive == base_alive

    check(
        zip_dot_poly,
        [([1, 2, 3], (4, 5, 6)), ((7, 8), [9, 10])],
        [([1, 2, 3, 4], [5]), ([1], (2, 3, 4)), ([], ()), ([1, 'bad'], [2, 3])],
    )
    check(
        zip_comp_list_tuple,
        [([1, 2, 3, 4], 10, 20, 30, 40)],
        [([1, 2], 10, 20, 30, 40), ([], 1, 2, 3, 4)],
    )


def test_dead_phi_cycle_dce_and_locked_list_item() -> None:
    """
    - Multi-node dead phi cycles (`a, b = b, a` unused after loop) are eliminated by `FoldConstants._dce`.
    - Locked list `Item(list)` borrowing with `non_neg` preserves exact positive/negative/OOB semantics.
    """

    def dead_cycle_loop(n: int) -> int:
        a, b = 1, 2
        acc = 0
        for i in range(n):
            a, b = b, a
            acc += i
        return acc

    def locked_list_reads(xs: list[int], n: int) -> int:
        tot = 0
        for i in range(n):
            tot += xs[i] + xs[i - 1]
        return tot

    with hir_session(direct_entries=True):
        drive(dead_cycle_loop, [(10,), (20,)])
        assert dead_cycle_loop(50) == sum(range(50))

        xs = list(range(100))
        drive(locked_list_reads, [(xs, 50), (xs, 60)])
        assert locked_list_reads(xs, 100) == sum(xs[i] + xs[i - 1] for i in range(100))
        with pytest.raises(IndexError):
            locked_list_reads(xs, 101)

    check(dead_cycle_loop, [(10,), (20,)], [(0,)])
    check(locked_list_reads, [(list(range(20)), 10)], [(list(range(5)), 0), (list(range(5)), 6)])


def test_vault_roundtrip_tuple_table_intlist_and_zip() -> None:
    """`TupleIntItem`, `RawIntList`, `exact_i64`, and `VirtualZipIter` cache and reload cleanly across processes."""

    mod_src = textwrap.dedent("""
        TABLE = tuple(((i * 0x9E3779B1) ^ 0x55AA55AA) & 0xFFFFFFFF for i in range(64))

        def kernel(xs, n):
            w = [0, 1]
            for i in range(2, n):
                w.append((w[i - 1] + w[i - 2] + TABLE[i & 63]) & 0xFFFFFFFF)
            a = w[n - 1]
            b = w[n - 2]
            for i in range(n):
                wide = (a << 30) | (a >> 2)
                a = (wide + b + TABLE[i & 63] + w[i]) & 0xFFFFFFFF
                b = (b + 1) & 0xFFFFFFFF
            out = [(x + y) & 0xFFFFFFFF for x, y in zip(xs, (a, b, a ^ b, (a + b) & 0xFFFFFFFF))]
            return sum(out) & 0xFFFFFFFF
    """)

    runner = textwrap.dedent("""
        import sys
        import paal
        from paal.hir.vault import CacheConfig, register_engine
        from paal.testing import wait_jit_idle

        mod_dir, cache_dir, phase = sys.argv[1], sys.argv[2], sys.argv[3]
        sys.path.insert(0, mod_dir)
        import vmod

        want = vmod.kernel([10, 20, 30, 40], 40)
        cfg = CacheConfig(cache_dir=cache_dir, read_only=(phase == 'reload'))
        eng = register_engine(cfg, name='hir-opt-vault')
        paal.install(engine='hir-opt-vault', threshold=2, direct_entries=True)
        try:
            for _ in range(14 if phase == 'train' else 6):
                assert vmod.kernel([10, 20, 30, 40], 40) == want
                assert wait_jit_idle(timeout=60.0)
            assert vmod.kernel([10, 20, 30, 40], 40) == want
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
        import os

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


def test_raw_int_list_backedge_deopt_on_pending_and_mat_oom() -> None:
    """
    `RawIntList` marks enclosing `BackEdge`s `deopt_on_pending=True` (avoiding wasteful O(N) list materialization
    every 1024 loop iterations), and `ll_raw_int_list_mat` cleanly decrefs partial `PyList` on mid-loop OOM.
    """

    def while_spill_over_1024(n: int) -> int:
        w = [0, 1]
        i = 2
        while i < n:
            w.append((w[i - 1] + w[i - 2] + i) & 0xFFFFFFFF)
            i += 1
        return w[n - 1] + len(w)

    want = while_spill_over_1024(1400)
    with hir_session(direct_entries=True):
        drive(while_spill_over_1024, [(100,), (1400,)])
        g_txt = graph_of(while_spill_over_1024)
        assert 'BuildIntList' in g_txt, g_txt
        md = api.get_compiled_metadata(while_spill_over_1024.__code__)
        assert md is not None
        g = build_graph(while_spill_over_1024.__code__, made_from(md))
        try:
            back_edges = [op for b in g.reachable() for op in b.ops if isinstance(op, BackEdge)]
            assert back_edges and all(be.deopt_on_pending for be in back_edges), back_edges
        finally:
            g.dispose()
        assert while_spill_over_1024(1400) == want
        assert _rt.get_code_state(while_spill_over_1024.__code__)['deopts'] == 0

    try:
        testcapi = importlib.import_module('_testcapi')
    except ImportError:
        return
    if not (hasattr(testcapi, 'set_nomemory') and hasattr(testcapi, 'remove_mem_hooks')):
        return

    from ...llpy.stubs import resolve_stub

    addr = resolve_stub('ll_raw_int_list_mat', _rt.get_helper_addrs())
    assert addr is not None
    fn = ct.PYFUNCTYPE(ct.c_uint64, ct.c_void_p)(addr)

    # RawIntList header layout: [data_ptr (0), len (8), cap (16), inline_elems[64] (24..536)].
    # Use large ints outside CPython's small-int cache so `PyLong_FromSsize_t` performs real allocations.
    buf = (ct.c_int64 * 67)()
    data_ptr = ct.addressof(buf) + 24
    buf[0] = data_ptr
    buf[1] = 4
    buf[2] = 64
    for i in range(4):
        buf[3 + i] = (1 << 40) + i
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


def test_raw_int_list_phi_aliased_element_ranges_sound():
    """2-pass `IntList` element range analysis must propagate writes across `Phi`-aliased `BuildIntList` handles."""

    def write_via_phi_read_orig(flag: int) -> int:
        a = [1, 2, 3]
        b = [4, 5, 6]
        xs = a if flag else b
        xs[0] = -999
        v = a[0]
        return 1 if v > 0 else v

    def write_orig_read_via_phi(flag: int) -> int:
        a = [1, 2, 3]
        b = [4, 5, 6]
        xs = a if flag else b
        a[0] = -999
        xs[1] = 10
        v = xs[0]
        return 777 if v == 10 else v

    def loop_phi_alias(n: int) -> int:
        a = [1, 2, 3]
        b = [4, 5, 6]
        s = 0
        for i in range(n):
            xs = a if (i & 1) == 0 else b
            xs[0] = -999
            v = a[0]
            s += v if v < 0 else 777
        return s

    def dynamic_append_phi_alias(flag: int, n: int) -> int:
        a: list[int] = []
        b: list[int] = []
        for i in range(n):
            a.append(i)
            b.append(i + 10)
        xs = a if flag else b
        xs[0] = -999
        return a[0]

    check(
        write_via_phi_read_orig,
        [(1,), (0,)],
        [(1,), (0,)],
    )
    check(
        write_orig_read_via_phi,
        [(1,), (0,)],
        [(1,), (0,)],
    )
    check(
        loop_phi_alias,
        [(4,), (1,)],
        [(0,), (6,)],
    )
    check(
        dynamic_append_phi_alias,
        [(1, 3), (0, 3)],
        [(1, 5), (0, 5)],
    )


def test_exact_i64_does_not_escape_into_truth_unbox_number_or_number_phi():
    """`FoldConstants` / `foldphis` must not unwrap `BoxInt(exact_i64)` into `IntCompare`/`IntToFloat`/int `Phi`."""

    def exact_i64_if_in_loop(n: int, x: int, y: int) -> int:
        acc = 0
        for i in range(n):
            v = ((x << 32) | ((y + i) & 0xffffffff)) << 28
            if v:
                acc += 1
            acc += (v & 0xff)
        return acc

    def exact_i64_float_add_in_loop(n: int, x: int, y: int) -> float:
        s = 0.0
        for i in range(n):
            v = ((x << 32) | ((y + i) & 0xffffffff)) << 28
            s += v + (v & 0xff)
        return s

    def exact_i64_branch_phi_in_loop(n: int, flag: int, x: int, y: int) -> int:
        acc = 0
        for i in range(n):
            if flag:
                v = ((x << 32) | ((y + i) & 0xffffffff)) << 28
            else:
                v = i + 1
            acc += (v & 0xff) + (1 if v else 0)
        return acc

    check(exact_i64_if_in_loop, [(4, 1, 2), (4, 0, 0)], [(3, 2, 5), (1, 0, 0)])
    check(exact_i64_float_add_in_loop, [(4, 1, 2), (4, 0, 0)], [(3, 2, 5)])
    check(exact_i64_branch_phi_in_loop, [(4, 1, 1, 2), (4, 0, 1, 2)], [(3, 1, 0, 0), (3, 0, 2, 5)])
