"""
Raises elided into their handlers (docs/54): an instance-value attribute read or delete that finds the attribute
absent, under `except AttributeError:` with nothing before its POP_EXCEPT, enters the handler body directly - no
exception object, no traceback - with every observable the same: results, the handled exception around it, refcounts;
a rebinding of AttributeError, or any guard miss, raises for real.
"""
import dis
import sys

import pytest

from .. import get_code_state
from .. import get_compiled_metadata
from ..testing import drive_to_optimized
from ..testing import jit_session
from ..testing import native_backend
from ..testing import wait_jit_idle


_SRC = """
class O:
    pass

def clear(o):
    try:
        del o.caches
    except AttributeError:
        pass
    return 1

def is_done(o):
    try:
        cps = o.state
    except AttributeError:
        return False
    return cps != 'pending'

def named(o):
    try:
        return o.state
    except AttributeError as e:   # the exception is bound: not elidable
        return e

def other(o):
    try:
        return o.state
    except KeyError:              # another class: not elidable
        return None

def busy(o):
    try:
        return o.state
    except AttributeError:
        print('seen')             # work before POP_EXCEPT that could observe the exception: not elidable
        return None
"""


def _offsets(fn, opname: str) -> list[int]:  # noqa: ANN001
    return [i.offset for i in dis.get_instructions(fn) if i.opname == opname]


def _optimized(fn, *args, key: str = 'exc_elisions') -> dict:  # noqa: ANN001
    md = dict(drive_to_optimized(fn, *args))
    for _ in range(8):
        if md.get(key):
            break
        for _ in range(60):
            fn(*args)
        wait_jit_idle()
        md = dict(get_compiled_metadata(fn) or {})
    return md


@pytest.fixture
def fns() -> dict:
    ns: dict = {}
    exec(compile(_SRC, '<elision>', 'exec'), ns)  # noqa: S102
    return ns


def test_absent_attribute_raises_are_elided(fns: dict) -> None:
    if not native_backend():
        pytest.skip('no native backend for this arch')
    o_cls = fns['O']
    present = o_cls()
    present.caches = 1
    present.state = 'done'
    absent = o_cls()
    with jit_session(threshold=1, specialize=True):
        # the shapes have to be seen first: the name must be in the type's shared keys (an instance set it)
        md = _optimized(fns['clear'], absent)
        assert md.get('exc_elisions') == {off: 'delete' for off in _offsets(fns['clear'], 'DELETE_ATTR')}, md
        md = _optimized(fns['is_done'], absent)
        assert md.get('exc_elisions') == {off: 'load' for off in _offsets(fns['is_done'], 'LOAD_ATTR')}, md
        base = {n: get_code_state(fns[n])['deopts'] for n in ('clear', 'is_done')}
        for _ in range(300):
            assert fns['clear'](absent) == 1
            assert fns['is_done'](absent) is False
            p = o_cls()
            p.caches = 2
            assert fns['clear'](p) == 1 and not hasattr(p, 'caches')
            assert fns['clear'](p) == 1  # (deleted: absent now)
            assert fns['is_done'](present) is True
        assert {n: get_code_state(fns[n])['deopts'] for n in ('clear', 'is_done')} == base
        for name in ('named', 'other', 'busy'):
            other_md = drive_to_optimized(fns[name], absent)
            assert other_md.get('kind') == 'optimized' and not other_md.get('exc_elisions'), name


def test_elision_keeps_the_handled_exception_and_refcounts(fns: dict) -> None:
    if not native_backend():
        pytest.skip('no native backend for this arch')
    o_cls = fns['O']
    seed = o_cls()
    seed.state = 'x'
    absent = o_cls()
    with jit_session(threshold=1, specialize=True):
        is_done = fns['is_done']
        assert _optimized(is_done, absent).get('exc_elisions')
        # the elided handler runs under an outer handled exception: sys.exc_info() is that exception after it
        seen: list = []
        try:
            raise ValueError('outer')
        except ValueError as outer:
            for _ in range(50):
                seen.append((is_done(absent), sys.exc_info()[1] is outer))
        assert seen == [(False, True)] * 50
        assert sys.exc_info()[1] is None
        # and with no exception being handled around it
        for _ in range(50):
            assert is_done(absent) is False
            assert sys.exc_info() == (None, None, None)
        before = sys.getrefcount(absent)
        for _ in range(500):
            is_done(absent)
            fns['clear'](absent)
        assert sys.getrefcount(absent) == before


def test_rebound_attribute_error_raises_for_real(fns: dict) -> None:
    if not native_backend():
        pytest.skip('no native backend for this arch')
    o_cls = fns['O']
    seed = o_cls()
    seed.state = 'x'
    absent = o_cls()
    with jit_session(threshold=1, specialize=True):
        is_done = fns['is_done']
        assert _optimized(is_done, absent).get('exc_elisions')
        fns['AttributeError'] = KeyError  # the handler's global now names another class: the raise must escape
        with pytest.raises(AttributeError):
            is_done(absent)
        del fns['AttributeError']
        for _ in range(20):
            assert is_done(absent) is False
