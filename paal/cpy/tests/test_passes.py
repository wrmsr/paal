"""The runtime-op passes: frame-slot forwarding's invalidation rules, and what tag knowledge then removes."""
import sys

import pytest

from ... import install
from ... import shutdown
from ...mir.nodes import Const
from ...mir.nodes import Copy
from ...mir.nodes import Load
from ...mir.nodes import Ty
from ...testing import native_backend
from ...testing import wait_compiled
from ..builder import FrameFunctionBuilder
from ..ops import SrClose
from ..passes import forward_frame_slots
from ..passes import resolve_known_tags


##


def _fn(nlocalsplus: int = 2):  # noqa: ANN202
    b = FrameFunctionBuilder('t')
    b.block('start')
    lp = b.localsplus()
    b.fn.meta['localsplus'] = lp
    b.fn.meta['nlocalsplus'] = nlocalsplus
    return b, lp


def _loads(b: FrameFunctionBuilder) -> int:
    return sum(isinstance(i, Load) for blk in b.fn.blocks for i in blk.insts)


def test_a_stack_slot_survives_a_call_and_its_borrow_close_is_removed() -> None:
    b, lp = _fn()
    ref = b.sr_borrow(b.load(b.add(lp, 0)))       # LOAD_FAST_BORROW local 0 ...
    b.store(ref, b.add(lp, 2 * 8))                 # ... to operand-stack slot 2
    b.call(Const(0x1000), [(Ty.L, ref)], ty=None)  # some leaf call (not handed the frame)
    b.sr_close(b.load(b.add(lp, 2 * 8)))           # DECREF_INPUTS: reload + close
    b.ret(0)
    assert forward_frame_slots(b.fn) == 1
    assert resolve_known_tags(b.fn) == 1           # the reload is the borrow: its close is a no-op, removed
    assert not any(isinstance(i, SrClose) for i in b.fn.blocks[0].insts)


def test_a_local_slot_does_not_survive_a_call() -> None:
    b, lp = _fn()
    v = b.load(b.add(lp, 8 * 8))
    b.store(v, b.add(lp, 1 * 8))                   # STORE_FAST local 1
    b.call(Const(0x1000), [], ty=None)             # arbitrary code: may rebind local 1 via f_locals
    b.load(b.add(lp, 1 * 8))                       # LOAD_FAST local 1: must really reload
    b.ret(0)
    assert forward_frame_slots(b.fn) == 0


def test_a_call_handed_the_frame_ends_every_frame_fact() -> None:
    b, lp = _fn()
    v = b.load(b.add(lp, 8 * 8))
    b.store(v, b.add(lp, 3 * 8))                   # operand-stack slot 3
    b.call(Const(0x1000), [(Ty.L, b.frame)], ty=None)  # a helper given the frame may write the window
    b.load(b.add(lp, 3 * 8))
    b.ret(0)
    assert forward_frame_slots(b.fn) == 0


def test_forwarded_loads_become_copies() -> None:
    b, lp = _fn()
    v = b.load(b.add(lp, 8 * 8))
    b.store(v, b.add(lp, 4 * 8))
    b.load(b.add(lp, 4 * 8))
    b.ret(0)
    n = _loads(b)
    assert forward_frame_slots(b.fn) == 1
    assert _loads(b) == n - 1
    assert any(isinstance(i, Copy) and i.src == v for i in b.fn.blocks[0].insts)


def _diamond(b: FrameFunctionBuilder, lp, arm, *, named: bool = True) -> None:  # noqa: ANN001
    # an operand stored to stack slot 2 and reloaded after a diamond - one arm falls through, `arm` builds the other.
    # `named`: the join is one the lowering names for forwarding (fn.meta['forward_joins']).
    if named:
        b.fn.meta['forward_joins'] = {'join'}
    v = b.load(b.add(lp, 8 * 8))
    b.store(v, b.add(lp, 2 * 8))
    b.jnz(b.load(b.add(lp, 9 * 8)), 'side', 'join')
    b.block('side')
    arm()
    b.jmp('join')
    b.block('join')
    b.load(b.add(lp, 2 * 8))
    b.ret(0)


