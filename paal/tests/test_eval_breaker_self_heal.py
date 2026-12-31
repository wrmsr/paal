"""
Regression tests for defensive self-healing of CPython 3.15.3t's stale `_PY_GIL_DROP_REQUEST_BIT` (bit 0) on
`PyThreadState.eval_breaker` after transient GIL enable/disable during C-extension imports.
"""
import ctypes
import sys

import pytest

from .. import _rt
from .. import install
from .. import shutdown
from ..api import get_default_hookless
from ..testing import wait_jit_idle


##


def _eval_breaker_cell() -> ctypes.c_uint64:
    py = ctypes.pythonapi
    py.PyThreadState_Get.restype = ctypes.c_void_p
    eb_off = _rt.get_object_layout()['tstate_eval_breaker_offset']
    return ctypes.c_uint64.from_address(py.PyThreadState_Get() + eb_off)


def _loop_kernel(n: int) -> int:
    s = 0
    for i in range(n):
        s += i * 3 + 1
    return s


def _frameless_leaf(x: int) -> int:
    return x * 7 + 3


def _frameless_caller(n: int) -> int:
    s = 0
    for i in range(n):
        s += _frameless_leaf(i)
    return s


def _gen_kernel(n: int):
    for i in range(n):
        yield i * 2


def _gen_driver(n: int) -> int:
    s = 0
    for x in _gen_kernel(n):
        s += x
    return s


def test_stale_gil_drop_request_bit_healed_on_jit_paths() -> None:
    if sys._is_gil_enabled():
        pytest.skip('free-threaded (GIL disabled) build required')

    eb = _eval_breaker_cell()
    want_loop = _loop_kernel(200)
    want_fl = _frameless_caller(200)
    want_gen = list(_gen_kernel(20))
    want_gen_sum = _gen_driver(20)

    install(engine='hir', threshold=2, direct_entries=True)
    try:
        for _ in range(15):
            assert _loop_kernel(200) == want_loop
            assert _frameless_caller(200) == want_fl
            assert list(_gen_kernel(20)) == want_gen
            assert _gen_driver(20) == want_gen_sum
            assert wait_jit_idle(timeout=15.0)

        # Simulate CPython 3.15.3t leaving _PY_GIL_DROP_REQUEST_BIT (0x1) stuck on eval_breaker with GIL disabled.
        try:
            eb.value |= 1
            assert (eb.value & 1) == 1
            assert _loop_kernel(200) == want_loop
            assert (eb.value & 1) == 0, f'loop path failed to heal stale bit 0: {hex(eb.value)}'

            eb.value |= 1
            assert _frameless_caller(200) == want_fl
            assert (eb.value & 1) == 0, f'frameless path failed to heal stale bit 0: {hex(eb.value)}'

            eb.value |= 1
            assert _gen_driver(20) == want_gen_sum
            assert (eb.value & 1) == 0, f'generator driver path failed to heal stale bit 0: {hex(eb.value)}'

            if not get_default_hookless():
                # In hooked mode, even CPython `list(_gen_kernel(20))` re-enters through the eval-frame hook.
                eb.value |= 1
                assert list(_gen_kernel(20)) == want_gen
                assert (eb.value & 1) == 0, f'generator hook path failed to heal stale bit 0: {hex(eb.value)}'
        finally:
            eb.value &= ~1
    finally:
        shutdown()


def test_stale_gil_drop_request_bit_healed_in_hookless_mode() -> None:
    if sys._is_gil_enabled():
        pytest.skip('free-threaded (GIL disabled) build required')

    eb = _eval_breaker_cell()
    want_fl = _frameless_caller(200)

    install(engine='hir', threshold=2, hookless=True)
    try:
        for _ in range(15):
            assert _frameless_caller(200) == want_fl
            assert wait_jit_idle(timeout=15.0)

        try:
            eb.value |= 1
            assert _frameless_caller(200) == want_fl
            assert (eb.value & 1) == 0, f'hookless path failed to heal stale bit 0: {hex(eb.value)}'
        finally:
            eb.value &= ~1
    finally:
        shutdown()
