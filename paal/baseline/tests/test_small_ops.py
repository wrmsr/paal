"""
End-to-end tests for the small operator batch: CONTAINS_OP (in / not in), IS_OP (is / is not), the unary ops
(UNARY_NEGATIVE / UNARY_INVERT / UNARY_NOT), and two that needed no new work - augmented assignment (`x += 1` is an
in-place BINARY_OP) and constant slices (`x[1:3]` is BINARY_OP with the '[]' operator).
"""
import pytest

from ... import compile_under_instrumentation
from ... import install
from ... import shutdown
from ...testing import native_backend as _native
from ...testing import wait_compiled as _wait


@compile_under_instrumentation
def _contains(x, c):  # noqa: ANN001, ANN202
    return x in c


@compile_under_instrumentation
def _notin(x, c):  # noqa: ANN001, ANN202
    return x not in c


@compile_under_instrumentation
def _is(a, b):  # noqa: ANN001, ANN202
    return a is b


@compile_under_instrumentation
def _isnot(a, b):  # noqa: ANN001, ANN202
    return a is not b


@compile_under_instrumentation
def _neg(x):  # noqa: ANN001, ANN202
    return -x


@compile_under_instrumentation
def _invert(x):  # noqa: ANN001, ANN202
    return ~x


@compile_under_instrumentation
def _notx(x):  # noqa: ANN001, ANN202
    return not x


@compile_under_instrumentation
def _incr(x):  # noqa: ANN001, ANN202
    x += 1
    return x


@compile_under_instrumentation
def _slice(x):  # noqa: ANN001, ANN202
    return x[1:3]


def test_contains_and_is_run_native() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    install(threshold=1)
    try:
        for f in (_contains, _notin, _is, _isnot):
            f(1, [1])
        for f in (_contains, _notin, _is, _isnot):
            assert _wait(f) == 'READY', f.__name__

        assert _contains(2, [1, 2, 3]) is True
        assert _contains(9, [1, 2, 3]) is False
        assert _contains('k', {'k': 1}) is True     # dict membership
        assert _contains('b', 'abc') is True        # substring
        assert _notin(9, [1, 2, 3]) is True
        assert _notin(2, [1, 2, 3]) is False

        assert _is(None, None) is True
        assert _is(1, 2) is False
        assert _isnot(1, 2) is True
        assert _isnot(None, None) is False
    finally:
        shutdown()


def test_unary_ops_run_native() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    install(threshold=1)
    try:
        _neg(1)
        _invert(1)
        _notx(1)
        for f in (_neg, _invert, _notx):
            assert _wait(f) == 'READY', f.__name__

        assert _neg(5) == -5
        assert _neg(-3) == 3
        assert _invert(5) == -6      # ~5
        assert _invert(0) == -1
        assert _notx(0) is True
        assert _notx('') is True
        assert _notx([]) is True
        assert _notx('x') is False
        assert _notx([1]) is False
    finally:
        shutdown()


def test_augmented_assign_and_slice_run_native() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    install(threshold=1)
    try:
        _incr(1)
        _slice([0, 1, 2, 3])
        assert _wait(_incr) == 'READY'
        assert _wait(_slice) == 'READY'

        assert _incr(10) == 11
        assert _incr(-1) == 0
        assert _slice([0, 1, 2, 3, 4]) == [1, 2]
        assert _slice('abcdef') == 'bc'
    finally:
        shutdown()


@compile_under_instrumentation
def _fmt(x):  # noqa: ANN001, ANN202
    return f'{x:5}'  # LOAD_CONST spec + FORMAT_WITH_SPEC


def test_format_with_spec_runs_native() -> None:
    # FORMAT_WITH_SPEC was added with only a C shim - its recipe is derived by the auto-recognizer, no hand-authoring
    if not _native():
        pytest.skip('no native backend for this arch')

    install(threshold=1)
    try:
        _fmt(1)
        assert _wait(_fmt) == 'READY'
        assert _fmt(42) == '   42'
        assert _fmt(7) == '    7'
        assert _fmt(3.5) == '  3.5'
    finally:
        shutdown()


@compile_under_instrumentation
def _to_bool(x):  # noqa: ANN001, ANN202
    return not not x  # noqa: SIM208  (the double-not is deliberate: TO_BOOL + UNARY_NOT -> PyObject_IsTrue+BoolFromInt)


@compile_under_instrumentation
def _cmp_raw(a, b):  # noqa: ANN001, ANN202
    return a < b  # COMPARE_OP oparg&16==0: steal the raw richcompare result


@compile_under_instrumentation
def _cmp_if(a, b):  # noqa: ANN001, ANN202
    if a < b:  # COMPARE_OP oparg&16==16: bool-coerce the result
        return 'T'
    return 'F'


def test_predicate_family_runs_native() -> None:
    # TO_BOOL / COMPARE_OP now call PyObject_IsTrue / PyObject_RichCompare directly (no C shim); both compare arms run
    if not _native():
        pytest.skip('no native backend for this arch')

    install(threshold=1)
    try:
        _to_bool(1)
        _cmp_raw(1, 2)
        _cmp_if(1, 2)
        for f in (_to_bool, _cmp_raw, _cmp_if):
            assert _wait(f) == 'READY', f.__name__

        assert _to_bool(0) is False and _to_bool([1]) is True and _to_bool('') is False

        # non-coerce arm returns the raw __lt__ result verbatim; coerce arm bool-casts it
        class C:
            def __lt__(self, o):  # noqa: ANN001, ANN204
                return 'raw'

        assert _cmp_raw(C(), C()) == 'raw'
        assert _cmp_if(C(), C()) == 'T'          # truthy string -> taken branch
        assert _cmp_raw(2, 3) is True and _cmp_if(3, 2) == 'F'
    finally:
        shutdown()


@compile_under_instrumentation
def _aug_subscript(lst, i):  # noqa: ANN001, ANN202
    lst[i] += 1  # COPY 2, SWAP 3, SWAP 2 (oparg-deep stack addressing) + STORE_SUBSCR
    return lst


@compile_under_instrumentation
def _chain_assign(a):  # noqa: ANN001, ANN202
    x = y = a  # COPY 1
    return x, y


def test_copy_and_swap_run_native() -> None:
    # oparg-deep stack addressing: COPY reads a slot below a pass-through window, SWAP exchanges two non-adjacent slots
    if not _native():
        pytest.skip('no native backend for this arch')

    install(threshold=1)
    try:
        _aug_subscript([10, 20, 30], 1)
        _chain_assign(5)
        assert _wait(_aug_subscript) == 'READY'
        assert _wait(_chain_assign) == 'READY'

        lst = [10, 20, 30]
        assert _aug_subscript(lst, 1) is lst and lst == [10, 21, 30]
        acc = [0, 0]
        _aug_subscript(acc, 0)
        _aug_subscript(acc, 0)
        assert acc == [2, 0]                       # repeated in-place update through COPY/SWAP
        assert _aug_subscript({'k': 5}, 'k')['k'] == 6
        assert _chain_assign(7) == (7, 7)
    finally:
        shutdown()


def test_small_op_errors_propagate() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    install(threshold=1)
    try:
        _neg(1)
        _contains(1, [1])
        assert _wait(_neg) == 'READY'
        assert _wait(_contains) == 'READY'

        with pytest.raises(TypeError):
            _neg('not a number')
        with pytest.raises(TypeError):
            _contains(1, 5)  # argument of type 'int' is not iterable
        assert _neg(7) == -7  # healthy afterward
    finally:
        shutdown()
