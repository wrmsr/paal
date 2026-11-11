"""
A callable held in an instance attribute and called (docs/55): `self._clock()` is a LOAD_ATTR in the method form whose
attribute is an instance value, not a method. It is read as the attribute form's instance values are - CPython's
LOAD_ATTR_INSTANCE_VALUE, with the NULL self_or_null pushed beside it - and an absent one under `except
AttributeError: pass` enters the handler without raising.
"""
import dis
import sys
import weakref

import pytest

from .. import get_code_state
from .. import get_compiled_metadata
from ..testing import drive_to_optimized
from ..testing import jit_session
from ..testing import native_backend
from ..testing import wait_jit_idle


##


_SRC = """
import weakref

def tick():
    return 'tick'

class Timer:
    def __init__(self, clock, target):
        self._clock = clock
        self._ref = weakref.ref(target)
        self.hits = 0

    def now(self):
        return self._clock()

    def target(self):
        return self._ref()

    def maybe(self):
        try:
            return self._late()
        except AttributeError:
            pass
        return 'absent'

class Target:
    pass
"""


def _make() -> dict:
    ns: dict = {}
    exec(compile(_SRC, '<method_form_values>', 'exec'), ns)  # noqa: S102
    return ns


def _sites(fn, name):  # noqa: ANN001, ANN202
    return [i.offset for i in dis.get_instructions(fn) if i.opname == 'LOAD_ATTR' and i.argval == name]


@pytest.fixture(autouse=True)
def _native():  # noqa: ANN202
    if not native_backend():
        pytest.skip('no native backend for this arch')


def test_a_callable_in_an_attribute() -> None:
    ns = _make()
    cls = ns['Timer']
    target = ns['Target']()
    t = cls(ns['tick'], target)
    with jit_session(threshold=1, specialize=True):
        md = drive_to_optimized(cls.now, t)
        tmd = drive_to_optimized(cls.target, t)
        assert md.get('method_form_values') == tuple(_sites(cls.now, '_clock')), md
        assert tmd.get('method_form_values') == tuple(_sites(cls.target, '_ref')), tmd
        wait_jit_idle()
        deopts = get_code_state(cls.now)['deopts']
        before = (sys.getrefcount(t), sys.getrefcount(target))
        for _ in range(500):
            assert t.now() == 'tick'
            assert t.target() is target
        assert (sys.getrefcount(t), sys.getrefcount(target)) == before
        assert get_code_state(cls.now)['deopts'] == deopts
        # another callable in the slot, of another kind
        t._clock = lambda: 'tock'  # noqa: SLF001
        assert t.now() == 'tock'
        t._clock = target.__class__  # noqa: SLF001
        assert type(t.now()) is ns['Target']
        # the attribute gone from the instance: the interpreter's AttributeError
        del t._clock  # noqa: SLF001
        with pytest.raises(AttributeError, match='_clock'):
            t.now()
        # ... and a method of that name on the class now: found there, bound
        cls._clock = lambda self: 'method'  # noqa: SLF001
        assert t.now() == 'method'
        # a dead referent
        gone = ns['Target']()
        late = cls(ns['tick'], gone)
        assert late.target() is gone
        del gone
        assert late.target() is None


def test_an_absent_callable_under_a_handler() -> None:
    ns = _make()
    cls = ns['Timer']
    with jit_session(threshold=1, specialize=True):
        seen = cls(ns['tick'], ns['Target']())
        seen._late = lambda: 'late'  # noqa: SLF001  (the name enters the class's shared keys)
        t = cls(ns['tick'], ns['Target']())
        for _ in range(40):
            assert seen.maybe() == 'late'
        md = drive_to_optimized(cls.maybe, seen)
        for _ in range(8):
            if md.get('exc_elisions'):
                break
            for _ in range(100):
                seen.maybe()
            wait_jit_idle()
            md = dict(get_compiled_metadata(cls.maybe) or {})
        assert md.get('method_form_values') == tuple(_sites(cls.maybe, '_late')), md
        assert md.get('exc_elisions'), md
        for _ in range(200):
            assert t.maybe() == 'absent'   # the slot empty: the handler entered, nothing raised
            assert seen.maybe() == 'late'
        del seen._late  # noqa: SLF001
        assert seen.maybe() == 'absent'
        ref = weakref.ref(t)
        assert ref() is t
