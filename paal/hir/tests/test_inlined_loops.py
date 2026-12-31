"""
Real CFG splicing (diamonds without path duplication) and bodies with loops (`while` and `for`/`ForIter`):
- SSA joins & phis inside spliced bodies, unboxed numeric loop counters, in-place Release inside loops
- `for` loops over list/tuple/range/dict/str/set/deque, generators, and custom Python iterators
- Exact tracebacks, `sys._getframe()`, `f_locals` inspection & mutation from `__next__`, `__del__`, and signal handlers
- 0-iteration loops, `break`/`continue`/early `return`, `maybe_unbound` locals, nested spliced loops (depth 2)
"""
import signal
import traceback

from ...utils import dataclasses as dc
from .. import testing
from ..lifting.capabilities.inliningstate import DEFAULT_INLINING_CONFIG
from ..testing import check
from ..testing import drive
from ..testing import graph_of
from ..testing import hir_session


##


_LOOPS_SRC = """
import collections
import sys


def diamond_chain(a, b, c):
    total = 0
    if a:
        total += 1
    else:
        total += 2
    if b:
        total += 10
    else:
        total += 20
    if c:
        total += 100
    else:
        total += 200
    return total


def use_diamond(a, b, c):
    return diamond_chain(a, b, c)


def while_sum(n):
    total = 0
    i = 0
    while i < n:
        total += i
        i += 1
    return total


def use_while_sum(n):
    return while_sum(n)


def entry_while(n):
    while n > 0:
        n -= 1
    return n


def use_entry_while(n):
    return entry_while(n)


def for_list_sum(xs):
    total = 0
    for x in xs:
        total += x
    return total


def use_for_list(xs):
    return for_list_sum(xs)


def for_tuple_find(xs, target):
    for x in xs:
        if x == target:
            return x
    return None


def use_for_tuple_find(xs, target):
    return for_tuple_find(xs, target)


def for_range_sum(n):
    total = 0
    for i in range(n):
        if i == 7:
            break
        if i == 2:
            continue
        total += i
    return total


def use_for_range(n):
    return for_range_sum(n)


def for_maybe_unbound(xs):
    for x in xs:
        last = x
    return last


def use_maybe_unbound(xs):
    return for_maybe_unbound(xs)


def sum_row(row):
    acc = 0
    for v in row:
        acc += v
    return acc


def sum_matrix(rows):
    total = 0
    for row in rows:
        total += sum_row(row)
    return total


def use_matrix(rows):
    return sum_matrix(rows)


class Counter:
    def __init__(self, x):
        self.x = x

    def bump_loop(self, n):
        i = 0
        while i < n:
            self.x = self.x + 1
            i += 1
        return self.x


def use_bump(c, n):
    return c.bump_loop(n)


class CustomIter:
    def __init__(self, items, *, fail_at=-1, inspect_at=-1, mutate_at=-1):
        self.items = items
        self.i = 0
        self.fail_at = fail_at
        self.inspect_at = inspect_at
        self.mutate_at = mutate_at
        self.seen = []

    def __iter__(self):
        return self

    def __next__(self):
        if self.i == self.fail_at:
            raise ValueError(f'iter_boom:{self.i}')
        if self.i == self.inspect_at:
            f = sys._getframe(1)
            self.seen.append((f.f_code.co_name, dict(f.f_locals)))
        if self.i == self.mutate_at:
            f = sys._getframe(1)
            f.f_locals['acc'] = 1000
        if self.i >= len(self.items):
            raise StopIteration
        v = self.items[self.i]
        self.i += 1
        return v


def drain_iter(it):
    acc = 0
    for x in it:
        acc += x
    return acc


def use_drain(it):
    return drain_iter(it)


def drain_caught(it):
    acc = 0
    try:
        for x in it:
            acc += x
        return acc
    except ValueError as e:
        return f'caught:{e}:{acc}'


def use_drain_caught(it):
    return drain_caught(it)


def gen_nums(n):
    for i in range(n):
        yield i * 2


def use_gen_drain(n):
    return drain_iter(gen_nums(n))


def for_dict_keys(d):
    out = 0
    for k in d:
        out += len(k)
    return out


def use_dict_keys(d):
    return for_dict_keys(d)


def for_deque_sum(dq):
    acc = 0
    for x in dq:
        acc += x
    return acc


def use_deque_sum(dq):
    return for_deque_sum(dq)
"""


def _ns(src: str = _LOOPS_SRC, name: str = 'paal_hir_inlined_loops') -> dict:
    ns: dict = {'__name__': name}
    exec(compile(src, f'<{name}>', 'exec'), ns)  # noqa: S102
    return ns


