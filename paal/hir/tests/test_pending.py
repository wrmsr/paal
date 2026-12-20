# ruff: noqa: ANN001, ANN201, ANN202, S101
"""
Locals kept as machine numbers (docs/74): a local the result of typed arithmetic is stored to has no object until
something needs one - and what the interpreter would show of it, it shows: its value wherever the frame is looked at
or handed over, and one object for as long as it is not stored to again.
"""
import signal
import sys
import time

import pytest

from ... import get_compiled_metadata
from ..testing import check
from ..testing import drive
from ..testing import hir_session


##


def triangle(n):
    i = 0
    total = 0
    while i < n:
        total = total + i * 2
        i = i + 1
    return total


def float_sum(xs, k):
    total = 0.0
    for x in xs:
        total += x * k
    return total


def temps(xs, k):
    total = 0.0
    for x in xs:
        t = x * k
        u = t + 1.0
        total += t * u
    return total


def from_int_zero(xs, k):
    total = 0
    for x in xs:
        total += x * k
    return total


def early(xs, limit):
    total = 0.0
    n = 0
    for x in xs:
        if x > limit:
            break
        if x < 0.0:
            continue
        total = total + x
        n = n + 1
    return total, n


def nested(n, m):
    total = 0
    i = 0
    while i < n:
        j = 0
        row = 0
        while j < m:
            row = row + i * j
            j = j + 1
        total = total + row
        i = i + 1
    return total


def swaps(n):
    a = 0
    b = 1
    i = 0
    while i < n:
        a, b = b, a + b
        i = i + 1
    return a


def branchy(xs):
    lo = 0.0
    hi = 0.0
    for x in xs:
        if x < 0.5:
            lo = lo + x
        else:
            hi = hi + x * 2.0
    return lo, hi


def shown(xs, k, out):
    total = 0.0
    for x in xs:
        total = total + x * k
        out.append(total)  # (the local's object is made here, each time round)
    return total


def raised_with(xs, k):
    total = 0.0
    for x in xs:
        total = total + x * k
        if total > 50.0:
            raise ValueError(total)
    return total


def caught(xs, k):
    total = 0.0
    try:
        for x in xs:
            total = total + k / x
    except ZeroDivisionError:
        return -total
    return total


def never_bound(xs, flag):
    for x in xs:
        if flag:
            t = x * 2.0
        flag = True
    return t  # noqa: F821  (unbound when the loop runs no trip)


_FLOATS = [float(i) / 8 for i in range(40)]


@pytest.mark.parametrize(('fn', 'typical', 'others'), [
    (triangle, [(50,), (3,)], [(0,), (2 ** 20,), (2.5,), ('x',)]),
    (float_sum, [(_FLOATS, 1.5)], [([], 1.5), ([1, 2, 3], 1.5), (_FLOATS, 2), ([1.0, 'x'], 1.5), ((1.0, 2.0), 0.5)]),
    (temps, [(_FLOATS, 1.5)], [([], 1.5), ([1, 2, 3], 1.5), (_FLOATS, 2), (_FLOATS, 'k')]),
    (from_int_zero, [(_FLOATS, 1.5)], [([], 1.5), ([1, 2], 3), (_FLOATS, 2)]),
    (early, [(_FLOATS, 3.0)], [(_FLOATS, 100.0), ([-1.0, 2.0, -3.0, 7.0], 5.0), ([], 1.0), ([1, 2], 5)]),
    (nested, [(12, 9)], [(0, 5), (5, 0), (2 ** 16, 2), (3, 2.5)]),
    (swaps, [(20,)], [(0,), (1,), (60,), (90,)]),
    (branchy, [(_FLOATS,)], [([],), ([0.25],), ([1, 0.75],), ([0.75, None],)]),
    (
        shown,
        [lambda: (_FLOATS, 1.5, [])],
        [lambda: ([], 1.5, []), lambda: ([1, 2], 1.5, []), lambda: (_FLOATS, 1.5, None)],
    ),
    (raised_with, [(_FLOATS[:8], 1.5)], [(_FLOATS, 1.5), ([], 1.5), ([40, 50], 1.5)]),
    (caught, [(_FLOATS[1:], 1.5)], [(_FLOATS, 1.5), ([2.0, 0.0], 1.0), ([2.0, 0], 1.0), ([], 1.0)]),
    (never_bound, [(_FLOATS, True)], [([], True), ([1.0], False), ([1.0, 2.0], False)]),
], ids=lambda v: getattr(v, '__name__', None))
def test_matches_the_interpreter(fn, typical, others) -> None:
    md = check(fn, typical, others)
    assert md['kind'] == 'hir', md


