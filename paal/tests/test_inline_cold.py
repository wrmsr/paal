"""
Inlined bodies with a cold path, and bound-method callees (docs/50). `check.not_none(x)` is `if x is None: raise ...;
return x` on a bound method of a module-global instance: the hot path is spliced into the caller, the raise path is
the inline deopt (the interpreter re-runs the call and raises, with the callee's frame in the traceback). Results,
exceptions and tracebacks against the interpreter; references balanced; what is refused stays refused.
"""
import dis
import gc
import sys
import time
import traceback

import pytest

from .. import _rt
from .. import get_code_state
from .. import get_compiled_metadata
from ..testing import drive_to_optimized
from ..testing import jit_session
from ..testing import native_backend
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


def _inlined(fn, *args) -> dict:  # noqa: ANN001, ANN002
    # to the optimizing tier, and through the bounded re-tier when the callee had not compiled or recorded yet (with
    # tier-ups served first, docs/49, the caller's optimizing compile usually comes before its callees' first ones)
    md = dict(drive_to_optimized(fn, *args))
    deadline = time.monotonic() + 60.0
    while md.get('inline_pending') and time.monotonic() < deadline:
        for _ in range(30):
            try:
                fn(*args)
            except Exception:  # noqa: BLE001, S110
                pass
        time.sleep(0.01)
        md = dict(get_compiled_metadata(fn) or {})
    assert md.get('inlined'), md
    return md


@pytest.fixture(autouse=True)
def _native():  # noqa: ANN202
    if not native_backend():
        pytest.skip('no native backend for this arch')


def test_a_guard_and_raise_body_is_inlined() -> None:
    ns, ref = _make(), _make()
    xs = list(range(1, 30))
    with jit_session(threshold=1, specialize=True):
        _inlined(ns['sum_nn'], xs)
        assert ns['sum_nn'](xs) == ref['sum_nn'](xs)
        for arg in (xs, [1, None, 3], [None], [], [2 ** 70, 1]):
            assert _outcome(ns['sum_nn'], arg) == _outcome(ref['sum_nn'], arg), arg


def test_two_hot_returns() -> None:
    ns, ref = _make(), _make()
    with jit_session(threshold=1, specialize=True):
        xs = [1, None, 3, None, 5]
        _inlined(ns['sum_pick'], xs, 10)
        for args in ((xs, 10), ([None] * 5, 7), (list(range(5)), 0), ([1, 'x'], 2)):
            assert _outcome(ns['sum_pick'], *args) == _outcome(ref['sum_pick'], *args), args


def test_a_specialized_compare_guards_the_cold_path() -> None:
    ns, ref = _make(), _make()
    with jit_session(threshold=1, specialize=True):
        xs = list(range(20))
        _inlined(ns['sum_positive'], xs)
        for arg in (xs, [1, -1, 2], [1.5, 2], [2 ** 70]):
            assert _outcome(ns['sum_positive'], arg) == _outcome(ref['sum_positive'], arg), arg


def test_a_body_with_a_loop_is_not_inlined() -> None:
    ns = _make()
    with jit_session(threshold=1, specialize=True):
        md = drive_to_optimized(ns['sum_loops'], list(range(20)))
        assert not md.get('inlined'), md


def test_a_bound_method_is_inlined() -> None:
    ns, ref = _make(), _make()
    xs = list(range(1, 30))
    with jit_session(threshold=1, specialize=True):
        _inlined(ns['sum_bound'], xs)
        for arg in (xs, [1, None], [None]):
            assert _outcome(ns['sum_bound'], arg) == _outcome(ref['sum_bound'], arg), arg
        # the method rebound to another instance: the guard is on the function, the body's self follows the method
        ns['not_none'] = ns['Checker']('other').not_none
        assert _outcome(ns['sum_bound'], [None]) == ('Boom', 'other', ['sum_bound', 'not_none'])
        ns['not_none'] = lambda v: 0  # a plain function of another code: the ordinary call
        assert ns['sum_bound']([None, 1]) == 0


