"""
Loop optimization end-to-end tests: loops with arithmetic, floats, branches, nested loops, and calls must match the
interpreter on the fast path AND on every deopt/exit edge.
"""
import pytest

from .. import install
from .. import shutdown
from ..testing import drive_to_optimized


##


def _native() -> bool:
    from .. import _rt
    return _rt.get_build_info()['machine'] in ('arm64', 'amd64')


def _make(src: str):  # noqa: ANN202
    ns: dict = {}
    exec(src, ns)  # noqa: S102
    return ns['work']


def _drive_to_optimized(fn, *args, deadline_s: float = 60.0) -> dict:  # noqa: ANN001, ANN002
    return dict(drive_to_optimized(fn, *args, timeout=deadline_s))


# a carried loop returning (s, i) so the post-loop LOCAL state is checked, not just a single value.
_CARRIED = (
    'def work(n, b):\n'
    '    s = 0\n'
    '    i = 0\n'
    '    while i < n:\n'
    '        s = s + b - 1\n'
    '        i = i + 1\n'
    '    return (s, i)\n'
)


def test_carried_loop_matches_interpreter_on_fast_path() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')
    ref = _make(_CARRIED)
    install(threshold=1)
    try:
        work = _make(_CARRIED)
        _drive_to_optimized(work, 30, 2)
        for args in [(0, 5), (1, 5), (30, 2), (30, -3), (100, 1)]:  # incl. n=0 (loop body never runs)
            assert work(*args) == ref(*args), args
    finally:
        shutdown()


def test_carried_loop_overflow_deopts_correctly() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')
    # s = s + b - 1 with a large b drives s out of the compact range mid-loop -> the body binop deopts to ceval, which
    # must resume a fully-boxed frame (carried s, i reboxed). The result stays exactly right past the boundary.
    ref = _make(_CARRIED)
    install(threshold=1)
    try:
        work = _make(_CARRIED)
        _drive_to_optimized(work, 30, 2)
        for args in [(50, 2 ** 20), (200, 10 ** 7), (1000, 2 ** 30)]:
            assert work(*args) == ref(*args), args
    finally:
        shutdown()


def test_carried_loop_noninteger_condition_deopts_correctly() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')
    # the loop condition `i < n` compares the carried counter against n; when n is a float the compare-guard misses and
    # must deopt (flushing the carried locals) rather than miscompile. (Python's int < float is well-defined.)
    src = 'def work(n):\n s=0\n i=0\n while i<n:\n  s=s+i-1\n  i=i+1\n return (s, i)\n'
    ref = _make(src)
    install(threshold=1)
    try:
        work = _make(src)
        _drive_to_optimized(work, 30)
        assert work(20) == ref(20)          # int n -> fast path
        assert work(5.5) == ref(5.5)        # float n -> compare-guard deopt, loop still runs to 6
        assert work(0) == ref(0)            # never enters
        assert work(-3.0) == ref(-3.0)      # float, never enters
    finally:
        shutdown()


def test_carried_float_accumulator_matches_interpreter() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')
    # s is a carried *double* accumulator; i a carried int counter. Both reboxed only on the way out (return checks s).
    src = 'def work(n, a):\n s=0.0\n i=0\n while i<n:\n  s=s+a-0.5\n  i=i+1\n return (s, i)\n'
    ref = _make(src)
    install(threshold=1)
    try:
        work = _make(src)
        _drive_to_optimized(work, 30, 1.5)
        for args in [(0, 1.5), (1, 1.5), (30, 2.25), (30, -4.0), (100, 0.1)]:
            assert work(*args) == ref(*args), args
        assert work(30, 3) == ref(30, 3)     # int a -> s=s+a is float+int (mixed, generic) but still exactly right
    finally:
        shutdown()


def test_break_loop_is_correct_end_to_end() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')
    src = 'def work(n):\n s=0\n i=0\n while i<n:\n  s=s+i\n  if s>1000:\n   break\n  i=i+1\n return (s, i)\n'
    ref = _make(src)
    install(threshold=1)
    try:
        work = _make(src)
        _drive_to_optimized(work, 100)
        for n in [0, 5, 50, 100, 500]:
            assert work(n) == ref(n), n
    finally:
        shutdown()


def test_carried_guarded_loop_both_branches() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')
    src = ('def work(n, b):\n s=0\n i=0\n while i<n:\n'
           '  if i>3:\n   s=s+b\n  else:\n   s=s-b+1\n  i=i+1\n return (s, i)\n')
    ref = _make(src)
    install(threshold=1)
    try:
        work = _make(src)
        _drive_to_optimized(work, 8, 2)
        for args in [(0, 2), (4, 2), (8, -3), (50, 7), (8, 2 ** 30)]:  # last: overflow deopt inside a branch
            assert work(*args) == ref(*args), args
    finally:
        shutdown()


