"""
Inlined bodies with a cold path, and bound-method callees (docs/50). `check.not_none(x)` is `if x is None: raise ...;
return x` on a bound method of a module-global instance: the hot path is spliced into the caller, the raise path is
the inline deopt (the interpreter re-runs the call and raises, with the callee's frame in the traceback). Results,
exceptions and tracebacks against the interpreter; references balanced; what is refused stays refused.
"""
import gc
import sys
import traceback

import pytest

from .. import _rt
from .. import get_code_state
from ..testing import drive_to_optimized
from ..testing import jit_session
from ..testing import native_backend
from ..testing import wait_compiled
from ..testing import wait_jit_idle
from ..utils import check


##


_SRC = """
class Boom(Exception):
    pass

def nn(v):
    if v is None:
        raise Boom('none')
    return v

def pick(a, b):
    if a is None:
        return b
    return a

def positive(x):
    if x < 0:
        raise Boom('negative')
    return x

def loops(v):
    n = 0
    while n < 3:
        n = n + 1
    return v

class Checker:
    def __init__(self, tag):
        self.tag = tag
    def not_none(self, v, msg=None):
        if v is None:
            raise Boom(self.tag)
        return v

checker = Checker('bound')
not_none = checker.not_none

def sum_nn(xs):
    s = 0
    for x in xs:
        s = s + nn(x)
    return s

def sum_pick(xs, d):
    s = 0
    for x in xs:
        s = s + pick(x, d)
    return s

def sum_positive(xs):
    s = 0
    for x in xs:
        s = s + positive(x)
    return s

def sum_loops(xs):
    s = 0
    for x in xs:
        s = s + loops(x)
    return s

def sum_bound(xs):
    s = 0
    for x in xs:
        s = s + not_none(x)
    return s

def sum_check(xs):
    s = 0
    for x in xs:
        s = s + check.not_none(x)
    return s

def sum_check_msg(xs):
    s = 0
    for x in xs:
        s = s + check.not_none(x, 'needed')
    return s
"""


def _make() -> dict:
    ns: dict = {'check': check}
    exec(compile(_SRC, '<inline_cold>', 'exec'), ns)  # noqa: S102
    return ns


def _outcome(fn, *args):  # noqa: ANN001, ANN002, ANN202
    try:
        return 'ok', fn(*args)
    except Exception as e:  # noqa: BLE001
        return type(e).__name__, str(e), [f.name for f in traceback.extract_tb(e.__traceback__)][1:]


def _inlined(fn, *args) -> None:  # noqa: ANN001, ANN002
    drive_to_optimized(fn, *args)


@pytest.fixture(autouse=True)
def _native():  # noqa: ANN202
    if not native_backend():
        pytest.skip('no native backend for this arch')


def test_a_guard_and_raise_body_is_inlined() -> None:
    ns, ref = _make(), _make()
    xs = list(range(1, 30))
    with jit_session(threshold=1):
        _inlined(ns['sum_nn'], xs)
        assert ns['sum_nn'](xs) == ref['sum_nn'](xs)
        for arg in (xs, [1, None, 3], [None], [], [2 ** 70, 1]):
            assert _outcome(ns['sum_nn'], arg) == _outcome(ref['sum_nn'], arg), arg


def test_two_hot_returns() -> None:
    ns, ref = _make(), _make()
    with jit_session(threshold=1):
        xs = [1, None, 3, None, 5]
        _inlined(ns['sum_pick'], xs, 10)
        for args in ((xs, 10), ([None] * 5, 7), (list(range(5)), 0), ([1, 'x'], 2)):
            assert _outcome(ns['sum_pick'], *args) == _outcome(ref['sum_pick'], *args), args


def test_a_specialized_compare_guards_the_cold_path() -> None:
    ns, ref = _make(), _make()
    with jit_session(threshold=1):
        xs = list(range(20))
        _inlined(ns['sum_positive'], xs)
        for arg in (xs, [1, -1, 2], [1.5, 2], [2 ** 70]):
            assert _outcome(ns['sum_positive'], arg) == _outcome(ref['sum_positive'], arg), arg


def test_a_bound_method_is_inlined() -> None:
    ns, ref = _make(), _make()
    xs = list(range(1, 30))
    with jit_session(threshold=1):
        _inlined(ns['sum_bound'], xs)
        for arg in (xs, [1, None], [None]):
            assert _outcome(ns['sum_bound'], arg) == _outcome(ref['sum_bound'], arg), arg
        # the method rebound to another instance: the guard is on the function, the body's self follows the method
        ns['not_none'] = ns['Checker']('other').not_none
        assert _outcome(ns['sum_bound'], [None]) == ('Boom', 'other', ['sum_bound', 'not_none'])
        ns['not_none'] = lambda v: 0  # a plain function of another code: the ordinary call
        assert ns['sum_bound']([None, 1]) == 0


def test_check_not_none_is_inlined() -> None:
    ns, ref = _make(), _make()
    xs = list(range(1, 40))
    with jit_session(threshold=1):
        _inlined(ns['sum_check'], xs)
        for _ in range(20):
            assert ns['sum_check'](xs) == ref['sum_check'](xs)
        mine, theirs = _outcome(ns['sum_check'], [1, None]), _outcome(ref['sum_check'], [1, None])
        assert mine == theirs, (mine, theirs)
        assert mine[0] == 'ValueError' and mine[2] == ['sum_check', 'not_none', '_raise']
        _inlined(ns['sum_check_msg'], xs)
        assert _outcome(ns['sum_check_msg'], [None]) == _outcome(ref['sum_check_msg'], [None])


