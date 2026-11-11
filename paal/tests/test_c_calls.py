"""
C callables called directly from generated code (docs/54): CPython's CALL_BUILTIN_O / _FAST / _FAST_WITH_KEYWORDS
and CALL_METHOD_DESCRIPTOR_O / _NOARGS / _FAST / _FAST_WITH_KEYWORDS. Nothing is pinned: the callable's type, its
PyMethodDef flags and the receiver's type are checked at the call; every other shape is the general call, inline.
"""
import dis
import sys

import pytest

from .. import get_code_state
from .. import get_compiled_metadata
from .. import get_type_feedback
from ..testing import drive_to_optimized
from ..testing import jit_session
from ..testing import native_backend
from ..testing import wait_jit_idle


_SRC = """
def m_append(l, x):
    l.append(x)
    return l
def m_get(d, k):
    return d.get(k)
def m_get2(d, k, dflt):
    return d.get(k, dflt)
def m_lower(s):
    return s.lower()
def m_find(b, needle):
    return b.find(needle)
def m_decode(b):
    return b.decode('latin-1')
def g_call(d, k):
    g = d.get
    return g(k)
def f_abs(x):
    return abs(x)
def f_sorted(l):
    return sorted(l)
def f_chr(x):
    return chr(x)
def bad_args(d):
    return d.get()
def cls_call(l):
    return dict.get(l, 1)
"""


def _call_offsets(fn) -> list[int]:  # noqa: ANN001
    return [i.offset for i in dis.get_instructions(fn) if i.opname == 'CALL']


def _optimized(fn, *args) -> dict:  # noqa: ANN001
    # the optimizing compile with the site's plan: an early compile can land before the site's callee feedback (the
    # baseline ran it too few times) and re-tiers once more
    md = dict(drive_to_optimized(fn, *args))
    assert md.get('kind') == 'optimized', (fn, md)
    for _ in range(8):
        if md.get('c_calls'):
            break
        for _ in range(60):
            fn(*args)
        wait_jit_idle()
        md = dict(get_compiled_metadata(fn) or {})
    assert md.get('c_calls'), (fn.__name__, get_type_feedback(fn), get_code_state(fn), {
        k: md.get(k) for k in ('inline_pending', 'retiers', 'known_calls', 'inlined', 'storms', 'despecialized')})
    return md


@pytest.fixture
def fns() -> dict:  # (fresh functions per test: a site's feedback outlives a session)
    ns: dict = {}
    exec(compile(_SRC, '<c-calls>', 'exec'), ns)  # noqa: S102
    return ns


_SHAPES = [
    # (function, args, expected kind)
    ('m_append', ([], 3), 'method'),       # list.append: METH_O
    ('m_get', ({1: 'a'}, 1), 'method'),    # dict.get: METH_FASTCALL
    ('m_get2', ({1: 'a'}, 2, 'z'), 'method'),
    ('m_lower', ('AbC',), 'method'),       # str.lower: METH_NOARGS
    ('m_find', (b'xxyy', b'y'), 'method'),  # bytes.find: METH_FASTCALL
    ('m_decode', (b'h\xe9',), 'method'),   # bytes.decode: METH_FASTCALL | METH_KEYWORDS, no keywords
    ('g_call', ({1: 'a'}, 1), 'builtin'),  # a bound builtin method made each call: PyCFunction, METH_FASTCALL
    ('f_abs', (-3,), 'builtin'),          # abs: METH_O through LOAD_GLOBAL + NULL
    ('f_sorted', ([3, 1, 2],), 'builtin'),  # sorted: METH_FASTCALL | METH_KEYWORDS
    ('f_chr', (65,), 'builtin'),          # chr: METH_O
]


