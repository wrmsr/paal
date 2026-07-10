"""
End-to-end tests for the calls/globals/attributes frontier through the real JIT. Stage 1a covers LOAD_GLOBAL,
LOAD_ATTR (classic form), PUSH_NULL and POP_TOP; CALL arrives in a later slice.
"""
import gc

import pytest

from ... import compile_under_instrumentation
from ... import install
from ... import shutdown
from ...testing import native_backend as _native
from ...testing import wait_compiled as _wait


##


_GLOBAL_VALUE = 1234


class _Box:
    def __init__(self, value: object) -> None:
        self.value = value
        self.inner = self


@compile_under_instrumentation
def _read_global():  # noqa: ANN202
    return _GLOBAL_VALUE


@compile_under_instrumentation
def _read_attr(o):  # noqa: ANN001, ANN202
    return o.value


@compile_under_instrumentation
def _read_attr_chain(o):  # noqa: ANN001, ANN202
    return o.inner.value


def test_load_global_runs_native() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    install(threshold=1)
    try:
        assert _read_global() == 1234
        assert _wait(_read_global) == 'READY'
        assert _read_global() == 1234
    finally:
        shutdown()


def test_load_attr_runs_native() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    box = _Box(7)
    install(threshold=1)
    try:
        assert _read_attr(box) == 7
        assert _read_attr_chain(box) == 7
        assert _wait(_read_attr) == 'READY'
        assert _wait(_read_attr_chain) == 'READY'
        assert _read_attr(_Box('hi')) == 'hi'
        assert _read_attr_chain(_Box(99)) == 99
    finally:
        shutdown()


def test_name_and_attribute_errors_propagate() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    def missing_global():  # noqa: ANN202
        return _DEFINITELY_NOT_DEFINED  # type: ignore[name-defined]  # noqa: F821

    install(threshold=1)
    try:
        with pytest.raises(NameError):
            missing_global()
        assert _wait(missing_global) == 'READY'
        with pytest.raises(NameError):
            missing_global()

        _read_attr(_Box(1))
        assert _wait(_read_attr) == 'READY'
        with pytest.raises(AttributeError):
            _read_attr(object())  # a plain object has no `.value`
    finally:
        shutdown()


@compile_under_instrumentation
def _method_arg(o):  # noqa: ANN001, ANN202
    return o.bit_length()


@compile_under_instrumentation
def _method_chain(s):  # noqa: ANN001, ANN202
    return s.upper().strip()


@compile_under_instrumentation
def _method_mutates(lst, x):  # noqa: ANN001, ANN202
    lst.append(x)
    return lst


def test_method_calls_run_native() -> None:
    # LOAD_ATTR method-load (obj.meth()): we push a bound method + NULL self, so CALL calls it directly. Same result.
    if not _native():
        pytest.skip('no native backend for this arch')

    class Compute:
        def __init__(self, base: int) -> None:
            self.base = base

        def scaled(self, n: int) -> int:
            return self.base * n

    install(threshold=1)
    try:
        c = Compute(3)

        def user_method(obj):  # noqa: ANN001, ANN202
            return obj.scaled(10)

        assert _method_arg(255) == 8
        assert _method_chain('  Hi  ') == 'HI'
        assert _method_mutates([1], 2) == [1, 2]
        assert user_method(c) == 30
        for f in (_method_arg, _method_chain, _method_mutates, user_method):
            assert _wait(f) == 'READY', f.__name__

        assert _method_arg(1023) == 10
        assert _method_chain('  data ') == 'DATA'
        xs: list[int] = []
        assert _method_mutates(xs, 7) is xs and xs == [7]
        assert user_method(Compute(5)) == 50
    finally:
        shutdown()


@compile_under_instrumentation
def _call_len(x):  # noqa: ANN001, ANN202
    return len(x)


@compile_under_instrumentation
def _call1(f, x):  # noqa: ANN001, ANN202
    return f(x)


@compile_under_instrumentation
def _call2(f, a, b):  # noqa: ANN001, ANN202
    return f(a, b)


@compile_under_instrumentation
def _call_nested(x):  # noqa: ANN001, ANN202
    return len(str(x))


@compile_under_instrumentation
def _call_stmt(f):  # noqa: ANN001, ANN202
    f()
    return 99