# one object


def alias(a, b):
    x = a * b
    y = x
    return x is y


def chained(a, b):
    x = y = a * b
    return x is y


def twice(a, b, n):
    out = []
    t = a * b
    i = 0
    while i < n:
        out.append(t)
        i = i + 1
    return all(o is out[0] for o in out)


def through(x, n):
    i = 0
    while i < n:
        x = x + 1.5
        i = i + 1
    return x


def kept(x, n, out):
    i = 0
    while i < n:
        out.append(x)  # (x is not stored to: the same object every time round, the caller's)
        i = i + 1
    x = x + 0.0
    return x


@pytest.mark.parametrize(('fn', 'typical'), [
    (alias, [(1.5, 2.5), (300, 700)]),
    (chained, [(1.5, 2.5), (300, 700)]),
    (twice, [(1.5, 2.5, 5), (300, 700, 5)]),
], ids=lambda v: getattr(v, '__name__', None))
def test_a_number_is_one_object(fn, typical) -> None:
    md = check(fn, typical)
    assert md['kind'] == 'hir', md


def test_a_local_not_stored_to_is_the_object_it_was() -> None:
    big = 12345.678
    with hir_session():
        drive(through, [(big, 3)])
        assert through(big, 0) is big
        assert through(big, 2) == big + 3.0
        drive(kept, [lambda: (big, 3, [])])
        out: list = []
        assert kept(big, 4, out) == big
        assert len(out) == 4 and all(o is big for o in out)


# the frame, looked at and written from Python that runs on an instruction's side path


class _Peeking:
    """An iterator whose `__next__` looks at - and may write - the locals of the frame that called it."""

    def __init__(self, n, seen, rebind=None) -> None:
        self._n = n
        self._i = 0
        self._seen = seen
        self._rebind = rebind

    def __iter__(self):
        return self

    def __next__(self):
        if self._i >= self._n:
            raise StopIteration
        self._i += 1
        frame = sys._getframe(1)  # noqa: SLF001
        if self._rebind is not None and self._i == self._rebind:
            frame.f_locals['total'] = 1000.0
        else:
            self._seen.append(frame.f_locals.get('total'))
        return float(self._i)


def summed(it, k):
    total = 0.0
    for x in it:
        total = total + x * k
    return total


def _summed_list(n, k, seen, rebind=None):
    # (a list is what the function is compiled for; then an iterator whose __next__ is Python)
    return summed(_Peeking(n, seen, rebind), k)


def test_python_run_by_for_iter_sees_and_writes_pending_locals() -> None:
    want_seen: list = []
    want = _summed_list(6, 1.5, want_seen)
    want_rebound = _summed_list(6, 1.5, [], rebind=4)
    with hir_session():
        md = drive(summed, [([1.0, 2.0, 3.0], 1.5)])
        assert md['kind'] == 'hir'
        for _ in range(3):
            seen: list = []
            assert _summed_list(6, 1.5, seen) == want
            assert seen == want_seen
            assert _summed_list(6, 1.5, [], rebind=4) == want_rebound
        assert (get_compiled_metadata(summed) or {}).get('kind') == 'hir'


class _Watching:
    """An iterator whose `__next__` records what the frame that called it shows of some locals."""

    def __init__(self, n, names, seen) -> None:
        self._n = n
        self._i = 0
        self._names = names
        self._seen = seen

    def __iter__(self):
        return self

    def __next__(self):
        if self._i >= self._n:
            raise StopIteration
        self._i += 1
        shown = sys._getframe(1).f_locals  # noqa: SLF001
        self._seen.append(tuple(shown.get(name, 'unbound') for name in self._names))
        return float(self._i)


def with_temps(it, k):
    total = 0.0
    for x in it:
        t = x * k
        u = t + 1.0
        total = total + t * u
    return total


def _watched(n, k, seen):
    return with_temps(_Watching(n, ('t', 'u', 'total'), seen), k)


