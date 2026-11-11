"""
A known call (docs/54): a CALL whose callee the plan pinned pushes the frame and runs it through the pinned code
state - no dispatch, no code-state lookup. The guard is the function's type and code and the self slot as expected;
anything else takes the general call. The callee's own tier-up still counts; the recursion limit still holds;
replacing the function's code misses the guard and stays correct.
"""
import dis
import sys

from .. import get_code_state
from .. import get_compiled_metadata
from ..testing import drive_to_optimized
from ..testing import jit_session
from ..testing import wait_jit_idle


_SRC = """
def leaf(x):
    try:
        return x + 1
    except Exception:
        raise

def other(x):
    try:
        return x - 1
    except Exception:
        raise

class C:
    def meth(self, x):
        try:
            return (self, x)
        except Exception:
            raise

def caller(x):
    return leaf(x)

def mcaller(c, x):
    return c.meth(x)

def rec(n):
    try:
        return rec(n + 1)
    except RecursionError:
        return n
"""


def _calls(fn):  # noqa: ANN001, ANN202
    return [i.offset for i in dis.get_instructions(fn) if i.opname == 'CALL']


def test_a_plain_function_call_is_known() -> None:
    ns: dict = {}
    exec(compile(_SRC, '<known>', 'exec'), ns)  # noqa: S102
    caller, leaf, other = ns['caller'], ns['leaf'], ns['other']
    with jit_session(threshold=1, specialize=True):
        drive_to_optimized(leaf, 1)  # (a callee the runtime has not compiled is not one its feedback can name)
        md = drive_to_optimized(caller, 1)
        for _ in range(8):  # (a caller that tiered up before its callee landed recompiles when it does)
            if md.get('known_calls'):
                break
            for _ in range(100):
                caller(1)
            wait_jit_idle()
            md = dict(get_compiled_metadata(caller) or {})
        assert md.get('known_calls') == tuple(_calls(caller)), md
        assert md.get('inlined') is None  # (the try block keeps the callee out of the inliner)
        for i in range(200):
            assert caller(i) == i + 1
        assert (get_compiled_metadata(leaf) or {}).get('kind') == 'optimized'
        before = sys.getrefcount(leaf)
        for i in range(200):
            assert caller(i) == i + 1
        assert sys.getrefcount(leaf) == before
        # the function's code replaced: the guard misses, the general call answers
        leaf.__code__ = other.__code__
        assert caller(5) == 4
        ns['leaf'] = other
        assert caller(5) == 4


def test_a_method_call_is_known() -> None:
    ns: dict = {}
    exec(compile(_SRC, '<known-method>', 'exec'), ns)  # noqa: S102
    mcaller, c = ns['mcaller'], ns['C']()
    with jit_session(threshold=1, specialize=True):
        drive_to_optimized(ns['C'].meth, c, 1)  # (the callee compiled first: only then can feedback name it)
        md = drive_to_optimized(mcaller, c, 1)
        for _ in range(8):
            if md.get('known_calls'):
                break
            for _ in range(100):
                mcaller(c, 1)
            wait_jit_idle()
            md = dict(get_compiled_metadata(mcaller) or {})
        assert md.get('known_calls') == tuple(_calls(mcaller)), md
        for i in range(200):
            assert mcaller(c, i) == (c, i)
        base = get_code_state(mcaller)['deopts']
        before = sys.getrefcount(c)
        for i in range(200):
            assert mcaller(c, i) == (c, i)
        assert get_code_state(mcaller)['deopts'] == base
        assert sys.getrefcount(c) == before
        # a different receiver type with a different method: the guard misses

        class D:
            def meth(self, x):  # noqa: ANN001, ANN202
                return x * 2
        assert mcaller(D(), 4) == 8


def test_recursion_through_known_calls_is_bounded() -> None:
    ns: dict = {}
    exec(compile(_SRC, '<known-rec>', 'exec'), ns)  # noqa: S102
    rec = ns['rec']
    with jit_session(threshold=1, specialize=True):
        for _ in range(3):
            rec(0)
            wait_jit_idle()
        md = dict(get_compiled_metadata(rec) or {})
        assert md.get('kind') == 'optimized' and md.get('known_calls'), md
        depth = rec(0)
        assert 100 < depth < sys.getrecursionlimit() + 50