def test_carried_one_sided_guard() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')
    # s updated only on the if-path; the else-path must leave s untouched and still correct.
    src = 'def work(n, b):\n s=0\n i=0\n while i<n:\n  if i>3:\n   s=s+b\n  i=i+1\n return (s, i)\n'
    ref = _make(src)
    install(threshold=1)
    try:
        work = _make(src)
        _drive_to_optimized(work, 8, 2)
        for args in [(0, 5), (4, 5), (8, 5), (50, -2), (8, 2 ** 30)]:
            assert work(*args) == ref(*args), args
    finally:
        shutdown()


def test_nested_loop_matches_interpreter() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')
    src = ('def work(n, m, b):\n s=0\n i=0\n j=0\n while i<n:\n  j=0\n  while j<m:\n'
           '   s=s+i*b-j\n   j=j+1\n  i=i+1\n return (s, i, j)\n')   # returns the inner counter j too
    ref = _make(src)
    install(threshold=1)
    try:
        work = _make(src)
        _drive_to_optimized(work, 4, 4, 2)
        for args in [(0, 0, 2), (1, 1, 3), (4, 4, 2), (10, 5, -3), (4, 4, 2 ** 30)]:  # last: inner-loop overflow deopt
            assert work(*args) == ref(*args), args
    finally:
        shutdown()


_CALL_SRC = (
    'class P:\n'
    '    __slots__ = ("x",)\n'
    '    def __init__(self, x): self.x = x\n'
    '    def step(self): return self.x * 3 - 1\n'
    'def work(o, n):\n'
    '    s = 0\n'
    '    i = 0\n'
    '    while i < n:\n'
    '        s = s + o.step()\n'
    '        i = i + 1\n'
    '    return (s, i)\n'
)


def test_carried_call_loop_matches_interpreter() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')
    ns: dict = {}
    exec(_CALL_SRC, ns)  # noqa: S102
    p_cls, work = ns['P'], ns['work']
    ref_ns: dict = {}
    exec(_CALL_SRC, ref_ns)  # noqa: S102
    ref = ref_ns['work']

    install(threshold=1)
    try:
        _drive_to_optimized(work, p_cls(3), 20)
        for x, n in [(3, 50), (-7, 20), (0, 5), (1000, 3), (0, 0)]:  # incl. never-entered
            assert work(p_cls(x), n) == ref(ref_ns['P'](x), n), (x, n)
    finally:
        shutdown()


def test_carried_call_loop_flush_edges_match_interpreter() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')
    ns: dict = {}
    exec(_CALL_SRC, ns)  # noqa: S102
    p_cls, work = ns['P'], ns['work']
    ref_ns: dict = {}
    exec(_CALL_SRC, ref_ns)  # noqa: S102
    ref, ref_p = ref_ns['work'], ref_ns['P']

    class _Other:  # a different receiver type: the cache guard misses on iteration 1
        __slots__ = ('x',)

        def __init__(self, x) -> None:  # noqa: ANN001
            self.x = x

        def step(self):  # noqa: ANN202
            return self.x + 1000

    install(threshold=1)
    try:
        _drive_to_optimized(work, p_cls(3), 20)
        # mid-loop overflow of s: x*3-1 sized so s crosses the compact bound partway through the loop
        big = (1 << 30) // 8
        assert work(p_cls(big), 20) == ref(ref_p(big), 20)
        # body deopts: non-compact int, float, and an error shape (str -> TypeError from the sub)
        assert work(p_cls(10**30), 5) == ref(ref_p(10**30), 5)
        assert work(p_cls(2.5), 5) == ref(ref_p(2.5), 5)
        with pytest.raises(TypeError):
            work(p_cls('ab'), 5)
        # a different receiver type: in-region cache miss -> flush + deopt; ceval runs the loop correctly
        o = _Other(4)
        assert work(o, 10) == (10 * 1004, 10)
        # and the fast path is healthy after every off-path shape
        assert work(p_cls(5), 8) == ref(ref_p(5), 8)
    finally:
        shutdown()


def test_call_region_carried_with_a_pure_property_in_the_body() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')
    src = (
        'class Q:\n'
        '    __slots__ = ("_x",)\n'
        '    def __init__(self, x): self._x = x\n'
        '    @property\n'
        '    def x(self): return self._x + 100\n'
        '    def step(self): return self.x * 3 - 1\n'
        'def work(o, n):\n'
        '    s = 0\n'
        '    i = 0\n'
        '    while i < n:\n'
        '        s = s + o.step()\n'
        '        i = i + 1\n'
        '    return (s, i)\n'
    )
    ns: dict = {}
    exec(src, ns)  # noqa: S102
    q_cls, work = ns['Q'], ns['work']

    install(threshold=1)
    try:
        _drive_to_optimized(work, q_cls(3), 20)
        for x, n in [(3, 10), (-7, 5)]:
            assert work(q_cls(x), n) == (n * ((x + 100) * 3 - 1), n), (x, n)
    finally:
        shutdown()
