"""
Calls of builtin classes and objects that are one C step, planned from feedback (docs/55): type(x) - CPython's
CALL_TYPE_1 - bool(x), weakref.ref(x), a weakref called, and the `super().__init__()` whose lookup reaches
object.__init__ (no call at all). Each against the interpreter, with its guard missing (the name rebound, another
callable, a subclass), its error paths, and the references it takes and gives back.
"""
import gc
import sys
import weakref

import pytest

from ..testing import drive_to_optimized
from ..testing import jit_session
from ..testing import native_backend
from ..testing import wait_jit_idle


##


_SRC = """
import weakref

class A:
    pass

class B(A):
    def __init__(self):
        super().__init__()
        self.x = 1

class Falsy:
    def __bool__(self):
        return False

class BadBool:
    def __bool__(self):
        raise ValueError('no truth here')

class Loud(weakref.ref):
    def __call__(self):
        return 'loud'

def type_of(x):
    return type(x)

def truth(x):
    return bool(x)

def make_ref(x):
    return weakref.ref(x)

def deref(r):
    return r()

def make_b():
    return B()
"""


def _make() -> dict:
    ns: dict = {}
    exec(compile(_SRC, '<class_calls>', 'exec'), ns)  # noqa: S102
    return ns


def _outcome(fn, *args):  # noqa: ANN001, ANN002, ANN202
    try:
        return 'ok', fn(*args)
    except Exception as e:  # noqa: BLE001
        return type(e).__name__, str(e)


def _kinds(md) -> set[str]:  # noqa: ANN001
    return set((md.get('builtin_calls') or {}).values())


@pytest.fixture(autouse=True)
def _native():  # noqa: ANN202
    if not native_backend():
        pytest.skip('no native backend for this arch')


def test_type_of_matches_the_interpreter() -> None:
    ns, ref = _make(), _make()
    values = [1, 'a', None, 2.5, [], (), {}, ns['A'](), ns['A'], type, object()]
    with jit_session(threshold=1, specialize=True):
        md = drive_to_optimized(ns['type_of'], 1)
        assert 'type1' in _kinds(md)
        for v in values:
            for _ in range(3):
                assert ns['type_of'](v) is type(v)
        ns['type'] = lambda x: 'rebound'  # the guard misses: the ordinary call of whatever `type` now is
        assert ns['type_of'](1) == 'rebound'
        del ns['type']
        assert ns['type_of'](1) is int
    assert ref['type_of'](1) is int


def test_bool_matches_the_interpreter() -> None:
    ns, ref = _make(), _make()
    with jit_session(threshold=1, specialize=True):
        md = drive_to_optimized(ns['truth'], 1)
        assert 'bool1' in _kinds(md)
        for v in (0, 1, '', 'a', None, [], [0], 0.0, ns['A'](), ns['Falsy']()):
            assert ns['truth'](v) is ref['truth'](v)
        assert _outcome(ns['truth'], ns['BadBool']()) == _outcome(ref['truth'], ref['BadBool']()) == (
            'ValueError', 'no truth here')
        assert ns['truth'](1) is True  # (and on after the error)


def test_a_weakref_made_and_called() -> None:
    ns, ref = _make(), _make()
    with jit_session(threshold=1, specialize=True):
        a = ns['A']()
        md_new = drive_to_optimized(ns['make_ref'], a)
        r = ns['make_ref'](a)
        md_call = drive_to_optimized(ns['deref'], r)
        assert 'weakref_new' in _kinds(md_new)
        assert 'weakref_call' in _kinds(md_call)
        assert type(r) is weakref.ref
        assert r is ns['make_ref'](a)  # (the object's one basic weakref, as weakref.ref returns it)
        for _ in range(50):
            assert ns['deref'](r) is a
        # what cannot be referenced raises the constructor's own TypeError
        assert _outcome(ns['make_ref'], 1) == _outcome(ref['make_ref'], 1)
        assert _outcome(ns['make_ref'], 1)[0] == 'TypeError'
        assert ns['make_ref'](a) is r
        # a dead referent is None
        del a
        gc.collect()
        assert ns['deref'](r) is None
        # guard misses: a subclass with its own __call__, a plain callable
        b = ns['A']()
        assert ns['deref'](ns['Loud'](b)) == 'loud'
        assert ns['deref'](lambda: 'plain') == 'plain'
        r2 = ns['make_ref'](b)
        assert ns['deref'](r2) is b


def test_references_are_balanced() -> None:
    ns = _make()
    with jit_session(threshold=1, specialize=True):
        a = ns['A']()
        r = weakref.ref(a)
        for name, arg in (('type_of', a), ('truth', a), ('make_ref', a), ('deref', r)):
            drive_to_optimized(ns[name], arg)
        wait_jit_idle()
        for _ in range(200):
            ns['type_of'](a)
            ns['truth'](a)
            ns['make_ref'](a)
            ns['deref'](r)
        wait_jit_idle()
        before = (sys.getrefcount(a), sys.getrefcount(r))
        for _ in range(1000):
            assert ns['type_of'](a) is ns['A']
            assert ns['truth'](a) is True
            assert ns['make_ref'](a) is r
            assert ns['deref'](r) is a
        assert (sys.getrefcount(a), sys.getrefcount(r)) == before


def test_super_init_reaching_object_is_no_call() -> None:
    ns = _make()
    with jit_session(threshold=1, specialize=True):
        b = ns['B']()
        md = drive_to_optimized(ns['B'].__init__, b)
        assert 'object_init' in _kinds(md), md.get('builtin_calls')
        for _ in range(50):
            assert ns['make_b']().x == 1
        # a base gaining an __init__ changes what super() finds: the lookup's guard misses and the call is made

        def init(self) -> None:  # noqa: ANN001
            self.y = 2

        ns['A'].__init__ = init
        made = ns['make_b']()
        assert (made.x, made.y) == (1, 2)
        del ns['A'].__init__
        made = ns['make_b']()
        assert made.x == 1 and not hasattr(made, 'y')