def test_check_not_none_is_inlined() -> None:
    # paal's own check module, the shape of yours: check.not_none is the bound method of its module-global instance
    ns, ref = _make(), _make()
    xs = list(range(1, 40))
    with jit_session(threshold=1, specialize=True):
        md = _inlined(ns['sum_check'], xs)
        assert md.get('inline_nested') is None, md
        base = get_code_state(ns['sum_check'])['deopts']
        for _ in range(20):
            assert ns['sum_check'](xs) == ref['sum_check'](xs)
        assert get_code_state(ns['sum_check'])['deopts'] == base  # the hot path never leaves the native code
        mine, theirs = _outcome(ns['sum_check'], [1, None]), _outcome(ref['sum_check'], [1, None])
        assert mine == theirs, (mine, theirs)
        assert mine[0] == 'ValueError' and mine[2] == ['sum_check', 'not_none', '_raise']
        assert get_code_state(ns['sum_check'])['deopts'] == base + 1
        _inlined(ns['sum_check_msg'], xs)
        assert _outcome(ns['sum_check_msg'], [None]) == _outcome(ref['sum_check_msg'], [None])


def test_references_are_balanced() -> None:
    ns = _make()
    with jit_session(threshold=1, specialize=True):
        objs = [object() for _ in range(5)]
        _inlined(ns['sum_pick'], objs[:1], objs[1])  # (a TypeError on the add: an exception path, still balanced)
        drive_to_optimized(ns['sum_check'], list(range(10)))

        def run() -> None:
            for _ in range(200):
                _outcome(ns['sum_pick'], [objs[0], None, objs[2]], objs[1])
                _outcome(ns['sum_check'], [1, 2, None])
                ns['sum_check'](list(range(5)))

        run()
        wait_jit_idle()  # (a recompile in flight pins what it compiles: seen once as +1 on the Checks instance)
        gc.collect()  # (the raises leave exception-traceback cycles, as they do in the interpreter)
        checks = check.not_none.__self__  # type: ignore[attr-defined]
        before = [sys.getrefcount(o) for o in objs] + [sys.getrefcount(checks)]
        run()
        wait_jit_idle()
        gc.collect()
        after = [sys.getrefcount(o) for o in objs] + [sys.getrefcount(checks)]
        # the objects passed through the inlined bodies: exactly balanced. The Checks instance sits in the frames of
        # the raise path's exception-traceback cycles, collected when the collector gets to them - so no growth, and
        # fewer is fine (a cycle from the first run collected in the second)
        assert after[:-1] == before[:-1]
        assert after[-1] <= before[-1], (before, after)


def test_the_plan_is_visible() -> None:
    ns = _make()
    with jit_session(threshold=1, specialize=True):
        md = _inlined(ns['sum_check'], list(range(1, 20)))
        assert md['inlined'] and (get_compiled_metadata(ns['sum_check']) or {}).get('kind') == 'optimized'


_STORM_SRC = """
def maybe(v):
    if v is None:
        return (v, 0)[1]  # a tuple built: not an admitted op, so this block is bet cold
    return v

def sum_maybe(xs):
    s = 0
    for x in xs:
        s = s + maybe(x)
    return s
"""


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
    # with tier-ups first, work's optimizing compile comes before top, mid and leaf have compiled; it is recompiled as
    # each lands (the wait by address) and re-tiered while their feedback fills in, until the whole chain is spliced
    ns: dict = {}
    exec(compile(_CHAIN_SRC, '<chain>', 'exec'), ns)  # noqa: S102
    with jit_session(threshold=1, specialize=True):
        md = dict(drive_to_optimized(ns['work'], 200))
        deadline = time.monotonic() + 60.0
        while (md.get('inline_nested') or {}).get(next(iter(md.get('inlined') or [0]), 0)) != 2 and (
                time.monotonic() < deadline):
            ns['work'](200)
            time.sleep(0.005)
            md = dict(get_compiled_metadata(ns['work']) or {})
        assert md.get('inlined') and list((md.get('inline_nested') or {}).values()) == [2], md
        assert ns['work'](200) == sum((i + 1) * 2 - 3 for i in range(200))


def test_tier_up_requests_made_while_one_waits_are_served_by_it() -> None:
    # a callee landing, a deopt storm and the call count can all ask for the same recompile (docs/50): while a request
    # waits in the queue the others are no-ops, so a burst of them costs one compile - at most two, when the first was
    # already taken by the compile thread as the rest arrived
    ns: dict = {}
    exec(compile(_CHAIN_SRC, '<dedupe>', 'exec'), ns)  # noqa: S102
    with jit_session(threshold=1, specialize=True):
        drive_to_optimized(ns['leaf'], 3)
        wait_jit_idle()
        before = get_code_state(ns['leaf'])['retired']
        assert all(_rt.request_tier_up(ns['leaf'].__code__) in (True, False) for _ in range(8))
        wait_jit_idle()
        grown = get_code_state(ns['leaf'])['retired'] - before
        assert 1 <= grown <= 2, grown
        assert ns['leaf'](41) == 42


