# ruff: noqa: ANN001, ANN201, ANN202, ANN204, S101
"""
FOR_ITER as this engine lowers it (paal.hir.lowering.loops): the step of the loop there is - a list's, a tuple's, a
range's in line, a generator's through the stub, by what the profile saw the loop made over - with the runtime's
step behind it for whatever comes instead. Held to the interpreter with each kind of loop handed every other kind
of iterable, an iterator that raises, one that looks at the frame, a list that changes under the loop.
"""
import pytest

from ..testing import check
from ..testing import drive
from ..testing import graph_of
from ..testing import hir_session


##


_SRC = """
import sys


def total(xs):
    n = 0
    for x in xs:
        n += x
    return n


def pairs(xs):
    out = []
    for i, x in enumerate(xs):
        out.append((i, x))
    return out


def nested(rows):
    n = 0
    for row in rows:
        for x in row:
            n += x
    return n


def counted(n):
    t = 0
    for i in range(n):
        t += i
    return t


def stepped(a, b, c):
    out = []
    for i in range(a, b, c):
        out.append(i)
    return out


def early(xs, stop):
    seen = []
    for x in xs:
        if x == stop:
            break
        seen.append(x)
    else:
        seen.append('all')
    return seen


def grows(xs):
    n = 0
    for x in xs:
        n += 1
        if len(xs) < 6:
            xs.append(x)
    return n, xs


def shrinks(xs):
    seen = []
    for x in xs:
        seen.append(x)
        if xs:
            xs.pop()
    return seen


def caught(xs):
    n = 0
    try:
        for x in xs:
            n += x
    except (TypeError, ValueError, KeyError) as e:
        return n, type(e).__name__
    return n, None


def pending(xs, k):
    # a machine number held across the step: written back before a step that may run Python
    n = k * 2
    for x in xs:
        n = n + 1
    return n


def kept(xs):
    it = iter(xs)
    first = []
    for x in it:
        first.append(x)
        break
    return first, list(it)


class Counting:
    def __init__(self, n, fail_at=None):
        self.i, self.n, self.fail_at = 0, n, fail_at

    def __iter__(self):
        return self

    def __next__(self):
        if self.i == self.fail_at:
            raise KeyError(self.i)
        if self.i >= self.n:
            raise StopIteration
        self.i += 1
        return self.i


class Peeking:
    # an iterator that looks at the frame of the loop it is stepped by
    def __init__(self, n):
        self.i, self.n, self.saw = 0, n, []

    def __iter__(self):
        return self

    def __next__(self):
        if self.i >= self.n:
            raise StopIteration
        self.i += 1
        self.saw.append(sorted(sys._getframe(1).f_locals))
        return self.i


class Writing(Peeking):
    # ... and one that writes one of its locals
    def __next__(self):
        value = super().__next__()
        sys._getframe(1).f_locals['n'] = 100
        return value


def gen(n):
    for i in range(n):
        yield i * 3
"""


def _ns() -> dict:
    ns: dict = {'__name__': 'paal_hir_loops'}
    exec(compile(_SRC, '<hir-loops>', 'exec'), ns)  # noqa: S102
    return ns


# each loop made over one kind as it is profiled, then handed the others
def _others(ns: dict) -> list:
    counting, gen = ns['Counting'], ns['gen']
    return [
        ([1, 2, 3],), ((4, 5),), (range(4),), (range(2 ** 40, 2 ** 40 + 3),), ({1: 'a', 2: 'b'},), ({7, 8},),
        (b'ab',), ([],), ((),), (range(0),), (None,), (3,), ([1, 'a'],),
        lambda: (gen(4),), lambda: (counting(3),), lambda: (counting(5, fail_at=2),), lambda: (iter([1, 2]),),
        lambda: ({1: 2}.keys(),), lambda: (map(abs, [-1, 2]),),
    ]


@pytest.mark.parametrize('kind', ['list', 'tuple', 'range', 'generator', 'dict', 'iterator'])
def test_a_loop_profiled_over_one_kind_takes_every_other(kind) -> None:
    ns = _ns()
    by_kind: dict[str, list] = {
        'list': [([1, 2, 3],)],
        'tuple': [((1, 2, 3),)],
        'range': [(range(5),)],
        'generator': [lambda: (ns['gen'](4),)],
        'dict': [({1: 'a', 2: 'b'},)],
        'iterator': [lambda: (ns['Counting'](3),)],
    }
    typical = by_kind[kind]
    check(ns['caught'], typical, _others(ns))