def test_a_loops_own_temporaries_are_shown_as_they_are() -> None:
    # (on the way into the loop they have no value; from the second trip on, the last trip's)
    want_seen: list = []
    want = _watched(5, 1.5, want_seen)
    assert want_seen[0] == ('unbound', 'unbound', 0.0)
    with hir_session():
        md = drive(with_temps, [([1.0, 2.0, 3.0], 1.5)])
        assert md['kind'] == 'hir'
        for _ in range(3):
            seen: list = []
            assert _watched(5, 1.5, seen) == want
            assert seen == want_seen
            assert with_temps([], 1.5) == 0.0
        assert (get_compiled_metadata(with_temps) or {}).get('kind') == 'hir'


def spin(limit):
    i = 0
    stop = 0
    while stop == 0:
        i = i + 1
        if i > limit:
            return -1
    return i


def test_a_signal_handler_sees_and_rebinds_pending_locals() -> None:
    seen: list = []

    def handler(signum, frame) -> None:
        if frame.f_code is spin.__code__:
            seen.append(frame.f_locals['i'])
            frame.f_locals['stop'] = 1

    with hir_session():
        md = drive(spin, [(50,)])
        assert md['kind'] == 'hir'
        before = signal.signal(signal.SIGALRM, handler)
        try:
            for _ in range(5):
                seen.clear()
                signal.setitimer(signal.ITIMER_REAL, 0.02)
                start = time.monotonic()
                result = spin(1 << 29)
                signal.setitimer(signal.ITIMER_REAL, 0)
                assert time.monotonic() - start < 30
                # the handler ran on a back-edge of the loop: it saw `i` as it was, and the loop saw its `stop`
                assert len(seen) == 1 and type(seen[0]) is int and seen[0] > 0, seen
                assert result == seen[0], (result, seen)
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
            signal.signal(signal.SIGALRM, before)


def _many(count: int):
    # (a call-free loop of `count` number locals, each stored to every time round)
    body = ''.join(f'        x{k} = i + scale + {k}\n' for k in range(count))
    ns: dict = {}
    exec(  # noqa: S102
        f'def many(n, scale, flag):\n    i = 0\n    t = 0\n    while flag[0] and i < n:\n{body}'
        f'        t = t + x0 + x{count // 2} + x{count - 1}\n        i = i + 1\n    return i, t\n',
        ns,
    )
    return ns['many']


def test_a_function_keeps_only_so_many_locals_as_numbers() -> None:
    # Every number local is an object for every way out of the code to make: seventy of them, in a loop, were
    # 1.6 MB of code and half a minute in the back end (docs/87). The ones past the count are objects in their
    # slots - and the function is what the interpreter's is, on every way out, either way.
    from ..lifting.lifter import _MAX_NUMBER_LOCALS  # noqa: PLC0415
    from ..testing import graph_of  # noqa: PLC0415

    md = check(_many(_MAX_NUMBER_LOCALS + 4), [(5, 1, [1]), (9, 2, [1])], [
        (3, 2.5, [1]), (4, 2 ** 40, [1]), (5, 1, [0]), (0, 1, [1]), (3, 'x', [1]), (3, 1, None)])
    assert md['kind'] == 'hir', md
    fresh = _many(70)
    with hir_session():
        md = drive(fresh, [(5, 1, [1]), (9, 2, [1])])
        graph = graph_of(fresh)
    edges = [line for line in graph.splitlines() if 'BackEdge' in line]
    assert edges, graph
    for line in edges:
        pending = line.partition(' pending ')[2].split()
        assert 0 < len(pending) <= _MAX_NUMBER_LOCALS, line
    # (its size, not its time: on an emulated machine the same compile is forty seconds)
    assert md['code_bytes'] < 200_000, md['code_bytes']


