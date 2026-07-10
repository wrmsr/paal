"""
Type feedback: the baseline tier, compiled under install(feedback=True), records the observed operand type at each
BINARY_OP site into a per-code feedback buffer whose address is baked into the machine code. This is the first step of
the profiling substrate that will feed the optimizing tier - so the tests assert both that the observations are correct
AND that instrumentation never changes the program's result (feedback writes to a private buffer, never to the stack).
"""
import time

import pytest

from .. import _rt
from .. import get_code_state
from .. import get_type_feedback
from .. import install
from .. import shutdown
from ..feedback import TypeFeedback


##


def _native() -> bool:
    return _rt.get_build_info()['machine'] in ('arm64', 'amd64')


def _await_ready(fn) -> str:  # noqa: ANN001
    deadline = time.monotonic() + 10.0
    while get_code_state(fn)['state'] not in ('READY', 'FAILED') and time.monotonic() < deadline:
        time.sleep(0.02)
    return get_code_state(fn)['state']


def test_feedback_off_by_default() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    def add(a, b):  # noqa: ANN001, ANN202
        return a + b

    install(threshold=1)  # no feedback -> dumb 1:1
    try:
        for _ in range(5):
            add(1, 2)
        assert _await_ready(add) == 'READY'
        for _ in range(5):
            add(3, 4)
        assert get_type_feedback(add) is None  # nothing recorded; the code is a plain 1:1 executor
    finally:
        shutdown()


def test_monomorphic_int_feedback() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    def add(a, b):  # noqa: ANN001, ANN202
        return a + b + 1  # two BINARY_OP sites

    install(threshold=1, feedback=True)
    try:
        for _ in range(5):
            add(1, 2)
        assert _await_ready(add) == 'READY'
        for _ in range(20):
            assert add(10, 20) == 31  # instrumentation must not disturb the result

        fb = get_type_feedback(add)
        assert fb is not None
        assert len(fb) == 2  # a+b and (a+b)+1
        for tf in fb.values():
            assert tf.is_monomorphic
            assert tf.type is int
    finally:
        shutdown()


def test_polymorphic_after_mixed_types() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    def combine(a, b):  # noqa: ANN001, ANN202
        return a + b

    install(threshold=1, feedback=True)
    try:
        combine(1, 2)
        assert _await_ready(combine) == 'READY'

        def sole(fn) -> TypeFeedback:  # noqa: ANN001
            fb = get_type_feedback(fn)
            assert fb is not None
            return next(iter(fb.values()))

        for _ in range(10):
            combine(1, 2)
        first = sole(combine)
        assert first.is_monomorphic and first.type is int

        # a second, distinct operand type at the same site -> polymorphic, and it stays that way
        assert combine('x', 'y') == 'xy'
        assert combine(1.0, 2.0) == 3.0
        after = sole(combine)
        assert after.state == 'polymorphic'
        assert after.type is None

        for _ in range(10):
            combine(1, 2)  # reverting to int does not un-poison the site
        assert sole(combine).state == 'polymorphic'
    finally:
        shutdown()


def test_feedback_offsets_match_bytecode() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    def f(a, b, c):  # noqa: ANN001, ANN202
        return a * b - c

    import dis
    binop_offsets = {i.offset for i in dis.get_instructions(f) if i.opname == 'BINARY_OP'}

    install(threshold=1, feedback=True)
    try:
        f(2, 3, 4)
        assert _await_ready(f) == 'READY'
        for _ in range(10):
            assert f(2, 3, 4) == 2
        fb = get_type_feedback(f)
        assert fb is not None
        assert set(fb) == binop_offsets  # one feedback site per BINARY_OP, keyed by its true bytecode offset
        assert all(tf.is_monomorphic and tf.type is int for tf in fb.values())
    finally:
        shutdown()