def test_loops_are_the_interpreters_on_every_way_out() -> None:
    ns = _ns()
    counting, peeking, writing = ns['Counting'], ns['Peeking'], ns['Writing']
    cases: list[tuple[str, list, list]] = [
        ('total', [([1, 2, 3],)], [((1.5, 2),), ([],), (range(3),), (None,), ([1, 'a'],)]),
        ('pairs', [(['a', 'b'],)], [((),), ('xy',), (None,)]),
        ('nested', [([[1, 2], [3]],)], [(((1,), (2, 3)),), ([[1], range(3)],), ([[1], None],), ([],)]),
        ('counted', [(10,)], [(0,), (-3,), (2 ** 20,), (2.5,)]),
        ('stepped', [(0, 10, 3)], [(10, 0, -4), (0, 0, 1), (5, 2 ** 40 + 5, 2 ** 39), (0, 3, 0)]),
        ('early', [([1, 2, 3], 2)], [([1, 2, 3], 9), ([], 1), ((1, 2), 1), (range(5), 3)]),
        ('grows', [lambda: ([1, 2],)], [lambda: ([],), lambda: ([1, 2, 3, 4, 5, 6, 7],)]),
        ('shrinks', [lambda: ([1, 2, 3, 4, 5],)], [lambda: ([],), lambda: ([1],)]),
        ('pending', [([1, 2, 3], 5)], [
            lambda: (counting(4), 2), lambda: (peeking(2), 3), lambda: (writing(3), 1), ((), 2.5), (None, 1)]),
        ('kept', [([1, 2, 3],)], [((1, 2),), (range(4),), ([],), lambda: (counting(3),)]),
    ]
    for name, typical, others in cases:
        check(ns[name], typical, others)


def test_an_iterator_that_looks_at_the_loops_frame_sees_its_locals() -> None:
    ns = _ns()
    pending, peeking = ns['pending'], ns['Peeking']
    want = peeking(3)
    assert pending(want, 5) == 13
    with hir_session():
        drive(pending, [([1, 2, 3], 5)])
        seen = peeking(3)
        assert pending(seen, 5) == 13
        assert seen.saw == want.saw  # (every local there, each step: the pending one written back before it)


@pytest.mark.parametrize(('name', 'typical', 'kind'), [
    ('total', [([1, 2, 3],)], 'list'),
    ('early', [((1, 2, 3), 2)], 'tuple'),
    ('counted', [(10,)], 'range'),
])
def test_the_step_is_the_one_for_what_the_loop_was_seen_made_over(name, typical, kind) -> None:
    fn = _ns()[name]
    with hir_session():
        drive(fn, typical)
        graph = graph_of(fn)
    assert f'for_iter {kind}' in graph, graph


def test_a_signal_on_the_way_round_a_loop_reads_and_writes_its_locals() -> None:
    # the back-edge's periodic check is this engine's (ops.BackEdge): locals held as machine numbers are written
    # back before the handler runs, and what the handler writes through the frame is what the loop goes on with
    import signal
    import time

    src = """
def spin(n):
    total = 0
    i = 0
    while i < n:
        total += i
        i += 1
    return total, i, n
"""
    ns: dict = {'__name__': 'paal_hir_loops_signal'}
    exec(compile(src, '<hir-loops-signal>', 'exec'), ns)  # noqa: S102
    spin = ns['spin']
    seen: list = []

    def handler(signum, frame):
        while frame is not None and frame.f_code.co_name != 'spin':
            frame = frame.f_back
        if frame is None:
            return
        seen.append((frame.f_locals['i'], frame.f_locals['total']))
        frame.f_locals['n'] = frame.f_locals['i']  # (the loop's bound: it ends at the next test)

    old = signal.signal(signal.SIGALRM, handler)
    try:
        with hir_session():
            drive(spin, [(2000,)])
            assert spin(1000) == (499500, 1000, 1000)
            signal.setitimer(signal.ITIMER_REAL, 0.05)
            began = time.monotonic()
            total, i, n = spin(10 ** 12)  # (hours, unless the handler's write is seen)
            assert time.monotonic() - began < 30
            assert seen and seen[-1][0] == n == i < 10 ** 12, (seen, i, n)
            assert total == i * (i - 1) // 2 == seen[-1][1]
            assert spin(1000) == (499500, 1000, 1000)
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, old)


