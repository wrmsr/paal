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
    deadline = time.monotonic() + 60.0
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


##
# What a CALL site's word says about its callable (docs/50, 53): a kind in bits 1-2 of an address. An address
# recorded here is sure only of 8-byte alignment - a static type is a global of the interpreter, wherever its linker
# put it: on macOS weakref.ref sits at 8 mod 16, and a mark in bit 3 was part of its address.


class _Ref:  # (stands in for a static type at an address of 8 mod 16: only the address matters to the reader)
    pass


def _decode(word: int, live: dict, codes: dict | None = None):  # noqa: ANN202
    from ..feedback import _read_callee  # noqa: PLC0415, PLC2701

    return _read_callee(word, (codes or {}).get, live)


@pytest.mark.parametrize('addr', [0x1_0000_1000, 0x1_0000_1008, 0x7F00_0000_0018])
def test_a_callee_word_reads_back_at_any_8_byte_aligned_address(addr: int) -> None:
    from ..feedback import BOUND_METHOD_BIT  # noqa: PLC0415
    from ..feedback import BUILTIN_BIT  # noqa: PLC0415
    from ..feedback import CALLEE_KIND_MASK  # noqa: PLC0415
    from ..feedback import INSTANCE_BITS  # noqa: PLC0415
    from ..feedback import KNOWN_BUILTINS  # noqa: PLC0415
    from ..feedback import POLYMORPHIC  # noqa: PLC0415

    # the marks fit under 8-byte alignment, apart from the POLYMORPHIC sentinel's bit, and are told apart
    assert CALLEE_KIND_MASK == 6 and not (CALLEE_KIND_MASK & POLYMORPHIC)
    assert len({0, BOUND_METHOD_BIT, BUILTIN_BIT, INSTANCE_BITS}) == 4
    assert all(k & ~CALLEE_KIND_MASK == 0 for k in (BOUND_METHOD_BIT, BUILTIN_BIT, INSTANCE_BITS))

    live = {addr: _Ref}
    code = test_feedback_off_by_default.__code__

    called = _decode(addr, live)                         # the class itself called: weakref.ref(x)
    assert (called.state, called.type, called.instance, called.addr) == ('monomorphic', _Ref, False, 0)

    instance = _decode(addr | INSTANCE_BITS, live)       # an instance of it called: r()
    assert (instance.state, instance.type, instance.instance) == ('monomorphic', _Ref, True)

    plain = _decode(addr, {}, {addr: code})              # a plain function: its code
    assert (plain.code, plain.bound, plain.type) == (code, False, None)

    bound = _decode(addr | BOUND_METHOD_BIT, {}, {addr: code})
    assert (bound.code, bound.bound, bound.instance) == (code, True, False)

    unknown = _decode(addr | BUILTIN_BIT, live)          # a builtin the reader does not plan
    assert (unknown.c_function, unknown.builtin, unknown.type) == (True, None, None)
    (ml, fn), *_ = KNOWN_BUILTINS.items()
    known = _decode(ml | BUILTIN_BIT, live)
    assert known.builtin is fn and known.c_function

    # nothing recorded is mistaken for another kind
    gone = _decode(addr | INSTANCE_BITS, {})
    assert (gone.state, gone.type, gone.instance) == ('monomorphic', None, True)


def test_every_address_a_call_site_records_is_8_byte_aligned() -> None:
    import builtins  # noqa: PLC0415
    import weakref  # noqa: PLC0415

    from ..feedback import KNOWN_BUILTINS  # noqa: PLC0415
    from ..feedback import _cfunction_def  # noqa: PLC0415, PLC2701

    seen: set[int] = set()
    todo: list[type] = [object]
    while todo:
        if id(tp := todo.pop()) not in seen:
            seen.add(id(tp))
            todo.extend(type.__subclasses__(tp))
    assert all(addr % 8 == 0 for addr in seen)                      # classes, and the types of callable instances
    assert all(ml % 8 == 0 for ml in KNOWN_BUILTINS)                # method definitions
    assert _cfunction_def(builtins.sorted) % 8 == 0 and _cfunction_def([].append) % 8 == 0
    assert id(test_feedback_off_by_default.__code__) % 8 == 0       # code objects
    assert id(weakref.ref) % 8 == 0


def test_a_weakref_made_and_called_is_recorded_as_what_it_is() -> None:
    # the generated code's side of it: the class called records the class, an instance called its type, marked
    import weakref  # noqa: PLC0415

    if not _native():
        pytest.skip('no native backend for this arch')

    class A:
        pass

    def make(x):  # noqa: ANN001, ANN202
        return weakref.ref(x)

    def call(r):  # noqa: ANN001, ANN202
        return r()

    a = A()
    install(threshold=1, feedback=True)
    try:
        for fn, arg in ((make, a), (call, weakref.ref(a))):
            for _ in range(5):
                fn(arg)
            assert _await_ready(fn) == 'READY'
            for _ in range(5):
                fn(arg)
        made = _sole_call(make)
        assert (made.state, made.type, made.instance) == ('monomorphic', weakref.ref, False)
        deref = _sole_call(call)
        assert (deref.state, deref.type, deref.instance) == ('monomorphic', weakref.ref, True)
    finally:
        shutdown()


def _sole_call(fn):  # noqa: ANN001, ANN202
    fb = get_type_feedback(fn)
    assert fb is not None
    (site,) = [s for s in fb.values() if s.op == 'CALL']
    return site.operands[0]