def test_a_fact_both_arms_of_a_diamond_hold_reaches_a_named_join() -> None:
    b, lp = _fn()
    _diamond(b, lp, lambda: b.call(Const(0x1000), [], ty=None))  # (not handed the frame: operand slots are safe)
    assert forward_frame_slots(b.fn) == 1

    b, lp = _fn()
    _diamond(b, lp, lambda: b.call(Const(0x1000), [], ty=None), named=False)
    assert forward_frame_slots(b.fn) == 0


def test_a_fact_one_arm_of_a_diamond_ends_does_not_reach_the_join() -> None:
    b, lp = _fn()
    _diamond(b, lp, lambda: b.call(Const(0x1000), [(Ty.L, lp)], ty=None))  # may write the window
    assert forward_frame_slots(b.fn) == 0

    b, lp = _fn()
    _diamond(b, lp, lambda: b.store(b.load(b.add(lp, 10 * 8)), b.add(lp, 2 * 8)))  # another value in the slot
    assert forward_frame_slots(b.fn) == 0


def test_a_fact_does_not_reach_a_loop_header() -> None:
    # the header's other predecessor is the loop's own end, not yet seen: whatever it stores, the header knows nothing
    b, lp = _fn()
    b.fn.meta['forward_joins'] = {'head'}
    v = b.load(b.add(lp, 8 * 8))
    b.store(v, b.add(lp, 2 * 8))
    b.jmp('head')
    b.block('head')
    b.load(b.add(lp, 2 * 8))
    b.store(b.load(b.add(lp, 10 * 8)), b.add(lp, 2 * 8))
    b.jnz(b.load(b.add(lp, 9 * 8)), 'head', 'out')
    b.block('out')
    b.ret(0)
    assert forward_frame_slots(b.fn) == 0


def test_a_writer_of_locals_only_ends_the_facts_of_locals_alone() -> None:
    # the deferred locals' write-back (docs/58): handed localsplus, it writes local slots - and closes what was in
    # them, which may run a finalizer that rebinds any local - but never an operand's slot
    def build(declared: bool):  # noqa: ANN202
        b, lp = _fn()
        v = b.load(b.add(lp, 8 * 8))
        b.store(v, b.add(lp, 1 * 8))                   # local 1
        b.store(v, b.add(lp, 2 * 8))                   # operand-stack slot 2
        helper = b.copy(0x1000)
        if declared:
            b.fn.meta.setdefault('writes_locals_only', set()).add(helper)
        b.call(helper, [(Ty.L, lp)], ty=None)
        local = b.load(b.add(lp, 1 * 8))
        operand = b.load(b.add(lp, 2 * 8))
        b.ret(0)
        forwarded = forward_frame_slots(b.fn)
        copies = {i.dst for i in b.fn.blocks[0].insts if isinstance(i, Copy) and i.src == v}
        return forwarded, local in copies, operand in copies

    assert build(declared=False) == (0, False, False)
    assert build(declared=True) == (1, False, True)


def _rebind() -> None:
    sys._getframe(1).f_locals['x'] = 'rebound'  # PEP 667: writes through to the caller's fast local


def test_a_local_rebound_through_f_locals_is_seen_by_jitted_code() -> None:
    if not native_backend():
        pytest.skip('no native backend for this arch')

    def f():  # noqa: ANN202
        x = 'orig'
        _rebind()
        return x

    assert f() == 'rebound'
    install(threshold=1, specialize=True)
    try:
        f()
        assert wait_compiled(f) == 'READY'
        for _ in range(50):
            assert f() == 'rebound'
    finally:
        shutdown()


class _RebindOnDel:
    def __del__(self) -> None:
        sys._getframe(1).f_locals['x'] = 'rebound-by-del'  # frame 1: the frame whose decref ran this finalizer


def test_a_local_rebound_by_a_finalizer_is_seen_by_jitted_code() -> None:
    # No call is handed the frame between storing x and reading it back - but the decref of r's old value runs
    # __del__, which rebinds x through f_locals: the forwarding must not survive that close.
    if not native_backend():
        pytest.skip('no native backend for this arch')

    def f():  # noqa: ANN202
        r: object = _RebindOnDel()
        x = 'orig'
        r = None  # noqa: F841 - the close of the old value runs __del__
        return x

    assert f() == 'rebound-by-del'
    install(threshold=1, specialize=True)
    try:
        f()
        assert wait_compiled(f) == 'READY'
        for _ in range(50):
            assert f() == 'rebound-by-del'
    finally:
        shutdown()
