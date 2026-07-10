"""
CALL_FUNCTION_EX: the `f(*args, **kwargs)` call form. A fixed four-slot window [func, null, callargs, kwargs] (kwargs a
PUSH_NULL when absent); the shim folds in _MAKE_CALLARGS_A_TUPLE (coerce a non-tuple callargs, with ceval's exact error
rewrite) then PyObject_Call. This also exercises DICT_MERGE, which builds the `**kwargs` dict just before the call.
"""
import time

import pytest

from .. import _rt
from .. import get_code_state
from .. import install
from .. import shutdown


##


def _native() -> bool:
    return _rt.get_build_info()['machine'] in ('arm64', 'amd64')


def _await_ready(fn) -> str:  # noqa: ANN001
    deadline = time.monotonic() + 10.0
    while get_code_state(fn)['state'] not in ('READY', 'FAILED') and time.monotonic() < deadline:
        time.sleep(0.02)
    return get_code_state(fn)['state']


def _add3(x, y, z):  # noqa: ANN001, ANN202
    return x + y + z


def _collect(*args, **kw):  # noqa: ANN002, ANN003, ANN202
    return args, tuple(sorted(kw.items()))


def test_star_args() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    def call(f, a):  # noqa: ANN001, ANN202
        return f(*a)  # CALL_FUNCTION_EX, kwargs is NULL

    install(threshold=1)
    try:
        call(_add3, [1, 2, 3])
        assert _await_ready(call) == 'READY'
        assert call(_add3, [10, 20, 30]) == 60
        assert call(_collect, (1, 2)) == ((1, 2), ())
    finally:
        shutdown()


def test_star_args_and_kwargs_dict_merge() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    def call(f, a, b):  # noqa: ANN001, ANN202
        return f(*a, **b)  # CALL_FUNCTION_EX + DICT_MERGE

    install(threshold=1)
    try:
        call(_collect, [1], {'k': 2})
        assert _await_ready(call) == 'READY'
        assert call(_collect, [1, 2], {'a': 1, 'b': 2}) == ((1, 2), (('a', 1), ('b', 2)))
    finally:
        shutdown()


def test_non_tuple_callargs_is_coerced() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    def call(f, gen):  # noqa: ANN001, ANN202
        return f(*gen)  # a generator callargs -> _MAKE_CALLARGS_A_TUPLE

    install(threshold=1)
    try:
        call(_add3, (i for i in (1, 2, 3)))
        assert _await_ready(call) == 'READY'
        assert call(_add3, (i for i in (7, 8, 9))) == 24
    finally:
        shutdown()


def test_error_messages_match_ceval() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    def star(f, a):  # noqa: ANN001, ANN202
        return f(*a)

    def starstar(f, a, b):  # noqa: ANN001, ANN202
        return f(*a, **b)

    install(threshold=1)
    try:
        star(_add3, [1, 2, 3])
        starstar(_collect, [1], {'k': 2})
        assert _await_ready(star) == 'READY'
        assert _await_ready(starstar) == 'READY'

        with pytest.raises(TypeError, match=r'argument after \* must be an iterable, not int'):
            star(_add3, 5)
        with pytest.raises(TypeError, match=r'argument after \*\* must be a mapping, not list'):
            starstar(_collect, [1], [2])
    finally:
        shutdown()
