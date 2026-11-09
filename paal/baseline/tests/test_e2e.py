"""
End-to-end through the real JIT path (install -> hot -> background compile via the baseline tier -> native execution),
exercising a shape the test_import.py corpus doesn't: LOAD_SMALL_INT mixed with a borrowed local.
"""
import pytest

from ... import get_code_state
from ... import get_compiled_metadata
from ... import install
from ... import shutdown
from ...testing import native_backend as _native
from ...testing import wait_compiled as _wait_ready


def test_jit_add_small_int() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    def f(a):
        return a + 5

    install(threshold=1, call_stats=True)
    try:
        assert f(10) == 15

        assert _wait_ready(f) == 'READY'

        meta = get_compiled_metadata(f)
        assert meta is not None
        assert meta['kind'] == 'baseline'
        assert 'LOAD_SMALL_INT' in meta['opcodes']

        before = get_code_state(f)['native_calls']
        assert f(100) == 105
        assert f(-5) == 0
        assert get_code_state(f)['native_calls'] == before + 2
    finally:
        shutdown()