def test_loop_priority_pending_budget_elided_materialize_and_pure_while_hoist() -> None:
    """
    Regression coverage for three Layer-4 loop/pending HIR optimizations:
    1. `_open` loop-priority pending budget: >16 setup int locals before a hot loop spill once on loop entry so the
       loop's own modified locals stay unboxed (0 `BoxInt` inside the loop) while preserving exact post-loop &
       cold-exception values.
    2. `_elide_dead_materialize_locals`: dead loop-exit `MaterializeLocal` before `Return` is elided while cold
       exceptions still observe exact frame locals.
    3. `_synth_pure_header_state`: a purely unboxed `while i < n:` loop over `array.array('I')` hoists `ArrayBuf`.
    """

    import array as arr_mod  # noqa: PLC0415

    from ..testing import graph_of  # noqa: PLC0415

    # 1. Many setup int locals before a hot loop -> loop body must still stay unboxed (0 BoxInt in loop)!
    def setup_then_loop(a: arr_mod.array, n: int, boom: int) -> int:
        s0 = n + 1
        s1 = s0 + 2
        s2 = s1 + 3
        s3 = s2 + 4
        s4 = s3 + 5
        s5 = s4 + 6
        s6 = s5 + 7
        s7 = s6 + 8
        s8 = s7 + 9
        s9 = s8 + 10
        s10 = s9 + 11
        s11 = s10 + 12
        s12 = s11 + 13
        s13 = s12 + 14
        s14 = s13 + 15
        s15 = s14 + 16
        s16 = s15 + 17
        i = 0
        acc = 0
        while i < n:
            v = a[i]
            w = v * 3 + i
            acc += w ^ (v >> 1)
            i += 1
        if boom:
            raise ValueError(f'boom:{s0}:{s16}:{i}:{acc}')
        return acc + s0 + s16

    # 2. Pure unboxed `while i < n:` loop over `array.array('I')` + dead loop-exit locals before `return`.
    def pure_while_array_sum(buf: arr_mod.array, n: int) -> int:
        i = 0
        acc = 0
        while i < n:
            x = buf[i]
            acc += x & 0xFFFF
            i += 1
        return acc

    arr = arr_mod.array('I', [3, 7, 11, 19, 23, 31, 37, 41])
    with hir_session():
        md1 = drive(setup_then_loop, [(arr, 8, 0), (arr, 4, 0)])
        assert md1['kind'] == 'hir', md1
        g1 = graph_of(setup_then_loop)
        assert 'ArrayBuf' in g1, g1
        assert setup_then_loop(arr, 8, 0) == sum(((arr[i] * 3 + i) ^ (arr[i] >> 1)) for i in range(8)) + (8 + 1) + (
            8 + sum(range(1, 18))
        )
        # Cold exception must still reconstruct spilled setup locals (`s0`, `s16`) AND loop locals (`i`, `acc`)!
        import pytest  # noqa: PLC0415

        with pytest.raises(ValueError, match=r'^boom:5:157:4:'):
            setup_then_loop(arr, 4, 1)

        md2 = drive(pure_while_array_sum, [(arr, 8), (arr, 4)])
        assert md2['kind'] == 'hir', md2
        g2 = graph_of(pure_while_array_sum)
        assert 'ArrayBuf' in g2, g2
        # Only the returned local `acc` (3) is materialized; dead loop-exit locals `i` (2) and `x` (4) are elided!
        assert 'MaterializeLocal 2 ' not in g2 and 'MaterializeLocal 4 ' not in g2, g2

    check(setup_then_loop, [(arr, 8, 0), (arr, 4, 0)], [(arr, 0, 0), (arr, 4, 1)])
    check(pure_while_array_sum, [(arr, 8), (arr, 4)], [(arr, 0), ([1, 2, 3], 3)])

    # 3. Dead `MaterializeLocal` before `Raise` must NOT be moved into `Raise.state.pending` (VerifyError regression),
    #    and splicing a `__getitem__` with `isinstance(idx, tuple)` must fold & splice cleanly when `idx` is `int`.
    class _Mat2D:
        def __init__(self, rows: list[list[int]]) -> None:
            self.data = rows

        def __getitem__(self, idx: object) -> object:
            if isinstance(idx, tuple):
                return self.data[idx[1]][idx[0]]
            return self.data[idx]  # type: ignore[call-overload]

    def raise_after_loop(n: int) -> int:
        i = 0
        acc = 0
        while i < n:
            acc += i
            i += 1
        if acc < 0:
            raise RuntimeError('neg')
        return acc

    def mat_row_sum(m: _Mat2D, n: int) -> int:
        tot = 0
        for i in range(n):
            tot += m[i][0]  # type: ignore[index]
        return tot

    mat = _Mat2D([[10], [20], [30], [40]])
    with hir_session():
        md_r = drive(raise_after_loop, [(5,), (8,)])
        assert md_r['kind'] == 'hir', md_r
        md_m = drive(mat_row_sum, [(mat, 4), (mat, 3)])
        assert md_m['kind'] == 'hir', md_m
        g_m = graph_of(mat_row_sum)
        assert 'Leaf BINARY_OP' not in g_m, g_m
        assert mat_row_sum(mat, 4) == 100
    check(raise_after_loop, [(5,), (8,)], [(0,)])
    check(mat_row_sum, [(mat, 4), (mat, 3)], [(mat, 0)])


