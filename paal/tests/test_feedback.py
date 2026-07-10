"""
Type feedback: the baseline tier, compiled under install(feedback=True), records the observed type of each operand at
every instrumented site (BINARY_OP, the unary ops, TO_BOOL, IS_OP, CONTAINS_OP) into a per-code feedback buffer whose
address is baked into the machine code. This is the first step of the profiling substrate that will feed the optimizing
tier - so the tests assert both that the observations are correct (per operand) AND that instrumentation never changes
the program's result (feedback writes to a private buffer, never to the stack).
"""
import time

import pytest

from .. import _rt
from .. import get_code_state
from .. import get_type_feedback
from .. import install
from .. import shutdown
from ..feedback import SiteFeedback


##


def _native() -> bool:
    return _rt.get_build_info()['machine'] in ('arm64', 'amd64')


def _await_ready(fn) -> str:  # noqa: ANN001
    deadline = time.monotonic() + 10.0
    while get_code_state(fn)['state'] not in ('READY', 'FAILED') and time.monotonic() < deadline:
        time.sleep(0.02)
    return get_code_state(fn)['state']


def _sole(fn) -> SiteFeedback:  # noqa: ANN001
    fb = get_type_feedback(fn)
    assert fb is not None
    return next(iter(fb.values()))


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


def test_binary_op_records_both_operands() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    def add(a, b):  # noqa: ANN001, ANN202
        return a + b + 1  # two BINARY_OP sites, each with two operands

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
        for site in fb.values():
            assert site.op == 'BINARY_OP'
            assert len(site.operands) == 2  # left AND right, not just left
            assert site.left.is_monomorphic and site.left.type is int
            assert site.right.is_monomorphic and site.right.type is int
            assert site.is_monomorphic
    finally:
        shutdown()


def test_operands_tracked_independently() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    def mul(a, b):  # noqa: ANN001, ANN202
        return a * b

    install(threshold=1, feedback=True)
    try:
        mul(2, 3)
        assert _await_ready(mul) == 'READY'
        # left always int, right always str -> the two operands must settle on different types independently
        for _ in range(10):
            assert mul(3, 'ab') == 'ababab'
        site = _sole(mul)
        assert site.left.is_monomorphic and site.left.type is int
        assert site.right.is_monomorphic and site.right.type is str
        assert site.is_monomorphic  # both operands individually monomorphic
    finally:
        shutdown()


def test_polymorphic_operand_poisons_only_itself() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    def combine(a, b):  # noqa: ANN001, ANN202
        return a + b

    install(threshold=1, feedback=True)
    try:
        combine(1, 2)
        assert _await_ready(combine) == 'READY'
        for _ in range(10):
            combine(1, 2)
        assert _sole(combine).left.type is int and _sole(combine).right.type is int

        # vary only the right operand's type; the left stays int
        assert combine(1, 2.0) == 3.0
        site = _sole(combine)
        assert site.left.is_monomorphic and site.left.type is int  # left untouched
        assert site.right.state == 'polymorphic'                   # right poisoned
        assert not site.is_monomorphic
    finally:
        shutdown()


def test_unary_op_single_operand() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    def neg(a):  # noqa: ANN001, ANN202
        return -a  # UNARY_NEGATIVE: one operand

    install(threshold=1, feedback=True)
    try:
        neg(1)
        assert _await_ready(neg) == 'READY'
        for _ in range(10):
            assert neg(5) == -5
        site = _sole(neg)
        assert site.op == 'UNARY_NEGATIVE'
        assert len(site.operands) == 1
        assert site.operands[0].is_monomorphic and site.operands[0].type is int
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
        assert all(s.is_monomorphic and s.left.type is int and s.right.type is int for s in fb.values())
    finally:
        shutdown()
