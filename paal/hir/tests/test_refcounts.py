"""
Tests for `OptimizeRefcounts` (immortal elision, pure-destructor `Release -> Close` demotion, borrowed `Dup` pair
elimination with cold-deopt `StackEntry.dup` materialization) and borrowed `CopyFreeVars`.
"""
import builtins
import gc
import sys
import weakref

import pytest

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