def test_diamond_cfg_spliced_linearly_and_matches_cpython(monkeypatch) -> None:
    monkeypatch.setattr(testing, 'REFS_CALLS', 8)
    ns = _ns()
    all_combos = [(a, b, c) for a in (False, True) for b in (False, True) for c in (False, True)]
    check(ns['use_diamond'], [(True, False, True), (False, True, False)], all_combos)
    ns2 = _ns()
    with hir_session():
        drive(ns2['use_diamond'], [(True, False, True), (False, True, False)])
        g = graph_of(ns2['use_diamond'])
        assert 'GuardFunction' in g and 'phi' in g, g
        # Without CFG joining, 3 sequential diamonds duplicate tails into 8 return paths; CFG splicing stays linear.
        assert g.count('spliced ') <= 12, g


def test_spliced_while_and_for_loops_match_cpython(monkeypatch) -> None:
    monkeypatch.setattr(testing, 'REFS_CALLS', 8)
    inlining_cfg = dc.replace(DEFAULT_INLINING_CONFIG, max_unconditional_callouts=2)
    ns = _ns()
    import collections
    ctr = ns['Counter']
    dq = collections.deque
    cases: list[tuple[str, list, list]] = [
        ('use_while_sum', [(5,), (0,)], [(1,), (20,), (-3,)]),
        ('use_entry_while', [(4,), (0,)], [(1,), (-1,)]),
        ('use_for_list', [([1, 2, 3],), ([],)], [([10],), ([1, 2, 3, 4, 5],)]),
        ('use_for_tuple_find', [((1, 2, 3), 2), ((1, 2, 3), 9)], [((), 1), ((5,), 5)]),
        ('use_for_range', [(5,), (10,)], [(0,), (1,), (3,), (8,)]),
        ('use_maybe_unbound', [([1, 2, 3],)], [([42],), ([],)]),
        ('use_matrix', [([[1, 2], [3, 4]],), ([],)], [([[], [5]],), ([[1], [2], [3]],)]),
        ('use_bump', [lambda: (ctr(0), 3), lambda: (ctr(5), 0)], [lambda: (ctr(10), 4)]),
        ('use_dict_keys', [({'a': 1, 'bb': 2},), ({},)], [({'xyz': 3},)]),
        ('use_deque_sum', [lambda: (dq([1, 2, 3]),), lambda: (dq(),)], [lambda: (dq([10, 20]),)]),
        ('use_gen_drain', [(4,), (0,)], [(1,), (6,)]),
    ]
    for name, typical, others in cases:
        check(ns[name], typical, others, inlining_config=inlining_cfg)


def test_spliced_loops_are_actually_inlined_in_hir_graph() -> None:
    inlining_cfg = dc.replace(DEFAULT_INLINING_CONFIG, max_unconditional_callouts=2)
    ns = _ns()
    with hir_session(inlining_config=inlining_cfg):
        drive(ns['use_while_sum'], [(5,)])
        g_while = graph_of(ns['use_while_sum'])
        assert 'GuardFunction' in g_while and 'BackEdge' in g_while and ' in while_sum@' in g_while, g_while

        drive(ns['use_for_list'], [([1, 2, 3],)])
        g_for = graph_of(ns['use_for_list'])
        assert 'GuardFunction' in g_for and 'for_iter list' in g_for and 'IterItem' in g_for, g_for
        assert 'GetIter list' in g_for, g_for

        drive(ns['use_matrix'], [([[1, 2], [3, 4]],)])
        g_mat = graph_of(ns['use_matrix'])
        assert g_mat.count('GuardFunction') >= 2 and g_mat.count('for_iter') >= 2, g_mat


