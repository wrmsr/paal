"""
Nested inlining (docs/44): a call inside an inlined body, itself inlined - `work -> top -> mid -> leaf` spliced into one
loop body. A body may now read globals: through its own cache cells, guarded by the callee's globals and builtins being
the running frame's; a cell miss refills the cell (no Python runs) and is the inline deopt. A nested call's guard miss
is the outermost call's inline deopt - the interpreter re-runs it, so every rebinding, deletion and foreign-globals
case here must give the interpreter's answer. Plus the returned-borrow fix: a body returning its argument hands back
a strong reference.
"""
import builtins
import sys
import time
import types

import pytest

from .. import get_compiled_metadata
from ..testing import drive_to_optimized
from ..testing import jit_session
from ..testing import native_backend


##


_SRC = """
K = 10

def leaf(x):
    return x + 1

def mid(x):
    return leaf(x) * 2

def top(x):
    return mid(x) - 3

def work(n):
    s = 0
    for i in range(n):
        s += top(i)
    return s

def chain_on(xs):
    s = 0
    for x in xs:
        s += top(x)
    return s

def kleaf(x):
    return x + K

def kwork(n):
    s = 0
    for i in range(n):
        s += kleaf(i)
    return s

def bleaf(x):
    return x + PAAL_TEST_BUILTIN

def bwork(n):
    s = 0
    for i in range(n):
        s += bleaf(i)
    return s

def ident(o):
    return o

def wrap(o):
    return ident(o)

def keep(n, f):
    acc = []
    for i in range(n):
        acc.append(wrap([i, i]))
        acc.append(wrap(f))
    return acc
"""


def _make() -> dict:
    ns: dict = {}
    exec(compile(_SRC, '<inline_nested>', 'exec'), ns)  # noqa: S102
    return ns


def _expected_work(n: int) -> int:
    return sum((i + 1) * 2 - 3 for i in range(n))


def _settle(ns: dict, fn_name: str, callees: tuple[str, ...], *args) -> dict:  # noqa: ANN002
    # the callees first (their CALL-site feedback is what the nested plans come from), then the caller - past any
    # pending re-tier - until its nested inlines are in
    for name in callees:
        for _ in range(100):
            ns[name](*((3,) if name != 'ident' else ([3],)))
    fn = ns[fn_name]
    md = dict(drive_to_optimized(fn, *args))
    deadline = time.monotonic() + 60.0
    while (md.get('inline_pending') or not md.get('inline_nested')) and time.monotonic() < deadline:
        for _ in range(50):
            fn(*args)
        time.sleep(0.01)
        md = dict(get_compiled_metadata(fn) or {})
    return md


@pytest.fixture(autouse=True)
def _native():  # noqa: ANN202
    if not native_backend():
        pytest.skip('no native backend for this arch')


def test_a_call_chain_is_inlined_whole() -> None:
    ns = _make()
    with jit_session(threshold=1, specialize=True):
        md = _settle(ns, 'work', ('leaf', 'mid', 'top'), 50)
        assert md.get('inline_nested'), md
        assert list(md['inline_nested'].values()) == [2], md  # mid inside top, leaf inside mid
        for n in (0, 1, 50, 300):
            assert ns['work'](n) == _expected_work(n)


def test_rebinding_or_deleting_a_global_down_the_chain_is_seen() -> None:
    ns = _make()
    with jit_session(threshold=1, specialize=True):
        _settle(ns, 'work', ('leaf', 'mid', 'top'), 50)
        assert ns['work'](50) == _expected_work(50)

        leaf = ns['leaf']
        ns['leaf'] = lambda x: x + 100  # the innermost body's global: its nested guard misses (another code)
        assert ns['work'](20) == sum((i + 100) * 2 - 3 for i in range(20))
        ns['leaf'] = leaf
        assert ns['work'](20) == _expected_work(20)

        mid = ns['mid']
        ns['mid'] = lambda x: -x  # the middle: another code object
        assert ns['work'](20) == sum(-i - 3 for i in range(20))
        ns['mid'] = mid

        # the same code object under a new function: still the planned body (same globals)
        ns['leaf'] = types.FunctionType(leaf.__code__, ns, 'leaf')
        assert ns['work'](20) == _expected_work(20)
        ns['leaf'] = leaf

        del ns['leaf']  # deleted: the cell misses, the interpreter re-runs the call and raises
        with pytest.raises(NameError, match="'leaf'"):
            ns['work'](5)
        ns['leaf'] = leaf
        ns['extra_name'] = 1  # a new key: the globals' keys version moves under every cell
        for n in (5, 50):
            assert ns['work'](n) == _expected_work(n)