def test_keep_locals_across_frameless_calls_and_flocals_mutation() -> None:
    """
    Layer 5 `keep_locals=True` across settled frameless `CallKnown`/`CallBound`:
    - Hot path skips `MaterializeLocal` for pending unboxed locals across settled frameless calls;
    - Cold `fl_resume` and `fallback` paths check `frame->frame_obj != NULL` before resuming JIT execution so
      `sys._getframe(1).f_locals` mutation inside a cold callee is preserved (never overwritten by stale pending).
    """

    import sys  # noqa: PLC0415

    from ... import _rt  # noqa: PLC0415
    from ..testing import graph_of  # noqa: PLC0415

    # Pad each helper past `_MAX_INLINE_INSTRS` so the inliner emits out-of-line `CallKnown`/`CallBound` while
    # staying 100% frameless (exercising `keep_locals=True` + cold `fl_resume` / `fallback` `frame_obj != NULL`).
    pad = '\n'.join('    s = (s + 1) - 1' for _ in range(40))
    ns_kl: dict = {'sys': sys}
    exec(  # noqa: S102
        compile(
            f"""\
def fl_obj_helper(a, mutate_caller):
    s = a
{pad}
    if mutate_caller:
        f = sys._getframe(1)
        f.f_locals['x'] = 999
        return 'mutated'
    return s + 2

def caller_known_obj(n, mutate_at):
    x = 10
    acc = 0
    for i in range(n):
        fl_obj_helper(i, 1 if i == mutate_at else 0)
        acc += x
        x += 1
    return acc + x

def fl_int_helper(a, mutate_caller):
    s = a
{pad}
    if mutate_caller:
        f = sys._getframe(1)
        f.f_locals['x'] = 777
        return s + 5
    return s + 2

def caller_known_int(n, mutate_at):
    x = 10
    acc = 0
    for i in range(n):
        r = fl_int_helper(i, 1 if i == mutate_at else 0)
        acc += x + r
        x += 1
    return acc + x

def fl_bound_helper(a, mutate_caller=0):
    s = a
{pad}
    if mutate_caller:
        f = sys._getframe(1)
        f.f_locals['x'] = 555
        return None
    return s * 2

def caller_bound(n, mutate_at):
    x = 10
    acc = 0
    for i in range(n):
        if i == mutate_at:
            fl_bound_helper(i, mutate_caller=1)
        else:
            fl_bound_helper(i)
        acc += x
        x += 1
    return acc + x

def target_fn(a):
    s = a
{pad}
    return s + 3

def mutate_fn(a):
    f = sys._getframe(1)
    f.f_locals['x'] = 888
    return a + 3

def caller_fallback(n, swap_fn):
    x = 10
    acc = 0
    fn = target_fn if swap_fn is None else swap_fn
    for i in range(n):
        fn(i)
        acc += x
        x += 1
    return acc + x
""",
            '<keep-locals-frameless>',
            'exec',
        ),
        ns_kl,
    )
    fl_obj_helper = ns_kl['fl_obj_helper']
    caller_known_obj = ns_kl['caller_known_obj']
    fl_int_helper = ns_kl['fl_int_helper']
    caller_known_int = ns_kl['caller_known_int']
    fl_bound_helper = ns_kl['fl_bound_helper']
    caller_bound = ns_kl['caller_bound']
    target_fn = ns_kl['target_fn']
    mutate_fn = ns_kl['mutate_fn']
    caller_fallback = ns_kl['caller_fallback']

    with hir_session():
        # Settle callees to frameless BEFORE compiling callers so `keep_locals=True` engages!
        drive(fl_obj_helper, [(1, 0), (2, 0)])
        drive(fl_int_helper, [(1, 0), (2, 0)])
        drive(fl_bound_helper, [(1, 0), (2, 0)])
        drive(target_fn, [(1,), (2,)])
        assert _rt.state_frameless_status(_rt.code_state_addr(fl_obj_helper.__code__)) == 1
        assert _rt.state_frameless_status(_rt.code_state_addr(fl_int_helper.__code__)) == 1
        assert _rt.state_frameless_status(_rt.code_state_addr(fl_bound_helper.__code__)) == 1
        assert _rt.state_frameless_status(_rt.code_state_addr(target_fn.__code__)) == 1

        drive(caller_known_obj, [(5, -1), (4, -1)])
        g_ko = graph_of(caller_known_obj)
        assert 'CallKnown' in g_ko, g_ko
        # `x` (local 2) and `acc` (local 3) stay pending across settled frameless `CallKnown`!
        assert 'MaterializeLocal 2 ' not in g_ko and 'MaterializeLocal 3 ' not in g_ko, g_ko

        drive(caller_known_int, [(5, -1), (4, -1)])
        g_ki = graph_of(caller_known_int)
        assert 'MaterializeLocal 2 ' not in g_ki and 'MaterializeLocal 3 ' not in g_ki, g_ki

        drive(caller_bound, [(5, -1), (4, -1)])
        drive(caller_fallback, [(5, None), (4, None)])

        # Verify cold `f_locals` mutation is observed immediately on EVERY path!
        # For n=5, mutate_at=2: i=0 -> x=10, i=1 -> x=11, i=2 -> x=999, i=3 -> x=1000, i=4 -> x=1001, final x=1002
        assert caller_known_obj(5, -1) == 10 + 11 + 12 + 13 + 14 + 15
        assert caller_known_obj(5, 2) == 10 + 11 + 999 + 1000 + 1001 + 1002

        # For caller_known_int(5, 2): r = [2, 3, 7, 5, 6], x = [10, 11, 777, 778, 779] + final 780
        assert caller_known_int(5, -1) == (10 + 2) + (11 + 3) + (12 + 4) + (13 + 5) + (14 + 6) + 15
        assert caller_known_int(5, 2) == (10 + 2) + (11 + 3) + (777 + 7) + (778 + 5) + (779 + 6) + 780

        assert caller_bound(5, -1) == 10 + 11 + 12 + 13 + 14 + 15
        assert caller_bound(5, 2) == 10 + 11 + 555 + 556 + 557 + 558

        assert caller_fallback(5, None) == 10 + 11 + 12 + 13 + 14 + 15
        assert caller_fallback(5, mutate_fn) == 888 * 5 + 889

    check(caller_known_obj, [(5, -1), (4, -1)], [(5, 2), (3, 0)])
    check(caller_known_int, [(5, -1), (4, -1)], [(5, 2), (3, 0)])
    check(caller_bound, [(5, -1), (4, -1)], [(5, 2), (3, 0)])
    check(caller_fallback, [(5, None), (4, None)], [(5, mutate_fn)])


