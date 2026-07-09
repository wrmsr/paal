"""
End-to-end through the real JIT path (install -> hot -> background compile via the baseline tier -> native execution),
exercising a shape the test_import.py corpus doesn't: LOAD_SMALL_INT mixed with a borrowed local.
"""
import time

import pytest

from ... import _rt
from ... import get_code_state
from ... import get_compiled_metadata
from ... import install
from ... import shutdown


##


# The native backend is arch-neutral above the pyqbe target flip, so both supported arches execute this path.
def _native() -> bool:
    return _rt.get_build_info()['machine'] in ('arm64', 'amd64')


def _wait_ready(fn: object, timeout: float = 2.0) -> dict:
    deadline = time.monotonic() + timeout
    state = get_code_state(fn)
    while state['state'] != 'READY' and time.monotonic() < deadline:
        time.sleep(0.01)
        state = get_code_state(fn)
    return state


def test_jit_add_small_int() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    def f(a):
        return a + 5

    install(threshold=1)
    try:
        assert f(10) == 15

        state = _wait_ready(f)
        assert state['state'] == 'READY'

        meta = get_compiled_metadata(f)
        assert meta is not None
        assert meta['kind'] == 'baseline'
        assert 'LOAD_SMALL_INT' in meta['opcodes']

        before = state['native_calls']
        assert f(100) == 105
        assert f(-5) == 0
        assert get_code_state(f)['native_calls'] == before + 2
    finally:
        shutdown()