def test_the_same_code_under_other_globals_is_not_inlined_against_the_frames() -> None:
    ns = _make()
    with jit_session(threshold=1, specialize=True):
        _settle(ns, 'work', ('leaf', 'mid', 'top'), 50)
        other = dict(ns)
        other['leaf'] = lambda x: x * 1000
        # top's code with other globals: its body's `mid` (and mid's `leaf`) must come from `other`
        ns['top'] = types.FunctionType(ns['top'].__code__, other, 'top')
        other['mid'] = types.FunctionType(ns['mid'].__code__, other, 'mid')
        assert ns['work'](20) == sum(i * 1000 * 2 - 3 for i in range(20))


def test_a_global_constant_and_a_builtin_read_inside_a_body() -> None:
    ns = _make()
    builtins.PAAL_TEST_BUILTIN = 7  # type: ignore[attr-defined]
    try:
        with jit_session(threshold=1, specialize=True):
            for name, callee in (('kwork', 'kleaf'), ('bwork', 'bleaf')):
                for _ in range(100):
                    ns[callee](3)
                md = dict(drive_to_optimized(ns[name], 30))
                deadline = time.monotonic() + 60.0
                while (md.get('inline_pending') or not md.get('inlined')) and time.monotonic() < deadline:
                    ns[name](30)
                    md = dict(get_compiled_metadata(ns[name]) or {})
                assert md.get('inlined'), (name, md)

            assert ns['kwork'](30) == sum(i + 10 for i in range(30))
            ns['K'] = 20  # rebound in place: the cell's entry stays, the value is read fresh
            assert ns['kwork'](30) == sum(i + 20 for i in range(30))

            assert ns['bwork'](30) == sum(i + 7 for i in range(30))
            builtins.PAAL_TEST_BUILTIN = 8  # type: ignore[attr-defined]
            assert ns['bwork'](30) == sum(i + 8 for i in range(30))
            ns['PAAL_TEST_BUILTIN'] = 100  # now shadowed by a module global
            assert ns['bwork'](30) == sum(i + 100 for i in range(30))
            del ns['PAAL_TEST_BUILTIN']
            assert ns['bwork'](30) == sum(i + 8 for i in range(30))
            del builtins.PAAL_TEST_BUILTIN  # type: ignore[attr-defined]
            with pytest.raises(NameError, match='PAAL_TEST_BUILTIN'):
                ns['bwork'](3)
    finally:
        if hasattr(builtins, 'PAAL_TEST_BUILTIN'):
            del builtins.PAAL_TEST_BUILTIN


def test_a_body_returning_its_argument_hands_back_a_strong_reference() -> None:
    # `return o` is a borrow of the argument; the caller then closes the arguments - for a temporary, the last other
    # reference. The result must be its own (the doc-43 function-call plans had it dangle); a deferred object (a
    # function) likewise, as a nested body's result lives in scratch.
    ns = _make()
    f = ns['leaf']
    expected = ns['keep'](30, f)
    refs_f = sys.getrefcount(f)
    with jit_session(threshold=1, specialize=True):
        md = _settle(ns, 'keep', ('ident', 'wrap'), 5, f)
        assert md.get('inlined'), md
        for _ in range(3):
            got = ns['keep'](300, f)
            junk = [[k, k, k] for k in range(2000)]  # reuse any freed list's memory
            assert got[:60] == expected
            assert all(got[2 * i] == [i, i] and got[2 * i + 1] is f for i in range(300))
            assert [sys.getrefcount(x) for x in got[:20:2]] == [sys.getrefcount(x) for x in expected[:20:2]]
            del got, junk
    assert sys.getrefcount(f) == refs_f


def test_a_forwarded_unboxed_result_meets_every_deopt() -> None:
    # leaf's and mid's results reach their enclosing bodies unboxed (docs/44): every way the enclosing arithmetic or the
    # caller then deopts - leaving the compact range at each level, a float, a bool, a TypeError - must materialize them
    ns, ref = _make(), _make()
    with jit_session(threshold=1, specialize=True):
        md = _settle(ns, 'chain_on', ('leaf', 'mid', 'top'), list(range(50)))
        assert md.get('inline_nested'), md
        for xs in (
            list(range(50)),
            [2 ** 29 - 2, 2 ** 29 - 1, 2 ** 29, 2 ** 30],  # leaf's +1, mid's *2, top's -3 cross the compact limit
            [-(2 ** 29), -(2 ** 30) + 1],
            [3, 10 ** 20, 4],
            [1, 2.5, 3],
            [True, False, 7],
            [],
        ):
            assert ns['chain_on'](xs) == ref['chain_on'](xs), xs
        with pytest.raises(TypeError):
            ns['chain_on']([1, None])
        assert ns['chain_on'](list(range(50))) == ref['chain_on'](list(range(50)))
