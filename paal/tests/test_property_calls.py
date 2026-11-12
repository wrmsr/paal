"""
A property read whose getter is called directly (docs/55): CPython's LOAD_ATTR_PROPERTY, for getters the inliner does
not take. The receiver type's version guards the property, the getter's code the known entry; a different class, a
replaced property, a replaced getter body and a raising getter each stay the interpreter's answer.
"""
import dis
import sys
import traceback

import pytest

from .. import get_code_state
from .. import get_compiled_metadata
from ..testing import drive_to_optimized
from ..testing import jit_session
from ..testing import native_backend
from ..testing import wait_jit_idle


##


_SRC = """
class P:
    def __init__(self, v):
        self._v = v
        self.n = 0

    @property
    def val(self):
        try:
            self.n += 1
            return self._v
        except Exception:
            raise

    @property
    def boom(self):
        try:
            raise ValueError('boom')
        except KeyError:
            raise

class Q(P):
    @property
    def val(self):
        try:
            return ('q', self._v)
        except Exception:
            raise

def other(self):
    try:
        return ('other', self._v)
    except Exception:
        raise

def read(p):
    return p.val

def read_twice(p):
    return (p.val, p.val)

def read_boom(p):
    return p.boom
"""


def _make() -> dict:
    ns: dict = {}
    exec(compile(_SRC, '<property_calls>', 'exec'), ns)  # noqa: S102
    return ns


def _attrs(fn):  # noqa: ANN001, ANN202
    return [i.offset for i in dis.get_instructions(fn) if i.opname == 'LOAD_ATTR']


def _planned(fn, *args):  # noqa: ANN001, ANN002, ANN202
    md = drive_to_optimized(fn, *args)
    for _ in range(8):  # (a reader that tiered up before the getter was known to the runtime recompiles)
        if md.get('property_calls'):
            break
        for _ in range(100):
            try:
                fn(*args)
            except ValueError:
                pass
        wait_jit_idle()
        md = dict(get_compiled_metadata(fn) or {})
    return md


@pytest.fixture(autouse=True)
def _native():  # noqa: ANN202
    if not native_backend():
        pytest.skip('no native backend for this arch')


def test_a_getter_is_called_directly() -> None:
    ns = _make()
    read, read_twice = ns['read'], ns['read_twice']
    with jit_session(threshold=1, specialize=True):
        v = object()
        p = ns['P'](v)
        md = _planned(read, p)
        md2 = _planned(read_twice, p)
        assert md.get('property_calls') == tuple(_attrs(read)), md
        assert md2.get('property_calls') == tuple(_attrs(read_twice)), md2
        assert md.get('properties') is None  # (the getter stores an attribute: not a body the inliner takes)
        wait_jit_idle()
        n0 = p.n
        deopts = get_code_state(read)['deopts']
        before = (sys.getrefcount(p), sys.getrefcount(v))
        for _ in range(500):
            assert read(p) is v
            assert read_twice(p) == (v, v)
        assert p.n == n0 + 1500  # the getter ran once per read
        assert (sys.getrefcount(p), sys.getrefcount(v)) == before
        assert get_code_state(read)['deopts'] == deopts


def test_the_guards_miss_to_the_generic_read() -> None:
    ns = _make()
    read = ns['read']
    with jit_session(threshold=1, specialize=True):
        p = ns['P'](1)
        md = _planned(read, p)
        assert md.get('property_calls'), md
        # another class, with its own property
        assert read(ns['Q'](2)) == ('q', 2)
        assert read(p) == 1
        # the getter's code replaced: the same function, the general call
        ns['P'].val.fget.__code__ = ns['other'].__code__
        assert read(p) == ('other', 1)
        # the property replaced on the class: the type's version moved
        ns['P'].val = property(lambda self: 'new')
        assert read(p) == 'new'
        # ... and gone, with an instance attribute in its place
        del ns['P'].val
        p.val = 'instance'
        assert read(p) == 'instance'


def test_a_raising_getter() -> None:
    ns, ref = _make(), _make()
    read_boom = ns['read_boom']

    def frames(fn, arg):  # noqa: ANN001, ANN202
        try:
            fn(arg)
        except ValueError as e:
            return str(e), [f.name for f in traceback.extract_tb(e.__traceback__)]
        raise AssertionError('no error')

    with jit_session(threshold=1, specialize=True):
        p = ns['P'](1)
        md = _planned(read_boom, p)
        assert md.get('property_calls') == tuple(_attrs(read_boom)), md
        before = sys.getrefcount(p)
        for _ in range(50):
            assert frames(read_boom, p) == ('boom', ['frames', 'read_boom', 'boom'])
        assert sys.getrefcount(p) == before
    assert frames(ref['read_boom'], ref['P'](1)) == ('boom', ['frames', 'read_boom', 'boom'])
