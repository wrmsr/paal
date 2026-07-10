"""
End-to-end coverage for the "everyday" op batch that broadened the baseline: attribute/subscript/global stores and
deletes, slicing, unary intrinsics, and LOAD_COMMON_CONSTANT (what `assert` uses to raise AssertionError). These are
the high-frequency ops a coverage census of real code (including paal's own) flagged as top blockers.
"""
import types

import pytest

from ... import compile_under_instrumentation
from ... import install
from ... import shutdown
from ...testing import native_backend as _native
from ...testing import wait_compiled as _wait


##


_Box = types.SimpleNamespace  # a dynamic-attribute box for STORE_ATTR/DELETE_ATTR
_G: object = None


@compile_under_instrumentation
def _set_attr(o, val):  # noqa: ANN001, ANN202
    o.x = val           # STORE_ATTR
    return o.x


@compile_under_instrumentation
def _del_attr(o):  # noqa: ANN001, ANN202
    del o.x             # DELETE_ATTR
    return hasattr(o, 'x')


@compile_under_instrumentation
def _del_sub(d, k):  # noqa: ANN001, ANN202
    del d[k]            # DELETE_SUBSCR
    return d


@compile_under_instrumentation
def _store_global(v):  # noqa: ANN001, ANN202
    global _G           # noqa: PLW0603
    _G = v              # STORE_GLOBAL
    return _G


@compile_under_instrumentation
def _bin_slice(s, a, b):  # noqa: ANN001, ANN202
    return s[a:b]       # BINARY_SLICE


@compile_under_instrumentation
def _store_slice(lst, a, b, v):  # noqa: ANN001, ANN202
    lst[a:b] = v        # STORE_SLICE
    return lst


@compile_under_instrumentation
def _uses_assert(x):  # noqa: ANN001, ANN202
    assert x > 0, 'must be positive'   # LOAD_COMMON_CONSTANT (AssertionError)
    return x


@compile_under_instrumentation
def _pos(x):  # noqa: ANN001, ANN202
    return +x           # CALL_INTRINSIC_1 (INTRINSIC_UNARY_POSITIVE)


@compile_under_instrumentation
def _unpack(seq):  # noqa: ANN001, ANN202
    a, b, c = seq       # UNPACK_SEQUENCE
    return c, b, a


@compile_under_instrumentation
def _is_none(x):  # noqa: ANN001, ANN202
    if x is None:       # POP_JUMP_IF_NONE
        return 'none'
    return 'some'


@compile_under_instrumentation
def _is_not_none(x):  # noqa: ANN001, ANN202
    if x is not None:   # POP_JUMP_IF_NOT_NONE
        return 'some'
    return 'none'


@compile_under_instrumentation
def _fstr(x, y):  # noqa: ANN001, ANN202
    return f'{x} & {y!r}!'   # FORMAT_SIMPLE + CONVERT_VALUE(!r) + BUILD_STRING


def _point(x, y, z=0):  # noqa: ANN001, ANN202
    return (x, y, z)


@compile_under_instrumentation
def _call_kw(a):  # noqa: ANN001, ANN202
    return _point(a, z=9, y=2)   # CALL_KW: positional + keyword mix


@compile_under_instrumentation
def _call_kw_sorted(xs, rev):  # noqa: ANN001, ANN202
    return sorted(xs, reverse=rev)   # CALL_KW to a builtin (xs passed in to avoid the LIST_EXTEND of a const literal)


def _warm(f, *a):  # noqa: ANN001, ANN202
    try:
        f(*a)
    except BaseException:  # noqa: BLE001, S110
        pass


def test_unpack_none_branches_fstrings() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    install(threshold=1)
    try:
        for f, a in [(_unpack, ((1, 2, 3),)), (_is_none, (None,)), (_is_not_none, (1,)), (_fstr, (1, 'a'))]:
            _warm(f, *a)
        for f in (_unpack, _is_none, _is_not_none, _fstr):
            assert _wait(f) == 'READY', f.__name__

        assert _unpack((10, 20, 30)) == (30, 20, 10)
        assert _unpack([7, 8, 9]) == (9, 8, 7)          # a list unpacks too
        with pytest.raises(ValueError):  # noqa: PT011
            _unpack((1, 2))                             # wrong count
        assert _is_none(None) == 'none' and _is_none(5) == 'some'
        assert _is_not_none(5) == 'some' and _is_not_none(None) == 'none'
        assert _fstr(1, 'a') == "1 & 'a'!"
        assert _fstr(42, [1, 2]) == '42 & [1, 2]!'
    finally:
        shutdown()


def test_call_kw() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    install(threshold=1)
    try:
        for f, a in [(_call_kw, (1,)), (_call_kw_sorted, ([3, 1, 2], True))]:
            _warm(f, *a)
        for f in (_call_kw, _call_kw_sorted):
            assert _wait(f) == 'READY', f.__name__

        assert _call_kw(1) == (1, 2, 9)                  # positional a, keywords y/z
        assert _call_kw(7) == (7, 2, 9)
        assert _call_kw_sorted([3, 1, 2], True) == [3, 2, 1]    # keyword arg to a builtin
        assert _call_kw_sorted([3, 1, 2], False) == [1, 2, 3]
    finally:
        shutdown()


def test_attr_subscript_global_slice_batch() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    install(threshold=1)
    try:
        b = _Box()
        b.x = 1
        for f, a in [(_set_attr, (_Box(), 5)), (_del_attr, (b,)), (_del_sub, ({'k': 1}, 'k')),
                     (_store_global, (7,)), (_bin_slice, ([1, 2, 3, 4], 1, 3)),
                     (_store_slice, ([0, 1, 2, 3], 1, 3, [9])), (_uses_assert, (1,)), (_pos, (5,))]:
            _warm(f, *a)
        for f in (_set_attr, _del_attr, _del_sub, _store_global, _bin_slice, _store_slice, _uses_assert, _pos):
            assert _wait(f) == 'READY', f.__name__

        o = _Box()
        assert _set_attr(o, 42) == 42 and o.x == 42
        o2 = _Box()
        o2.x = 1
        assert _del_attr(o2) is False
        assert _del_sub({'a': 1, 'b': 2}, 'a') == {'b': 2}
        assert _store_global(99) == 99
        assert _bin_slice([10, 20, 30, 40], 1, 3) == [20, 30]
        assert _bin_slice('abcdef', 2, 4) == 'cd'
        assert _store_slice([0, 1, 2, 3, 4], 1, 3, [7, 8, 9]) == [0, 7, 8, 9, 3, 4]
        assert _uses_assert(5) == 5
        with pytest.raises(AssertionError, match='must be positive'):
            _uses_assert(-1)
        assert _pos(7) == 7
    finally:
        shutdown()
