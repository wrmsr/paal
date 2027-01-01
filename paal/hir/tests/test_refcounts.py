"""
Tests for `OptimizeRefcounts` (immortal elision, pure-destructor `Release -> Close` demotion, borrowed `Dup` pair
elimination with cold-deopt `StackEntry.dup` materialization) and borrowed `CopyFreeVars`.
"""
import builtins
import cProfile
import gc
import sys
import typing as ta
import weakref

import pytest

from ...bytecode.decoding import decode
from ...utils import dataclasses as pdc
from ..ir.ops import VirtualDict
from ..ir.ops import VirtualList
from ..ir.optraits import NO_RELEASE_STATIC_OPS
from ..ir.optraits import VIRTUAL_STATIC_VALUE_OPS
from ..ir.verifying import verify
from ..passes.escape.common import BytecodeLiveness
from ..passes.escape.common import local_dead_at_offset
from ..passes.pipelines import default_passes
from ..passes.refcounts.core import OptimizeRefcounts
from ..runtime.compiling import Inputs
from ..runtime.compiling import build_graph
from ..testing import check
from ..testing import drive
from ..testing import graph_of
from ..testing import hir_session


##


def test_borrowed_copy_free_vars_closures_frames_and_generators() -> None:
    src = """
def make_closures(x, y):
    z = [x, y]

    def read_and_nested(k):
        def inner(m):
            return x + y + m + z[0]
        return inner(k) + len(z)

    def inspect_frame(k):
        if False:
            _ = (x, y)
        f = sys._getframe()
        return f.f_locals['x'] + f.f_locals['y'] + k

    def mutate_cell(v):
        nonlocal x
        old = x
        x = v
        return old + x

    def gen(n):
        for i in range(n):
            yield x + y + i

    return read_and_nested, inspect_frame, mutate_cell, gen
"""
    ns: dict = {'__builtins__': builtins, 'sys': sys}
    exec(compile(src, '<hir-copyfreevars>', 'exec'), ns)  # noqa: S102
    read_and_nested, inspect_frame, mutate_cell, gen = ns['make_closures'](10, 20)

    with hir_session():
        md_r = drive(read_and_nested, [(5,)])
        assert md_r['kind'] == 'hir' and 'CopyFreeVars' in graph_of(read_and_nested), graph_of(read_and_nested)
        assert read_and_nested(5) == 47

        md_i = drive(inspect_frame, [(7,)])
        assert md_i['kind'] == 'hir'
        assert inspect_frame(7) == 37

        md_m = drive(mutate_cell, [(10,)])
        assert md_m['kind'] == 'hir'
        assert mutate_cell(11) == 21
        assert mutate_cell(10) == 21

        md_g = drive(lambda: list(gen(4)), [()])
        assert md_g['kind'] == 'hir'
        assert list(gen(4)) == [30, 31, 32, 33]

        # Escaped frame via exception traceback still reads closure cells cleanly after GC.
        saved_tb = None

        def failing(k):
            if k == 0:
                raise ValueError(x_val := read_and_nested(k))  # noqa: F841
            return read_and_nested(k)

        drive(failing, [(1,)])
        try:
            failing(0)
        except ValueError as exc:
            saved_tb = exc.__traceback__
        gc.collect()
        assert saved_tb is not None and saved_tb.tb_next is not None
        assert saved_tb.tb_next.tb_frame.f_locals['k'] == 0
        assert saved_tb.tb_next.tb_frame.f_locals['read_and_nested'] is read_and_nested


def test_optimize_refcounts_demotes_pure_dtor_and_preserves_finalizers() -> None:
    log: list[str] = []

    class Tracked:
        def __init__(self, tag: str) -> None:
            self.tag = tag

        def __del__(self) -> None:
            log.append(f'del:{self.tag}')

    class Holder:
        def __init__(self, s, obj):
            self.s = s
            self.obj = obj

    def use_fields(h: Holder) -> int:
        # `h.s` is guarded str -> its Release must demote to Close; `h.obj` has __del__ -> stays Release.
        n = len(h.s) + len(h.s)
        return n if h.obj is not None else 0

    with hir_session():
        h = Holder('hello' * 20, Tracked('keep'))
        md = drive(use_fields, [(h,)])
        assert md['kind'] == 'hir', md
        # Second LoadField(h.s) forwarded via Dup -> borrowed Dup eliminated -> zero Dup in graph!
        assert 'Dup' not in graph_of(use_fields), graph_of(use_fields)
        assert use_fields(h) == 200

        # Weakref callback and __del__ must still fire deterministically with frame intact.
        cb_log: list[str] = []

        def drop_local(maker):
            x = maker()
            x = None
            return x

        drive(drop_local, [(lambda: Tracked('tmp'),)])
        log.clear()
        w = None

        def make_one():
            nonlocal w
            t = Tracked('exact')
            w = weakref.ref(t, lambda _r: cb_log.append('wr'))
            return t

        assert drop_local(make_one) is None
        assert 'del:exact' in log and 'wr' in cb_log, (log, cb_log)


def test_borrowed_dup_cold_deopt_materializes_owned_ref() -> None:
    """
    When a forwarded `Dup` is eliminated from the hot path and an intermediate guard deopts on an unexpected type,
    `StackEntry.dup=True` must materialize an owned reference on the cold leaving path without leaking or crashing.
    """

    class Box:
        def __init__(self, a, b):
            self.a = a
            self.b = b

    def check_twice(box: Box) -> int:
        # First read loads `box.a` (stored in `x`); second read `box.a` forwards via Dup -> eliminated into
        # borrowed read with cold `StackEntry.dup=True` on the `GuardType(str)` / `Length` deopt!
        x = box.a
        n = 1 if x is not None else 0
        return n + len(box.a)

    with hir_session():
        b_str = Box('abcdef' * 5, 1)
        md = drive(check_twice, [(b_str,)])
        assert md['kind'] == 'hir', md
        assert 'Dup' not in graph_of(check_twice), graph_of(check_twice)
        assert check_twice(b_str) == 31

        # Trigger deopt on an object whose `a` is a list (misses `GuardType(str)` on eliminated `Dup`!).
        b_list = Box([1, 2, 3], 2)
        assert check_twice(b_list) == 4

        # Trigger deopt on bytes as well.
        b_bytes = Box(b'xyz', 3)
        assert check_twice(b_bytes) == 4