def test_a_cold_path_that_is_hot_is_dropped_after_a_deopt_storm() -> None:
    # `maybe`'s tuple-building branch is bet cold and inlined; with every x None the bet is wrong - a deopt per
    # call. The runtime notices (docs/50) and recompiles sum_maybe without that call site's plan (docs/62: the site
    # that stormed, not every cold path of the function): the deopts stop, results stay right.
    ns: dict = {}
    exec(compile(_STORM_SRC, '<storm>', 'exec'), ns)  # noqa: S102
    with jit_session(threshold=1, specialize=True):
        md = _inlined(ns['sum_maybe'], list(range(1, 20)))
        assert md.get('cold_paths') is True
        nones = [None] * 10
        deadline = time.monotonic() + 60.0
        while (get_compiled_metadata(ns['sum_maybe']) or {}).get('inlined') and time.monotonic() < deadline:
            assert ns['sum_maybe'](nones) == 0
            time.sleep(0.002)
        md = dict(get_compiled_metadata(ns['sum_maybe']) or {})
        assert not md.get('inlined') and md.get('despecialized') and md.get('cold_paths') is True, md
        wait_jit_idle()
        before = get_code_state(ns['sum_maybe'])['deopts']
        for _ in range(100):
            assert ns['sum_maybe'](nones) == 0
            assert ns['sum_maybe']([1, None, 2]) == 3
        assert get_code_state(ns['sum_maybe'])['deopts'] == before


_TWO_BETS_SRC = """
def good(v):
    if v is None:
        return (v, 0)[1]  # never taken by `both`: a right bet
    return v

def bad(v):
    if v is None:
        return 0
    return (v, 1)[0]      # always taken by `both`: a wrong one, a deopt on every call

def both(x):
    return good(x) + bad(x)
"""


def test_a_storm_drops_its_site_and_only_once() -> None:
    # (docs/62) `bad`'s splice storms and is dropped; `good`'s stays, and so do the function's cold paths. Called
    # without a pause - the replaced code deopting all through the recompile: those deopts are not the new code's,
    # and counted as its own they were a second storm at once, with no new site to drop: every cold path given up.
    ns: dict = {}
    exec(compile(_TWO_BETS_SRC, '<two-bets>', 'exec'), ns)  # noqa: S102
    both = ns['both']
    good_call, bad_call = [i.offset for i in dis.get_instructions(both) if i.opname == 'CALL']
    with jit_session(threshold=1, specialize=True):
        deadline = time.monotonic() + 90.0
        while time.monotonic() < deadline:
            md = get_compiled_metadata(both) or {}
            if md.get('despecialized'):
                break
            for _ in range(200):
                assert both(3) == 6
        assert md.get('despecialized') == (bad_call,), md
        spin_until = time.monotonic() + 1.0
        while time.monotonic() < spin_until:
            assert both(3) == 6
        wait_jit_idle()
        for _ in range(4):  # (the re-tiers that bring `good`'s splice back, if the storm's recompile held it back)
            for _ in range(200):
                assert both(3) == 6
            wait_jit_idle()
        md = dict(get_compiled_metadata(both) or {})
        assert md.get('storms') == 1 and md.get('cold_paths') is True, md
        assert md.get('inlined') == (good_call,), md
        before = get_code_state(both)['deopts']
        for _ in range(300):
            assert both(3) == 6
        assert get_code_state(both)['deopts'] == before


_GUARDED_WORK_SRC = """
class Tracker:
    def __init__(self):
        self.off = False
        self.seen = {}

    def note(self, key, value):   # an early return, then the work - which every call here does
        if self.off:
            return None
        return self.store(key, value)

    def store(self, key, value):  # (a loop: nothing splices it, so its call is what makes `note`'s arm impure)
        for k in (key,):
            self.seen[k] = value
        return value

    def pick(self, v, spec):      # two ways through: both run, each caller on its own
        if type(spec) is type:
            return isinstance(v, spec)
        return self.unpack(spec)

    def unpack(self, spec):
        return spec == 'any'

def record(t, k, v):
    t.note(k, v)
    return v

def by_class(t, v):
    return t.pick(v, int)

def by_name(t, v):
    return t.pick(v, 'any')
"""


