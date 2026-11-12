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
    while x is None:  # (a loop on its hot path: what keeps a callee out of the inliner - docs/62: a `try` no longer)
        pass
    return x + 1

def other(x):
    while x is None:
        pass
    return x - 1

class C:
    def meth(self, x):
        while x is None:
            pass
        return (self, x)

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
        assert md.get('inlined') is None  # (the loop keeps the callee out of the inliner)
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


_SRC_DEFAULTS = """
def leaf(x, y=10, z=(1, 2)):
    try:
        return (x, y, z)
    except Exception:
        raise

def one(a, b='dflt'):
    try:
        return (a, b)
    except Exception:
        raise

class C:
    def meth(self, x, tag=None):
        try:
            return (self, x, tag)
        except Exception:
            raise

def caller(x):
    return leaf(x)

def caller2(x, y):
    return leaf(x, y)

def plain_one(x):
    return one(x)

def mcaller(c, x):
    return c.meth(x)
"""


def _known(fn, *args):  # noqa: ANN001, ANN002, ANN202
    md = drive_to_optimized(fn, *args)
    for _ in range(8):  # (a caller that tiered up before its callee landed recompiles when it does)
        if md.get('known_calls'):
            break
        for _ in range(100):
            fn(*args)
        wait_jit_idle()
        md = dict(get_compiled_metadata(fn) or {})
    return md


def _outcome(fn, *args):  # noqa: ANN001, ANN002, ANN202
    try:
        return 'ok', fn(*args)
    except Exception as e:  # noqa: BLE001
        return type(e).__name__, str(e)


def test_a_call_leaving_defaults_is_known() -> None:
    # docs/55: parameters the arguments do not reach are filled from the function's __defaults__ at the call - read
    # then, so a replaced tuple is honoured, and one too short is the interpreter's TypeError
    ns: dict = {}
    exec(compile(_SRC_DEFAULTS, '<known-defaults>', 'exec'), ns)  # noqa: S102
    ref: dict = {}
    exec(compile(_SRC_DEFAULTS, '<known-defaults>', 'exec'), ref)  # noqa: S102
    caller, caller2, leaf = ns['caller'], ns['caller2'], ns['leaf']
    with jit_session(threshold=1, specialize=True):
        drive_to_optimized(leaf, 1)
        md = _known(caller, 1)
        md2 = _known(caller2, 1, 2)
        assert md.get('known_calls') == tuple(_calls(caller)), md
        assert md2.get('known_calls') == tuple(_calls(caller2)), md2
        assert md.get('inlined') is None
        z = leaf.__defaults__[1]
        for i in range(200):
            assert caller(i) == (i, 10, z)
            assert caller2(i, 'y') == (i, 'y', z)
        wait_jit_idle()
        before = (sys.getrefcount(z), sys.getrefcount(leaf))
        for i in range(500):
            assert caller(i) == (i, 10, z)
            assert caller2(i, 'y') == (i, 'y', z)
        assert (sys.getrefcount(z), sys.getrefcount(leaf)) == before
        # the defaults replaced: read at the call
        leaf.__defaults__ = ('a', 'b')
        assert caller(1) == (1, 'a', 'b')
        assert caller2(1, 2) == (1, 2, 'b')
        # too few: the general call raises what the interpreter raises
        leaf.__defaults__ = None
        ref['leaf'].__defaults__ = None
        assert _outcome(caller, 1) == _outcome(ref['caller'], 1)
        assert _outcome(caller, 1)[0] == 'TypeError'
        leaf.__defaults__ = (10, z)
        assert caller(3) == (3, 10, z)


def test_defaults_with_and_without_a_self() -> None:
    # a function called with one default left has the argument count of a method called exactly: the exact plan's
    # guard on the self slot sends it to the entry that binds defaults, not to the general call (docs/55)
    ns: dict = {}
    exec(compile(_SRC_DEFAULTS, '<known-defaults-self>', 'exec'), ns)  # noqa: S102
    plain_one, mcaller, c = ns['plain_one'], ns['mcaller'], ns['C']()
    with jit_session(threshold=1, specialize=True):
        drive_to_optimized(ns['one'], 1)
        drive_to_optimized(ns['C'].meth, c, 1)
        md = _known(plain_one, 1)
        mmd = _known(mcaller, c, 1)
        assert md.get('known_calls') == tuple(_calls(plain_one)), md
        assert mmd.get('known_calls') == tuple(_calls(mcaller)), mmd
        base = (get_code_state(plain_one)['deopts'], get_code_state(mcaller)['deopts'])
        before = sys.getrefcount(c)
        for i in range(300):
            assert plain_one(i) == (i, 'dflt')
            assert mcaller(c, i) == (c, i, None)
        assert (get_code_state(plain_one)['deopts'], get_code_state(mcaller)['deopts']) == base
        assert sys.getrefcount(c) == before
        ns['one'].__defaults__ = ('other',)
        assert plain_one(1) == (1, 'other')