def test_guard_field_is_frozen_dataclass_and_virt_pool_and_fstrings() -> None:
    """
    Covers Wave 3B:
    - Closure-captured `object.__setattr__` (`@dataclass(frozen=True)` shape) lifted directly to `StoreField` with
      `LoadField + GuardIs + Close` fused & deduplicated into `GuardFieldIs`.
    - Per-thread `PaalVirtPool` for spliced `*args, **kwargs` call-outs: recursion, frame inspection/escape/mutation
      of `f_locals['args']`/`['kwargs']`, exceptions, GC, and thread exit cleanup.
    - `FORMAT_SIMPLE` / `CONVERT_VALUE 1` (`!s`) / `BUILD_STRING 2` -> `StrConcat` on exact `str`.
    """

    import threading  # noqa: PLC0415

    # 1. Closure-captured object.__setattr__ (exact shape generated by omcore frozen dataclasses).
    _set = object.__setattr__

    class FrozenPoint:
        __slots__ = ('x', 'y', 'z')
        x: object
        y: object
        z: object

        def __init__(self, x: object, y: object, z: object) -> None:
            _set(self, 'x', x)
            _set(self, 'y', y)
            _set(self, 'z', z)

        def __setattr__(self, name, value):
            raise AttributeError('frozen')

    # 2. Recursive spliced *args, **kwargs wrapper exercising PaalVirtPool (VirtualTuple + VirtualEmptyDict).
    escaped: list[object] = []

    def leaf_fn(n: int, mode: str) -> int:
        if mode == 'inspect':
            f = sys._getframe(1)
            escaped.append(f.f_locals['args'])
            kw = f.f_locals['kwargs']
            kw['mutated'] = 1
            escaped.append(kw)
            return n + 100
        if mode == 'gc':
            gc.collect()
            return n + 1
        if mode == 'fail':
            raise ValueError('virt-boom')
        if n <= 0:
            return 0
        return n + outer_wrap(n - 1, mode)

    dispatch_tbl = {'go': leaf_fn, 'inspect': leaf_fn, 'gc': leaf_fn, 'fail': leaf_fn}

    def inner_wrap(*args, **kwargs):
        return dispatch_tbl[args[1]](*args, **kwargs)

    def outer_wrap(n, mode):
        return inner_wrap(n, mode)

    # 3. F-string fast path.
    def fmt_pair(a, b):
        return f'{a}{b}'

    def fmt_str_conv(a, b):
        return f'{a!s}:{b}'

    with hir_session():
        # Test 1: FrozenPoint.__init__ compiles with GuardFieldIs + StoreField and zero Call 3.
        fp0 = FrozenPoint(1, 2, 3)
        assert (fp0.x, fp0.y, fp0.z) == (1, 2, 3)
        drive(FrozenPoint.__init__, [(object.__new__(FrozenPoint), 1, 2, 3)])
        gi = graph_of(FrozenPoint.__init__)
        assert 'GuardFieldIs' in gi and 'StoreField' in gi and 'Call 3' not in gi, gi
        assert gi.count('StoreField') == 3, gi
        fp = FrozenPoint(10, 20, 30)
        assert (fp.x, fp.y, fp.z) == (10, 20, 30)

        # Test 2: PaalVirtPool recursion, GC, frame inspection + kwargs mutation, exception, and worker thread exit.
        drive(outer_wrap, [(3, 'go'), (2, 'go')])
        assert outer_wrap(5, 'go') == 15
        assert outer_wrap(4, 'gc') == 5
        escaped.clear()
        assert outer_wrap(7, 'inspect') == 107
        assert escaped[0] == (7, 'inspect') and escaped[1] == {'mutated': 1}
        # Next call must NOT see mutated kwargs from the previous escaped call!
        escaped.clear()
        assert outer_wrap(8, 'inspect') == 108
        assert escaped[0] == (8, 'inspect') and escaped[1] == {'mutated': 1}
        with pytest.raises(ValueError, match='virt-boom'):
            outer_wrap(1, 'fail')

        # Exercise thread creation + exit so PaalVirtPool's tstate->dict capsule destructor runs cleanly.
        t_out: list[int] = []

        def worker() -> None:
            t_out.append(outer_wrap(6, 'go'))

        threads = [threading.Thread(target=worker) for _ in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        assert t_out == [21, 21, 21, 21]

        # Test 3: F-strings on exact str -> StrConcat, zero Leaf FORMAT_SIMPLE / Generic BUILD_STRING 2.
        drive(fmt_pair, [('ab', 'cd'), ('x', 'y')])
        gp = graph_of(fmt_pair)
        assert 'StrConcat' in gp and 'FORMAT_SIMPLE' not in gp and 'BUILD_STRING' not in gp, gp
        assert fmt_pair('hi ', 'there') == 'hi there'
        assert fmt_pair(12, 34) == '1234'

        drive(fmt_str_conv, [('ab', 'cd'), ('x', 'y')])
        gs = graph_of(fmt_str_conv)
        assert 'CONVERT_VALUE' not in gs and 'FORMAT_SIMPLE' not in gs, gs
        assert fmt_str_conv('k', 'v') == 'k:v'
        assert fmt_str_conv(1, 2) == '1:2'


def test_per_slot_local_inference_quiet_backed_releases_and_compact_compare() -> None:
    """
    Wave 4B:
    - List comprehensions (`LOAD_FAST_AND_CLEAR`) taint only their comprehension local slot, not the whole function,
      so `NO_FINALIZER` local inference and `local_backed` quiet-Release inference still fire on all other locals.
    - Container-backed `SwapLocal` / `StoreListInt` / `ForIter` items mark `Release(quiet=True)` across loops.
    - `(int, int)` `COMPARE_OP` emits straight-line `UnboxInt + IntCompare` by default and promotes via `big_ints`
      to `IntCompareObj` when a site sees `>= 2**30` ints.
    """

    from ...testing import wait_jit_idle  # noqa: PLC0415

    class Box:
        def __init__(self, v: int, tag: int) -> None:
            self.v = v
            self.tag = tag

    def scan_boxes(boxes: list[Box], n: int) -> int:
        # List comprehension uses LOAD_FAST_AND_CLEAR on its hidden slot; `total`, `b`, `v`, `tag` must still infer!
        buckets: list[list[int]] = [[] for _ in range(n)]
        counts = [0] * n
        total = 0
        for b in boxes:
            v = b.v
            tag = b.tag
            if tag == 1:
                total += v
            elif tag == 2:
                total += v * 2
            idx = v % n
            counts[idx] = counts[idx] + 1
            buckets[idx].append(v)
        return total + counts[0] + len(buckets[0])

    def big_cmp_promote(a: int, b: int) -> bool:
        return a > b

    bxs = [Box(i, (i % 3) + 1) for i in range(12)]
    check(scan_boxes, [(bxs, 4), (bxs[:3], 2)], [([], 3)])
    check(big_cmp_promote, [(1, 2), (5, 3)], [(1 << 40, 1 << 39), (-(1 << 50), 1 << 40)])

    with hir_session():
        drive(scan_boxes, [(bxs, 4), (bxs[:4], 2)])
        g = graph_of(scan_boxes)
        # Compact `(int, int)` comparisons use straight-line IntCompare (not IntCompareObj call diamonds!).
        assert 'IntCompare eq' in g and 'IntCompareObj' not in g, g
        # `NO_FINALIZER` local inference still demotes int locals (`v`, `tag`, `idx`) despite LOAD_FAST_AND_CLEAR!
        assert 'Close ' in g, g
        assert scan_boxes(bxs, 4) == sum(b.v * b.tag for b in bxs if b.tag in (1, 2)) + 3 + 3

        # 2-digit ints (1 << 40) stay in straight-line UnboxInt + IntCompare; >59-bit ints promote via `big_ints`.
        drive(big_cmp_promote, [(1, 2), (5, 3)])
        assert 'IntCompare gt' in graph_of(big_cmp_promote) and 'IntCompareObj' not in graph_of(big_cmp_promote)
        assert big_cmp_promote(1 << 40, 1 << 39) is True
        big_a, big_b = 1 << 70, 1 << 69
        for _ in range(120):
            assert big_cmp_promote(big_a, big_b) is True
            assert big_cmp_promote(big_b, big_a) is False
        assert wait_jit_idle()
        assert 'IntCompareObj gt' in graph_of(big_cmp_promote), graph_of(big_cmp_promote)


def _count_leaked(
        types_: tuple[type, ...],
        body: ta.Callable[[], None],
) -> tuple[int, list[str]]:
    from ... import _rt  # noqa: PLC0415
    from ... import disable_code  # noqa: PLC0415
    from ...engines import get_engine  # noqa: PLC0415
    from ...testing import wait_jit_idle  # noqa: PLC0415

    # Disable compilation of the test-harness wrapper `body` itself so it cannot promote to Tier 2 mid-measurement
    # (whose compiler metadata/keepalives otherwise show up as tuple/list/dict objects in `gc.get_objects()`).
    disable_code(body)
    disable_code(_count_leaked)
    by_tier = getattr(get_engine('hir'), 'by_tier', None)

    def _compiles() -> int:
        return sum(by_tier.values()) if isinstance(by_tier, dict) else 0

    disable_code(_compiles)

    # Warm inner helpers/genexprs until three consecutive passes trigger zero compiles.
    calm = 0
    for _ in range(30):
        before = _compiles()
        body()
        _rt.set_thread_disabled(True)
        try:
            idle_ok = wait_jit_idle()
        finally:
            _rt.set_thread_disabled(False)
        assert idle_ok
        calm = calm + 1 if _compiles() == before else 0
        if calm >= 3:
            break
    _rt.set_thread_disabled(True)
    gc.collect()
    gc.disable()
    try:
        before = _compiles()
        ids0 = {id(o) for o in gc.get_objects()}
        _rt.set_thread_disabled(False)
        try:
            body()
        finally:
            _rt.set_thread_disabled(True)
        assert wait_jit_idle()
        assert _compiles() == before, 'unexpected background compile during leak measurement'
        leaked = [
            type(o).__name__
            for o in gc.get_objects()
            if id(o) not in ids0 and type(o) in types_
        ]
    finally:
        _rt.set_thread_disabled(False)
        gc.enable()
    return len(leaked), leaked[:10]


def test_pea_tuple_loop_escape_and_stack_virtuals_no_leak() -> None:
    """
    Regressions for PEA refcount leaks:
    - Loop-carried `TupleDesc` escaping inside a loop must be tracked in `_verify_carried_virtuals`
      (`hdr_field_phis[vid] = {}`) so it materializes before the loop instead of leaking a tuple per iteration.
    - Virtual objects sitting on the operand stack (`state.stack`) across framed call-outs (`Generic`, `Call`,
      `Leaf`, non-virtual `ForIter`, `Yield`) must be materialized before the call-out rather than re-materialized
      and leaked on every execution/iteration.
    - `VirtualList` and `VirtualDict` must be included in `VIRTUAL_STATIC_VALUE_OPS` and `NO_RELEASE_STATIC_OPS`.
    """

    from ...testing import wait_jit_idle  # noqa: PLC0415

    assert VirtualList in VIRTUAL_STATIC_VALUE_OPS and VirtualDict in VIRTUAL_STATIC_VALUE_OPS
    assert VirtualList in NO_RELEASE_STATIC_OPS and VirtualDict in NO_RELEASE_STATIC_OPS

    @pdc.dataclass()
    class _StackBox:
        x: int

    class _Elem:
        def __init__(self, value: object) -> None:
            self.value = value

    def any_escaping_tuple(a: _Elem, b: _Elem) -> bool:
        return any(isinstance(e.value, int) and e.value > 100 for e in (a, b))

    def stack_lists_across_comp(items: dict[str, int]) -> tuple[list[int], list[int], dict[str, int]]:
        return ([], [], {k: v for k, v in items.items()})  # noqa: C416

    def stack_lists_nested_comp(
            items: dict[str, int],
            ends: list[dict[str, int]],
    ) -> tuple[list[int], list[int], dict[str, int], dict[str, int]]:
        return (
            [],
            [],
            {k: v for k, v in items.items() if all(s.get(k) is v for s in ends)},
            {k: v for k, v in items.items() if all(s.get(k) is v for s in ends)},
        )

    def stack_dict_across_comp(items: dict[str, int]) -> tuple[dict[str, int], dict[str, int]]:
        return ({}, {k: v for k, v in items.items()})  # noqa: C416

    def stack_record_across_comp(items: dict[str, int], n: int) -> tuple[_StackBox, dict[str, int]]:
        return (_StackBox(n), {k: v for k, v in items.items()})  # noqa: C416

    def stack_tuple_ref_across_comp(items: dict[str, int], s: object) -> tuple[tuple[object, int], dict[str, int]]:
        return ((s, 1), {k: v for k, v in items.items()})  # noqa: C416

    def stack_list_across_yield(items: dict[str, int]):
        yield ([], {k: v for k, v in items.items()})  # noqa: C416

    ea, eb = _Elem(5), _Elem(200)
    items = {'x': 1, 'y': 2, 'z': 3}
    ends = [items, {'x': 1, 'y': 2}]
    marker = object()

    with hir_session():
        drive(any_escaping_tuple, [(ea, eb), (eb, ea), (ea, ea)])
        drive(stack_lists_across_comp, [(items,)])
        drive(stack_lists_nested_comp, [(items, ends)])
        drive(stack_dict_across_comp, [(items,)])
        drive(stack_record_across_comp, [(items, 42)])
        drive(stack_tuple_ref_across_comp, [(items, marker)])
        for _ in range(250):
            assert list(stack_list_across_yield(items)) == [([], items)]
        assert wait_jit_idle()

        # Run a warm pass after all functions have promoted so no Tier-2 recompile fires inside the leak window.
        for _ in range(100):
            any_escaping_tuple(ea, eb)
            stack_lists_across_comp(items)
            stack_lists_nested_comp(items, ends)
            stack_dict_across_comp(items)
            stack_record_across_comp(items, 42)
            stack_tuple_ref_across_comp(items, marker)
            list(stack_list_across_yield(items))
        assert wait_jit_idle()

        assert 'VirtualList' not in graph_of(stack_lists_across_comp), graph_of(stack_lists_across_comp)
        assert 'VirtualRecord' not in graph_of(stack_record_across_comp), graph_of(stack_record_across_comp)

        def run_batch() -> None:
            for _ in range(150):
                assert any_escaping_tuple(ea, eb) is True
                assert any_escaping_tuple(eb, ea) is True
                assert any_escaping_tuple(ea, ea) is False
                r1 = stack_lists_across_comp(items)
                r2 = stack_lists_nested_comp(items, ends)
                r3 = stack_dict_across_comp(items)
                r4 = stack_record_across_comp(items, 42)
                r5 = stack_tuple_ref_across_comp(items, marker)
                r6 = list(stack_list_across_yield(items))
                assert r1 == ([], [], items)
                assert r2 == ([], [], {'x': 1, 'y': 2}, {'x': 1, 'y': 2})
                assert r3 == ({}, items)
                assert isinstance(r4[0], _StackBox) and r4[0].x == 42 and r4[1] == items
                assert r5 == ((marker, 1), items)
                assert r6 == [([], items)]
                del r1, r2, r3, r4, r5, r6

        rc_ea, rc_eb, rc_m = sys.getrefcount(ea), sys.getrefcount(eb), sys.getrefcount(marker)
        n_leaked, sample = _count_leaked((list, dict, tuple, _StackBox), run_batch)
        assert n_leaked == 0, f'leaked {n_leaked} objects: {sample}'
        assert sys.getrefcount(ea) == rc_ea
        assert sys.getrefcount(eb) == rc_eb
        assert sys.getrefcount(marker) == rc_m


def test_spliced_for_iter_callee_temps_and_framed_call_out_made_no_leak() -> None:
    """
    Regressions for lowering refcount leaks:
    - `CalleeResumer.for_iter_callee` must close `ac.callee_temps` on every branch/error exit (`got_back`,
      `gone_back`, `got_cold`, `gone_cold`, `raised_lbl`) so virtual containers on a spliced callee's frame do
      not leak on loop iteration/exhaustion.
    - Framed main-path `sync`/`call_out`/`emit_generic`/`_t_for_iter` must zero and `sr_close` any `made` stack
      entries (`StackEntry.dup=True`, virtual values, unboxed `Rep.INT`/`Rep.FLOAT`) on normal continuation.
    """

    from ... import _rt  # noqa: PLC0415
    from ...bytecode.decoding import decode  # noqa: PLC0415
    from ...codeinfo import CodeInfo  # noqa: PLC0415
    from ...cpy.ops import SrClose  # noqa: PLC0415
    from ...symbols import SymbolTable  # noqa: PLC0415
    from ...testing import wait_jit_idle  # noqa: PLC0415
    from ..ir.graphs import ForIter  # noqa: PLC0415
    from ..ir.ops import Call  # noqa: PLC0415
    from ..ir.ops import Generic  # noqa: PLC0415
    from ..ir.states import FrameState  # noqa: PLC0415
    from ..ir.states import StackEntry  # noqa: PLC0415
    from ..lifting.lifter import LiftCallbacks  # noqa: PLC0415
    from ..lifting.lifter import LiftEnvironment  # noqa: PLC0415
    from ..lifting.lifter import LiftFeedback  # noqa: PLC0415
    from ..lifting.lifter import LiftTarget  # noqa: PLC0415
    from ..lifting.lifter import lift  # noqa: PLC0415
    from ..lifting.plans import NO_CALL_PLANS  # noqa: PLC0415
    from ..lowering import generic as hir_generic  # noqa: PLC0415
    from ..lowering.inputs import LowerOptions  # noqa: PLC0415
    from ..lowering.inputs import LowerTarget  # noqa: PLC0415
    from ..lowering.mirlowering import Lowerer  # noqa: PLC0415
    from ..profiling.profile import EmptyProfile  # noqa: PLC0415

    # 1. Spliced callee with `VirtualDict 0` live across non-virtual `for_iter_callee`.
    class _IterMap:
        def __init__(self, pairs: list[tuple[str, int]], *, mode: str = 'ok') -> None:
            self._pairs = pairs
            self._mode = mode

        def items(self):
            for k, v in self._pairs:
                if self._mode == 'boom':
                    raise ValueError('iter-boom')
                if self._mode == 'inspect':
                    _ = sys._getframe(1).f_locals
                yield (k, v)

    def _spliced_filter(m: dict[str, int]) -> dict[str, int]:
        out: dict[str, int] = {}
        for k, v in m.items():
            if v > 100:
                out[k] = v  # noqa: PERF403
        return out

    def call_spliced_filter(m: dict[str, int]) -> dict[str, int]:
        return _spliced_filter(m)

    with hir_session():
        drive(call_spliced_filter, [({},), ({'a': 1, 'b': 2},)])
        assert wait_jit_idle()
        gs = graph_of(call_spliced_filter)
        assert 'for_iter' in gs and 'VirtualDict' in gs, gs

        def run_spliced() -> None:
            for _ in range(150):
                r_empty = call_spliced_filter({})
                r_nonempty = call_spliced_filter({'a': 1, 'b': 2})
                assert r_empty == {}
                assert r_nonempty == {}
                del r_empty, r_nonempty

        n_leaked, sample = _count_leaked((dict,), run_spliced)
        assert n_leaked == 0, f'leaked {n_leaked} dicts from for_iter_callee: {sample}'

        # Verify exception & frame-inspection exit paths too.
        with pytest.raises(ValueError, match='iter-boom'):
            call_spliced_filter(_IterMap([('k', 1)], mode='boom'))  # type: ignore[arg-type]
        inspected = call_spliced_filter(
            _IterMap([('k', 1), ('big', 200)], mode='inspect'),  # type: ignore[arg-type]
        )
        assert inspected == {'big': 200}

    # 2. Direct Lowerer check: `StackEntry.dup=True` below Call / Generic / ForIter emits exact `SrClose` ops.
    def _sample_call_and_loop(x, fn, seq):
        a = (x, fn(x, 1))
        b = (x, {x, *seq})
        c = (x, [fn(i) for i in seq])
        return (a, b, c)

    co = _sample_call_and_loop.__code__
    ci = CodeInfo.from_raw(_rt.get_code_info(co))
    dec = decode(co, refuse_instrumented=True)
    g = lift(
        LiftTarget(code=co, decoded=dec, nlocalsplus=ci.nlocalsplus),
        LiftFeedback(profile=EmptyProfile(), calls=NO_CALL_PLANS),
        LiftEnvironment(dicts=(_sample_call_and_loop.__globals__, builtins.__dict__)),
        LiftCallbacks(runnable=hir_generic.supported, calls_python=hir_generic.runs_a_call),
    )
    helpers = SymbolTable(_rt.get_helper_addrs())

    def _count_sr_close() -> tuple[int, int]:
        lo = Lowerer(
            LowerTarget(graph=g, code=co, helpers=helpers, name='test_made'),
            LowerOptions(direct_entries=False, use_deps=False, arch='amd64'),
        )
        ir = lo.lower()
        try:
            assert not lo._frames.call_out_made  # noqa: SLF001
            return sum(isinstance(i, SrClose) for b in ir.blocks for i in b.insts), len(ir.blocks)
        finally:
            ir.dispose()

    try:
        base_closes, base_blocks = _count_sr_close()
        p_call = p_gen = p_for = 0
        for blk in g.blocks:
            for op in blk.ops:
                if isinstance(op, Call) and op.state is not None and len(op.state.stack) > len(op.args) + 2:
                    e0 = op.state.stack[0]
                    op.state = FrameState(
                        op.state.instr,
                        (StackEntry(e0.value, False, None, True), *op.state.stack[1:]),
                        op.state.pending,
                        op.state.live,
                        op.state.drops,
                        op.state.callee,
                    )
                    p_call += 1
                elif (
                    isinstance(op, Generic)
                    and op.state is not None
                    and hir_generic.generic_preserved_limit(op.instr, len(op.state.stack)) > 0
                ):
                    e0 = op.state.stack[0]
                    op.state = FrameState(
                        op.state.instr,
                        (StackEntry(e0.value, False, None, True), *op.state.stack[1:]),
                        op.state.pending,
                        op.state.live,
                        op.state.drops,
                        op.state.callee,
                    )
                    p_gen += 1
            if isinstance(blk.term, ForIter) and len(blk.term.state.stack) > 2:
                e0 = blk.term.state.stack[0]
                blk.term.state = FrameState(
                    blk.term.state.instr,
                    (StackEntry(e0.value, False, None, True), *blk.term.state.stack[1:]),
                    blk.term.state.pending,
                    blk.term.state.live,
                    blk.term.state.drops,
                    blk.term.state.callee,
                )
                p_for += 1

        assert p_call >= 1 and p_gen >= 1 and p_for >= 1
        after_closes, after_blocks = _count_sr_close()
        assert after_closes - base_closes == p_call + p_gen + 2 * p_for
        assert after_blocks - base_blocks == 2 * p_for
    finally:
        g.dispose()


def test_refcounts_and_escape_scale_linearly_on_repeated_tuple_unpacking() -> None:
    """
    Guard against O(N^2)/O(N^3) regressions in `OptimizeRefcounts` and `EscapeAnalysis` on long straight-line
    blocks with repeated tuple construction/unpacking (`Dup` chains, `TupleItem`, `StoreLocal`, `local_dead_at`).
    Uses deterministic `cProfile` call-count ratios (zero wall-clock dependence, immune to load/QEMU/sanitizers).
    """

    def make_fn(kind: str, n: int):
        if kind == 'arith':
            body = [f'    a = a + b + {i}' for i in range(n)] + ['    return a']
        elif kind == 'arith_fresh':
            body = ['    x0 = a + b'] + [f'    x{i} = x{i - 1} + {i}' for i in range(1, n)] + [f'    return x{n - 1}']
        elif kind == 'tuple_same':
            body = ['    t = (a, b)\n    a, b = t' for _ in range(n)] + ['    return a, b']
        elif kind == 'tuple_direct':
            body = ['    t = (a, b)\n    x, y = t\n    a, b = y, x' for _ in range(n)] + ['    return a, b']
        else:
            body = [f'    t{i} = (a, b)\n    a, b = t{i}' for i in range(n)] + ['    return a, b']
        src = 'def f(a, b):\n' + '\n'.join(body)
        ns: dict = {'__builtins__': builtins}
        exec(compile(src, f'<hir-scale-{kind}-{n}>', 'exec'), ns)  # noqa: S102
        return ns['f']

    def measure_calls(kind: str, n: int) -> tuple[int, int, int]:
        fn = make_fn(kind, n)
        g = build_graph(fn.__code__, Inputs(), passes=())
        try:
            verify(g)
            ref1_pr = cProfile.Profile()
            ref2_pr = cProfile.Profile()
            esc_pr = cProfile.Profile()
            for p in default_passes():
                if isinstance(p, OptimizeRefcounts):
                    pr = ref2_pr if p._borrow_tuples else ref1_pr  # noqa: SLF001
                    pr.enable()
                    changed = p.run(g)
                    pr.disable()
                elif p.name == 'escape-analysis':
                    esc_pr.enable()
                    changed = p.run(g)
                    esc_pr.disable()
                else:
                    changed = p.run(g)
                if changed:
                    verify(g)
            return (
                sum(e.callcount for e in ref1_pr.getstats()),
                sum(e.callcount for e in ref2_pr.getstats()),
                sum(e.callcount for e in esc_pr.getstats()),
            )
        finally:
            g.dispose()

    # Warm one-shot matcher/fusion caches before comparing N=25 vs N=100 (4x size, within PEA's single-round cap).
    measure_calls('tuple_same', 4)

    for kind in ('arith', 'arith_fresh', 'tuple_same', 'tuple_direct', 'tuple_fresh'):
        c_small = measure_calls(kind, 25)
        c_large = measure_calls(kind, 100)
        for stage, small_n, large_n in zip(('ref#1', 'ref#2', 'escape'), c_small, c_large):
            ratio = large_n / max(small_n, 1)
            # True O(N) gives ~4.0x; O(N log N) gives ~4.5-5.5x; O(N^2) blows past ~14-16x.
            assert ratio < 7.0, (
                f'{kind} {stage} scaled superlinearly: n=25 calls={small_n}, n=100 calls={large_n}, ratio={ratio:.2f}x'
            )

    # Verify runtime & refcount parity on the tuple-unpacking shapes (`--hir-refs 8` checks every exit).
    class Box:
        def __init__(self, v: int) -> None:
            self.v = v

        def __eq__(self, other: object) -> bool:
            return isinstance(other, Box) and self.v == other.v

        def __hash__(self) -> int:
            return hash(self.v)

    for kind in ('tuple_same', 'tuple_direct', 'tuple_fresh'):
        fn = make_fn(kind, 4)
        check(fn, [lambda: (Box(1), Box(2)), (10, 20)], [('a', 'b'), (None, [1, 2])])


def test_bytecode_liveness_matches_per_offset_reference() -> None:
    def tricky(a, b, c):
        x = a + 1
        try:
            y = b + x
            a, b = b, a
            if c:
                del y
                return locals()
            for i in range(c):
                x = x + i
                a = a + x
        except ValueError:
            return a + c
        finally:
            b = b + 1
        return a + b

    def gen_tricky(n):
        x = n
        y = x + 1
        yield y
        x = x + 2
        return x

    def tuple_chain(a, b):
        t0 = (a, b)
        a, b = t0
        t1 = (a, b)
        a, b = t1
        a, b = b, a
        return a, b

    for fn in (tricky, gen_tricky, tuple_chain):
        dec = decode(fn.__code__)
        lv = BytecodeLiveness(dec)
        by_label = {b.label: b for b in dec.blocks}
        offset_map: dict[int, tuple[str, int]] = {}
        for b in dec.blocks:
            for idx_i, ins in enumerate(b.instrs):
                offset_map.setdefault(ins.offset, (b.label, idx_i))
                if ins.resume_offset != ins.offset:
                    offset_map.setdefault(ins.resume_offset, (b.label, idx_i))
        for li in range(fn.__code__.co_nlocals):
            cache: dict[int, bool] = {}
            for off in offset_map:
                ref = local_dead_at_offset(dec, li, off, by_label=by_label, offset_map=offset_map, cache=cache)
                assert lv.is_dead_at_offset(li, off) == ref, (fn.__name__, li, off)


def test_release_float_freelist_hint_for_overwritten_containers_and_finalizers() -> None:
    """
    `StoreListInt` / `SwapLocal` / `StoreField` writing `float` values hint `val_type=float` to
    `emit_close_if_nofin` while remaining 100% sound when overwriting non-float or `__del__` objects.
    """

    from ..lowering import releases as _releases  # noqa: PLC0415

    finalized: list[int] = []

    class WithDel:
        def __init__(self, tag: int) -> None:
            self.tag = tag

        def __del__(self) -> None:
            finalized.append(self.tag)

    def update_floats(xs: list[ta.Any], dt: float, n: int) -> float:
        acc = 0.0
        for i in range(n):
            v = xs[0]
            if isinstance(v, float):
                xs[0] = v + dt * (i + 1)
                acc += xs[0]
            else:
                xs[0] = dt + i
                acc += dt
        return acc

    seen_types: list[type | None] = []
    orig_emit = _releases.emit_close_if_nofin

    def spy_emit(
            mir: ta.Any,
            assets: ta.Any,
            ref: ta.Any,
            slow: str,
            cont: str,
            *,
            val_type: type | None = None,
    ) -> None:
        if mir.code is update_floats.__code__:
            seen_types.append(val_type)
        orig_emit(mir, assets, ref, slow, cont, val_type=val_type)

    _releases.emit_close_if_nofin = spy_emit
    try:
        with hir_session():
            drive(update_floats, [([1.5], 0.25, 8), ([2.0], 0.5, 6)])
            assert float in seen_types, seen_types
            xs_f: list[ta.Any] = [1.0]
            assert update_floats(xs_f, 0.5, 4) == pytest.approx(1.5 + 2.5 + 4.0 + 6.0)
            assert xs_f[0] == pytest.approx(6.0)

            # Overwriting an int, a str, and an object with a `__del__` finalizer must remain exact.
            xs_i: list[ta.Any] = [42]
            assert update_floats(xs_i, 0.5, 2) == pytest.approx(0.5 + 1.5)
            xs_s: list[ta.Any] = ['hello']
            assert update_floats(xs_s, 0.25, 2) == pytest.approx(0.25 + 0.75)

            finalized.clear()
            xs_d: list[ta.Any] = [WithDel(77)]
            assert update_floats(xs_d, 0.5, 2) == pytest.approx(0.5 + 1.5)
            gc.collect()
            assert finalized == [77], finalized
    finally:
        _releases.emit_close_if_nofin = orig_emit

    check(
        update_floats,
        [lambda: ([1.5], 0.25, 6), lambda: ([2.0], 0.5, 4)],
        [lambda: ([123], 0.5, 3), lambda: (['abc'], 0.25, 3), lambda: ([None], 0.5, 2)],
    )


def test_close_unique_if_nofin_soundness_and_frame_visibility() -> None:
    """
    Soundness and frame-visibility tests for expanded `ll_close_sr_if_nofin` / `ll_close_unique_if_nofin`:
    - Uniquely owned containers, iterators, exhausted generators, slices, bound methods, `re.Match`, and pure-Python
      slotted / inline-dict instances without finalizers or weakrefs release without leaking.
    - Adversarial aliasing (`(x, x)`, `[x, x]`, `{'a': x, 'b': x}`, `{x}`, `S(x, x)`, `D(x, x)`), weakref callbacks
      on `set`/method/exhausted generator/instances, live suspended generators with `finally`, custom `str` subclasses
      with `__del__`, and classes with `__del__` MUST still flush the caller's frame before running Python callbacks.
    """

    import re  # noqa: PLC0415
    import weakref  # noqa: PLC0415

    observed_locals: list[int] = []

    class _Spy:
        def __init__(self, tag: int) -> None:
            self.tag = tag

        def __del__(self) -> None:
            f = sys._getframe(1)
            observed_locals.append(int(f.f_locals.get('acc', -999)))

        def meth(self) -> int:
            return self.tag

    class _MyStr(str):
        __slots__ = ()

        def __del__(self) -> None:
            f = sys._getframe(1)
            observed_locals.append(int(f.f_locals.get('acc', -999)))

    class _Slotted:
        __slots__ = ('a', 'b')

        def __init__(self, a: ta.Any, b: ta.Any) -> None:
            self.a = a
            self.b = b

    class _SlottedWeak:
        __slots__ = ('__weakref__', 'a')

        def __init__(self, a: ta.Any) -> None:
            self.a = a

    class _InlineDict:
        def __init__(self, a: ta.Any, b: ta.Any) -> None:
            self.a = a
            self.b = b

        def ping(self) -> int:
            return 1

    class _SlotBaseDictSub(_Slotted):
        def __init__(self, a: ta.Any, b: ta.Any, c: ta.Any) -> None:
            super().__init__(a, b)
            self.c = c

    pat = re.compile('a+')

    def _done_gen(n: int):
        yield n

    def _live_gen(n: int):
        try:
            yield n
        finally:
            f = sys._getframe(1)
            observed_locals.append(int(f.f_locals.get('acc', -999)))

    def drop_box(box: list[ta.Any], n: int) -> int:
        acc = 0
        for i in range(n):
            acc += i + 1
            box[0] = None
        return acc

    def exercise_safe(n: int) -> int:
        acc = 0
        for i in range(n):
            t = (i, i + 1, 'ok')
            lst = [i, i + 2]
            d = {'k': i, 'm': 'v'}
            s = {i, i + 1}
            sl = slice(i, i + 2, 1)
            inst1 = _Slotted(i, 'x')
            inst2 = _InlineDict(i, float(i))
            inst3 = _SlotBaseDictSub(i, 'y', i + 3)
            m = pat.match('aaa')
            g = _done_gen(i)
            acc += next(g)
            for _ in g:
                pass
            for x in t:
                if isinstance(x, int):
                    acc += x
            for x in lst:
                acc += x
            for k, v in d.items():
                if isinstance(v, int):
                    acc += len(k) + v
            for v in d.values():
                if isinstance(v, int):
                    acc += v
            for ch in 'ab':
                acc += len(ch)
            acc += len(s) + (sl.stop - sl.start) + inst1.a + inst2.a + inst3.c + (1 if m is not None else 0)
            bm = inst2.ping
            acc += 1 if bm is not None else 0
            del t, lst, d, s, sl, inst1, inst2, inst3, m, g, bm
        return acc

    with hir_session():
        drive(exercise_safe, [(5,), (6,)])
        expected = exercise_safe.__wrapped__(10) if hasattr(exercise_safe, '__wrapped__') else None
        _ = expected
        r1 = exercise_safe(10)

        def run_safe_batch() -> None:
            for _ in range(40):
                assert exercise_safe(6) > 0

        n_leaked, sample = _count_leaked((_Slotted, _InlineDict, _SlotBaseDictSub), run_safe_batch)
        assert n_leaked == 0, f'leaked safe instances: {n_leaked} {sample}'
        assert r1 > 0

        drive(drop_box, [([None], 3), ([(1, 2)], 3)])
        wr_refs: list[ta.Any] = []

        def wr_cb(_ref: ta.Any) -> None:
            f = sys._getframe(1)
            observed_locals.append(int(f.f_locals.get('acc', -999)))

        # 1. Aliased finalizers in tuple, list, dict (unicode + general), set, slice, slotted, inline-dict, method.
        def mk_cases() -> list[tuple[str, ta.Callable[[], ta.Any]]]:
            def _aliased_tuple() -> ta.Any:
                x = _Spy(1)
                return (x, x)

            def _aliased_list() -> ta.Any:
                x = _Spy(2)
                return [x, x]

            def _aliased_dict_u() -> ta.Any:
                x = _Spy(3)
                return {'a': x, 'b': x}

            def _aliased_dict_g() -> ta.Any:
                x = _Spy(4)
                return {1: x, 2: x}

            def _set_fin() -> ta.Any:
                return {_Spy(5)}

            def _slice_fin() -> ta.Any:
                x = _Spy(6)
                return slice(x, x, x)

            def _method_fin() -> ta.Any:
                return _Spy(7).meth

            def _slotted_aliased() -> ta.Any:
                x = _Spy(8)
                return _Slotted(x, x)

            def _inline_aliased() -> ta.Any:
                x = _Spy(9)
                return _InlineDict(x, x)

            def _slotbase_aliased() -> ta.Any:
                x = _Spy(10)
                return _SlotBaseDictSub(x, x, x)

            def _live_generator() -> ta.Any:
                g = _live_gen(11)
                next(g)
                return g

            def _str_sub_iter() -> ta.Any:
                return iter(_MyStr('abc'))

            def _match_str_sub() -> ta.Any:
                return pat.match(_MyStr('aaa'))

            def _set_weakref() -> ta.Any:
                s = {1, 2}
                wr_refs.append(weakref.ref(s, wr_cb))
                return s

            def _method_weakref() -> ta.Any:
                inst = _InlineDict(1, 2)
                bm = inst.ping
                wr_refs.append(weakref.ref(bm, wr_cb))
                return bm

            def _gen_weakref() -> ta.Any:
                g = _done_gen(12)
                for _ in g:
                    pass
                wr_refs.append(weakref.ref(g, wr_cb))
                return g

            def _inst_weakref() -> ta.Any:
                inst = _InlineDict(1, 2)
                wr_refs.append(weakref.ref(inst, wr_cb))
                return inst

            def _slot_weakref() -> ta.Any:
                inst = _SlottedWeak(1)
                wr_refs.append(weakref.ref(inst, wr_cb))
                return inst

            return [
                ('aliased_tuple', _aliased_tuple),
                ('aliased_list', _aliased_list),
                ('aliased_dict_u', _aliased_dict_u),
                ('aliased_dict_g', _aliased_dict_g),
                ('set_fin', _set_fin),
                ('slice_fin', _slice_fin),
                ('method_fin', _method_fin),
                ('slotted_aliased', _slotted_aliased),
                ('inline_aliased', _inline_aliased),
                ('slotbase_aliased', _slotbase_aliased),
                ('live_generator', _live_generator),
                ('str_sub_iter', _str_sub_iter),
                ('match_str_sub', _match_str_sub),
                ('set_weakref', _set_weakref),
                ('method_weakref', _method_weakref),
                ('gen_weakref', _gen_weakref),
                ('inst_weakref', _inst_weakref),
                ('slot_weakref', _slot_weakref),
            ]

        for label, mk in mk_cases():
            observed_locals.clear()
            box = [mk()]
            res = drop_box(box, 1)
            assert res == 1
            assert observed_locals == [1], f'{label}: frame local acc not visible on release: {observed_locals}'
            wr_refs.clear()


def test_borrowed_tuple_item_not_chained_across_parent_release() -> None:
    """
    Regression (`HIR-B4`): `classify_src` must not classify a `borrowed=True` tuple item as owned `'ssa'`.
    Otherwise a chained `Item(tuple)` on a borrowed `Item(tuple)` is also marked `borrowed=True` and survives
    `SwapLocal` + `Release` of the parent tuple, leaving a dangling reference.
    """

    class Marker:
        def __init__(self, v: int) -> None:
            self.v = v

    def chained_walrus_drop(t: ta.Any, cb: ta.Callable[[], ta.Any]) -> bool:
        return t[0][1] is (cb(), (t := None))[1]

    def chained_walrus_attr(t: ta.Any) -> int:
        return (t[0][1], (t := None))[0].v

    def _noop() -> None:
        return None

    with hir_session(threshold=2):
        drive(chained_walrus_drop, [(((1, Marker(7)),), _noop)])
        g_drop = graph_of(chained_walrus_drop)
        borrowed_items = [ln for ln in g_drop.splitlines() if 'Item tuple borrowed' in ln]
        # Outer `t[0]` may be borrowed (only live until inner `t[0][1]`), but inner `t[0][1]` MUST be owned!
        assert len(borrowed_items) <= 1, g_drop

        for i in range(10):
            fresh = ((1, Marker(i)),)
            assert chained_walrus_drop(fresh, gc.collect) is False

        drive(chained_walrus_attr, [(((1, Marker(10)),),), (((2, Marker(20)),),)])
        for i in range(50, 60):
            assert chained_walrus_attr(((1, Marker(i)),)) == i

    check(
        chained_walrus_drop,
        [lambda: (((1, Marker(1)),), _noop)],
        [lambda: (((1, Marker(2)),), gc.collect), lambda: (((1, None),), gc.collect)],
    )
    check(chained_walrus_attr, [lambda: (((1, Marker(3)),),)], [lambda: (((1, Marker(99)),),)])


def test_s4_close_unique_if_nofin_extensions_and_aliasing_soundness() -> None:
    """
    S4 soundness and leak coverage for `ll_close_sr_if_nofin` / `ll_close_unique_if_nofin` /
    `ll_close_subtype_if_nofin` / `ll_close_extra_if_nofin`:
    - Safe fast release without leaks for deferred-RC objects, no-callback `weakref.ref`, `callable_iterator`,
      `enumerate`, `reversed`, `list_reverseiterator`, `builtin_function_or_method`, `itertools.accumulate`,
      `itertools.chain`, `collections._deque_iterator`, `namedtuple`, `list` subclasses (inline-dict + slotted),
      split-table & materialized `managed_dict != NULL`, and exact non-leaf multiplicity up to 64 elements.
    - Adversarial frame-visibility checks proving callbacks/finalizers STILL see flushed caller locals for:
      callback `weakref.ref`, aliased duplicates at len=2 and len=40, `enumerate` aliasing `en_result` with unique
      list, `callable_iterator`/`accumulate`/`chain`/`reversed`/`_deque_iterator` holding `_Spy`, `namedtuple` and
      `ListSub` aliasing between elements and attrs, split/combined `managed_dict` with `_Spy` or escaped `__dict__`,
      and `builtin_function_or_method` with weakref callback.
    """

    import collections  # noqa: PLC0415
    import itertools  # noqa: PLC0415

    observed_locals: list[int] = []

    class _Spy:
        def __init__(self, tag: int) -> None:
            self.tag = tag

        def __call__(self, *_a: ta.Any) -> int:
            return self.tag

        def __del__(self) -> None:
            f = sys._getframe(1)
            observed_locals.append(int(f.f_locals.get('acc', -999)))

        def meth(self) -> int:
            return self.tag

    class _Item:
        __slots__ = ('v',)

        def __init__(self, v: int) -> None:
            self.v = v

    class _ListSub(list):
        def __init__(self, xs: list[ta.Any], tag: ta.Any) -> None:
            super().__init__(xs)
            self.tag = tag

    class _ListSubSlots(list):
        __slots__ = ('tag',)

        def __init__(self, xs: list[ta.Any], tag: ta.Any) -> None:
            super().__init__(xs)
            self.tag = tag

    class _MDictObj:
        def __init__(self, a: ta.Any, b: ta.Any) -> None:
            self.a = a
            self.b = b

    _Pair = collections.namedtuple('_Pair', ('x', 'y'))  # noqa: PYI024

    class _StepMaker:
        def __init__(self, lim: int) -> None:
            self.i = 0
            self.lim = lim

        def nxt(self) -> int:
            if self.i >= self.lim:
                return -1
            self.i += 1
            return self.i

    def drop_box(box: list[ta.Any], n: int) -> int:
        acc = 0
        for i in range(n):
            acc += i + 1
            box[0] = None
        return acc

    def exercise_s4_safe(n: int, keep_items: list[_Item], dq: collections.deque[int]) -> int:
        acc = 0
        for i in range(n):
            # Exhausted & unexhausted callable_iterator (bound method + builtin method)
            sm = _StepMaker(2)
            ci_ex = iter(sm.nxt, -1)
            for v in ci_ex:
                acc += v
            ci_mid = iter(sm.nxt, -1)
            del ci_ex, ci_mid, sm

            # enumerate (small + big start + unique list_iterator + unique 2-tuple)
            en = enumerate([i, i + 1, keep_items[0]], 1 << 70)
            k_en, _ = next(en)
            acc += k_en & 3
            del en

            # reversed (tuple + list_reverseiterator)
            rt = reversed((keep_items[0], keep_items[1]))
            rl: ta.Iterator[ta.Any] = reversed([keep_items[0], i])
            acc += next(rt).v + int(next(rl))
            del rt, rl

            # itertools.accumulate + itertools.chain + _deque_iterator + PyCFunction
            ac = itertools.accumulate([1, 2, 3])
            acc += next(ac) + next(ac)
            ch = itertools.chain([keep_items[0]], (keep_items[1],))
            acc += next(ch).v
            di = iter(dq)
            acc += next(di)
            cf = keep_items.append
            acc += 1 if cf is not None else 0
            del ac, ch, di, cf

            # No-callback weakref.ref (direct + in container)
            holder = _MDictObj(i, 'ok')
            wr = weakref.ref(holder)
            wr_list = [weakref.ref(holder)]
            acc += 1 if wr() is holder and len(wr_list) == 1 else 0
            del wr, wr_list

            # namedtuple + list subclasses + split-table & combined managed_dict != NULL
            nt = _Pair(keep_items[0], i)
            ls = _ListSub([keep_items[0], keep_items[1]], 'tag')
            lss = _ListSubSlots([keep_items[2]], keep_items[3])
            _ = holder.__dict__
            holder_comb = _MDictObj(keep_items[0], 'comb')
            comb_d: dict[ta.Any, ta.Any] = holder_comb.__dict__
            comb_d[99] = keep_items[1]
            acc += nt.x.v + len(ls) + len(lss) + holder.a + holder_comb.a.v
            del nt, ls, lss, holder, holder_comb, comb_d

            # 40 distinct non-leaf elements each with refcnt == 2 (exceeds old min_loc=40 check!)
            big_list = list(keep_items)
            big_tup = tuple(keep_items)
            acc += len(big_list) + len(big_tup)
            del big_list, big_tup
        return acc

    keep_items = [_Item(i) for i in range(40)]
    dq = collections.deque([5, 6, 7])

    with hir_session():
        drive(exercise_s4_safe, [(3, keep_items, dq), (4, keep_items, dq)])

        def run_safe_batch() -> None:
            for _ in range(30):
                assert exercise_s4_safe(3, keep_items, dq) > 0

        n_leaked, sample = _count_leaked((_Pair, _ListSub, _ListSubSlots, _MDictObj, _StepMaker), run_safe_batch)
        assert n_leaked == 0, f'S4 safe batch leaked: {n_leaked} {sample}'

        drive(drop_box, [([None], 3), ([(1, 2)], 3)])
        wr_refs: list[ta.Any] = []
        keep_ref_targets: list[ta.Any] = []

        def wr_cb(_ref: ta.Any) -> None:
            f = sys._getframe(1)
            observed_locals.append(int(f.f_locals.get('acc', -999)))

        def mk_cases() -> list[tuple[str, ta.Callable[[], ta.Any]]]:
            def _wr_with_spy_cb() -> ta.Any:
                t = _MDictObj(1, 2)
                keep_ref_targets.append(t)
                return weakref.ref(t, _Spy(1))

            def _big_list_aliased_40() -> ta.Any:
                x = _Spy(2)
                xs: list[ta.Any] = list(keep_items[:38])
                xs.extend((x, x))
                return xs

            def _big_tuple_aliased_40() -> ta.Any:
                x = _Spy(3)
                return (*keep_items[:38], x, x)

            def _calliter_spy_method() -> ta.Any:
                return iter(_Spy(4).meth, -1)

            def _calliter_aliased() -> ta.Any:
                x = _Spy(5)
                return iter(x, x)

            def _enum_aliased_result_and_list() -> ta.Any:
                en = enumerate([_Spy(6)])
                next(en)
                return en

            def _reversed_tuple_spy() -> ta.Any:
                return reversed((_Spy(7),))

            def _reversed_list_spy() -> ta.Any:
                return reversed([_Spy(8)])

            def _accumulate_aliased_total_and_list() -> ta.Any:
                ac = itertools.accumulate([_Spy(9)])
                next(ac)
                return ac

            def _accumulate_spy_initial() -> ta.Any:
                return itertools.accumulate([1], initial=_Spy(10))

            def _chain_spy_in_active() -> ta.Any:
                ch = itertools.chain([_Spy(11)], [1])
                next(ch)
                return ch

            def _deque_iter_unique_spy() -> ta.Any:
                return iter(collections.deque([_Spy(12)]))

            def _namedtuple_aliased() -> ta.Any:
                x = _Spy(13)
                return _Pair(x, x)

            def _listsub_aliased_elem_and_attr() -> ta.Any:
                x = _Spy(14)
                return _ListSub([x], x)

            def _listsub_slots_aliased() -> ta.Any:
                x = _Spy(15)
                return _ListSubSlots([x], x)

            def _split_mdict_spy() -> ta.Any:
                o = _MDictObj(_Spy(16), 1)
                _ = o.__dict__
                return o

            def _combined_mdict_spy() -> ta.Any:
                o = _MDictObj(1, 2)
                od: dict[ta.Any, ta.Any] = o.__dict__
                od[99] = _Spy(17)
                return o

            def _cfunc_weakref_cb() -> ta.Any:
                xs_c: list[int] = []
                cf = xs_c.append
                wr_refs.append(weakref.ref(cf, wr_cb))
                return cf

            return [
                ('wr_with_spy_cb', _wr_with_spy_cb),
                ('big_list_aliased_40', _big_list_aliased_40),
                ('big_tuple_aliased_40', _big_tuple_aliased_40),
                ('calliter_spy_method', _calliter_spy_method),
                ('calliter_aliased', _calliter_aliased),
                ('enum_aliased_result_and_list', _enum_aliased_result_and_list),
                ('reversed_tuple_spy', _reversed_tuple_spy),
                ('reversed_list_spy', _reversed_list_spy),
                ('accumulate_aliased_total_and_list', _accumulate_aliased_total_and_list),
                ('accumulate_spy_initial', _accumulate_spy_initial),
                ('chain_spy_in_active', _chain_spy_in_active),
                ('deque_iter_unique_spy', _deque_iter_unique_spy),
                ('namedtuple_aliased', _namedtuple_aliased),
                ('listsub_aliased_elem_and_attr', _listsub_aliased_elem_and_attr),
                ('listsub_slots_aliased', _listsub_slots_aliased),
                ('split_mdict_spy', _split_mdict_spy),
                ('combined_mdict_spy', _combined_mdict_spy),
                ('cfunc_weakref_cb', _cfunc_weakref_cb),
            ]

        for label, mk in mk_cases():
            observed_locals.clear()
            box = [mk()]
            res = drop_box(box, 1)
            assert res == 1
            assert observed_locals == [1], f'{label}: frame local acc not visible on release: {observed_locals}'
            wr_refs.clear()
            keep_ref_targets.clear()


def test_m6_gc_untracking_freelists_and_fast_dealloc() -> None:
    """
    M6 soundness, GC-tracking, freelist, and multi-threaded stress coverage:
    - Acyclic tuples (1/2/3/4+, nested acyclic tuples, `tuple(list/gen/map/filter)`, slices, concat, splice) are
      untracked by GC (`not gc.is_tracked(t)`), while tuples containing mutable/GC-tracked objects stay tracked
      and participate in cyclic GC collection.
    - Per-thread freelist fast paths for tuples, empty lists, empty dicts, empty-list recycle, direct `_Py_Dealloc`,
      direct `func_version` init in `ll_make_function`, and `rt_close_shared_quiet` on GC-merged `ob_tid == 0`
      objects preserve exact values, refcounts, and multi-threaded safety.
    """

    import threading  # noqa: PLC0415

    from ...testing import wait_jit_idle  # noqa: PLC0415

    class _CycleBox:
        def __init__(self, tag: int) -> None:
            self.tag = tag
            self.ref: ta.Any = None

    def build_acyclic_tuples(a: int, b: str, c: float, xs: list[int]) -> tuple[ta.Any, ...]:
        t1 = (a,)
        t2 = (a, b)
        t3 = (a, b, c)
        t4 = (a, b, c, True)
        tn = ((a, b), (c, 'z'))
        tl = tuple(xs)
        tg = tuple(i + 1 for i in xs)
        tg_big = tuple(i + 1 for i in range(20))
        tm = tuple(map(str, xs))
        tf = tuple(filter(None, xs))
        ts = t4[1:3]
        tc = t1 + t2
        tp = (*t1, *t2, a)
        return (t1, t2, t3, t4, tn, tl, tg, tg_big, tm, tf, ts, tc, tp)

    def build_tracked_tuples(x: int) -> tuple[ta.Any, ...]:
        lst = [x]
        d = {'k': x}
        t_list = (lst,)
        t_dict = (d, x)
        t_nested = ((lst,), x)
        t_slice = (lst, x, 2)[0:2]
        t_left = (x,)
        t_concat = t_left + t_list
        src_list: list[ta.Any] = [lst, x]
        t_from_list = tuple(src_list)
        return (t_list, t_dict, t_nested, t_slice, t_concat, t_from_list)

    def make_tuple_cycle(tag: int) -> weakref.ref[_CycleBox]:
        box = _CycleBox(tag)
        tup = ((box,), tag)
        box.ref = tup
        return weakref.ref(box)

    def churn_freelists_and_closures(n: int, shared_objs: tuple[ta.Any, ...]) -> int:
        acc = 0
        for i in range(n):
            e_list: list[int] = []
            e_dict: dict[str, int] = {}
            t1 = (i,)
            t2 = (i, i + 1)
            t3 = (i, i + 1, i + 2)
            t4 = (i, i + 1, i + 2, i + 3)

            def adder(k: int, _i: int = i) -> int:
                return _i + k

            acc += len(e_list) + len(e_dict) + t1[0] + t2[1] + t3[2] + t4[3] + adder(1)
            # Exercise decref on GC-merged (`ob_tid == 0`) / shared objects from `shared_objs`.
            s0 = shared_objs[i & 3]
            s1 = shared_objs[(i + 1) & 3]
            acc += (1 if s0 is not None else 0) + (1 if s1 is not None else 0)
            del e_list, e_dict, t1, t2, t3, t4, adder, s0, s1
        return acc

    # Create objects and run `gc.collect()` so CPython 3.15t merges their refcounts (`ob_tid == 0`).
    shared_objs = (_CycleBox(1), [10, 20], {'a': 1}, (1.25, 'shared'))
    gc.collect()

    with hir_session():
        drive(build_acyclic_tuples, [(1, 'x', 2.5, [0, 1, 2]), (2, 'y', 3.5, [1, 2, 3])])
        drive(build_tracked_tuples, [(1,), (2,)])
        drive(make_tuple_cycle, [(1,), (2,)])
        drive(churn_freelists_and_closures, [(8, shared_objs), (10, shared_objs)])
        assert wait_jit_idle()

        acyclic = build_acyclic_tuples(7, 'hi', 1.5, [0, 2, 3])
        assert not gc.is_tracked(acyclic), 'outer tuple of untracked acyclic tuples should be untracked'
        for idx, t in enumerate(acyclic):
            assert isinstance(t, tuple), idx
            assert not gc.is_tracked(t), f'acyclic tuple #{idx} unexpectedly GC-tracked: {t!r}'

        tracked = build_tracked_tuples(9)
        assert gc.is_tracked(tracked)
        for idx, t in enumerate(tracked):
            assert isinstance(t, tuple), idx
            assert gc.is_tracked(t), f'tracked tuple #{idx} lost GC tracking: {t!r}'

        # Cycles through tuples must still be collected cleanly.
        wrs = [make_tuple_cycle(i) for i in range(25)]
        gc.collect()
        assert all(w() is None for w in wrs), 'tuple cycle leaked past gc.collect()'

        # Zero leaks under freelist + closure + shared-decref churn.
        for _ in range(20):
            churn_freelists_and_closures(8, shared_objs)
        assert wait_jit_idle()

        def run_churn() -> None:
            for _ in range(80):
                assert churn_freelists_and_closures(8, shared_objs) > 0

        n_leaked, sample = _count_leaked((list, dict, tuple, _CycleBox), run_churn)
        assert n_leaked == 0, f'M6 churn leaked {n_leaked} objects: {sample}'

        # Multi-threaded stress: concurrent freelist churn, tuple untracking, shared-obj decref, and GC.
        errors: list[BaseException] = []
        barrier = threading.Barrier(4)

        def worker(tid_idx: int) -> None:
            try:
                barrier.wait()
                untracked_hits = 0
                for j in range(120):
                    r = churn_freelists_and_closures(10, shared_objs)
                    assert r > 0
                    ac = build_acyclic_tuples(j + tid_idx, 'mt', float(j), [0, 1, j & 7])
                    if j > 0 and not gc.is_tracked(ac):
                        untracked_hits += 1
                    wr = make_tuple_cycle(j)
                    if (j & 31) == 0:
                        gc.collect()
                    del ac, wr
                # Concurrent `gc.collect()` STW can trigger a legitimate `BackEdge(deopt_on_pending=True)` handover
                # to CPython (whose `BUILD_TUPLE` leaves tuples tracked until GC), so require the vast majority of
                # calls to execute on JIT code and return untracked acyclic tuples.
                assert untracked_hits >= 80, f'tid={tid_idx} untracked_hits={untracked_hits}/119'
            except BaseException as exc:  # noqa: BLE001
                errors.append(exc)

        threads = [threading.Thread(target=worker, args=(i,)) for i in range(4)]
        for th in threads:
            th.start()
        for th in threads:
            th.join()
        assert not errors, errors

    check(build_acyclic_tuples, [(1, 'a', 1.5, [0, 1, 2])], [(5, 'b', 2.5, [1, 0, 3])])
    check(build_tracked_tuples, [(1,)], [(42,)])
    check(churn_freelists_and_closures, [(6, shared_objs)], [(12, shared_objs)])


def test_foreign_owner_release_fused_slow_path_and_frame_visibility() -> None:
    """
    Cross-thread ownership coverage for fused `SrCloseFast` + `ll_close_sr_if_nofin` (docs/137 §5.1):
    - Quiet shared decrement (`rt_close_shared_quiet == 0`) for arbitrary foreign-owned objects (scalars, containers,
      deferred refs, weakrefs, and objects with `__del__`) without running destructors or leaking.
    - Non-quiet shared outcomes (`rt_close_shared_quiet == 1`: `shared == 0`, `_Py_REF_MAYBE_WEAKREF`, and last-ref
      GC-merged `new_shared == _Py_REF_MERGED`) preserving frame visibility (`sys._getframe(1).f_locals`), weakref
      callbacks, destructor re-entry, and exact refcounts under multi-threaded stress.
    """

    import ctypes  # noqa: PLC0415
    import threading  # noqa: PLC0415

    from ... import _rt  # noqa: PLC0415
    from ...testing import wait_jit_idle  # noqa: PLC0415

    ob_tid_off = _rt.get_object_layout()['ob_tid_offset']

    def _ob_tid(obj: ta.Any) -> int:
        return ctypes.c_uint64.from_address(id(obj) + ob_tid_off).value

    seen_frames: list[dict[str, ta.Any]] = []
    cb_frames: list[dict[str, ta.Any]] = []
    reentry_results: list[int] = []

    def drop_slot(box: list[ta.Any], tag: int) -> int:
        # Hold local `tag_val` across the `Release` of `x` (triggered by overwriting `x = None`) so `__del__` /
        # weakref callbacks can inspect `sys._getframe(1).f_locals`.
        tag_val = tag * 100 + 7
        x = box[0]
        box[0] = None
        x = None  # noqa: F841
        return tag_val

    def drop_two_and_reenter(box: list[ta.Any], tag: int) -> int:
        marker = tag + 1000
        x = box[0]
        box[0] = None
        x = None  # noqa: F841
        return marker

    class _FinProbe:
        def __init__(self, tag: int, *, reenter: bool = False) -> None:
            self.tag = tag
            self.reenter = reenter

        def __del__(self) -> None:
            f = sys._getframe(1)
            seen_frames.append({'tag': self.tag, 'locals': dict(f.f_locals)})
            if self.reenter:
                # Destructor re-entry into the same compiled function on a different non-finalizer object.
                reentry_results.append(drop_two_and_reenter([1234567890123456789012345], self.tag + 1))

    class _WeakTarget:
        def __init__(self, tag: int) -> None:
            self.tag = tag

    def on_wr_dead(_ref: ta.Any) -> None:
        f = sys._getframe(1)
        cb_frames.append(dict(f.f_locals))

    def _deferred_fn(x: int) -> int:
        return x + 1

    def run_in_worker(fn: ta.Callable[[], ta.Any]) -> ta.Any:
        box: list[ta.Any] = []
        err: list[BaseException] = []

        def _target() -> None:
            try:
                box.append(fn())
            except BaseException as exc:  # noqa: BLE001
                err.append(exc)

        t = threading.Thread(target=_target)
        t.start()
        t.join()
        assert not err, err[0]
        return box[0]

    def make_merged_boxes(factory: ta.Callable[[], list[ta.Any]]) -> list[list[ta.Any]]:
        """
        Allocate objects on a short-lived worker, hand a shared ref to this thread, and drop the worker's local ref
        so `_Py_MergeZeroLocalRefcount` deterministically merges `ob_tid == 0` for both GC and non-GC objects.
        """

        handoff: list[ta.Any] = []
        ev_ready = threading.Event()
        ev_taken = threading.Event()
        err: list[BaseException] = []

        def _producer() -> None:
            try:
                handoff.extend(factory())
            except BaseException as exc:  # noqa: BLE001
                err.append(exc)
            finally:
                ev_ready.set()
            ev_taken.wait()
            handoff.clear()

        t = threading.Thread(target=_producer)
        t.start()
        ev_ready.wait()
        boxes = [[o] for o in handoff]
        ev_taken.set()
        t.join()
        assert not err, err[0]
        assert all(_ob_tid(bx[0]) == 0 for bx in boxes)
        return boxes

    with hir_session():
        # Warm both functions to the optimizing tier.
        for i in range(6):
            drive(drop_slot, [([10 ** 30 + i], i), ([float(i) + 0.5], i + 1)])
            drive(drop_two_and_reenter, [([f'warm-{i}'], i)])
        assert wait_jit_idle()

        # 1. Foreign-owner quiet decrement (`rt_close_shared_quiet == 0`): owner thread keeps objects alive while a
        #    worker thread holds extra shared refs and drops one via compiled `drop_slot`.
        owner_fin = _FinProbe(11)
        owner_wr_target = _WeakTarget(12)
        owner_wr_nocb = weakref.ref(owner_wr_target)
        owner_wr_cb = weakref.ref(owner_wr_target, on_wr_dead)
        foreign_objs: list[ta.Any] = [
            10 ** 35 + 1,
            3.1415926535 + 1.0,
            'foreign-str-' + 'x' * 32,
            [1, 2, 3],
            {'k': 9},
            _deferred_fn,
            owner_wr_nocb,
            owner_wr_cb,
            owner_fin,
        ]
        # Pin extra refs so `ob_ref_shared` stays > 1 on the worker (quiet CAS == 0) AND also test dropping the
        # worker's only shared ref (`shared == 0` / `_Py_REF_MAYBE_WEAKREF`, CAS == 1).

        def worker_foreign_alive() -> list[int]:
            out: list[int] = []
            for idx, obj in enumerate(foreign_objs):
                # Extra ref held in `keep` keeps shared count >= 2 -> quiet CAS == 0.
                keep = [obj, obj]
                out.append(drop_slot([obj], idx + 1))
                del keep
                # Single shared ref -> dropping queues/merges without deallocating owner's ref -> CAS == 1.
                out.append(drop_slot([obj], idx + 20))
            return out

        rc_before = [sys.getrefcount(o) for o in foreign_objs]
        res = run_in_worker(worker_foreign_alive)
        assert len(res) == len(foreign_objs) * 2
        assert not seen_frames, f'quiet foreign release prematurely ran __del__: {seen_frames}'
        assert not cb_frames, f'quiet foreign release prematurely ran weakref cb: {cb_frames}'
        gc.collect()
        rc_after = [sys.getrefcount(o) for o in foreign_objs]
        assert rc_after == rc_before, f'refcount drift on foreign-owner quiet release: {rc_before} -> {rc_after}'

        # 2. Merged (`ob_tid == 0`) last-reference release of an object WITH `__del__` (and destructor re-entry)
        #    in a different thread: `rt_close_shared_quiet` must return 1 (`new_shared == _Py_REF_MERGED`), leave the
        #    ref untouched, and `ll_close_sr_if_nofin` must return 1 so the frame-visible slow path runs `__del__`.
        fin_box = make_merged_boxes(lambda: [_FinProbe(42, reenter=True)])[0]
        seen_frames.clear()
        reentry_results.clear()
        ret = run_in_worker(lambda: drop_two_and_reenter(fin_box, 42))
        assert ret == 1042
        assert len(seen_frames) == 1, f'expected exactly one __del__, got {seen_frames}'
        assert seen_frames[0]['tag'] == 42
        assert seen_frames[0]['locals'].get('marker') == 1042, seen_frames[0]
        assert reentry_results == [1043], reentry_results

        # 3. Merged (`ob_tid == 0`) last-reference release of a weakref target WITH callback in a worker thread:
        #    `_Py_REF_MAYBE_WEAKREF` forces slow path with frame visibility.
        wt_box = make_merged_boxes(lambda: [_WeakTarget(77)])[0]
        wt_cb_ref = weakref.ref(wt_box[0], on_wr_dead)
        assert _ob_tid(wt_box[0]) == 0
        cb_frames.clear()
        ret2 = run_in_worker(lambda: drop_slot(wt_box, 77))
        assert ret2 == 7707
        assert wt_cb_ref() is None
        assert len(cb_frames) == 1, f'expected weakref callback to fire once, got {cb_frames}'
        assert cb_frames[0].get('tag_val') == 7707, cb_frames[0]

        # 4. Merged (`ob_tid == 0`) last-reference release of no-finalizer objects (scalars, deferred, weakref no-cb)
        #    in a worker thread: must deallocate cleanly with zero leaks. (Construct dynamically so CPython's
        #    peephole optimizer doesn't constant-fold them into immortal code constants, and use a fresh weakref
        #    target so `weakref.ref` allocates a new weakref instead of reusing `owner_wr_nocb`.)
        nofin_wr_target = _WeakTarget(88)
        nofin_boxes = make_merged_boxes(lambda: [
            int('1' + '0' * 40) + 99,
            float('5.718281828'),
            ''.join(['merged-unicode-', 'y' * 40]),
            b''.join([b'merged-bytes-', b'z' * 40]),
            weakref.ref(nofin_wr_target),
        ])
        ret3 = run_in_worker(lambda: [drop_slot(bx, i) for i, bx in enumerate(nofin_boxes)])
        assert ret3 == [i * 100 + 7 for i in range(len(nofin_boxes))]

        # 5. Multi-threaded cross-owner stress: 4 threads concurrently create and release foreign objects across
        #    all CAS outcomes (with/without `__del__`, weakrefs, GC merges).
        mt_errors: list[BaseException] = []
        mt_deleted = [0]
        mt_lock = threading.Lock()

        class _StressFin:
            def __del__(self) -> None:
                with mt_lock:
                    mt_deleted[0] += 1

        # Create half of the batches on the live main thread (foreign-owner BRC path) and half via `make_merged_boxes`
        # (deterministically merged `ob_tid == 0` path).
        def _make_objs(tid_idx: int) -> list[ta.Any]:
            objs: list[ta.Any] = []
            for j in range(40):
                if j % 4 == 0:
                    objs.append(_StressFin())
                elif j % 4 == 1:
                    objs.append(int('1' + '0' * 32) + tid_idx * 100 + j)
                elif j % 4 == 2:
                    objs.append(float(j) + 0.125 * tid_idx + 0.001)
                else:
                    objs.append([j, f's-{tid_idx}-{j}'])
            return objs

        def _make_merged_for(ti: int) -> list[list[ta.Any]]:
            return make_merged_boxes(lambda: _make_objs(ti))

        queues: list[list[list[ta.Any]]] = [
            [[o] for o in _make_objs(tid_idx)] if tid_idx < 2 else _make_merged_for(tid_idx)
            for tid_idx in range(4)
        ]
        expected_del = 4 * 10
        gc.collect()
        barrier = threading.Barrier(4)

        def stress_worker(idx: int) -> None:
            try:
                barrier.wait()
                for k, bx in enumerate(queues[idx]):
                    assert drop_slot(bx, k) == k * 100 + 7
                    if (k & 7) == 0:
                        assert drop_slot([foreign_objs[k % len(foreign_objs)]], k) == k * 100 + 7
            except BaseException as exc:  # noqa: BLE001
                mt_errors.append(exc)

        threads = [threading.Thread(target=stress_worker, args=(i,)) for i in range(4)]
        for th in threads:
            th.start()
        for th in threads:
            th.join()
        assert not mt_errors, mt_errors
        gc.collect()
        assert mt_deleted[0] == expected_del, f'deleted {mt_deleted[0]} != {expected_del}'

        # Clean up `owner_fin` safely while `seen_frames` isn't asserted on.
        foreign_objs.clear()
        del owner_fin, owner_wr_cb, owner_wr_nocb, owner_wr_target
        gc.collect()


def test_close_unique_if_nofin_coro_func_subtypes_wrapper_token_zip_soundness() -> None:
    """
    Soundness & zero-leak coverage for expanded `ll_close_sr_if_nofin` / `ll_close_unique_if_nofin` /
    `ll_close_subtype_if_nofin` / `ll_close_extra_if_nofin` / `ll_close_func_if_nofin`:
    - Fast quiet release without leaks for finished coroutines, closures (unique tuple of cells + GC-merged
      captures), `method-wrapper`, `dict` subclasses (inline values + managed dict + GC-merged values), `str`
      subclasses directly and inside `list`/`tuple`, `_contextvars.Token`, `zip`, 1-level nested `list`/`tuple`,
      and GC-merged (`ob_tid == 0`) non-dying objects.
    - Adversarial frame-visibility checks proving finalizers/weakrefs STILL see flushed caller locals for:
      nested aliased `(x, [x, x])`, `list` holding `_Spy` after safe tail elements, `dict` subclass holding `_Spy`
      in key/value/attr, `str` subclass with `__del__`, closure capturing `_Spy` / aliased cells / weakref,
      `method-wrapper` on `_Spy`, `Token` holding `_Spy`, `zip` holding `_Spy`, and finished coroutine with
      weakref callback.
    """

    import contextvars  # noqa: PLC0415

    observed_locals: list[int] = []

    class _Spy:
        def __init__(self, tag: int) -> None:
            self.tag = tag

        def __del__(self) -> None:
            f = sys._getframe(1)
            observed_locals.append(int(f.f_locals.get('acc', -999)))

    class _StrSub(str):
        __slots__ = ()

    class _StrSubFin(str):
        __slots__ = ()

        def __del__(self) -> None:
            f = sys._getframe(1)
            observed_locals.append(int(f.f_locals.get('acc', -999)))

    class _DictSub(dict):
        def __init__(self, ctx: ta.Any, data: dict[ta.Any, ta.Any]) -> None:
            super().__init__(data)
            self.ctx = ctx

    class _Box:
        def __init__(self, v: int) -> None:
            self.v = v

        def get(self) -> int:
            return self.v

    cvar: contextvars.ContextVar[ta.Any] = contextvars.ContextVar('_test_close_cvar', default=None)

    async def _done_coro(x: int) -> int:
        return x + 1

    def _run_coro_sync(c: ta.Any) -> int:
        try:
            c.send(None)
        except StopIteration as exc:
            return int(exc.value)
        raise AssertionError('coroutine did not finish')

    def exercise_safe(n: int, shared_box: _Box, shared_dict: dict[str, int]) -> int:
        acc = 0
        for i in range(n):
            c = _done_coro(i)
            acc += _run_coro_sync(c)
            del c

            def _clos(k: int, _d: int = i) -> int:
                return shared_box.v + shared_dict['k'] + k + _d

            acc += _clos(1)
            del _clos

            mw = shared_box.__repr__
            m = shared_box.get
            cf = shared_dict.get
            acc += 1 if (mw is not None and m is not None and cf is not None) else 0
            del mw, m, cf

            ds = _DictSub(shared_box, {'a': shared_box, 'b': i})
            ss = _StrSub(f'v{i}')
            lst = [ss, _StrSub('x'), (i, shared_box), {'m': shared_box}, shared_box]
            tup = ([i, i + 1], _StrSub('t'), shared_box)
            acc += len(ds) + len(ss) + len(lst) + len(tup)
            del ds, ss, lst, tup

            tok = cvar.set(shared_box)
            cvar.reset(tok)
            del tok

            z = zip([i, i + 1], (shared_box, i))
            p0, _ = next(z)
            acc += p0
            del z
        return acc

    def drop_box(box: list[ta.Any], n: int) -> int:
        acc = 0
        for i in range(n):
            acc += i + 1
            box[0] = None
        return acc

    shared_box = _Box(7)
    shared_dict = {'k': 3}
    gc.collect()  # Merge refcounts (`ob_tid == 0`) on `shared_box` and `shared_dict`.

    with hir_session():
        drive(exercise_safe, [(3, shared_box, shared_dict), (4, shared_box, shared_dict)])

        def run_safe_batch() -> None:
            for _ in range(30):
                assert exercise_safe(3, shared_box, shared_dict) > 0

        # Settle all inner helpers (`_done_coro`, `_run_coro_sync`, `_clos`, `_DictSub.__init__`) past tier-2
        # before `_count_leaked` snapshots compile counts.
        from ...testing import wait_jit_idle  # noqa: PLC0415

        for _ in range(4):
            run_safe_batch()
            assert wait_jit_idle()

        n_leaked, sample = _count_leaked((_DictSub, _StrSub, _Box), run_safe_batch)
        assert n_leaked == 0, f'expanded close safe batch leaked: {n_leaked} {sample}'

        drive(drop_box, [([None], 3), ([(1, 2)], 3)])
        wr_refs: list[ta.Any] = []

        def wr_cb(_ref: ta.Any) -> None:
            f = sys._getframe(1)
            observed_locals.append(int(f.f_locals.get('acc', -999)))

        def _mk_cases() -> list[tuple[str, ta.Callable[[], ta.Any]]]:
            def _tuple_aliased_nested() -> ta.Any:
                x = _Spy(1)
                return (x, [x, x])

            def _list_spy_with_safe_tail() -> ta.Any:
                return [_Spy(2), _StrSub('safe'), (1, 2), shared_box]

            def _list_nested_tuple_spy() -> ta.Any:
                return [(_Spy(3),), _StrSub('tail')]

            def _dictsub_val_spy() -> ta.Any:
                return _DictSub(shared_box, {'s': _Spy(4)})

            def _dictsub_attr_spy() -> ta.Any:
                return _DictSub(_Spy(5), {'a': 1})

            def _strsub_fin() -> ta.Any:
                return [_StrSubFin('boom'), _StrSub('ok')]

            def _func_closure_spy() -> ta.Any:
                s = _Spy(6)

                def _f() -> ta.Any:
                    return s

                return _f

            def _func_aliased_cells_spy() -> ta.Any:
                s = _Spy(7)
                t = s

                def _f() -> tuple[ta.Any, ta.Any]:
                    return s, t

                return _f

            def _func_weakref_cb() -> ta.Any:
                def _f() -> int:
                    return 1

                wr_refs.append(weakref.ref(_f, wr_cb))
                return _f

            def _mw_spy() -> ta.Any:
                return _Spy(8).__repr__

            def _token_spy() -> ta.Any:
                t1 = cvar.set(_Spy(9))
                t2 = cvar.set(None)
                cvar.reset(t2)
                cvar.reset(t1)
                return t2

            def _zip_spy() -> ta.Any:
                z = zip([_Spy(10)], [1])
                next(z)
                return z

            def _coro_weakref_cb() -> ta.Any:
                c = _done_coro(1)
                _run_coro_sync(c)
                wr_refs.append(weakref.ref(c, wr_cb))
                return c

            return [
                ('tuple_aliased_nested', _tuple_aliased_nested),
                ('list_spy_with_safe_tail', _list_spy_with_safe_tail),
                ('list_nested_tuple_spy', _list_nested_tuple_spy),
                ('dictsub_val_spy', _dictsub_val_spy),
                ('dictsub_attr_spy', _dictsub_attr_spy),
                ('strsub_fin', _strsub_fin),
                ('func_closure_spy', _func_closure_spy),
                ('func_aliased_cells_spy', _func_aliased_cells_spy),
                ('func_weakref_cb', _func_weakref_cb),
                ('mw_spy', _mw_spy),
                ('token_spy', _token_spy),
                ('zip_spy', _zip_spy),
                ('coro_weakref_cb', _coro_weakref_cb),
            ]

        for label, mk in _mk_cases():
            observed_locals.clear()
            box = [mk()]
            res = drop_box(box, 1)
            assert res == 1
            assert observed_locals == [1], f'{label}: frame local acc not visible on release: {observed_locals}'
            wr_refs.clear()


def test_close_subtype_if_nofin_c_heap_types_and_member_slots() -> None:
    """
    Regression coverage for `ll_close_subtype_if_nofin`: C heap types created via `PyType_FromSpec` /
    `PyType_FromModuleAndSpec` without `Py_tp_dealloc` inherit `subtype_dealloc` with `tp_base == object`, yet their
    payload bytes `[sizeof(PyObject) .. tp_basicsize)` are raw C struct fields rather than `PyObject*` slots (e.g.
    Darwin's `select.kevent`, `_testcapi._test_structmembersType_NewAPI`, `_testcapi.HeapCTypeWithBuffer`,
    `_testcapi.HeapCTypeVectorcall`, `_testcapi.ManagedDictType`, `_random.Random`, and Python subclasses thereof).

    Verifies:
    - Non-GC C heap types and GC C heap types (plus Python subclasses with `__slots__` or managed dicts) release
      cleanly without dereferencing raw C fields or leaking objects.
    - GC `subtype_dealloc` types still walk `_PyHeapType_GET_MEMBERS(cur)` across the `tp_base` chain (including
      custom metaclasses and `_Py_AFTER_ITEMS` tuple subclasses) and bail out so dying `_Spy` slot / managed-dict
      finalizers observe flushed caller frame locals.
    """

    import _random  # noqa: PLC0415
    import select  # noqa: PLC0415

    testcapi: ta.Any = pytest.importorskip('_testcapi')
    kevent_cls: ta.Any = getattr(select, 'kevent', None)

    observed_locals: list[int] = []

    class _Spy:
        def __init__(self, tag: int) -> None:
            self.tag = tag

        def __del__(self) -> None:
            f = sys._getframe(1)
            observed_locals.append(int(f.f_locals.get('acc', -999)))

    class _Safe:
        __slots__ = ('v',)

        def __init__(self, v: int) -> None:
            self.v = v

    class _SubBuf(testcapi.HeapCTypeWithBuffer):
        __slots__ = ('tag',)

        def __init__(self, tag: ta.Any) -> None:
            self.tag = tag

    class _SubBufDict(testcapi.HeapCTypeWithBuffer):
        pass

    class _SubRandom(_random.Random):
        k: ta.Any

    class _SubRandomSlots(_random.Random):
        __slots__ = ('tag',)

        def __init__(self, tag: ta.Any) -> None:
            self.tag = tag

    class _SubManagedDict(testcapi.ManagedDictType):
        __slots__ = ('y',)

        def __init__(self, y: ta.Any) -> None:
            self.y = y

    class _SlotBase:
        __slots__ = ('a', 'b')

        def __init__(self, a: ta.Any, b: ta.Any) -> None:
            self.a = a
            self.b = b

    class _SlotChild(_SlotBase):
        __slots__ = ('c',)

        def __init__(self, a: ta.Any, b: ta.Any, c: ta.Any) -> None:
            super().__init__(a, b)
            self.c = c

    class _Meta(type):
        pass

    class _MetaSlotted(metaclass=_Meta):
        __slots__ = ('a',)

        def __init__(self, a: ta.Any) -> None:
            self.a = a

    class _HeapMetaSlotted(metaclass=testcapi.HeapCTypeMetaclass):
        __slots__ = ('a',)

        def __init__(self, a: ta.Any) -> None:
            self.a = a

    class _TupSlots(tuple):
        __slots__ = ('a',)
        a: ta.Any

        def __new__(cls, items: tuple[ta.Any, ...], a: ta.Any) -> ta.Self:
            self = super().__new__(cls, items)
            self.a = a
            return self

    class _FloatSlots(float):
        __slots__ = ('a',)
        a: ta.Any

        def __new__(cls, val: float, a: ta.Any) -> ta.Self:
            self = super().__new__(cls, val)
            self.a = a
            return self

    def exercise_c_heap_safe(n: int, safe: _Safe) -> int:
        acc = 0
        for i in range(n):
            sm = testcapi._test_structmembersType_NewAPI()  # noqa: SLF001
            sm.T_LONG = 11 + i
            sm.T_DOUBLE = 3.25
            sm.T_BYTE = 7
            acc += sm.T_LONG
            del sm

            hb = testcapi.HeapCTypeWithBuffer()
            acc += len(bytes(memoryview(hb)))
            del hb

            hv = testcapi.HeapCTypeVectorcall()
            acc += hv.value
            del hv

            md = testcapi.ManagedDictType()
            md.k = safe
            acc += md.k.v
            del md

            sb = _SubBuf(safe)
            acc += len(bytes(memoryview(sb))) + sb.tag.v
            del sb

            sbd = _SubBufDict()
            sbd.k = safe
            acc += len(bytes(memoryview(sbd))) + sbd.k.v
            del sbd

            rnd = _random.Random(i)
            acc += rnd.getrandbits(4)
            del rnd

            sr = _SubRandom(i)
            sr.k = safe
            acc += sr.getrandbits(4) + sr.k.v
            del sr

            srs = _SubRandomSlots(safe)
            acc += srs.getrandbits(4) + srs.tag.v
            del srs

            smd = _SubManagedDict(safe)
            smd.k = safe
            acc += smd.y.v + smd.k.v
            del smd

            sc = _SlotChild(safe, safe, safe)
            acc += sc.a.v + sc.c.v
            del sc

            ms = _MetaSlotted(safe)
            hms = _HeapMetaSlotted(safe)
            ts = _TupSlots((1, safe), safe)
            fs = _FloatSlots(1.5, safe)
            acc += ms.a.v + hms.a.v + ts.a.v + fs.a.v
            del ms, hms, ts, fs

            if kevent_cls is not None:
                ev = kevent_cls(11 + (i & 7))
                acc += ev.ident
                del ev
        return acc

    def drop_box(box: list[ta.Any], n: int) -> int:
        acc = 0
        for i in range(n):
            acc += i + 1
            box[0] = None
        return acc

    safe = _Safe(5)
    with hir_session():
        drive(exercise_c_heap_safe, [(3, safe), (4, safe)])

        def run_safe_batch() -> None:
            for _ in range(25):
                assert exercise_c_heap_safe(3, safe) > 0

        from ...testing import wait_jit_idle  # noqa: PLC0415

        for _ in range(4):
            run_safe_batch()
            assert wait_jit_idle()

        n_leaked, sample = _count_leaked(
            (
                testcapi._test_structmembersType_NewAPI,  # noqa: SLF001
                testcapi.HeapCTypeWithBuffer,
                testcapi.HeapCTypeVectorcall,
                testcapi.ManagedDictType,
                _SubBuf,
                _SubBufDict,
                _SubRandom,
                _SubRandomSlots,
                _SubManagedDict,
                _SlotChild,
                _MetaSlotted,
                _HeapMetaSlotted,
                _TupSlots,
                _FloatSlots,
            ),
            run_safe_batch,
        )
        assert n_leaked == 0, f'C heap subtype safe batch leaked: {n_leaked} {sample}'

        drive(drop_box, [([None], 3), ([(1, 2)], 3)])

        def _mk_subbuf_slot_spy() -> ta.Any:
            sb = _SubBuf(_Spy(1))
            _ = bytes(memoryview(sb))  # populate raw C buffer bytes before release
            return sb

        def _mk_subbuf_dict_spy() -> ta.Any:
            sbd = _SubBufDict()
            _ = bytes(memoryview(sbd))
            sbd.k = _Spy(2)
            return sbd

        def _mk_subrand_slot_spy() -> ta.Any:
            return _SubRandomSlots(_Spy(3))

        def _mk_subrand_dict_spy() -> ta.Any:
            sr = _SubRandom(1)
            sr.k = _Spy(4)
            return sr

        def _mk_managed_dict_spy() -> ta.Any:
            md = testcapi.ManagedDictType()
            md.k = _Spy(5)
            return md

        def _mk_sub_managed_dict_slot_spy() -> ta.Any:
            return _SubManagedDict(_Spy(6))

        def _mk_sub_managed_dict_attr_spy() -> ta.Any:
            smd = _SubManagedDict(safe)
            smd.k = _Spy(7)
            return smd

        def _mk_slotchild_base_spy() -> ta.Any:
            return _SlotChild(_Spy(8), safe, safe)

        def _mk_slotchild_child_spy() -> ta.Any:
            return _SlotChild(safe, safe, _Spy(9))

        def _mk_slotbase_aliased_spy() -> ta.Any:
            s = _Spy(10)
            return _SlotBase(s, s)

        def _mk_meta_slot_spy() -> ta.Any:
            return _MetaSlotted(_Spy(11))

        def _mk_heap_meta_slot_spy() -> ta.Any:
            return _HeapMetaSlotted(_Spy(12))

        def _mk_tup_after_items_slot_spy() -> ta.Any:
            return _TupSlots((1, 2), _Spy(13))

        def _mk_float_slot_spy() -> ta.Any:
            return _FloatSlots(2.5, _Spy(14))

        cases: list[tuple[str, ta.Callable[[], ta.Any]]] = [
            ('subbuf_slot_spy', _mk_subbuf_slot_spy),
            ('subbuf_dict_spy', _mk_subbuf_dict_spy),
            ('subrand_slot_spy', _mk_subrand_slot_spy),
            ('subrand_dict_spy', _mk_subrand_dict_spy),
            ('managed_dict_spy', _mk_managed_dict_spy),
            ('sub_managed_dict_slot_spy', _mk_sub_managed_dict_slot_spy),
            ('sub_managed_dict_attr_spy', _mk_sub_managed_dict_attr_spy),
            ('slotchild_base_spy', _mk_slotchild_base_spy),
            ('slotchild_child_spy', _mk_slotchild_child_spy),
            ('slotbase_aliased_spy', _mk_slotbase_aliased_spy),
            ('meta_slot_spy', _mk_meta_slot_spy),
            ('heap_meta_slot_spy', _mk_heap_meta_slot_spy),
            ('tup_after_items_slot_spy', _mk_tup_after_items_slot_spy),
            ('float_slot_spy', _mk_float_slot_spy),
        ]

        for label, mk in cases:
            observed_locals.clear()
            box = [mk()]
            res = drop_box(box, 1)
            assert res == 1
            assert observed_locals == [1], f'{label}: frame local acc not visible on release: {observed_locals}'


def test_close_nofin_zip_fast_min_and_no_bailout_mutation() -> None:
    """
    Regression tests for `ll_close_extra_if_nofin` / `ll_close_subtype_if_nofin` / `ll_close_unique_if_nofin`:
    - `ZIP_TYPE_ADDR` must use `fast_min=288` (8 iterators x 32 items + 32 result items), so dropping a unique `zip`
      holding >128 references to an object with `__del__` flushes pending frame locals before running `__del__`.
    - `ll_close_*_if_nofin` must never mutate a container/instance/method/cell before committing to deallocation: on a
      frameless `Generic:LOAD_ATTR` (`ll_getattr_site_frameless`) bailout where `ll_close_sr_if_nofin` returns 1, the
      interpreter re-executes `LOAD_ATTR` on the owner, so a GC-merged (`ob_tid == 0`) or foreign-thread attribute must
      never be overwritten with `None`.
    """

    import threading  # noqa: PLC0415

    seen: list[tuple[str, int]] = []

    class _ZipSpy:
        def __del__(self) -> None:
            f = sys._getframe(1)
            seen.append((f.f_code.co_name, int(f.f_locals.get('acc', -999))))

    class _HasDel:
        def __del__(self) -> None:
            pass

    class _A:
        def __init__(self, a: ta.Any, b: ta.Any) -> None:
            self.a = a
            self.b = b

    class _B:
        def __init__(self, a: ta.Any, b: ta.Any) -> None:
            self.a = a
            self.b = b

    class _C:
        def __init__(self, a: ta.Any, b: ta.Any) -> None:
            self.a = a
            self.b = b

    class _D:
        def __init__(self, a: ta.Any, b: ta.Any) -> None:
            self.a = a
            self.b = b

    class _E:
        def __init__(self, a: ta.Any, b: ta.Any) -> None:
            self.a = a
            self.b = b

    class _F:
        def __init__(self, a: ta.Any, b: ta.Any) -> None:
            self.a = a
            self.b = b

    class _G:
        def __init__(self, a: ta.Any, b: ta.Any) -> None:
            self.a = a
            self.b = b

    def _make_zip_box() -> list[ta.Any]:
        w = _ZipSpy()
        return [zip([w] * 32, [w] * 32, [w] * 32, [w] * 32, [w] * 32)]

    def _make_nested_list_box() -> list[ta.Any]:
        w = _ZipSpy()
        return [[[w], [w]]]

    def drop_in_loop(lsts: list[ta.Any], n: int) -> int:
        acc = 0
        for i in range(n):
            acc += i
        z = lsts.pop()
        acc += 1000
        z = None  # noqa: F841
        return acc

    def pop_dict_attr(d: dict[int, ta.Any], k: int) -> ta.Any:
        return d.pop(k).a

    def run_loop(dicts: list[dict[int, ta.Any]]) -> list[ta.Any]:
        out: list[ta.Any] = []
        for d in dicts:
            out.append(pop_dict_attr(d, 0))
        return out

    # Single-threaded GC-merged (`ob_tid == 0`) object and live foreign-thread object.
    merged_obj = object()
    gc.collect()

    ev_stop = threading.Event()
    ev_ready = threading.Event()
    live_foreign: list[ta.Any] = []

    def _hold_foreign() -> None:
        o = object()
        live_foreign.append(o)
        ev_ready.set()
        ev_stop.wait()

    t = threading.Thread(target=_hold_foreign)
    t.start()
    ev_ready.wait()
    fv = live_foreign[0]
    keep_extra = [fv, fv]
    try:
        rc_merged0 = sys.getrefcount(merged_obj)
        rc_fv0 = sys.getrefcount(fv)
        classes = (_A, _B, _C, _D, _E, _F, _G)
        with hir_session(threshold=2):
            drive(drop_in_loop, [([zip([1], [2])], 5), ([zip([1], [2])], 5)])
            drive(pop_dict_attr, [({0: cls(1, 2)}, 0) for cls in classes] * 2)
            drive(run_loop, [([{0: cls(1, 2)} for cls in classes],)] * 2)

            seen.clear()
            assert drop_in_loop(_make_zip_box(), 5) == 1010
            assert seen == [('drop_in_loop', 1010)], seen

            seen.clear()
            assert drop_in_loop(_make_nested_list_box(), 5) == 1010
            assert seen == [('drop_in_loop', 1010)], seen

            res_f = run_loop([{0: _A(fv, _HasDel())}, {0: _A(fv, [0] * 33)}])
            assert len(res_f) == 2 and all(r is fv for r in res_f), res_f

            res_m = run_loop([{0: _A(merged_obj, _HasDel())}, {0: _A(merged_obj, [0] * 33)}])
            assert len(res_m) == 2 and all(r is merged_obj for r in res_m), res_m

            del res_f, res_m
        gc.collect()
        assert sys.getrefcount(merged_obj) == rc_merged0
        assert sys.getrefcount(fv) == rc_fv0
    finally:
        del keep_extra
        ev_stop.set()
        t.join()


def test_backedge_for_iter_and_release_handover_close_drops_and_owned_vrs() -> None:
    """
    Regression test for BUG-86:
    1. `BackEdge.hand_over` (`loops.py`) must close `state.drops` and owned `VirtualRecord` fields before returning
       `DEOPT_SENTINEL`.
    2. `ForIter._unless_observed` (`loops.py`) must close `step.state.drops` and owned `VirtualRecord` fields on
       both the `got` and `gone` handover exits before returning `DEOPT_SENTINEL`.
    3. `Release` (`releases.py`) must track `is_made_stack_entry` (including `BuildIntList`) in `_release_slow` and
       `_release_compact` eligibility, and close owned `VirtualRecord` fields in `_release_compact` handover.
    """

    from ... import _rt
    from ...bytecode.decoding import decode
    from ...cpy.conventions import DEOPT_SENTINEL
    from ...cpy.ops import SrClose
    from ...cpy.ops import SrXClose
    from ...mir.nodes import Const as MirConst
    from ...mir.nodes import Ret as MirRet
    from ...symbols import SymbolTable
    from ..ir.graphs import Block
    from ..ir.graphs import ForIter
    from ..ir.graphs import Graph
    from ..ir.graphs import Jump
    from ..ir.graphs import Return
    from ..ir.ops import BackEdge
    from ..ir.ops import BoxInt
    from ..ir.ops import BuildIntList
    from ..ir.ops import Close
    from ..ir.ops import ConstInt
    from ..ir.ops import LoadLocal
    from ..ir.ops import Null
    from ..ir.ops import Release
    from ..ir.states import FrameState
    from ..ir.states import StackEntry
    from ..ir.verifying import verify
    from ..lowering.inputs import LowerOptions
    from ..lowering.inputs import LowerTarget
    from ..lowering.mirlowering import Lowerer

    def _f(it: ta.Any) -> int:
        for _ in it:
            pass
        return 0

    co = _f.__code__
    dec = decode(co)
    fi_ins = next(i for i in dec.instrs if i.opinfo.name == 'FOR_ITER')
    jb_ins = next(i for i in dec.instrs if i.opinfo.name == 'JUMP_BACKWARD')
    helpers = SymbolTable(_rt.get_helper_addrs())

    def _deopt_ret_xclose_counts(g: Graph, *, fast: bool = False) -> list[int]:
        ir = Lowerer(
            LowerTarget(graph=g, code=co, helpers=helpers, name='bug86'),
            LowerOptions(direct_entries=False, use_deps=False, fast=fast),
        ).lower()
        try:
            out: list[int] = []
            for blk in ir.blocks:
                if (
                    blk.cold and
                    isinstance(blk.term, MirRet) and
                    isinstance(blk.term.value, MirConst) and
                    blk.term.value.value == DEOPT_SENTINEL
                ):
                    out.append(sum(isinstance(ins, SrXClose) for ins in blk.insts))
            return out
        finally:
            ir.dispose()

    # 1. BackEdge(deopt_on_pending=False) with state.drops=(bx,) must close bx on hand_over.
    b0, b1, b2 = Block(number=0), Block(number=1), Block(number=2)
    g1 = Graph(decoded=dec, nlocalsplus=co.co_nlocals, entry=b0, blocks=[b0, b1, b2])
    ci1 = ta.cast(ConstInt, g1.add(ConstInt(value=10**9 + 7)))
    bx1 = ta.cast(BoxInt, g1.add(BoxInt(args=[ci1])))
    b0.ops.extend([ci1, bx1])
    b0.term = Jump(target=b1)
    b1.preds.append(b0)
    st_be = FrameState(instr=jb_ins, drops=(bx1,), pending=((1, ci1),))
    be1 = ta.cast(BackEdge, g1.add(BackEdge(instr=jb_ins, state=st_be, deopt_on_pending=False)))
    b1.ops.append(be1)
    b1.term = Jump(target=b2)
    b2.preds.append(b1)
    b2.ops.append(ta.cast(Close, g1.add(Close(args=[bx1]))))
    b2.term = Return(value=ci1, owned=False)
    verify(g1)
    be_counts = _deopt_ret_xclose_counts(g1)
    assert be_counts and all(c >= 1 for c in be_counts), be_counts

    # 2. ForIter._unless_observed taken: (both got and gone exits) must close step.state.drops.
    b0, b1, b2, b3 = Block(number=0), Block(number=1), Block(number=2), Block(number=3)
    g2 = Graph(decoded=dec, nlocalsplus=co.co_nlocals, entry=b0, blocks=[b0, b1, b2, b3])
    it_v = ta.cast(LoadLocal, g2.add(LoadLocal(index=0)))
    nv = ta.cast(Null, g2.add(Null()))
    ci2 = ta.cast(ConstInt, g2.add(ConstInt(value=10**9 + 9)))
    bx2 = ta.cast(BoxInt, g2.add(BoxInt(args=[ci2])))
    b0.ops.extend([it_v, nv, ci2, bx2])
    b0.term = Jump(target=b1)
    b1.preds.append(b0)
    st_fi = FrameState(
        instr=fi_ins,
        stack=(StackEntry(it_v, False), StackEntry(nv, False)),
        pending=((1, ci2),),
        drops=(bx2,),
    )
    b1.term = ForIter(instr=fi_ins, state=st_fi, exhausted=b3, body=b2, exhausted_at=jb_ins, body_at=jb_ins)
    b2.preds.append(b1)
    b2.ops.append(ta.cast(Close, g2.add(Close(args=[bx2]))))
    b2.term = Return(value=ci2, owned=False)
    b3.preds.append(b1)
    b3.ops.append(ta.cast(Close, g2.add(Close(args=[bx2]))))
    b3.term = Return(value=ci2, owned=False)
    verify(g2)
    fi_counts = _deopt_ret_xclose_counts(g2)
    assert len(fi_counts) == 2 and all(c >= 1 for c in fi_counts), fi_counts

    # 3. Release with BuildIntList on state.stack must NOT pick _release_compact and must emit SrClose on back path.
    b0 = Block(number=0)
    g3 = Graph(decoded=dec, nlocalsplus=co.co_nlocals, entry=b0, blocks=[b0])
    ci3 = ta.cast(ConstInt, g3.add(ConstInt(value=10**9 + 11)))
    bx3 = ta.cast(BoxInt, g3.add(BoxInt(args=[ci3])))
    il3 = ta.cast(BuildIntList, g3.add(BuildIntList(slot=0, alt_slot=-1, args=[ci3])))
    st_rel = FrameState(instr=jb_ins, stack=(StackEntry(il3, True),))
    rel3 = ta.cast(Release, g3.add(Release(at=jb_ins, args=[bx3], state=st_rel, check_frame=True, quiet=False)))
    b0.ops.extend([ci3, bx3, il3, rel3])
    b0.term = Return(value=ci3, owned=False)
    verify(g3)
    helpers_novm = SymbolTable({k: v for k, v in _rt.get_helper_addrs().items() if k != 'hir_deopt_vm'})
    ir3 = Lowerer(
        LowerTarget(graph=g3, code=co, helpers=helpers_novm, name='bug86_rel'),
        LowerOptions(direct_entries=False, use_deps=False, fast=True),
    ).lower()
    try:
        assert sum(isinstance(ins, SrClose) for blk in ir3.blocks for ins in blk.insts) >= 1
    finally:
        ir3.dispose()