def test_loop_parallel_unpack_copies_and_tier1_str_join() -> None:
    """
    - Parallel tuple-unpack rotations (`BUILD_TUPLE` + `UNPACK_SEQUENCE` + `STORE_FAST_STORE_FAST`) and 2-var swaps
      (`a, b = b, a + b`) propagate unboxed `Rep.INT` phis across all rotating state locals.
    - Non-numeric swaps (`x, y = y, x` on strings) and `_TAG_BIG` locals (`s0 = a << 30`) stay safely boxed with
      zero steady deopts while masked downstream state vars (`(s0 + b) & mask`) stay unboxed `Rep.INT`.
    - Tier-1 (`tier='first'`) `''.join(<genexpr>)` emits no speculative argument guard and has zero Tier-1 deopts.
    """

    from ... import _rt  # noqa: PLC0415
    from ..testing import graph_of  # noqa: PLC0415
    from ..testing import wait_jit_idle  # noqa: PLC0415

    def rotate4(a, b, c, d, n):
        mask = 0xFFFFFFFF
        for i in range(n):
            a, b, c, d = b, c, d, (a + b + i) & mask
        return (a + b + c + d) & mask

    def fib_swap(n):
        a, b = 0, 1
        for _ in range(n):
            a, b = b, a + b
        return a

    def swap_non_num(a, b, n):
        for _ in range(n):
            a, b = b, a
        return a + b

    def rotate_with_big_local(a, b, c, d, n):
        mask = 0xFFFFFFFF
        for _ in range(n):
            s0 = (a << 30) ^ (a >> 2)
            t = (s0 + b) & mask
            d, c, b, a = c, b, a, t
        return (a + b + c + d) & mask

    def join_genexpr(xs):
        return ''.join(f'{x:02x}' for x in xs)

    ref_rot4 = rotate4(1, 2, 3, 4, 10)
    ref_rb = rotate_with_big_local(0xDEADBEEF, 10, 20, 30, 16)

    with hir_session(direct_entries=True):
        drive(rotate4, [(1, 2, 3, 4, 20), (5, 6, 7, 8, 15)])
        g_rot = graph_of(rotate4)
        # All 4 rotating state vars are unboxed `int` phis; no boxing/unboxing inside the loop!
        assert g_rot.count(':int = phi ') >= 5, g_rot
        assert 'BoxInt' not in g_rot and 'MaterializeLocal' not in g_rot, g_rot
        assert rotate4(1, 2, 3, 4, 10) == ref_rot4

        drive(fib_swap, [(10,), (20,)])
        g_fib = graph_of(fib_swap)
        assert g_fib.count(':int = phi ') >= 3, g_fib
        assert 'BoxInt' not in g_fib, g_fib
        assert fib_swap(20) == 6765

        drive(swap_non_num, [('a', 'b', 5), ('x', 'y', 4)])
        d_sn = _rt.get_code_state(swap_non_num.__code__)['deopts']
        assert swap_non_num('hi', 'lo', 3) == 'lohi'
        assert _rt.get_code_state(swap_non_num.__code__)['deopts'] == d_sn

        drive(rotate_with_big_local, [(0x80000001, 2, 3, 4, 12), (0xFFFFFFFF, 5, 6, 7, 12)])
        for _ in range(40):
            assert rotate_with_big_local(0xDEADBEEF, 10, 20, 30, 16) == ref_rb
            assert wait_jit_idle()
            if (get_compiled_metadata(rotate_with_big_local.__code__) or {}).get('big_int_sites'):
                break
        g_rb = graph_of(rotate_with_big_local)
        assert 'IntMask 0xffffffff' in g_rb, g_rb
        # `a, b, c, d` + loop counter are unboxed `int` phis while `s0` stays boxed (zero steady deopts).
        assert g_rb.count(':int = phi ') >= 5, g_rb
        d_rb = _rt.get_code_state(rotate_with_big_local.__code__)['deopts']
        assert rotate_with_big_local(0xDEADBEEF, 10, 20, 30, 16) == ref_rb
        assert _rt.get_code_state(rotate_with_big_local.__code__)['deopts'] == d_rb

    # Tier-1 check: `''.join(<genexpr>)` must compile to `tier='first'` and run with 0 deopts before promotion.
    with hir_session(threshold=3):
        sample = [1, 2, 3, 4]
        for _ in range(3):
            assert join_genexpr(sample) == '01020304'
        assert wait_jit_idle()
        md_j = get_compiled_metadata(join_genexpr.__code__) or {}
        assert md_j.get('tier') == 'first', md_j
        for _ in range(4):
            assert join_genexpr(sample) == '01020304'
        assert _rt.get_code_state(join_genexpr.__code__)['deopts'] == 0

    check(rotate4, [(1, 2, 3, 4, 12), (5, 6, 7, 8, 10)], [(1, 2, 3, 4, 0), (1.5, 2, 3, 4, 5)])
    check(fib_swap, [(10,), (15,)], [(0,), (1,), (80,)])
    check(swap_non_num, [('a', 'b', 5), ('x', 'y', 4)], [([1], [2], 3), (1, 2, 3)])
    check(
        rotate_with_big_local,
        [(0x80000001, 2, 3, 4, 10), (0xFFFFFFFF, 5, 6, 7, 8)],
        [(0, 0, 0, 0, 0), (-1, -2, -3, -4, 6)],
    )
    check(join_genexpr, [([1, 2, 3],), ([10, 255],)], [([],), ([0],)])