def test_flagged_pending_local_join_with_materialized_arm():
    """
    A loop-carried local that is conditionally assigned an int inside a loop (carrying a live flag) can meet an arm
    where that same local was materialized by a call before the loop back-edge (as in docutils StringList.get_indented).
    The join must not form a non-null Rep.REF phi from a flagged pending local and then emit an unchecked UnboxInt.
    """

    def work(lines, block_indent):
        indent = block_indent
        end = 0
        last = len(lines)
        while end < last:
            line = lines[end]
            stripped = line.lstrip()
            if not stripped:
                pass
            elif block_indent is None:
                line_indent = len(line) - len(stripped)
                if indent is None:
                    indent = line_indent
                else:
                    indent = min(indent, line_indent)
            end += 1
        return indent, end

    cases = [
        (['  a', '    b', '  c'], None),
        (['', '  a', ''], None),
        (['  a', '  b'], 2),
        (['', ''], 2),
        (['', '  a', '    b'], None),
    ]
    expected = [work(*c) for c in cases]
    with hir_session():
        # Warm with block_indent=None first so line_indent is profiled as int and min() forces materialization.
        drive(work, [(['  a', '    b', '  c'], None)])
        for case, exp in zip(cases, expected):
            assert work(*case) == exp


def test_exhausted_list_iter_wrapped_in_map_and_filter():
    """
    CPython 3.15t `listiter_next` (and PAAL's compiled `list_iterator` `FOR_ITER`) marks a list_iterator exhausted by
    setting it_index = -1 without clearing it_seq. paal/llpy iterator fast paths (used by map/filter/list/all/any/sum)
    must compare it_index unsigned against ob_size so re-stepping an exhausted iterator never reads ob_item[-1].
    """

    def drain(xs):
        total = 0
        for x in xs:
            total += x
        return total

    def drain_map(it):
        total = 0
        for x in map(abs, it):
            total += x
        return total

    def drain_filter(it):
        out = 0
        for x in filter(bool, it):
            out += x
        return out

    with hir_session():
        drive(drain, [([-1, 2, -3],)])
        drive(drain_map, [(iter([-1, 2]),)])
        drive(drain_filter, [(iter([0, 3, -1]),)])

        # Exhaust list_iterator via compiled FOR_ITER_LIST (leaves it_index == -1, it_seq != NULL),
        # then feed the exhausted iterator into map/filter/ll builtins.
        li = iter([-1, 2, -3])
        assert drain(li) == -2
        assert drain_map(li) == 0
        assert drain_filter(li) == 0
        assert list(map(abs, li)) == []
        assert all(map(bool, li)) is True
        assert any(map(bool, li)) is False

        # Re-stepping the same map/filter object after exhaustion must stay empty and never crash.
        m = map(abs, [-1, 2])
        assert drain(m) == 3
        for _ in range(8):
            assert drain(m) == 0
            assert list(m) == []
        f = filter(bool, [0, 3, 0, -4])
        assert drain(f) == -1
        for _ in range(8):
            assert drain(f) == 0
            assert list(f) == []


def test_loop_local_int_unboxed_with_cold_call_store():
    """
    A loop-carried integer counter updated both by hot arithmetic (`pos += 1`) and a cold call/unpack
    (`pos, extra = step(pos)`) stays unboxed (`Rep.INT`) across the hot loop while still deopting cleanly
    if the cold call ever returns a non-int.
    """

    def step(p):
        return p + 2, 10

    def step_float_end(p):
        return p + 10.5, 1

    def step_float_err(p):
        return p + 1.5, 1

    def scan(s, fn):
        pos = 0
        total = 0
        n = len(s)
        while pos < n:
            c = s[pos]
            if c == '\\':
                pos, extra = fn(pos)
                total += extra
                continue
            total += 1
            pos += 1
        return pos, total

    with hir_session(direct_entries=True):
        drive(scan, [('abcdefg', step), ('ab\\cd\\ef', step)])
        g = graph_of(scan)
        # The hot loop uses unboxed int ops and doesn't materialize `pos` on the hot arithmetic path.
        assert 'IntBinary add' in g and 'phi ' in g, g
        assert scan('a\\bc\\d', step) == (6, 22)
        assert scan('hello', step) == (5, 5)
        # Cold call returning float triggers clean deopt on UnboxInt.
        assert scan('a\\bc', step_float_end) == (11.5, 2)
        with pytest.raises(TypeError):
            scan('a\\bc', step_float_err)