def test_custom_iter_traceback_getframe_and_f_locals_in_spliced_loop(monkeypatch) -> None:
    monkeypatch.setattr(testing, 'REFS_CALLS', 8)
    inlining_cfg = dc.replace(DEFAULT_INLINING_CONFIG, max_unconditional_callouts=2)
    ns = _ns()
    ci = ns['CustomIter']
    use_drain = ns['use_drain']
    use_drain_caught = ns['use_drain_caught']

    check(
        use_drain,
        [lambda: (ci([1, 2, 3]),)],
        [lambda: (ci([]),), lambda: (ci([5, 6], fail_at=1),)],
        inlining_config=inlining_cfg,
    )
    check(
        use_drain_caught,
        [lambda: (ci([1, 2, 3]),), lambda: (ci([1, 2, 3], fail_at=2),)],
        [lambda: (ci([10], fail_at=0),)],
        inlining_config=inlining_cfg,
    )

    # Exact traceback verification through spliced for-loop generic __next__
    def tb_names(fn, arg):
        try:
            fn(arg)
        except ValueError as exc:
            return [(f.name, f.lineno) for f in traceback.extract_tb(exc.__traceback__) if f.name != 'tb_names']
        raise AssertionError('did not raise')

    want_tb = tb_names(use_drain, ci([1, 2, 3], fail_at=2))
    assert [n for n, _ in want_tb] == ['use_drain', 'drain_iter', '__next__']

    want_mut = use_drain(ci([1, 2, 3], mutate_at=1))
    assert want_mut == 1005

    ns2 = _ns()
    ci2 = ns2['CustomIter']
    u2 = ns2['use_drain']
    with hir_session(inlining_config=inlining_cfg):
        drive(u2, [lambda: (ci2([1, 2, 3]),)])
        g = graph_of(u2)
        assert 'GuardFunction' in g and 'for_iter' in g and ' in drain_iter@' in g, g
        assert tb_names(u2, ci2([1, 2, 3], fail_at=2)) == want_tb

        it_insp = ci2([10, 20, 30], inspect_at=1)
        assert u2(it_insp) == 60
        assert len(it_insp.seen) == 1
        fname, flocs = it_insp.seen[0]
        assert fname == 'drain_iter' and flocs['acc'] == 10 and flocs['x'] == 10, it_insp.seen

        assert u2(ci2([1, 2, 3], mutate_at=1)) == want_mut


def test_del_during_spliced_loop_sees_frame_and_mutates_f_locals(monkeypatch) -> None:
    monkeypatch.setattr(testing, 'REFS_CALLS', 8)
    src = """
import sys


class Track:
    def __init__(self, tag, log, *, mutate=False):
        self.tag = tag
        self.log = log
        self.mutate = mutate

    def __del__(self):
        f = sys._getframe(1)
        self.log.append((self.tag, f.f_code.co_name, f.f_locals.get('acc')))
        if self.mutate:
            f.f_locals['acc'] = 500


def loop_overwrite(xs):
    acc = 0
    cur = None
    for x in xs:
        cur = x
        acc += 1
    return acc


def use_overwrite(xs):
    return loop_overwrite(xs)
"""
    ns = _ns(src, 'paal_hir_loop_del')
    track = ns['Track']
    use_ow = ns['use_overwrite']

    log_interp: list = []
    res_interp = use_ow(track(t, log_interp, mutate=(t == 'b')) for t in ('a', 'b', 'c'))
    assert res_interp == 501  # mutates acc=500 when 'b' is overwritten by 'c', then acc += 1 -> 501

    with hir_session():
        drive(use_ow, [lambda: ((track(t, []) for t in ('w1', 'w2')),)])
        g = graph_of(use_ow)
        assert 'GuardFunction' in g and 'Release' in g and ' in loop_overwrite@' in g, g
        log_jit: list = []
        res_jit = use_ow(track(t, log_jit, mutate=(t == 'b')) for t in ('a', 'b', 'c'))
        assert res_jit == res_interp
        assert log_jit == log_interp


def test_signal_in_spliced_while_loop_preserves_frame_and_catches_in_body() -> None:
    src = """
import os
import signal


def spin_catch(n):
    i = 0
    try:
        while i < n:
            if i == 100:
                os.kill(os.getpid(), signal.SIGUSR1)
            i += 1
        return i
    except RuntimeError as e:
        return ('caught', str(e), i)


def use_spin_catch(n):
    return spin_catch(n)
"""
    ns = _ns(src, 'paal_hir_loop_sig')
    seen_frames: list[tuple[str, int | None]] = []

    def handler(signum, frame):
        seen_frames.append((frame.f_code.co_name, frame.f_locals.get('i')))
        raise RuntimeError('sig_in_loop')

    prev = signal.signal(signal.SIGUSR1, handler)
    try:
        with hir_session():
            drive(ns['use_spin_catch'], [(5,)])
            g = graph_of(ns['use_spin_catch'])
            assert 'GuardFunction' in g and 'BackEdge' in g and ' in spin_catch@' in g, g
            res = ns['use_spin_catch'](500)
            assert res == ('caught', 'sig_in_loop', 100), res
            assert seen_frames == [('spin_catch', 100)], seen_frames
    finally:
        signal.signal(signal.SIGUSR1, prev)
