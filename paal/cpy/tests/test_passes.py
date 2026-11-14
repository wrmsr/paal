"""The runtime-op passes: frame-slot forwarding's invalidation rules, and what tag knowledge then removes."""
import sys

import pytest

from ... import install
from ... import shutdown
from ...mir.nodes import Add
from ...mir.nodes import Call
from ...mir.nodes import Const
from ...mir.nodes import Copy
from ...mir.nodes import Jmp
from ...mir.nodes import Jnz
from ...mir.nodes import Load
from ...mir.nodes import Store
from ...mir.nodes import Ty
from ...testing import native_backend
from ...testing import wait_compiled
from ..builder import FrameFunctionBuilder
from ..layout import object_layout
from ..ops import SetInstrPtr
from ..ops import SetStackTop
from ..ops import SrClose
from ..passes import expand_frame_stores
from ..passes import forward_frame_slots
from ..passes import resolve_known_tags
from ..passes import sink_frame_stores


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


##
# frame-state stores, held back to where something can look (docs/69)


def _const(v: object) -> int:
    assert isinstance(v, Const)
    return v.value


def _tops(blk) -> list[int]:  # noqa: ANN001
    return [_const(i.args[1]) for i in blk.insts if isinstance(i, SetStackTop)]


def _blocks(b: FrameFunctionBuilder) -> dict:
    return {blk.label: blk for blk in b.fn.blocks}


def test_a_stackpointer_store_is_made_once_before_the_call_that_can_look() -> None:
    # three "instructions", each its own block and each syncing the stackpointer; one call, at the end
    b = FrameFunctionBuilder('t')
    b.block('start')
    b.set_stacktop(1)
    guard = b.cmp('ceql', b.load(b.add(b.frame, 0x100)), 0)
    b.jnz(guard, 'miss', 'two')
    b.block('miss', cold=True)
    b.ret(0)
    b.block('two')
    b.set_stacktop(2)
    b.jmp('three')
    b.block('three')
    b.set_stacktop(3)
    b.call(Const(0x1000), [], ty=None)
    b.ret(1)

    assert sink_frame_stores(b.fn) == 1
    blocks = _blocks(b)
    assert _tops(blocks['start']) == [] and _tops(blocks['two']) == []
    assert _tops(blocks['three']) == [3]                         # before the call; the return finds it stored
    assert isinstance(blocks['three'].insts[-1], Call)
    assert _tops(blocks['miss']) == [1]                          # the miss returns: the runtime reads the frame


def test_a_store_only_one_arm_needs_moves_onto_that_edge() -> None:
    # after the store, one arm overwrites it unseen; the other joins a block that looks at it - a join, which the
    # entry reaches too, holding nothing back
    b = FrameFunctionBuilder('t')
    b.block('start')
    b.jnz(b.cmp('ceql', b.load(b.add(b.frame, 0x100)), 0), 'head', 'shared')
    b.block('head')
    b.set_stacktop(1)
    b.jnz(b.cmp('ceql', b.load(b.add(b.frame, 0x108)), 0), 'shared', 'hot')
    b.block('hot')
    b.set_stacktop(2)
    b.call(Const(0x1000), [], ty=None)
    b.ret(1)
    b.block('shared', cold=True)
    b.call(Const(0x1000), [], ty=None)
    b.ret(0)

    sink_frame_stores(b.fn)
    blocks = _blocks(b)
    assert _tops(blocks['head']) == [] and _tops(blocks['hot']) == [2] and _tops(blocks['shared']) == []
    via = [blk for blk in b.fn.blocks if blk.label.startswith('head.fs')]
    assert len(via) == 1 and via[0].cold and _tops(via[0]) == [1]
    assert via[0].term == Jmp('shared')
    term = blocks['head'].term
    assert isinstance(term, Jnz) and term.if_true == via[0].label and term.if_false == 'hot'


def test_a_call_not_handed_the_frame_leaves_the_field_as_stored() -> None:
    b = FrameFunctionBuilder('t')
    b.block('start')
    b.set_stacktop(2)
    b.call(Const(0x1000), [(Ty.L, Const(7))], ty=None)   # looks (a collection can), cannot write
    b.set_stacktop(2)                                    # ... so this one is not needed
    b.call(Const(0x1000), [(Ty.L, b.frame)], ty=None)    # handed the frame: it may have moved the stackpointer
    b.set_stacktop(2)
    b.ret(0)

    sink_frame_stores(b.fn)
    (blk,) = b.fn.blocks
    kinds = [type(i).__name__ for i in blk.insts]
    assert kinds == ['SetStackTop', 'Call', 'Call', 'SetStackTop']


def test_a_plain_store_to_the_field_replaces_what_was_held_back() -> None:
    # RERAISE: frame->instr_ptr is set from a value on the stack, after the instruction's own SetInstrPtr
    lay = object_layout()
    b = FrameFunctionBuilder('t')
    b.block('start')
    b.set_instr_ptr(8)
    b.store(b.load(b.add(b.frame, 0x100)), b.add(b.frame, lay.frame_instr_ptr_offset))
    b.call(Const(0x1000), [], ty=None)
    b.ret(0)

    sink_frame_stores(b.fn)
    assert not any(isinstance(i, SetInstrPtr) for i in b.fn.blocks[0].insts)


def test_a_store_held_back_around_a_loop_is_made_where_the_loop_looks() -> None:
    b = FrameFunctionBuilder('t')
    b.block('start')
    b.set_stacktop(1)
    b.jmp('loop')
    b.block('loop')
    b.set_stacktop(1)
    b.jnz(b.cmp('ceql', b.load(b.add(b.frame, 0x100)), 0), 'loop', 'out')
    b.block('out')
    b.call(Const(0x1000), [], ty=None)
    b.ret(0)

    sink_frame_stores(b.fn)
    blocks = _blocks(b)
    assert _tops(blocks['start']) == [] and _tops(blocks['loop']) == []   # nothing in the loop looks
    assert _tops(blocks['out']) == [1]


def test_the_frame_stores_left_are_expanded_to_plain_stores() -> None:
    lay = object_layout()
    b = FrameFunctionBuilder('t')
    b.block('start')
    b.set_stacktop(3)
    b.set_instr_ptr(8)
    b.ret(0)

    sink_frame_stores(b.fn)
    expand_frame_stores(b.fn)
    insts = b.fn.blocks[0].insts
    assert not any(isinstance(i, (SetStackTop, SetInstrPtr)) for i in insts)
    stores = [i for i in insts if isinstance(i, Store)]
    assert len(stores) == 2
    adds: dict[object, Add] = {i.dst: i for i in insts if isinstance(i, Add)}
    assert {_const(adds[s.addr].rhs) for s in stores} == {lay.frame_stackpointer_offset, lay.frame_instr_ptr_offset}
    assert lay.frame_localsplus_offset + 3 * lay.stackref_size in {_const(adds[s.val].rhs) for s in stores}