def test_references_are_balanced() -> None:
    ns = _make()
    with jit_session(threshold=1):
        objs = [object() for _ in range(5)]
        drive_to_optimized(ns['sum_pick'], objs[:1], objs[1])
        drive_to_optimized(ns['sum_check'], list(range(10)))

        def run() -> None:
            for _ in range(200):
                _outcome(ns['sum_pick'], [objs[0], None, objs[2]], objs[1])
                _outcome(ns['sum_check'], [1, 2, None])
                ns['sum_check'](list(range(5)))

        from ..runtime import _RUNTIME  # noqa: PLC0415
        for _ in range(12):
            c0 = _RUNTIME.compiles
            run()
            wait_jit_idle()
            if _RUNTIME.compiles == c0:
                break
        gc.collect()
        checks = check.not_none.__self__  # type: ignore[attr-defined]
        before = [sys.getrefcount(o) for o in objs] + [sys.getrefcount(checks)]
        run()
        wait_jit_idle()
        gc.collect()
        after = [sys.getrefcount(o) for o in objs] + [sys.getrefcount(checks)]
        assert after[:-1] == before[:-1]
        assert after[-1] <= before[-1], (before, after)


_CHAIN_SRC = """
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
"""


def test_a_chain_inlines_once_its_callees_have_compiled() -> None:
    ns: dict = {}
    exec(compile(_CHAIN_SRC, '<chain>', 'exec'), ns)  # noqa: S102
    with jit_session(threshold=1):
        drive_to_optimized(ns['work'], 200)
        assert ns['work'](200) == sum((i + 1) * 2 - 3 for i in range(200))


def test_tier_up_requests_made_while_one_waits_are_served_by_it() -> None:
    ns: dict = {}
    exec(compile(_CHAIN_SRC, '<dedupe>', 'exec'), ns)  # noqa: S102
    with jit_session(threshold=1):
        ns['leaf'](3)
        assert wait_compiled(ns['leaf']) == 'READY'
        wait_jit_idle()
        before = get_code_state(ns['leaf'])['retired']
        assert all(_rt.request_tier_up(ns['leaf'].__code__) in (True, False) for _ in range(8))
        wait_jit_idle()
        grown = get_code_state(ns['leaf'])['retired'] - before
        assert 1 <= grown <= 2, grown
        assert ns['leaf'](41) == 42


_STATE_SRC = """
from paal.utils.check import check

def guard_flag(flag, x):
    check.state(flag)
    return x

def guard_both(a, b):
    check.state(a is not None and b > 0)
    return b

def guard_exc(x):
    check.state(x > 0, ValueError)
    return x
"""


def test_check_state_is_inlined() -> None:
    ns: dict = {}
    exec(compile(_STATE_SRC, '<check-state>', 'exec'), ns)  # noqa: S102
    ref: dict = {}
    exec(compile(_STATE_SRC, '<check-state-ref>', 'exec'), ref)  # noqa: S102
    with jit_session(threshold=1):
        for name, args, bad in (('guard_flag', (True, 3), (False, 3)), ('guard_both', (1, 2), (None, 2)),
                                ('guard_exc', (3,), (-1,))):
            fn = ns[name]
            _inlined(fn, *args)
            for _ in range(200):
                assert fn(*args) == ref[name](*args)
            mine, theirs = _outcome(fn, *bad), _outcome(ref[name], *bad)
            assert mine == theirs, (name, mine, theirs)
            assert mine[0] == 'ValueError' and mine[2][:2] == [name, 'state'], mine


_HANDLER_SRC = """
class Specials:
    def __init__(self, *names):
        self.names = names

    @property
    def set(self):           # the cached-attribute idiom: the handler runs once an instance
        try:
            return self._set
        except AttributeError:
            pass
        ret = frozenset(self.names)
        self._set = ret
        return ret

    def first(self, d):      # ... and a method whose try usually does raise
        try:
            return d.first
        except AttributeError:
            return None

class Has:
    def __init__(self):
        self.first = 1

class HasNot:
    def __init__(self):
        self.second = 2

def member(sp, name):
    return name in sp.set

def first_of(sp, d):
    return sp.first(d)
"""


def test_a_body_with_an_exception_handler() -> None:
    ns: dict = {}
    exec(compile(_HANDLER_SRC, '<handler>', 'exec'), ns)  # noqa: S102
    member, first_of, specials = ns['member'], ns['first_of'], ns['Specials']
    with jit_session(threshold=1):
        sp = specials('a', 'b')
        for _ in range(8):
            for _ in range(100):
                assert member(sp, 'a') is True and member(sp, 'z') is False
            wait_jit_idle()
        for _ in range(300):
            assert member(sp, 'b') is True
        for i in range(40):
            fresh = specials(f'n{i}')
            assert not hasattr(fresh, '_set')
            assert member(fresh, f'n{i}') is True and member(fresh, 'a') is False
            assert fresh._set == frozenset({f'n{i}'})  # noqa: SLF001

        has, has_not = ns['Has'](), ns['HasNot']()
        for _ in range(6):
            for _ in range(100):
                assert first_of(sp, has) == 1
            wait_jit_idle()
        for _ in range(200):
            assert first_of(sp, has_not) is None and first_of(sp, has) == 1
