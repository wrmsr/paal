"""
Container spreads: LIST_EXTEND (`[*a]`), SET_UPDATE (`{*a}`), DICT_UPDATE (`{**a}`). Each borrows an oparg-deep target
container plus the top iterable/mapping, updates the target in place, and folds ceval's exact error-message rewrite into
its shim - so a bad spread raises the identical TypeError. (DICT_MERGE, the `**kwargs` merge, co-occurs with the still-
unsupported CALL_FUNCTION_EX, so it is covered by construction but exercised once that lands.)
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
    deadline = time.monotonic() + 60.0
    while get_code_state(fn)['state'] not in ('READY', 'FAILED') and time.monotonic() < deadline:
        time.sleep(0.02)
    return get_code_state(fn)['state']


def test_spreads_compile_and_run() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    def spreads(a, b, c):  # noqa: ANN001, ANN202
        lst = [0, *a, *b]       # BUILD_LIST + LIST_EXTEND (twice)
        st = {*a, *b}           # BUILD_SET + SET_UPDATE
        d = {**c, 'z': 9}       # DICT_UPDATE
        return lst, st, d

    install(threshold=1)
    try:
        spreads([1, 2], [3], {'x': 1})
        assert _await_ready(spreads) == 'READY'
        lst, st, d = spreads([1, 2], [3, 4], {'x': 1, 'y': 2})
        assert lst == [0, 1, 2, 3, 4]
        assert st == {1, 2, 3, 4}
        assert d == {'x': 1, 'y': 2, 'z': 9}
    finally:
        shutdown()


def test_list_extend_non_iterable_message() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    def build(a, b):  # noqa: ANN001, ANN202
        return [*a, *b]

    install(threshold=1)
    try:
        build([1], [2])
        assert _await_ready(build) == 'READY'
        with pytest.raises(TypeError, match=r'Value after \* must be an iterable, not int'):
            build([1], 5)  # the JIT-compiled path must raise ceval's exact spread message
    finally:
        shutdown()


def test_dict_update_non_mapping_message() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    def merge(a):  # noqa: ANN001, ANN202
        return {**a, 'k': 1}

    install(threshold=1)
    try:
        merge({'x': 1})
        assert _await_ready(merge) == 'READY'
        with pytest.raises(TypeError, match=r'is not a mapping'):
            merge(5)
    finally:
        shutdown()


def test_spread_result_matches_interpreter() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    def f(xs, ys, m):  # noqa: ANN001, ANN202
        return [*xs, *ys], {*xs, *ys}, {**m}

    expected = f([1, 2], [2, 3], {'a': 1})  # computed before install / under the interpreter

    install(threshold=1)
    try:
        f([1, 2], [2, 3], {'a': 1})
        assert _await_ready(f) == 'READY'
        assert f([1, 2], [2, 3], {'a': 1}) == expected
    finally:
        shutdown()