@compile_under_instrumentation
def _fib(n):  # noqa: ANN001, ANN202
    if n < 2:
        return n
    return _fib(n - 1) + _fib(n - 2)


def test_call_builtin_and_function() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    install(threshold=1)
    try:
        assert _call_len([1, 2, 3]) == 3
        assert _call2(lambda a, b: a + b, 2, 3) == 5
        assert _wait(_call_len) == 'READY'
        assert _wait(_call2) == 'READY'

        assert _call_len('hello') == 5
        assert _call2(lambda a, b: a * b, 6, 7) == 42
    finally:
        shutdown()


def test_call_nested_and_statement() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    install(threshold=1)
    try:
        seen: list[int] = []
        assert _call_nested(12345) == 5
        assert _call_stmt(lambda: seen.append(1)) == 99
        assert _wait(_call_nested) == 'READY'
        assert _wait(_call_stmt) == 'READY'

        assert _call_nested([1, 2]) == len(str([1, 2]))
        assert _call_stmt(lambda: seen.append(2)) == 99
        assert seen == [1, 2]
    finally:
        shutdown()


def test_call_many_args() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    def call5(f, a, b, c, d, e):  # noqa: ANN001, ANN202  -- 5 args crosses the fast-call small-stack boundary
        return f(a, b, c, d, e)

    install(threshold=1)
    try:
        assert call5(lambda *a: sum(a), 1, 2, 3, 4, 5) == 15
        assert _wait(call5) == 'READY'
        assert call5(lambda a, b, c, d, e: a * b * c * d * e, 1, 2, 3, 4, 5) == 120
    finally:
        shutdown()


def test_call_recursion_through_jit() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    install(threshold=1)
    try:
        assert _fib(5) == 5
        assert _wait(_fib) == 'READY'
        # the recursive callee is the same (now-native) code object: exercises nested JIT frames + teardown
        assert _fib(10) == 55
        assert _fib(15) == 610
    finally:
        shutdown()


def test_callee_exceptions_propagate() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    def boom(_):  # noqa: ANN001, ANN202
        raise RuntimeError('kaboom')

    install(threshold=1)
    try:
        _call2(lambda a, b: a, 1, 2)
        assert _wait(_call2) == 'READY'

        with pytest.raises(RuntimeError, match='kaboom'):
            _call2(lambda a, b: boom(a), 1, 2)
        with pytest.raises(TypeError):
            _call2(123, 1, 2)  # 123 is not callable
        assert _call2(lambda a, b: a + b, 4, 5) == 9  # healthy afterward
    finally:
        shutdown()


def test_call_does_not_leak_args_or_callable() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    arg_finalized: list[int] = []
    callable_finalized: list[int] = []

    class Arg:
        def __del__(self) -> None:
            arg_finalized.append(1)

    class Held:
        def __del__(self) -> None:
            callable_finalized.append(1)

    def taker(_):  # noqa: ANN001, ANN202
        return None

    def make_callable():  # noqa: ANN202  -- a closure that actually captures a Held instance
        held = Held()
        return lambda x: (held, x)[1]

    install(threshold=1)
    try:
        _call1(taker, 0)
        assert _wait(_call1) == 'READY'

        # the argument object must be released after the call closes its stack slots
        for _ in range(500):
            arg = Arg()
            _call1(taker, arg)
            del arg
        gc.collect()
        assert len(arg_finalized) == 500, f'leaked {500 - len(arg_finalized)} argument objects'

        # a fresh callable each iteration (capturing a Held) must be released too
        for _ in range(500):
            fn = make_callable()
            _call1(fn, 0)
            del fn
        gc.collect()
        assert len(callable_finalized) == 500, f'leaked {500 - len(callable_finalized)} callables'
    finally:
        shutdown()


def test_attr_reads_do_not_leak() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    finalized: list[int] = []

    class Tracked:
        def __del__(self) -> None:
            finalized.append(1)

    install(threshold=1)
    try:
        _read_attr(_Box(0))
        assert _wait(_read_attr) == 'READY'
        for _ in range(500):
            box = _Box(Tracked())
            assert type(_read_attr(box)).__name__ == 'Tracked'
            del box
        gc.collect()
        assert len(finalized) == 500
    finally:
        shutdown()
