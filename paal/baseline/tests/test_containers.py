"""
End-to-end tests for container literals (BUILD_LIST/TUPLE/SET/MAP) and subscripting through the real JIT. Subscript
reads (x[i]) are BINARY_OP with the '[]' operator and ride the existing binary-op path; STORE_SUBSCR is its own op.
"""
import gc
import time

import pytest

from ... import _rt
from ... import get_code_state
from ... import install
from ... import shutdown


##


def _native() -> bool:
    return _rt.get_build_info()['machine'] in ('arm64', 'amd64')


def _wait(fn: object, timeout: float = 3.0) -> str:
    deadline = time.monotonic() + timeout
    state = get_code_state(fn)
    while state['state'] not in ('READY', 'FAILED') and time.monotonic() < deadline:
        time.sleep(0.01)
        state = get_code_state(fn)
    return state['state']


def _mk_list(a, b, c):  # noqa: ANN001, ANN202
    return [a, b, c]


def _mk_empty():  # noqa: ANN202
    return []


def _mk_tuple(a, b):  # noqa: ANN001, ANN202
    return (a, b)


def _mk_set(a, b):  # noqa: ANN001, ANN202
    return {a, b}


def _mk_dict(a, b):  # noqa: ANN001, ANN202
    return {'x': a, 'y': b}


def _get(x, i):  # noqa: ANN001, ANN202
    return x[i]


def _setidx(x, i, v):  # noqa: ANN001, ANN202
    x[i] = v
    return x


def test_container_builds_run_native() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    install(threshold=1)
    try:
        _mk_list(1, 2, 3)
        _mk_empty()
        _mk_tuple(1, 2)
        _mk_set(1, 2)
        _mk_dict(1, 2)
        for f in (_mk_list, _mk_empty, _mk_tuple, _mk_set, _mk_dict):
            assert _wait(f) == 'READY', f.__name__

        assert _mk_list('a', 'b', 'c') == ['a', 'b', 'c']
        assert _mk_empty() == []
        assert _mk_tuple(1, 2) == (1, 2)
        assert _mk_set(3, 3) == {3}
        assert _mk_set(3, 4) == {3, 4}
        assert _mk_dict(10, 20) == {'x': 10, 'y': 20}
    finally:
        shutdown()


def test_subscript_read_and_store() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    install(threshold=1)
    try:
        _get([10, 20, 30], 1)
        _setidx([0], 0, 1)
        assert _wait(_get) == 'READY'
        assert _wait(_setidx) == 'READY'

        # reads: list, dict, string
        assert _get([10, 20, 30], 2) == 30
        assert _get({'k': 5}, 'k') == 5
        assert _get('hello', 1) == 'e'

        # stores: list and dict
        lst = [0, 0, 0]
        assert _setidx(lst, 1, 99) is lst and lst == [0, 99, 0]
        d: dict = {}
        _setidx(d, 'key', 'val')
        assert d == {'key': 'val'}
    finally:
        shutdown()


def test_container_and_subscript_errors_propagate() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    install(threshold=1)
    try:
        _mk_set(1, 2)
        _setidx([0], 0, 1)
        assert _wait(_mk_set) == 'READY'
        assert _wait(_setidx) == 'READY'

        with pytest.raises(TypeError):
            _mk_set([1], [2])  # unhashable set elements
        with pytest.raises(TypeError):
            _setidx((1, 2), 0, 9)  # tuple does not support item assignment
        with pytest.raises(IndexError):
            _setidx([0], 5, 9)  # index out of range
        assert _mk_set(1, 2) == {1, 2}  # healthy afterward
    finally:
        shutdown()


def test_builds_and_store_do_not_leak() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    elems: list[int] = []
    replaced: list[int] = []

    class Elem:
        def __del__(self) -> None:
            elems.append(1)

    class Val:
        def __del__(self) -> None:
            replaced.append(1)

    install(threshold=1)
    try:
        _mk_list(1, 2, 3)
        _setidx({}, 'k', 0)
        assert _wait(_mk_list) == 'READY'
        assert _wait(_setidx) == 'READY'

        # elements built into a discarded list must all be released
        for _ in range(500):
            a, b, c = Elem(), Elem(), Elem()
            lst = _mk_list(a, b, c)
            del a, b, c, lst
        gc.collect()
        assert len(elems) == 1500, f'leaked {1500 - len(elems)} list elements'

        # each overwrite of d['k'] must release the previous value
        d: dict = {}
        for _ in range(500):
            _setidx(d, 'k', Val())
        del d
        gc.collect()
        assert len(replaced) == 500, f'leaked {500 - len(replaced)} replaced values'
    finally:
        shutdown()
