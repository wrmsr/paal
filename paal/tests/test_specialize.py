"""
The first end-to-end specialization: profile -> specialize -> guard -> deopt.

Under install(specialize=True) a function is first compiled with type-feedback instrumentation (the baseline). Once it
runs hot, it tiers up: a recompile that reads the recorded feedback and emits a guarded int fast path (direct
_PyLong_<op>) at each monomorphic (int, int) BINARY_OP site, with the generic BINARY_OP lowering as the *inline* deopt -
same localsplus, same function, no frame reconstruction (the whole reason the eager baseline is the deopt target).

These tests drive the real runtime loop: warm to compile, run hot to trigger tier-up, then assert the specialized code
is correct on ints (the fast path) AND on non-ints (the deopt path), and that non-monomorphic / non-arithmetic sites
are left generic.
"""
import time

import pytest

from .. import _rt
from .. import get_code_state
from .. import get_compiled_metadata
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


def _drive_tier_up(fn, *args) -> dict:  # noqa: ANN001, ANN002
    # run hot until the specialized recompile lands (or give up), returning the final metadata.
    deadline = time.monotonic() + 10.0
    while time.monotonic() < deadline:
        for _ in range(10):
            fn(*args)
        md = get_compiled_metadata(fn)
        if md is not None and md.get('kind') == 'specialized':
            return dict(md)
        time.sleep(0.02)
    return dict(get_compiled_metadata(fn) or {})


def test_specialize_off_by_default() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    def add(a, b):  # noqa: ANN001, ANN202
        return a + b

    install(threshold=1)  # no specialize
    try:
        for _ in range(50):
            add(1, 2)
        assert _await_ready(add) == 'READY'
        md = get_compiled_metadata(add)
        assert md is not None and md.get('kind') == 'baseline'
        assert 'specialized' not in md
    finally:
        shutdown()


def test_int_binop_tiers_up_and_stays_correct() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    def calc(a, b):  # noqa: ANN001, ANN202
        return a + b - 1  # NB_ADD then NB_SUBTRACT: two specializable sites

    install(threshold=1, specialize=True)
    try:
        for _ in range(3):
            calc(1, 2)
        assert _await_ready(calc) == 'READY'
        md = _drive_tier_up(calc, 10, 3)
        assert md.get('kind') == 'specialized', 'never tiered up'
        assert set(md['specialized'].values()) == {'_PyLong_Add', '_PyLong_Subtract'}
        # the fast path is correct on ints...
        for _ in range(20):
            assert calc(100, 25) == 124
    finally:
        shutdown()


def test_deopt_path_handles_non_int() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    def add(a, b):  # noqa: ANN001, ANN202
        return a + b

    install(threshold=1, specialize=True)
    try:
        for _ in range(3):
            add(1, 2)
        assert _await_ready(add) == 'READY'
        md = _drive_tier_up(add, 5, 6)
        assert md.get('kind') == 'specialized'
        # ...and the guard-miss deopt to the generic BINARY_OP is correct for every non-int shape:
        assert add(2, 3) == 5           # both int -> fast path
        assert add(1.5, 2.5) == 4.0     # floats -> deopt
        assert add(2, 3.0) == 5.0       # mixed -> deopt (left int, right not)
        assert add('a', 'b') == 'ab'    # strings -> deopt
        assert add([1], [2]) == [1, 2]  # lists -> deopt
    finally:
        shutdown()


def test_polymorphic_site_is_not_specialized() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    def add(a, b):  # noqa: ANN001, ANN202
        return a + b

    install(threshold=1, specialize=True)
    try:
        # feed it mixed types from the very first runs, so the site never looks monomorphic-int
        add(1, 2)
        assert _await_ready(add) == 'READY'
        for _ in range(3):
            add(1, 2)
            add(1.0, 2.0)
            add('x', 'y')
        md = _drive_tier_up(add, 1, 2.0)
        # it may or may not have tiered up, but if it did, the polymorphic site must NOT be specialized
        assert not md.get('specialized'), f'specialized a non-monomorphic site: {md.get("specialized")}'
        assert add(1, 2) == 3
        assert add('p', 'q') == 'pq'
    finally:
        shutdown()


def test_non_arithmetic_int_op_not_specialized() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    def divide(a, b):  # noqa: ANN001, ANN202
        return a / b  # NB_TRUE_DIVIDE returns float - deliberately not in the int fast-path set

    install(threshold=1, specialize=True)
    try:
        for _ in range(3):
            divide(6, 2)
        assert _await_ready(divide) == 'READY'
        md = _drive_tier_up(divide, 8, 2)
        assert not md.get('specialized'), 'true-divide must not be int-specialized'
        assert divide(9, 2) == 4.5
    finally:
        shutdown()