def test_a_cold_bet_needs_the_bodys_own_runs_behind_it() -> None:
    # (docs/62) An impure arm is bet cold only where the body's feedback backs the bet. `note`'s work is impure and
    # is all its runs ever did past the guard: spliced with that arm cold, every call would deopt until a storm
    # dropped the site. It is not spliced - and never deopts. `pick` has run both its arms: the caller that passes a
    # class splices the pure one.
    ns: dict = {}
    exec(compile(_GUARDED_WORK_SRC, '<guarded-work>', 'exec'), ns)  # noqa: S102
    record, by_class, by_name, t = ns['record'], ns['by_class'], ns['by_name'], ns['Tracker']()
    with jit_session(threshold=1, specialize=True):
        for _ in range(8):
            for i in range(100):
                assert record(t, i, i) == i
                assert by_class(t, i) is True and by_name(t, i) is True
            wait_jit_idle()
        md = dict(get_compiled_metadata(record) or {})
        assert md.get('kind') == 'optimized' and not md.get('inlined'), md
        assert get_code_state(record)['deopts'] == 0 and not md.get('storms'), (md, get_code_state(record))
        assert (get_compiled_metadata(by_class) or {}).get('inlined'), get_compiled_metadata(by_class)
        assert by_class(t, 'x') is False  # (a type's first "no" is not known in a body: once, the call itself asks)
        before = get_code_state(by_class)['deopts']
        for i in range(300):
            assert by_class(t, i) is True and by_class(t, 'x') is False
        assert get_code_state(by_class)['deopts'] == before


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
    # docs/54: check.state's body opens with TO_BOOL on the condition - specialized on bool it is pure in a body, its
    # miss the inline deopt - and the two-argument form passes the exception class as a positional. All three shapes
    # splice at their callers; the hot path never leaves the native code; the raise is the interpreter's.
    ns: dict = {}
    exec(compile(_STATE_SRC, '<check-state>', 'exec'), ns)  # noqa: S102
    ref: dict = {}
    exec(compile(_STATE_SRC, '<check-state-ref>', 'exec'), ref)  # noqa: S102
    with jit_session(threshold=1, specialize=True):
        for name, args, bad in (('guard_flag', (True, 3), (False, 3)), ('guard_both', (1, 2), (None, 2)),
                                ('guard_exc', (3,), (-1,))):
            fn = ns[name]
            md = _inlined(fn, *args)
            assert md.get('inlined'), (name, md)
            base = get_code_state(fn)['deopts']
            for _ in range(200):
                assert fn(*args) == ref[name](*args)
            assert get_code_state(fn)['deopts'] == base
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
    # (docs/62) the handler's blocks are cold - nothing branches to them - and what would raise in the body is the
    # inline deopt: the interpreter runs the call in a frame of its own, handler and all
    ns: dict = {}
    exec(compile(_HANDLER_SRC, '<handler>', 'exec'), ns)  # noqa: S102
    member, first_of, specials = ns['member'], ns['first_of'], ns['Specials']
    getter = specials.set.fget.__code__
    with jit_session(threshold=1, specialize=True, call_stats=True):
        sp = specials('a', 'b')
        for _ in range(8):
            for _ in range(100):
                assert member(sp, 'a') is True and member(sp, 'z') is False
            wait_jit_idle()
        md = dict(get_compiled_metadata(member) or {})
        assert md.get('properties'), md
        before = get_code_state(getter)['native_calls']
        for _ in range(300):
            assert member(sp, 'b') is True
        assert get_code_state(getter)['native_calls'] == before  # (the getter's frame is never entered)
        # an instance not yet cached: the read misses, the call is run for real - once - and caches
        for i in range(40):
            fresh = specials(f'n{i}')
            assert not hasattr(fresh, '_set')
            assert member(fresh, f'n{i}') is True and member(fresh, 'a') is False
            assert fresh._set == frozenset({f'n{i}'})  # noqa: SLF001

        # a try that raises on most calls: each is a deopt, the storm drops the splice, the answers never change
        has, has_not = ns['Has'](), ns['HasNot']()
        for _ in range(6):
            for _ in range(100):
                assert first_of(sp, has) == 1
            wait_jit_idle()
        deadline = time.monotonic() + 60.0
        while (get_compiled_metadata(first_of) or {}).get('inlined') and time.monotonic() < deadline:
            assert first_of(sp, has_not) is None
            time.sleep(0.002)
        wait_jit_idle()
        for _ in range(200):
            assert first_of(sp, has_not) is None and first_of(sp, has) == 1
