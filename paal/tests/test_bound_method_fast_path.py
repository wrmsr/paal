"""
The call path's fast case (docs/69), for the two shapes docs/70 found it missing on real code: a bound method called
with nothing in the self slot - a method read in the plain form and then called, as `check.not_none(x)` is when
`check` is an instance bound by an import, or a bound method kept in a variable - and a call that leaves trailing
parameters to their defaults. Both are ceval's own steps (`_MAYBE_EXPAND_METHOD`; `initialize_locals`' defaults),
taken on the way into the callee's native code. Checked against the interpreter under the rote engine, whose
unspecialized CALL is that path: results, errors, reference counts, and a bound method released mid-call.
"""
import gc
import sys
import weakref

import pytest

from ..testing import jit_session
from ..testing import native_backend
from ..testing import wait_compiled
from ..testing import wait_jit_idle


##


_SRC = """
class Checks:
    def not_none(self, v, msg=None):
        if v is None:
            raise ValueError(msg)
        return v

    def trio(self, a, b=2, c=3):
        return (self, a, b, c)

    def needs_two(self, a, b):
        return (a, b)

    def gen(self, n, start=10):
        for i in range(n):
            yield start + i

check = Checks()

def with_defaults(a, b=5, c=7):
    return (a, b, c)

def by_global(x):
    return check.not_none(x)

def kept(m, x):
    return m(x)

def kept2(m, x, y):
    return m(x, y)

def kept0(m):
    return m()
"""


def _fresh() -> dict:
    ns: dict = {}
    exec(compile(_SRC, '<bound>', 'exec'), ns)  # noqa: S102
    return ns


def _outcome(fn, *args):  # noqa: ANN001, ANN002, ANN202
    try:
        return ('ok', fn(*args))
    except Exception as e:  # noqa: BLE001
        return ('raised', type(e), str(e))


def _cases(ns: dict) -> list:
    check = ns['check']
    return [
        (ns['by_global'], (1,)),
        (ns['by_global'], (None,)),
        (ns['kept'], (check.not_none, 'x')),
        (ns['kept'], (check.trio, 1)),
        (ns['kept2'], (check.trio, 1, 9)),
        (ns['kept'], (ns['with_defaults'], 1)),
        (ns['kept2'], (ns['with_defaults'], 1, 2)),
        (ns['kept'], (check.needs_two, 1)),       # too few and no default: the general call's TypeError
        (ns['kept0'], (check.trio,)),             # ... the same, a parameter with no default left over
        (ns['kept0'], (ns['with_defaults'],)),
        (ns['kept2'], (check.not_none, 1, 'm')),  # a default overridden
    ]


@pytest.mark.skipif(not native_backend(), reason='no native backend')
def test_results_and_errors_match_the_interpreter() -> None:
    ns = _fresh()
    want = [_outcome(fn, *args) for fn, args in _cases(ns)]
    with jit_session(threshold=1, engine='rote'):
        for _ in range(40):
            for fn, args in _cases(ns):
                _outcome(fn, *args)
        for name in ('by_global', 'kept', 'kept2', 'kept0'):
            assert wait_compiled(ns[name]) == 'READY'
        wait_jit_idle()
        for _ in range(3):
            assert [_outcome(fn, *args) for fn, args in _cases(ns)] == want


@pytest.mark.skipif(not native_backend(), reason='no native backend')
def test_a_generator_method_with_a_default() -> None:
    ns = _fresh()
    kept, check = ns['kept'], ns['check']
    want = list(kept(check.gen, 4))
    with jit_session(threshold=1, engine='rote'):
        for _ in range(40):
            assert list(kept(check.gen, 4)) == want
        assert wait_compiled(kept) == 'READY'
        wait_jit_idle()
        assert list(kept(check.gen, 4)) == want


@pytest.mark.skipif(not native_backend(), reason='no native backend')
def test_reference_counts_stay_put() -> None:
    ns = _fresh()
    kept, kept2, check = ns['kept'], ns['kept2'], ns['check']
    default = ns['Checks'].trio.__defaults__[0]
    arg = object()
    watched = (check, arg, default, ns['Checks'].trio)
    with jit_session(threshold=1, engine='rote'):
        for _ in range(60):
            kept(check.trio, arg)
            kept2(check.trio, arg, arg)
            kept(ns['with_defaults'], arg)
        assert wait_compiled(kept) == 'READY'
        assert wait_compiled(kept2) == 'READY'
        wait_jit_idle()
        for _ in range(200):  # (settled: whatever a late recompile pins, it has pinned)
            kept(check.trio, arg)
        gc.collect()
        before = [sys.getrefcount(o) for o in watched]
        for _ in range(1000):
            kept(check.trio, arg)
            kept2(check.trio, arg, arg)
            kept(ns['with_defaults'], arg)
        gc.collect()
        after = [sys.getrefcount(o) for o in watched]
        assert after == before


@pytest.mark.skipif(not native_backend(), reason='no native backend')
def test_the_bound_method_is_released_as_the_call_is_made() -> None:
    # `g.m(x)` with `m` a property that hands back a bound method: the method object is on the stack as the callable,
    # nothing in the self slot, and the stack's is its only reference. Expanding it releases it - which runs the
    # weakref's callback, a collection included, before the callee's frame exists - and the call goes on.
    ns = _fresh()
    check = ns['check']
    src = """
import gc
import weakref

class Giver:
    def __init__(self, obj):
        self.obj = obj
        self.refs = []
        self.ran = 0

    def note(self, ref):
        self.ran += 1
        gc.collect()

    @property
    def m(self):
        bound = self.obj.trio
        self.refs.append(weakref.ref(bound, self.note))
        return bound

def call_given(g, x):
    return g.m(x)
"""
    exec(compile(src, '<given>', 'exec'), ns)  # noqa: S102
    call_given = ns['call_given']
    g = ns['Giver'](check)
    want = call_given(g, 1)
    assert want == (check, 1, 2, 3)
    with jit_session(threshold=1, engine='rote'):
        for _ in range(40):
            assert call_given(g, 1) == want
        assert wait_compiled(call_given) == 'READY'
        wait_jit_idle()
        del g.refs[:]
        g.ran = 0
        before = sys.getrefcount(check)
        for _ in range(50):
            assert call_given(g, 1) == want
        assert g.ran == 50
        assert all(r() is None for r in g.refs)
        del g.refs[:]
        gc.collect()
        assert sys.getrefcount(check) == before
    assert isinstance(weakref.ref(check)(), ns['Checks'])
