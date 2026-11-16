"""
A method call under an exception handler is spliced like any other (docs/71).

The planner looks for the CALL that consumes a method read's (function, self) pair, and used to give up at the first
instruction with an exception handler - an edge it does not follow. In a generator every instruction has one (the
handler that turns a StopIteration into a RuntimeError), and so does everything in a `try` or a `with`: there the
method plan was never made, the function-call plan left for the same CALL wanted a bound method the method cache
never pushes, and the callee was entered on every call - with no deopt to say so. A handler that unwinds the pair
away is no obstacle now; only one that would run with the pair still on the stack refuses.

And why a known callee is still called is in the caller's metadata (`inline_refused`), for the tools.
"""
import time
import typing as ta

import pytest

from .. import get_code_state
from .. import get_compiled_metadata
from ..api import get_default_engine
from ..testing import drive_to_optimized
from ..testing import jit_session
from ..testing import native_backend
from ..testing import wait_jit_idle


_SRC = """
class R:
    def __init__(self, indent):
        self._indent = indent
        self.seen = 0

    def pad(self):
        if not self._indent:
            return ''
        return self._indent

    def note(self, x):
        self.seen = x
        return x

    def gen(self, n):
        for i in range(n):
            yield self.pad()

    def tried(self, n):
        out = []
        for i in range(n):
            try:
                out.append(self.pad())
            except KeyError:
                out.append(None)
        return out

    def withed(self, n, cm):
        out = []
        for i in range(n):
            with cm:
                out.append(self.pad())
        return out

    def comp(self, n):
        return self.same([self.pad() for i in range(n)])

    def same(self, parts):
        return parts

    def stores(self, n):
        t = 0
        for i in range(n):
            t += self.note(i)
        return t


class Cm:
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def run_gen(r, n):
    return list(r.gen(n))
"""


@pytest.fixture(autouse=True)
def _native():  # noqa: ANN202
    if not native_backend():
        pytest.skip('no native backend for this arch')
    if get_default_engine() is not None:
        pytest.skip("the built-in engine's splices")


def _ns() -> dict:
    ns: dict = {}
    exec(compile(_SRC, '<under_handlers>', 'exec'), ns)  # noqa: S102
    return ns


def _entered(code, fn, *args) -> int:  # noqa: ANN001, ANN002
    before = get_code_state(code)['native_calls']
    fn(*args)
    return get_code_state(code)['native_calls'] - before


def _settles_at(code, want: int, fn, *args, timeout: float = 60.0) -> int:  # noqa: ANN001, ANN002
    # A caller's splice of a body waits on the callee's own feedback - a re-tier or two after its first optimizing
    # compile, however long the compile queue makes that: the entries a call of `fn` makes of `code`, once they are
    # `want` or the time is up.
    end = time.monotonic() + timeout
    while True:
        for _ in range(20):
            fn(*args)
        wait_jit_idle()
        n = _entered(code, fn, *args)
        if n == want or time.monotonic() > end:
            return n


@pytest.mark.parametrize('shape', ['gen', 'tried', 'withed'])
def test_a_method_call_under_a_handler_is_spliced(shape: str) -> None:
    ns = _ns()
    r = ns['R']('')
    pad = ns['R'].pad.__code__
    fn: ta.Callable[..., ta.Any]
    args: tuple[ta.Any, ...]
    with jit_session(threshold=1, specialize=True, call_stats=True):
        if shape == 'gen':
            fn, args, caller = ns['run_gen'], (r, 40), ns['R'].gen
        elif shape == 'tried':
            fn, args, caller = r.tried, (40,), ns['R'].tried
        else:
            fn, args, caller = r.withed, (40, ns['Cm']()), ns['R'].withed
        expect = fn(*args)
        assert expect == [''] * 40
        drive_to_optimized(fn, *args)
        # the body runs in the caller: the callee itself is not entered
        entered = _settles_at(pad, 0, fn, *args)
        md = get_compiled_metadata(caller)
        assert md is not None and md.get('kind') == 'optimized'
        assert entered == 0, (md.get('inlined'), md.get('inline_refused'))
        assert fn(*args) == expect


def test_a_handler_that_keeps_the_pair_is_not_followed() -> None:
    # `self.same([... for ...])`: the comprehension's handler runs with (same, self) still below it - the method
    # read's CALL is not looked for across it, and the call stays an ordinary one, with the right answer. (The
    # `self.pad()` inside the comprehension is above that handler's depth, and is spliced.)
    ns = _ns()
    r = ns['R']('')
    with jit_session(threshold=1, specialize=True, call_stats=True):
        assert r.comp(7) == [''] * 7
        drive_to_optimized(r.comp, 7)
        assert _settles_at(ns['R'].pad.__code__, 0, r.comp, 7) == 0
        assert r.comp(9) == [''] * 9
        assert _entered(ns['R'].same.__code__, r.comp, 7) == 1


def test_why_a_known_callee_is_still_called_is_recorded() -> None:
    ns = _ns()
    r = ns['R']('')
    with jit_session(threshold=1, specialize=True, call_stats=True):
        assert r.stores(10) == 45
        drive_to_optimized(r.stores, 10)
        for _ in range(60):
            r.stores(10)
        wait_jit_idle()
        md = get_compiled_metadata(ns['R'].stores)
        assert md is not None
        assert not md.get('inlined')
        refused = md.get('inline_refused')
        assert refused and list(refused.values()) == ['a method: its first block has STORE_ATTR'], refused
        assert r.stores(10) == 45 and r.seen == 9