def test_c_calls_are_planned_and_right(fns: dict) -> None:
    if not native_backend():
        pytest.skip('no native backend for this arch')
    with jit_session(threshold=1, specialize=True):
        for name, args, kind in _SHAPES:
            fn = fns[name]
            md = _optimized(fn, *args)
            assert md.get('c_calls') == {off: kind for off in _call_offsets(fn)}, (
                name, md.get('c_calls'), get_type_feedback(fn), {k: md.get(k) for k in (
                    'inline_pending', 'retiers', 'known_calls', 'inlined', 'builtin_calls', 'record_ctors',
                    'method_cache', 'ctor_splices', 'storms', 'despecialized')})
        base = {name: get_code_state(fns[name])['deopts'] for name, _, _ in _SHAPES}
        for _ in range(300):
            assert fns['m_append']([1], 2) == [1, 2]
            assert fns['m_get']({1: 'a'}, 1) == 'a' and fns['m_get']({1: 'a'}, 7) is None
            assert fns['m_get2']({1: 'a'}, 7, 'z') == 'z'
            assert fns['m_lower']('AbC') == 'abc'
            assert fns['m_find'](b'xxyy', b'y') == 2
            assert fns['m_decode'](b'h\xe9') == 'h\xe9'
            assert fns['g_call']({1: 'a'}, 1) == 'a'
            assert fns['f_abs'](-3) == 3
            assert fns['f_sorted']([3, 1, 2]) == [1, 2, 3]
            assert fns['f_chr'](65) == 'A'
        # the direct path never deopts to ceval: a refused shape is the general call, inline
        assert {name: get_code_state(fns[name])['deopts'] for name, _, _ in _SHAPES} == base


def test_c_call_errors_raise_as_the_interpreter_does(fns: dict) -> None:
    if not native_backend():
        pytest.skip('no native backend for this arch')
    with jit_session(threshold=1, specialize=True):
        md = _optimized(fns['m_find'], b'xxyy', b'y')
        assert md.get('c_calls')
        with pytest.raises(TypeError) as ei:
            fns['m_find'](b'xxyy', 3.5)
        assert any(f.name == 'm_find' for f in __import__('traceback').extract_tb(ei.value.__traceback__))
        # the C function itself rejects the arguments: its TypeError, through the direct path
        drive_to_optimized(fns['bad_args'], {})
        with pytest.raises(TypeError, match='get'):
            fns['bad_args']({})
        # a descriptor reached without its receiver (dict.get(l, 1) through the class): the general call raises
        drive_to_optimized(fns['cls_call'], {1: 2})
        assert fns['cls_call']({1: 2}) == 2
        with pytest.raises(TypeError):
            fns['cls_call']([1])


def test_c_call_guards_refuse_other_shapes(fns: dict) -> None:
    # the same sites, called with a receiver of another type, a Python callable, or a method bound to a subclass: each
    # miss is the general call, inline - the same results, no deopt
    if not native_backend():
        pytest.skip('no native backend for this arch')

    class D(dict):
        def get(self, k, default='sub'):  # noqa: ANN001, ANN202
            return default

    class HasGet:
        def get(self, k):  # noqa: ANN001, ANN202
            return ('py', k)

    with jit_session(threshold=1, specialize=True):
        md = _optimized(fns['m_get'], {1: 'a'}, 1)
        assert md.get('c_calls')
        base = get_code_state(fns['m_get'])['deopts']
        for _ in range(50):
            assert fns['m_get'](D({1: 'a'}), 1) == 'sub'   # a Python override: not a descriptor at all
            assert fns['m_get'](HasGet(), 1) == ('py', 1)
            assert fns['m_get']({1: 'a'}, 1) == 'a'
        assert get_code_state(fns['m_get'])['deopts'] == base
        md = _optimized(fns['g_call'], {1: 'a'}, 1)
        assert md.get('c_calls')
        assert fns['g_call'](HasGet(), 1) == ('py', 1)  # g is a bound Python method: the type guard misses


def test_c_calls_keep_refcounts(fns: dict) -> None:
    if not native_backend():
        pytest.skip('no native backend for this arch')
    key = 'the-key-' * 3
    d = {key: 'v'}
    needle = b'needle!'
    hay = b'hay ' * 4 + needle
    with jit_session(threshold=1, specialize=True):
        shapes = (('m_get', (d, key)), ('m_find', (hay, needle)), ('g_call', (d, key)), ('m_get2', (d, key, needle)))
        for name, args in shapes:
            assert _optimized(fns[name], *args).get('c_calls')
        before = (sys.getrefcount(key), sys.getrefcount(d), sys.getrefcount(needle), sys.getrefcount(hay))
        for _ in range(500):
            fns['m_get'](d, key)
            fns['m_find'](hay, needle)
            fns['g_call'](d, key)
            fns['m_get2'](d, key, needle)
        assert (sys.getrefcount(key), sys.getrefcount(d), sys.getrefcount(needle), sys.getrefcount(hay)) == before
        assert (get_compiled_metadata(fns['m_get']) or {}).get('kind') == 'optimized'
