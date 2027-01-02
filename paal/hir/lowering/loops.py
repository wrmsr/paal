"""
FOR_ITER, lowered by this engine (docs/81): the step of a loop, on the frame as the graph's terminator has it - the
iterator in the frame's slot at the top of the operand stack, the next item left in the slot above it on the way
to the loop's body, nothing on the way out of the loop.

What the built-in tier's lowering does for every loop - CPython's FOR_ITER_LIST, _TUPLE and _RANGE in line, one after
the other, then the runtime's step - is done here for the loop there is: the first tier records what a loop is made
over (GET_ITER's operand: profiling.kinds.operand_types), and the step is the one path for that - a list's, a
tuple's, a range's in line; a generator's through the stub that resumes its compiled code (lowering.entries) - with
the runtime's step behind it for anything else. A loop the profile says nothing of, or several things, has all three,
as before. A fifth of the code of a `for`, and no chain of type tests in front of the path taken.

The three in line run no Python, need the iterator to be this thread's alone (as ceval's specializations do in the
free-threaded build), and are transcribed from the built-in tier's (docs/43), which transcribed ceval's.

The runtime's step can run Python - `__next__` - so it is a side path of the instruction's (ops): pending
locals are written back before it (`flush`), and after it the frame is asked whether that Python took a frame
object - through which alone it can have written a local: then the frame is the interpreter's, at the first
instruction of the way the step went.
"""
import array
import typing as ta

from ... import _rt
from ...bytecode.decoding import DecodedInstr
from ...cpy.conventions import DEOPT_SENTINEL
from ...cpy.conventions import PERIODIC_EVERY
from ...cpy.layout import array_layout
from ...cpy.layout import object_layout
from ...llpy.lib.sets import set_iter_step_inline as _ll_set_iter_step_inline
from ...llpy.types import MTYPES as _LL_MTYPES
from ...mir import Ty
from ...mir.nodes import CC_DEFAULT
from ...mir.nodes import CC_PRESERVE_ALL
from ...mir.nodes import Const as MirConst
from ...mir.nodes import Phi as MirPhi
from ...mir.nodes import Temp
from ...mir.nodes import Value as MirValue
from ...utils import check
from ...utils import dataclasses as dc
from ..ir.ops import BackEdge
from ..ir.ops import VirtualTuple
from ..ir.ops import is_raw_float_list_val
from ..ir.ops import is_raw_int_list_val
from ..ir.reps import Rep
from ..ir.states import FrameState
from ..ir.values import Value
from .arraylocks import ArrayLocks
from .assets import RuntimeAssets
from .depstracker import DepsTracker
from .entries import emit_code_local_monitors_check
from .entrymeta import FOR_ITER_STUB
from .excpads import ExceptionPads
from .frameaddr import FrameAddressing
from .guardsink import GuardDeoptSink
from .materializer import ValueMaterializer
from .mirstate import MirEmitter
from .rules import lowers


if ta.TYPE_CHECKING:
    from .callouts import CallOutCoordinator
    from .context import LowerRuleCtx


##


_OBJ = object_layout()
_ARR = array_layout()
_LL = _rt.get_ll_layout()

# what a loop was seen made over (the lifter's reading of the profile) -> the paths in line for it
KINDS: ta.Mapping[type, str] = frozendict({
    list: 'list',
    tuple: 'tuple',
    range: 'range',
})


@dc.dataclass(frozen=True, slots=True)
class Step:
    """One FOR_ITER, as the lowering hands it over."""

    instr: DecodedInstr = dc.field() | dc.field_options(repr_fn='short')
    depth: int                 # the operand stack's depth with the iterator on it
    exhausted: str             # the labels each way
    body: str
    # ... and where the interpreter goes on each way, if it must
    exhausted_at: DecodedInstr = dc.field() | dc.field_options(repr_fn='short')
    body_at: DecodedInstr = dc.field() | dc.field_options(repr_fn='short')
    # 'list', 'tuple', 'range', 'generator'; None: not known
    kind: str | None = dc.field() | dc.field_options(repr_fn='or_none')
    raised: str                # where to go when the step has raised (the frame as it is here)
    # writes pending locals back; None: there are none (an observed graph)
    flush: ta.Callable[[], None] | None = dc.field() | dc.field_options(repr_fn='short')
    # in-body FOR_ITER: iterator directly from SSA, next item written to alloca, generic path lazily pushes callee chain
    iter_ref: MirValue | None = dc.field(default=None) | dc.field_options(repr_fn='or_none')
    idx_slot: MirValue | None = dc.field(default=None) | dc.field_options(repr_fn='or_none')
    next_slot: MirValue | None = dc.field(default=None) | dc.field_options(repr_fn='or_none')
    callee_generic: ta.Callable[[MirValue], None] | None = dc.field(default=None) | dc.field_options(repr_fn='short')
    state: FrameState | None = dc.field(default=None) | dc.field_options(repr_fn='short')


def _list_virtual(
        mir: MirEmitter,
        seq: MirValue,
        idx_slot: MirValue,
        idx_val: MirValue,
        slot: MirValue,
        has_next: str,
        exhausted: str,
        generic: str,
) -> None:
    b = mir.b
    owned = b.cmp('ceql', b.load(b.add(seq, _OBJ.ob_tid_offset), ty=Ty.L, atomic='relaxed'), b.tid, ty=Ty.W)
    shared_bit = b.and_(
        b.load(b.add(seq, _OBJ.ob_gc_bits_offset), ty=Ty.W, op='loadub', atomic='relaxed'),
        _OBJ.gc_bits_shared, ty=Ty.W)
    readable = mir.cont()
    b.jnz(b.or_(owned, shared_bit, ty=Ty.W), readable, generic)
    b.block(readable)
    idx = b.sar(idx_val, _OBJ.stackref_int_shift)
    done, in_size = mir.cont(), mir.cont()
    size = b.load(b.add(seq, _OBJ.var_size_offset), ty=Ty.L, atomic='relaxed')
    b.jnz(b.cmp('cultl', idx, size, ty=Ty.W), in_size, done)
    b.block(in_size)
    items = b.load(b.add(seq, _OBJ.list_items_offset), ty=Ty.L, op='ldarl')
    has_items = mir.cont()
    b.jnz_nonnull(items, has_items, done)
    b.block(has_items)
    in_cap = mir.cont()
    cap = b.load(b.sub(items, 8), ty=Ty.L)
    b.jnz(b.cmp('cultl', idx, cap, ty=Ty.W), in_cap, done)
    b.block(in_cap)
    item_addr = b.add(items, b.mul(idx, 8))
    obj = b.load(item_addr, ty=Ty.L, op='ldarl')
    has_obj = mir.cont()
    b.jnz_nonnull(obj, has_obj, generic)
    b.block(has_obj)
    ref = b.sr_try_new_compare(item_addr, obj)
    took = mir.cont()
    b.jnz_nonnull(ref, took, generic)
    b.block(took)
    b.store(b.add(idx_val, 1 << _OBJ.stackref_int_shift), idx_slot, ty=Ty.L)
    b.store(ref, slot, ty=Ty.L)
    b.jmp(has_next)
    b.block(done)
    b.store(_OBJ.tag_int(-1), idx_slot, ty=Ty.L)
    b.jmp(exhausted)


def _tuple_virtual(
        mir: MirEmitter,
        seq: MirValue,
        idx_slot: MirValue,
        idx_val: MirValue,
        slot: MirValue,
        has_next: str,
        exhausted: str,
) -> None:
    b = mir.b
    idx = b.sar(idx_val, _OBJ.stackref_int_shift)
    inside = mir.cont()
    size = b.load(b.add(seq, _OBJ.var_size_offset), ty=Ty.L)
    b.jnz(b.cmp('cultl', idx, size, ty=Ty.W), inside, exhausted)
    b.block(inside)
    item = b.load(b.add(b.add(seq, _OBJ.tuple_items_offset), b.mul(idx, 8)), ty=Ty.L)
    b.store(b.add(idx_val, 1 << _OBJ.stackref_int_shift), idx_slot, ty=Ty.L)
    b.store(b.sr_new(item), slot, ty=Ty.L)
    b.jmp(has_next)


def _unique(mir: MirEmitter, it: MirValue, miss: str) -> None:
    """The iterator is this thread's alone - unlocked, owned by it, one local ref, no shared ones - or `miss`."""

    b = mir.b
    for flag in (
            lambda: b.cmp(
                'ceqw',
                b.load(b.add(it, _LL['ob_mutex_offset']), ty=Ty.W, op='loadub', atomic='relaxed'),
                0,
                ty=Ty.W,
            ),
            lambda: b.cmp('ceql', b.load(b.add(it, _OBJ.ob_tid_offset), ty=Ty.L, atomic='relaxed'), b.tid, ty=Ty.W),
            lambda: b.cmp('ceql', b.load_u32(b.add(it, _OBJ.ob_ref_local_offset), atomic='relaxed'), 1, ty=Ty.W),
            lambda: b.cmp('ceql', b.load(b.add(it, _OBJ.ob_ref_shared_offset), ty=Ty.L, atomic='relaxed'), 0, ty=Ty.W),
    ):
        ok = mir.cont()
        b.jnz(flag(), ok, miss)
        b.block(ok)


def _list(
        mir: MirEmitter,
        assets: RuntimeAssets,
        addr: FrameAddressing,
        step: Step,
        it: MirValue,
        slot: MirValue,
        has_next: str,
        exhausted: str,
        generic: str,
) -> None:
    # _PyList_GetItemRefNoLock, transcribed (the list owned by this thread or shared, so a concurrent resize frees
    # the old item array through QSBR; capacity from the array's header)
    b = mir.b
    seq = b.load(b.add(it, _OBJ.seqiter_seq_offset), ty=Ty.L)
    has_seq = mir.cont()
    b.jnz_nonnull(seq, has_seq, generic)
    b.block(has_seq)
    owned = b.cmp('ceql', b.load(b.add(seq, _OBJ.ob_tid_offset), ty=Ty.L, atomic='relaxed'), b.tid, ty=Ty.W)
    shared_bit = b.and_(
        b.load(b.add(seq, _OBJ.ob_gc_bits_offset), ty=Ty.W, op='loadub', atomic='relaxed'),
        _OBJ.gc_bits_shared, ty=Ty.W)
    readable = mir.cont()
    b.jnz(b.or_(owned, shared_bit, ty=Ty.W), readable, generic)
    b.block(readable)
    index_addr = b.add(it, _OBJ.seqiter_index_offset)
    idx = b.load(index_addr, ty=Ty.L)
    done, in_size = mir.cont(), mir.cont()
    size = b.load(b.add(seq, _OBJ.var_size_offset), ty=Ty.L, atomic='relaxed')
    b.jnz(b.cmp('cultl', idx, size, ty=Ty.W), in_size, done)
    b.block(in_size)
    items = b.load(b.add(seq, _OBJ.list_items_offset), ty=Ty.L, op='ldarl')
    has_items = mir.cont()
    b.jnz_nonnull(items, has_items, done)
    b.block(has_items)
    in_cap = mir.cont()
    cap = b.load(b.sub(items, 8), ty=Ty.L)
    b.jnz(b.cmp('cultl', idx, cap, ty=Ty.W), in_cap, done)
    b.block(in_cap)
    item_addr = b.add(items, b.mul(idx, 8))
    obj = b.load(item_addr, ty=Ty.L, op='ldarl')
    has_obj = mir.cont()
    b.jnz_nonnull(obj, has_obj, generic)  # (a lost race: the slow path)
    b.block(has_obj)
    ref = b.sr_try_new_compare(item_addr, obj)
    took = mir.cont()
    b.jnz_nonnull(ref, took, generic)
    b.block(took)
    b.store(b.add(idx, 1), index_addr, ty=Ty.L)
    b.store(ref, slot, ty=Ty.L)
    b.jmp(has_next)
    b.block(done)  # exhausted: it_index = -1, as free-threaded listiter_next does
    b.store(-1, index_addr, ty=Ty.L)
    b.jmp(exhausted)


def _tuple(
        mir: MirEmitter,
        assets: RuntimeAssets,
        addr: FrameAddressing,
        step: Step,
        it: MirValue,
        slot: MirValue,
        has_next: str,
        exhausted: str,
        generic: str,
) -> None:
    # tuples are immutable, so the item is alive while the iterator holds the tuple
    b = mir.b
    seq = b.load(b.add(it, _OBJ.tupleiter_seq_offset), ty=Ty.L)
    has_seq = mir.cont()
    b.jnz_nonnull(seq, has_seq, exhausted)
    b.block(has_seq)
    index_addr = b.add(it, _OBJ.tupleiter_index_offset)
    idx = b.load(index_addr, ty=Ty.L)
    inside = mir.cont()
    size = b.load(b.add(seq, _OBJ.var_size_offset), ty=Ty.L)
    b.jnz(b.cmp('cultl', idx, size, ty=Ty.W), inside, exhausted)
    b.block(inside)
    item = b.load(b.add(b.add(seq, _OBJ.tuple_items_offset), b.mul(idx, 8)), ty=Ty.L)
    b.store(b.add(idx, 1), index_addr, ty=Ty.L)
    b.store(b.sr_new(item), slot, ty=Ty.L)
    b.jmp(has_next)


def _range(
        mir: MirEmitter,
        assets: RuntimeAssets,
        addr: FrameAddressing,
        step: Step,
        it: MirValue,
        slot: MirValue,
        has_next: str,
        exhausted: str,
        generic: str,
) -> None:
    # three longs; a small value is the immortal small int, any other a new int
    b = mir.b
    len_addr = b.add(it, _OBJ.rangeiter_len_offset)
    length = b.load(len_addr, ty=Ty.L)
    more = mir.cont()
    b.jnz(b.cmp('csgtl', length, 0, ty=Ty.W), more, exhausted)
    b.block(more)
    start_addr = b.add(it, _OBJ.rangeiter_start_offset)
    value = b.load(start_addr, ty=Ty.L)
    stride = b.load(b.add(it, _OBJ.rangeiter_step_offset), ty=Ty.L)
    b.store(b.add(value, stride), start_addr, ty=Ty.L)
    b.store(b.sub(length, 1), len_addr, ty=Ty.L)
    small, boxed = mir.cont(), mir.cont()
    lo, hi = -_OBJ.small_int_neg_count, _OBJ.small_int_pos_count  # the statically allocated small ints
    b.jnz(b.cmp('cultl', b.sub(value, lo), hi - lo, ty=Ty.W), small, boxed)
    b.block(small)
    b.store(
        b.or_(b.add(_OBJ.small_int_addr(0), b.mul(value, _OBJ.small_int_stride)), _OBJ.stackref_tag_refcnt),
        slot, ty=Ty.L)
    b.jmp(has_next)
    b.block(boxed)
    if step.callee_generic is None:
        addr.set_sp(step.depth)
        b.set_instr_ptr(step.instr.offset)

    long_o = check.not_none(b.call(assets.helper('PyLong_FromLong'), [(Ty.L, value)], ty=Ty.L))
    made = mir.cont()
    b.jnz_nonnull(long_o, made, step.raised)
    b.block(made)
    b.store(b.sr_steal(long_o), slot, ty=Ty.L)
    b.jmp(has_next)


_INLINE: ta.Mapping[str, ta.Callable[..., None]] = frozendict({'list': _list, 'tuple': _tuple, 'range': _range})
_TYPES: ta.Mapping[str, ta.Callable[[], int]] = frozendict({
    'list': lambda: _OBJ.listiter_type_addr,
    'tuple': lambda: _OBJ.tupleiter_type_addr,
    'range': lambda: _OBJ.rangeiter_type_addr,
})


def _unless_observed(
        mir: MirEmitter,
        addr: FrameAddressing,
        deps: DepsTracker,
        locks: ArrayLocks,
        mat: ValueMaterializer,
        step: Step,
        depth: int,
        first: DecodedInstr,
) -> None:
    """After Python may have run: hand over if a frame object was taken (with pending locals) or deps invalidated."""

    need_frame = step.flush is not None
    need_deps = deps.has_deps
    if not need_frame and not need_deps:
        return
    b = mir.b
    taken, none = mir.cont(cold=True), mir.cont()
    if need_frame:
        frame_obj = b.load(b.add(mir.frame, _OBJ.frame_frame_obj_offset), ty=Ty.L)
        check_deps = mir.cont() if need_deps else none
        b.jnz_nonnull(frame_obj, taken, check_deps)
        if need_deps:
            b.block(check_deps)
            deps.emit_deps_cold_check(taken)
            b.jmp(none)
    else:
        deps.emit_deps_cold_check(taken)
        b.jmp(none)

    b.block(taken, cold=True)
    locks.emit_unlock_all_array_locks()
    if step.state is not None:
        mat.materialize_viter_slots(step.state)
        mat.close_owned_vrs(step.state)
        for v in step.state.drops:
            b.sr_xclose(mir.val(v))
    addr.set_sp(depth)
    b.set_instr_ptr(first.resume_offset)  # (past nothing: an EXTENDED_ARG prefix is re-read - docs/43)
    locks.emit_free_all_int_lists()
    b.ret(DEOPT_SENTINEL)
    b.block(none)


def for_iter(
        mir: MirEmitter,
        assets: RuntimeAssets,
        addr: FrameAddressing,
        deps: DepsTracker,
        locks: ArrayLocks,
        mat: ValueMaterializer,
        guards: GuardDeoptSink | None,
        step: Step,
) -> None:
    b = mir.b
    in_body = step.callee_generic is not None
    if in_body:
        iter_ref = check.not_none(step.iter_ref)
        idx_slot = check.not_none(step.idx_slot)
        next_slot = check.not_none(step.next_slot)
    else:
        iter_slot = addr.stack_slot(step.depth - 2)
        idx_slot = addr.stack_slot(step.depth - 1)
        next_slot = addr.stack_slot(step.depth)
        iter_ref = b.load(iter_slot, ty=Ty.L)

    has_next, exhausted, generic = mir.cont(), mir.cont(), mir.cont(cold=step.kind in ('list', 'tuple', 'range'))

    if step.kind != 'generator':
        it = b.sr_as_obj_borrow(iter_ref)
        tp = b.load(b.add(it, _OBJ.ob_type_offset), ty=Ty.L)
        if not in_body:
            idx_val = b.load(idx_slot, ty=Ty.L)
            real_iter = mir.cont()
            virt_iter = mir.cont() if step.kind in ('list', 'tuple', None) else generic
            b.jnz(b.cmp('ceql', idx_val, _OBJ.stackref_null, ty=Ty.W), real_iter, virt_iter)
            if virt_iter != generic:
                b.block(virt_iter)
                vpaths = [step.kind] if step.kind in ('list', 'tuple') else ['list', 'tuple']
                for at, vkind in enumerate(vpaths):
                    vthis = mir.cont()
                    vother = generic if at == len(vpaths) - 1 else mir.cont()
                    vtp = _OBJ.list_type_addr if vkind == 'list' else _OBJ.tuple_type_addr
                    b.jnz(b.cmp('ceql', tp, vtp, ty=Ty.W), vthis, vother)
                    b.block(vthis)
                    if vkind == 'list':
                        _list_virtual(mir, it, idx_slot, idx_val, next_slot, has_next, exhausted, generic)
                    else:
                        _tuple_virtual(mir, it, idx_slot, idx_val, next_slot, has_next, exhausted)
                    if vother != generic:
                        b.block(vother)

            b.block(real_iter)

        paths = [step.kind] if step.kind is not None else ['list', 'tuple', 'range']
        for at, kind in enumerate(paths):
            this, other = mir.cont(), (generic if at == len(paths) - 1 else mir.cont())
            b.jnz(b.cmp('ceql', tp, _TYPES[kind](), ty=Ty.W), this, other)
            b.block(this)
            _unique(mir, it, generic)
            _INLINE[kind](mir, assets, addr, step, it, next_slot, has_next, exhausted, generic)
            if other != generic:
                b.block(other)
    else:
        b.jmp(generic)

    # the runtime's step (or, for a generator, the stub in its place): a side path - it may run Python
    b.block(generic, cold=step.kind in ('list', 'tuple', 'range'))
    if step.callee_generic is not None:
        step.callee_generic(iter_ref)
    elif locks.has_raw_locks and step.state is not None and guards is not None:
        # Never call `ll_for_iter` / `FOR_ITER_STUB` (which can run Python or block on `PyCriticalSection_Begin`)
        # while a raw `ArrayBuf`/`ObjectLock`/`ArrayCache` mutex slot exists on this frame: deopt cleanly first.
        b.jmp(guards.leave(step.state))
    else:
        addr.set_sp(step.depth)
        if step.flush is not None:
            step.flush()
        b.set_instr_ptr(step.instr.offset)
        helper = (
            FOR_ITER_STUB
            if step.kind in ('generator', None) and assets.has_helper(FOR_ITER_STUB)
            else 'll_for_iter'
        )
        next_o = check.not_none(b.call(
            assets.helper(helper),
            [(Ty.L, mir.tstate), (Ty.L, mir.frame), (Ty.L, iter_ref), (Ty.L, idx_slot)],
            ty=Ty.L,
        ))
        got, no_next = mir.cont(), mir.cont()
        b.jnz_nonnull(next_o, got, no_next)
        b.block(got)
        b.store(b.sr_steal(next_o), next_slot, ty=Ty.L)
        _unless_observed(mir, addr, deps, locks, mat, step, step.depth + 1, step.body_at)
        b.jmp(has_next)
        b.block(no_next)
        # (NULL: the iterator is exhausted - or it raised, told apart by whether an exception is set)
        err = check.not_none(b.call(assets.helper('ll_err_occurred'), [(Ty.L, mir.tstate)], ty=Ty.L))
        gone = mir.cont()
        b.jnz_nonnull(err, step.raised, gone)
        b.block(gone)
        _unless_observed(mir, addr, deps, locks, mat, step, step.depth, step.exhausted_at)
        b.jmp(exhausted)

    b.block(has_next)
    if not in_body:
        addr.set_sp(step.depth + 1)  # [iter, index_or_null, next]
    b.jmp(step.body)
    b.block(exhausted)
    if not in_body:
        addr.set_sp(step.depth)  # [iter, index_or_null] stays for the loop's exit (POP_ITER) to close
    b.jmp(step.exhausted)


def _viter_tuple_step(
        mir: MirEmitter,
        seq_obj: MirValue,
        idx: MirValue,
        idx_home: Temp,
        next_slot: MirValue,
        body: str,
        exhausted: str,
        enum_idx_home: Temp | None,
        reverse: bool = False,
        end_home: Temp | None = None,
) -> None:
    b = mir.b
    size = b.load(end_home, ty=Ty.L) if end_home is not None else b.load(b.add(seq_obj, _OBJ.var_size_offset), ty=Ty.L)
    inside = mir.cont()
    done = mir.cont() if end_home is not None else exhausted
    b.jnz(b.cmp('cultl', idx, size, ty=Ty.W), inside, done)
    b.block(inside)
    item = b.load(b.add(b.add(seq_obj, _OBJ.tuple_items_offset), b.mul(idx, 8)), ty=Ty.L)
    if enum_idx_home is not None:
        b.store(idx, enum_idx_home, ty=Ty.L)
    b.store(b.sub(idx, 1) if reverse else b.add(idx, 1), idx_home, ty=Ty.L)
    b.store(b.sr_new(item), next_slot, ty=Ty.L)
    b.jmp(body)
    if end_home is not None:
        b.block(done)
        b.store(-1, idx_home, ty=Ty.L)
        b.jmp(exhausted)


def _viter_list_step(
        mir: MirEmitter,
        assets: RuntimeAssets,
        seq_obj: MirValue,
        idx: MirValue,
        idx_home: Temp,
        next_slot: MirValue,
        body: str,
        exhausted: str,
        enum_idx_home: Temp | None,
        reverse: bool = False,
        end_home: Temp | None = None,
        leave_lbl: str | None = None,
) -> None:
    b = mir.b
    done = mir.cont()
    if end_home is not None:
        in_end = mir.cont()
        end = b.load(end_home, ty=Ty.L)
        b.jnz(b.cmp('cultl', idx, end, ty=Ty.W), in_end, done)
        b.block(in_end)

    owned = b.cmp('ceql', b.load(b.add(seq_obj, _OBJ.ob_tid_offset), ty=Ty.L, atomic='relaxed'), b.tid, ty=Ty.W)
    shared_bit = b.and_(
        b.load(b.add(seq_obj, _OBJ.ob_gc_bits_offset), ty=Ty.W, op='loadub', atomic='relaxed'),
        _OBJ.gc_bits_shared, ty=Ty.W)
    readable = mir.cont()
    # Never call blocking `ll_list_viter_next` (`PyCriticalSection_Begin`) while an `ArrayBuf`/`ObjectLock` raw mutex
    # slot exists on this frame (prevents self-deadlock on aliased `for x in b: a[0] = ...` and AB-BA deadlocks).
    slow = leave_lbl if leave_lbl is not None else mir.cont(cold=True)
    b.jnz(b.or_(owned, shared_bit, ty=Ty.W), readable, slow)

    b.block(readable)
    in_size = mir.cont()
    size = b.load(b.add(seq_obj, _OBJ.var_size_offset), ty=Ty.L, atomic='relaxed')
    b.jnz(b.cmp('cultl', idx, size, ty=Ty.W), in_size, done)

    b.block(in_size)
    items = b.load(b.add(seq_obj, _OBJ.list_items_offset), ty=Ty.L, op='ldarl')
    has_items = mir.cont()
    b.jnz_nonnull(items, has_items, done)

    b.block(has_items)
    in_cap = mir.cont()
    cap = b.load(b.sub(items, 8), ty=Ty.L)
    b.jnz(b.cmp('cultl', idx, cap, ty=Ty.W), in_cap, done)

    b.block(in_cap)
    item_addr = b.add(items, b.mul(idx, 8))
    obj = b.load(item_addr, ty=Ty.L, op='ldarl')
    has_obj = mir.cont()
    b.jnz_nonnull(obj, has_obj, slow)

    b.block(has_obj)
    ref = b.sr_try_new_compare(item_addr, obj)
    took = mir.cont()
    b.jnz_nonnull(ref, took, slow)

    b.block(took)
    if enum_idx_home is not None:
        b.store(idx, enum_idx_home, ty=Ty.L)
    b.store(b.sub(idx, 1) if reverse else b.add(idx, 1), idx_home, ty=Ty.L)
    b.store(ref, next_slot, ty=Ty.L)
    b.jmp(body)

    if leave_lbl is None:
        b.block(slow, cold=True)
        slow_item = check.not_none(b.call(
            assets.helper('ll_list_viter_next'), [(Ty.L, seq_obj), (Ty.L, idx)], ty=Ty.L))
        slow_got = mir.cont(cold=True)
        b.jnz_nonnull(slow_item, slow_got, done)

        b.block(slow_got, cold=True)
        if enum_idx_home is not None:
            b.store(idx, enum_idx_home, ty=Ty.L)
        b.store(b.sub(idx, 1) if reverse else b.add(idx, 1), idx_home, ty=Ty.L)
        b.store(b.sr_steal(slow_item), next_slot, ty=Ty.L)
        b.jmp(body)

    b.block(done)
    b.store(-1, idx_home, ty=Ty.L)
    b.jmp(exhausted)


def _viter_fetch_seq_item(
        mir: MirEmitter,
        assets: RuntimeAssets,
        kind: type | None,
        seq_obj: MirValue,
        idx: MirValue,
        done_lbl: str,
        leave_lbl: str | None = None,
) -> MirValue:
    """Fetch owned stackref `seq_obj[idx]` (for `tuple`, `list`, or polymorphic `None`); jumps to `done_lbl` if OOB."""

    b = mir.b
    if kind is tuple:
        size = b.load(b.add(seq_obj, _OBJ.var_size_offset), ty=Ty.L)
        inside = mir.cont()
        b.jnz(b.cmp('cultl', idx, size, ty=Ty.W), inside, done_lbl)
        b.block(inside)
        item = b.load(b.add(b.add(seq_obj, _OBJ.tuple_items_offset), b.mul(idx, 8)), ty=Ty.L)
        return b.sr_new(item)

    if kind is list:
        owned = b.cmp('ceql', b.load(b.add(seq_obj, _OBJ.ob_tid_offset), ty=Ty.L, atomic='relaxed'), b.tid, ty=Ty.W)
        shared_bit = b.and_(
            b.load(b.add(seq_obj, _OBJ.ob_gc_bits_offset), ty=Ty.W, op='loadub', atomic='relaxed'),
            _OBJ.gc_bits_shared,
            ty=Ty.W,
        )
        readable = mir.cont()
        slow = leave_lbl if leave_lbl is not None else mir.cont(cold=True)
        b.jnz(b.or_(owned, shared_bit, ty=Ty.W), readable, slow)

        b.block(readable)
        in_size = mir.cont()
        size = b.load(b.add(seq_obj, _OBJ.var_size_offset), ty=Ty.L, atomic='relaxed')
        b.jnz(b.cmp('cultl', idx, size, ty=Ty.W), in_size, done_lbl)

        b.block(in_size)
        items = b.load(b.add(seq_obj, _OBJ.list_items_offset), ty=Ty.L, op='ldarl')
        has_items = mir.cont()
        b.jnz_nonnull(items, has_items, done_lbl)

        b.block(has_items)
        in_cap = mir.cont()
        cap = b.load(b.sub(items, 8), ty=Ty.L)
        b.jnz(b.cmp('cultl', idx, cap, ty=Ty.W), in_cap, done_lbl)

        b.block(in_cap)
        item_addr = b.add(items, b.mul(idx, 8))
        obj = b.load(item_addr, ty=Ty.L, op='ldarl')
        has_obj = mir.cont()
        b.jnz_nonnull(obj, has_obj, slow)

        b.block(has_obj)
        ref_fast = b.sr_try_new_compare(item_addr, obj)
        if leave_lbl is not None:
            took = mir.cont()
            b.jnz_nonnull(ref_fast, took, slow)
            b.block(took)
            return ref_fast

        took, got = mir.cont(), mir.cont()
        b.jnz_nonnull(ref_fast, took, slow)

        b.block(took)
        took_lbl = check.not_none(b.cur_block).label
        b.jmp(got)

        b.block(slow, cold=True)
        slow_item = check.not_none(b.call(
            assets.helper('ll_list_viter_next'),
            [(Ty.L, seq_obj), (Ty.L, idx)],
            ty=Ty.L,
        ))
        slow_got = mir.cont(cold=True)
        b.jnz_nonnull(slow_item, slow_got, done_lbl)

        b.block(slow_got, cold=True)
        ref_slow = b.sr_steal(slow_item)
        slow_lbl = check.not_none(b.cur_block).label
        b.jmp(got)

        b.block(got)
        out = b.tmp()
        b.emit(MirPhi(out, Ty.L, ((took_lbl, ref_fast), (slow_lbl, ref_slow))))
        return out

    check.state(kind is None, kind)
    tp = b.load(b.add(seq_obj, _OBJ.ob_type_offset), ty=Ty.L)
    is_list, is_tuple, got = mir.cont(), mir.cont(), mir.cont()
    b.jnz(b.cmp('ceql', tp, _OBJ.list_type_addr, ty=Ty.W), is_list, is_tuple)
    b.block(is_list)
    ref_l = _viter_fetch_seq_item(mir, assets, list, seq_obj, idx, done_lbl, leave_lbl=leave_lbl)
    l_lbl = check.not_none(b.cur_block).label
    b.jmp(got)
    b.block(is_tuple)
    ref_t = _viter_fetch_seq_item(mir, assets, tuple, seq_obj, idx, done_lbl, leave_lbl=leave_lbl)
    t_lbl = check.not_none(b.cur_block).label
    b.jmp(got)
    b.block(got)
    out = b.tmp()
    b.emit(MirPhi(out, Ty.L, ((l_lbl, ref_l), (t_lbl, ref_t))))
    return out


def _viter_fetch_zip_item(
        mir: MirEmitter,
        assets: RuntimeAssets,
        mat: ValueMaterializer,
        kind: type | None,
        arg: Value,
        unboxed_rep: Rep | None,
        idx: MirValue,
        done_lbl: str,
        *,
        range_homes: tuple[Temp, Temp, Temp] | None = None,
        leave_lbl: str | None = None,
) -> MirValue:
    b = mir.b

    if isinstance(arg, VirtualTuple):
        elems = arg.args
        k = len(elems)
        got = mir.cont()
        phi_inc: list[tuple[str, MirValue]] = []
        for i in range(k):
            take = mir.cont()
            nxt = done_lbl if i == k - 1 else mir.cont()
            b.jnz(b.cmp('ceql', idx, i, ty=Ty.W), take, nxt)
            b.block(take)
            e = elems[i]
            if unboxed_rep is not None:
                val_i: MirValue = mir.val(e)
            elif e.rep is Rep.INT:
                val_i = mat.box_int_sr(mir.val(e))
            elif e.rep is Rep.FLOAT:
                val_i = b.sr_steal(mat.box(mir.val(e), Rep.FLOAT))
            elif e.rep is Rep.BOOL:
                val_i = mir.bool_ref(mir.val(e))
            else:
                val_i = b.sr_dup(mir.val(e))
            phi_inc.append((check.not_none(b.cur_block).label, val_i))
            b.jmp(got)
            if nxt != done_lbl:
                b.block(nxt)
        b.block(got)
        out = b.tmp()
        b.emit(MirPhi(out, Ty.D if unboxed_rep is Rep.FLOAT else Ty.L, tuple(phi_inc)))
        return out

    if is_raw_int_list_val(arg):
        hdr = mir.val(arg)
        sz = b.load(b.add(hdr, 8), ty=Ty.L)
        more = mir.cont()
        b.jnz(b.cmp('cultl', idx, sz, ty=Ty.W), more, done_lbl)
        b.block(more)
        data = b.load(hdr, ty=Ty.L)
        is_fl = is_raw_float_list_val(arg)
        raw = b.load(b.add(data, b.shl(idx, 3)), ty=Ty.D if is_fl else Ty.L)
        if unboxed_rep is not None:
            return raw
        if is_fl:
            return b.sr_steal(mat.box(raw, Rep.FLOAT))
        return mat.box_int_sr(raw)

    if kind is range:
        s_home, st_home, l_home = check.not_none(range_homes)
        rlen = b.load(l_home, ty=Ty.L)
        ok_len, more = mir.cont(), mir.cont()
        b.jnz(b.cmp('csltl', rlen, 0, ty=Ty.W), check.not_none(leave_lbl), ok_len)
        b.block(ok_len)
        b.jnz(b.cmp('cultl', idx, rlen, ty=Ty.W), more, done_lbl)
        b.block(more)
        rval = b.add(b.load(s_home, ty=Ty.L), b.mul(idx, b.load(st_home, ty=Ty.L)))
        if unboxed_rep is Rep.INT:
            return rval
        return mat.box_int_sr(rval)

    seq_obj = mir.obj(arg)
    if kind is bytes:
        size = b.load(b.add(seq_obj, _OBJ.var_size_offset), ty=Ty.L)
        more = mir.cont()
        b.jnz(b.cmp('cultl', idx, size, ty=Ty.W), more, done_lbl)
        b.block(more)
        ch = b.load(b.add(b.add(seq_obj, _LL['bytes_sval_offset']), idx), ty=Ty.L, op='loadub')
        if unboxed_rep is Rep.INT:
            return ch
        item_obj = b.add(b.copy(_OBJ.small_int_zero_addr), b.mul(ch, _OBJ.small_int_stride))
        return b.or_(item_obj, _OBJ.stackref_tag_refcnt)

    if kind is str:
        size = b.load(b.add(seq_obj, _OBJ.unicode_length_offset), ty=Ty.L)
        more, fast_ascii, slow_uni, ok_uni, got = (
            mir.cont(),
            mir.cont(),
            mir.cont(cold=True),
            mir.cont(cold=True),
            mir.cont(),
        )
        b.jnz(b.cmp('cultl', idx, size, ty=Ty.W), more, done_lbl)
        b.block(more)
        st = b.load_u32(b.add(seq_obj, _OBJ.unicode_state_offset))
        is_ascii = b.cmp(
            'ceql',
            b.and_(st, _OBJ.unicode_compact_ascii_mask),
            _OBJ.unicode_compact_ascii_value,
            ty=Ty.W,
        )
        b.jnz(is_ascii, fast_ascii, slow_uni)
        b.block(fast_ascii)
        ch = b.load(b.add(b.add(seq_obj, _OBJ.ascii_object_size), idx), ty=Ty.L, op='loadub')
        item_obj = b.add(b.copy(_OBJ.ascii_strings_addr), b.mul(ch, _OBJ.ascii_strings_stride))
        ref_a = b.or_(item_obj, _OBJ.stackref_tag_refcnt)
        a_lbl = check.not_none(b.cur_block).label
        b.jmp(got)
        b.block(slow_uni, cold=True)
        ch_obj = check.not_none(b.call(
            assets.helper('ll_str_iter_next_char'),
            [(Ty.L, seq_obj), (Ty.L, idx)],
            ty=Ty.L,
        ))
        b.jnz_nonnull(ch_obj, ok_uni, mir.oom())
        b.block(ok_uni, cold=True)
        ref_u = b.sr_steal(ch_obj)
        u_lbl = check.not_none(b.cur_block).label
        b.jmp(got)
        b.block(got)
        out = b.tmp()
        b.emit(MirPhi(out, Ty.L, ((a_lbl, ref_a), (u_lbl, ref_u))))
        return out

    if kind is array.array:
        helper_name = (
            'll_array_viter_next_int' if unboxed_rep is Rep.INT else
            'll_array_viter_next_double' if unboxed_rep is Rep.FLOAT else
            'll_array_viter_next_obj'
        )
        rc = check.not_none(b.call(
            assets.helper(helper_name),
            [(Ty.L, seq_obj), (Ty.L, idx), (Ty.L, mir.scratch)],
            ty=Ty.W,
        ))
        got_a, nonpos = mir.cont(), mir.cont()
        b.jnz(b.cmp('csgtw', rc, 0, ty=Ty.W), got_a, nonpos)
        b.block(nonpos)
        b.jnz(b.cmp('ceqw', rc, 0, ty=Ty.W), done_lbl, check.not_none(leave_lbl))
        b.block(got_a)
        if unboxed_rep is Rep.INT:
            return b.load(mir.scratch, ty=Ty.L)
        if unboxed_rep is Rep.FLOAT:
            return b.load(mir.scratch, ty=Ty.D)
        return b.sr_steal(b.load(mir.scratch, ty=Ty.L))

    return _viter_fetch_seq_item(mir, assets, kind, seq_obj, idx, done_lbl, leave_lbl=leave_lbl)


def _viter_check_zip_exhausted(
        mir: MirEmitter,
        kind: type | None,
        arg: Value,
        idx: MirValue,
        ok_lbl: str,
        leave_lbl: str,
        *,
        range_homes: tuple[Temp, Temp, Temp] | None = None,
) -> None:
    """Jump to `ok_lbl` if zip operand `arg` is provably exhausted at `idx`, else `leave_lbl`."""

    b = mir.b
    if isinstance(arg, VirtualTuple):
        b.jnz(b.cmp('cultl', idx, len(arg.args), ty=Ty.W), leave_lbl, ok_lbl)
        return

    if is_raw_int_list_val(arg):
        sz = b.load(b.add(mir.val(arg), 8), ty=Ty.L)
        b.jnz(b.cmp('cultl', idx, sz, ty=Ty.W), leave_lbl, ok_lbl)
        return

    if kind is range:
        _, _, l_home = check.not_none(range_homes)
        rlen = b.load(l_home, ty=Ty.L)
        # Unsigned compare handles both `0 <= idx < rlen` and `rlen < 0` (longrange unpack fallback).
        b.jnz(b.cmp('cultl', idx, rlen, ty=Ty.W), leave_lbl, ok_lbl)
        return

    seq_obj = mir.obj(arg)
    if kind is bytes:
        size = b.load(b.add(seq_obj, _OBJ.var_size_offset), ty=Ty.L)
        b.jnz(b.cmp('cultl', idx, size, ty=Ty.W), leave_lbl, ok_lbl)
        return

    if kind is str:
        size = b.load(b.add(seq_obj, _OBJ.unicode_length_offset), ty=Ty.L)
        b.jnz(b.cmp('cultl', idx, size, ty=Ty.W), leave_lbl, ok_lbl)
        return

    if kind is array.array:
        chk_tid, chk_sh, readable = mir.cont(), mir.cont(), mir.cont()
        mtx = b.load(b.add(seq_obj, _LL['ob_mutex_offset']), ty=Ty.W, op='loadub', atomic='relaxed')
        b.jnz(b.cmp('ceqw', mtx, 0, ty=Ty.W), chk_tid, leave_lbl)
        b.block(chk_tid)
        tid = b.load(b.add(seq_obj, _OBJ.ob_tid_offset), ty=Ty.L, atomic='relaxed')
        b.jnz(b.cmp('ceql', tid, b.tid, ty=Ty.W), chk_sh, leave_lbl)
        b.block(chk_sh)
        sh = b.load(b.add(seq_obj, _OBJ.ob_ref_shared_offset), ty=Ty.L, atomic='relaxed')
        b.jnz(b.cmp('ceql', sh, 0, ty=Ty.W), readable, leave_lbl)
        b.block(readable)
        size = b.load(b.add(seq_obj, _ARR.ob_size_offset), ty=Ty.L)
        b.jnz(b.cmp('cultl', idx, size, ty=Ty.W), leave_lbl, ok_lbl)
        return

    _viter_check_seq_exhausted(mir, kind, seq_obj, idx, ok_lbl, leave_lbl)


def _viter_check_seq_exhausted(
        mir: MirEmitter,
        kind: type | None,
        seq_obj: MirValue,
        idx: MirValue,
        ok_lbl: str,
        leave_lbl: str,
) -> None:
    """Jump to `ok_lbl` if `seq_obj` is provably exhausted at `idx`, else `leave_lbl` (cold `strict=True` deopt)."""

    b = mir.b
    if kind is tuple:
        size = b.load(b.add(seq_obj, _OBJ.var_size_offset), ty=Ty.L)
        b.jnz(b.cmp('cultl', idx, size, ty=Ty.W), leave_lbl, ok_lbl)
        return

    if kind is list:
        owned = b.cmp('ceql', b.load(b.add(seq_obj, _OBJ.ob_tid_offset), ty=Ty.L, atomic='relaxed'), b.tid, ty=Ty.W)
        readable = mir.cont()
        b.jnz(owned, readable, leave_lbl)
        b.block(readable)
        size = b.load(b.add(seq_obj, _OBJ.var_size_offset), ty=Ty.L, atomic='relaxed')
        b.jnz(b.cmp('cultl', idx, size, ty=Ty.W), leave_lbl, ok_lbl)
        return

    check.state(kind is None, kind)
    tp = b.load(b.add(seq_obj, _OBJ.ob_type_offset), ty=Ty.L)
    is_list, is_tuple = mir.cont(), mir.cont()
    b.jnz(b.cmp('ceql', tp, _OBJ.list_type_addr, ty=Ty.W), is_list, is_tuple)
    b.block(is_list)
    _viter_check_seq_exhausted(mir, list, seq_obj, idx, ok_lbl, leave_lbl)
    b.block(is_tuple)
    _viter_check_seq_exhausted(mir, tuple, seq_obj, idx, ok_lbl, leave_lbl)


def _viter_bytes_step(
        mir: MirEmitter,
        seq_obj: MirValue,
        idx: MirValue,
        idx_home: Temp,
        next_slot: MirValue,
        body: str,
        exhausted: str,
        enum_idx_home: Temp | None,
        reverse: bool,
        end_home: Temp | None = None,
        range_idx_home: Temp | None = None,
) -> None:
    b = mir.b
    size = b.load(end_home, ty=Ty.L) if end_home is not None else b.load(b.add(seq_obj, _OBJ.var_size_offset), ty=Ty.L)
    more, done = mir.cont(), mir.cont()
    b.jnz(b.cmp('cultl', idx, size, ty=Ty.W), more, done)
    b.block(more)
    ch = b.load(b.add(b.add(seq_obj, _LL['bytes_sval_offset']), idx), ty=Ty.L, op='loadub')
    if enum_idx_home is not None:
        b.store(idx, enum_idx_home, ty=Ty.L)
    b.store(b.sub(idx, 1) if reverse else b.add(idx, 1), idx_home, ty=Ty.L)
    if range_idx_home is not None:
        b.store(ch, range_idx_home, ty=Ty.L)
    else:
        item_obj = b.add(b.copy(_OBJ.small_int_zero_addr), b.mul(ch, _OBJ.small_int_stride))
        ref = b.or_(item_obj, _OBJ.stackref_tag_refcnt)
        b.store(ref, next_slot, ty=Ty.L)
    b.jmp(body)
    b.block(done)
    b.store(-1, idx_home, ty=Ty.L)
    b.jmp(exhausted)


def _viter_str_step(
        mir: MirEmitter,
        assets: RuntimeAssets,
        seq_obj: MirValue,
        idx: MirValue,
        idx_home: Temp,
        next_slot: MirValue,
        body: str,
        exhausted: str,
        enum_idx_home: Temp | None,
        reverse: bool,
        end_home: Temp | None = None,
) -> None:
    b = mir.b
    size = (
        b.load(end_home, ty=Ty.L)
        if end_home is not None else
        b.load(b.add(seq_obj, _OBJ.unicode_length_offset), ty=Ty.L)
    )
    more, fast_ascii, slow_uni, ok_uni, done = (
        mir.cont(),
        mir.cont(),
        mir.cont(cold=True),
        mir.cont(cold=True),
        mir.cont(),
    )
    b.jnz(b.cmp('cultl', idx, size, ty=Ty.W), more, done)
    b.block(more)
    st = b.load_u32(b.add(seq_obj, _OBJ.unicode_state_offset))
    is_ascii = b.cmp(
        'ceql',
        b.and_(st, _OBJ.unicode_compact_ascii_mask),
        _OBJ.unicode_compact_ascii_value,
        ty=Ty.W,
    )
    b.jnz(is_ascii, fast_ascii, slow_uni)

    b.block(fast_ascii)
    ch = b.load(b.add(b.add(seq_obj, _OBJ.ascii_object_size), idx), ty=Ty.L, op='loadub')
    item_obj = b.add(b.copy(_OBJ.ascii_strings_addr), b.mul(ch, _OBJ.ascii_strings_stride))
    ref = b.or_(item_obj, _OBJ.stackref_tag_refcnt)
    if enum_idx_home is not None:
        b.store(idx, enum_idx_home, ty=Ty.L)
    b.store(b.sub(idx, 1) if reverse else b.add(idx, 1), idx_home, ty=Ty.L)
    b.store(ref, next_slot, ty=Ty.L)
    b.jmp(body)

    b.block(slow_uni, cold=True)
    ch_obj = check.not_none(b.call(
        assets.helper('ll_str_iter_next_char'),
        [(Ty.L, seq_obj), (Ty.L, idx)],
        ty=Ty.L,
    ))
    b.jnz_nonnull(ch_obj, ok_uni, mir.oom())
    b.block(ok_uni, cold=True)
    if enum_idx_home is not None:
        b.store(idx, enum_idx_home, ty=Ty.L)
    b.store(b.sub(idx, 1) if reverse else b.add(idx, 1), idx_home, ty=Ty.L)
    b.store(b.sr_steal(ch_obj), next_slot, ty=Ty.L)
    b.jmp(body)

    b.block(done)
    b.store(-1, idx_home, ty=Ty.L)
    b.jmp(exhausted)


def _viter_array_int_step(
        mir: MirEmitter,
        assets: RuntimeAssets,
        seq_obj: MirValue,
        idx: MirValue,
        idx_home: Temp,
        range_idx_home: Temp,
        body: str,
        exhausted: str,
        leave_lbl: str,
) -> None:
    b = mir.b
    (
        chk_uniq,
        chk_loc,
        chk_sh,
        chk_sz,
        chk_tc,
        chk_q,
        chk_l,
        chk_u8,
        chk_i,
    ) = (
        mir.cont(),
        mir.cont(),
        mir.cont(),
        mir.cont(),
        mir.cont(),
        mir.cont(),
        mir.cont(),
        mir.cont(),
        mir.cont(),
    )
    (
        fast_u32,
        fast_q,
        ok_q,
        fast_u8,
        fast_i,
        slow,
        slow_got,
        slow_nonpos,
        done,
    ) = (
        mir.cont(),
        mir.cont(),
        mir.cont(),
        mir.cont(),
        mir.cont(),
        mir.cont(cold=True),
        mir.cont(cold=True),
        mir.cont(cold=True),
        mir.cont(),
    )
    # Uncontended fast path (matching `_emit_array_uncontended` in `builtins/arrays.py`)
    mtx = b.load(b.add(seq_obj, _LL['ob_mutex_offset']), ty=Ty.W, op='loadub', atomic='relaxed')
    b.jnz(b.cmp('ceqw', mtx, 0, ty=Ty.W), chk_uniq, slow)

    b.block(chk_uniq)
    tid = b.load(b.add(seq_obj, _OBJ.ob_tid_offset), ty=Ty.L, atomic='relaxed')
    b.jnz(b.cmp('ceql', tid, mir.tid, ty=Ty.W), chk_loc, slow)

    b.block(chk_loc)
    loc = b.load_u32(b.add(seq_obj, _OBJ.ob_ref_local_offset), atomic='relaxed')
    b.jnz(b.cmp('ceqw', loc, 1, ty=Ty.W), chk_sh, slow)

    b.block(chk_sh)
    sh = b.load(b.add(seq_obj, _OBJ.ob_ref_shared_offset), ty=Ty.L, atomic='relaxed')
    b.jnz(b.cmp('ceql', sh, 0, ty=Ty.W), chk_sz, slow)

    b.block(chk_sz)
    size = b.load(b.add(seq_obj, _ARR.ob_size_offset), ty=Ty.L)
    b.jnz(b.cmp('cultl', idx, size, ty=Ty.W), chk_tc, done)

    b.block(chk_tc)
    buf = b.load(b.add(seq_obj, _ARR.ob_item_offset), ty=Ty.L)
    descr = b.load(b.add(seq_obj, _ARR.ob_descr_offset), ty=Ty.L)
    tc = b.load(b.add(descr, _ARR.descr_typecode_offset), ty=Ty.W, op='loadub')
    b.jnz(b.cmp('ceqw', tc, ord('I'), ty=Ty.W), fast_u32, chk_q)

    b.block(chk_q)
    if _ARR.sizeof_c_long == 8:
        b.jnz(b.cmp('ceqw', tc, ord('q'), ty=Ty.W), fast_q, chk_l)
        b.block(chk_l)
        b.jnz(b.cmp('ceqw', tc, ord('l'), ty=Ty.W), fast_q, chk_u8)
    else:
        b.jnz(b.cmp('ceqw', tc, ord('q'), ty=Ty.W), fast_q, chk_u8)

    b.block(chk_u8)
    b.jnz(b.cmp('ceqw', tc, ord('B'), ty=Ty.W), fast_u8, chk_i)

    b.block(chk_i)
    if _ARR.sizeof_c_short == 2:
        chk_h, chk_uh, fast_h, fast_uh = mir.cont(), mir.cont(), mir.cont(), mir.cont()
        b.jnz(b.cmp('ceqw', tc, ord('i'), ty=Ty.W), fast_i, chk_h)
        b.block(chk_h)
        b.jnz(b.cmp('ceqw', tc, ord('h'), ty=Ty.W), fast_h, chk_uh)
        b.block(chk_uh)
        b.jnz(b.cmp('ceqw', tc, ord('H'), ty=Ty.W), fast_uh, slow)
        b.block(fast_h)
        v_h = b.load(b.add(buf, b.shl(idx, 1)), ty=Ty.L, op='loadsh')
        b.store(b.add(idx, 1), idx_home, ty=Ty.L)
        b.store(v_h, range_idx_home, ty=Ty.L)
        b.jmp(body)
        b.block(fast_uh)
        v_uh = b.load(b.add(buf, b.shl(idx, 1)), ty=Ty.L, op='loaduh')
        b.store(b.add(idx, 1), idx_home, ty=Ty.L)
        b.store(v_uh, range_idx_home, ty=Ty.L)
        b.jmp(body)
    else:
        b.jnz(b.cmp('ceqw', tc, ord('i'), ty=Ty.W), fast_i, slow)

    b.block(fast_u32)
    v_u32 = b.load(b.add(buf, b.shl(idx, 2)), ty=Ty.L, op='loaduw')
    b.store(b.add(idx, 1), idx_home, ty=Ty.L)
    b.store(v_u32, range_idx_home, ty=Ty.L)
    b.jmp(body)

    b.block(fast_q)
    v_q = b.load(b.add(buf, b.shl(idx, 3)), ty=Ty.L)
    b.jnz(
        b.cmp('ceql', b.sar(b.shl(v_q, 4, ty=Ty.L), 4, ty=Ty.L), v_q, ty=Ty.W),
        ok_q,
        slow,
    )
    b.block(ok_q)
    b.store(b.add(idx, 1), idx_home, ty=Ty.L)
    b.store(v_q, range_idx_home, ty=Ty.L)
    b.jmp(body)

    b.block(fast_u8)
    v_u8 = b.load(b.add(buf, idx), ty=Ty.L, op='loadub')
    b.store(b.add(idx, 1), idx_home, ty=Ty.L)
    b.store(v_u8, range_idx_home, ty=Ty.L)
    b.jmp(body)

    b.block(fast_i)
    v_i = b.load(b.add(buf, b.shl(idx, 2)), ty=Ty.L, op='loadsw')
    b.store(b.add(idx, 1), idx_home, ty=Ty.L)
    b.store(v_i, range_idx_home, ty=Ty.L)
    b.jmp(body)

    b.block(slow, cold=True)
    rc = check.not_none(b.call(
        assets.helper('ll_array_viter_next_int'),
        [(Ty.L, seq_obj), (Ty.L, idx), (Ty.L, mir.scratch)],
        ty=Ty.W,
    ))
    b.jnz(b.cmp('csgtw', rc, 0, ty=Ty.W), slow_got, slow_nonpos)
    b.block(slow_got, cold=True)
    sval = b.load(mir.scratch, ty=Ty.L)
    b.store(b.add(idx, 1), idx_home, ty=Ty.L)
    b.store(sval, range_idx_home, ty=Ty.L)
    b.jmp(body)
    b.block(slow_nonpos, cold=True)
    b.jnz(b.cmp('ceqw', rc, 0, ty=Ty.W), done, leave_lbl)

    b.block(done)
    b.store(-1, idx_home, ty=Ty.L)
    b.jmp(exhausted)


def _viter_array_float_step(
        mir: MirEmitter,
        assets: RuntimeAssets,
        seq_obj: MirValue,
        idx: MirValue,
        idx_home: Temp,
        float_iter_home: Temp,
        body: str,
        exhausted: str,
        leave_lbl: str,
) -> None:
    b = mir.b
    chk_uniq, chk_loc, chk_sh, chk_sz, chk_tc, chk_f = (
        mir.cont(),
        mir.cont(),
        mir.cont(),
        mir.cont(),
        mir.cont(),
        mir.cont(),
    )
    fast_d, fast_f, slow, slow_got, slow_nonpos, done = (
        mir.cont(),
        mir.cont(),
        mir.cont(cold=True),
        mir.cont(cold=True),
        mir.cont(cold=True),
        mir.cont(),
    )
    mtx = b.load(b.add(seq_obj, _LL['ob_mutex_offset']), ty=Ty.W, op='loadub', atomic='relaxed')
    b.jnz(b.cmp('ceqw', mtx, 0, ty=Ty.W), chk_uniq, slow)

    b.block(chk_uniq)
    tid = b.load(b.add(seq_obj, _OBJ.ob_tid_offset), ty=Ty.L, atomic='relaxed')
    b.jnz(b.cmp('ceql', tid, mir.tid, ty=Ty.W), chk_loc, slow)

    b.block(chk_loc)
    loc = b.load_u32(b.add(seq_obj, _OBJ.ob_ref_local_offset), atomic='relaxed')
    b.jnz(b.cmp('ceqw', loc, 1, ty=Ty.W), chk_sh, slow)

    b.block(chk_sh)
    sh = b.load(b.add(seq_obj, _OBJ.ob_ref_shared_offset), ty=Ty.L, atomic='relaxed')
    b.jnz(b.cmp('ceql', sh, 0, ty=Ty.W), chk_sz, slow)

    b.block(chk_sz)
    size = b.load(b.add(seq_obj, _ARR.ob_size_offset), ty=Ty.L)
    b.jnz(b.cmp('cultl', idx, size, ty=Ty.W), chk_tc, done)

    b.block(chk_tc)
    buf = b.load(b.add(seq_obj, _ARR.ob_item_offset), ty=Ty.L)
    descr = b.load(b.add(seq_obj, _ARR.ob_descr_offset), ty=Ty.L)
    tc = b.load(b.add(descr, _ARR.descr_typecode_offset), ty=Ty.W, op='loadub')
    if _ARR.sizeof_c_float == 4:
        b.jnz(b.cmp('ceqw', tc, ord('d'), ty=Ty.W), fast_d, chk_f)
        b.block(chk_f)
        b.jnz(b.cmp('ceqw', tc, ord('f'), ty=Ty.W), fast_f, slow)
        b.block(fast_f)
        v_f = b.exts(b.load(b.add(buf, b.shl(idx, 2)), ty=Ty.S, op='loads'))
        b.store(b.add(idx, 1), idx_home, ty=Ty.L)
        b.store(v_f, float_iter_home, ty=Ty.D)
        b.jmp(body)
    else:
        b.jnz(b.cmp('ceqw', tc, ord('d'), ty=Ty.W), fast_d, slow)

    b.block(fast_d)
    v_d = b.load(b.add(buf, b.shl(idx, 3)), ty=Ty.D)
    b.store(b.add(idx, 1), idx_home, ty=Ty.L)
    b.store(v_d, float_iter_home, ty=Ty.D)
    b.jmp(body)

    b.block(slow, cold=True)
    rc = check.not_none(b.call(
        assets.helper('ll_array_viter_next_double'),
        [(Ty.L, seq_obj), (Ty.L, idx), (Ty.L, mir.scratch)],
        ty=Ty.W,
    ))
    b.jnz(b.cmp('csgtw', rc, 0, ty=Ty.W), slow_got, slow_nonpos)
    b.block(slow_got, cold=True)
    sval = b.load(mir.scratch, ty=Ty.D)
    b.store(b.add(idx, 1), idx_home, ty=Ty.L)
    b.store(sval, float_iter_home, ty=Ty.D)
    b.jmp(body)
    b.block(slow_nonpos, cold=True)
    b.jnz(b.cmp('ceqw', rc, 0, ty=Ty.W), done, leave_lbl)

    b.block(done)
    b.store(-1, idx_home, ty=Ty.L)
    b.jmp(exhausted)


def _viter_raw_list_step(
        mir: MirEmitter,
        hdr: MirValue,
        is_float: bool,
        idx: MirValue,
        idx_home: Temp,
        val_home: Temp,
        body: str,
        exhausted: str,
        reverse: bool,
) -> None:
    b = mir.b
    sz = b.load(b.add(hdr, 8), ty=Ty.L)
    more, done = mir.cont(), mir.cont()
    b.jnz(b.cmp('cultl', idx, sz, ty=Ty.W), more, done)
    b.block(more)
    data = b.load(hdr, ty=Ty.L)
    elem_ty = Ty.D if is_float else Ty.L
    val = b.load(b.add(data, b.shl(idx, 3)), ty=elem_ty)
    b.store(b.sub(idx, 1) if reverse else b.add(idx, 1), idx_home, ty=Ty.L)
    b.store(val, val_home, ty=elem_ty)
    b.jmp(body)
    b.block(done)
    b.store(-1, idx_home, ty=Ty.L)
    b.jmp(exhausted)


class LoopLowering:
    """Capability-injected lowering collaborator for `ForIter`, virtual iterators, and `BackEdge` periodic checks."""

    def __init__(
            self,
            mir: MirEmitter,
            assets: RuntimeAssets,
            addr: FrameAddressing,
            deps: DepsTracker,
            locks: ArrayLocks,
            mat: ValueMaterializer,
            guards: GuardDeoptSink,
            exc: ExceptionPads,
            callouts: CallOutCoordinator,
    ) -> None:
        super().__init__()

        self._mir = mir
        self._assets = assets
        self._addr = addr
        self._deps = deps
        self._locks = locks
        self._mat = mat
        self._guards = guards
        self._exc = exc
        self._callouts = callouts

    def for_iter(self, step: Step) -> None:
        for_iter(
            self._mir,
            self._assets,
            self._addr,
            self._deps,
            self._locks,
            self._mat,
            self._guards,
            step,
        )

    def for_iter_virtual(
            self,
            kind: type | None,
            seq_obj: MirValue,
            idx_home: Temp,
            next_slot: MirValue,
            body: str,
            exhausted: str,
            *,
            enum_idx_home: Temp | None = None,
            reverse: bool = False,
            end_home: Temp | None = None,
            range_idx_home: Temp | None = None,
            float_iter_home: Temp | None = None,
            raw_list_is_float: bool | None = None,
            leave_lbl: str | None = None,
    ) -> None:
        """
        Zero-allocation FOR_ITER for an escape-analyzed `VirtualSeqIter` / `VirtualEnumIter` (`tuple`, `list`, `bytes`,
        `array.array` unboxed int, `RawIntList`/`RawFloatList`, or polymorphic `None` for `list | tuple`, forward or
        `reverse=True`): reads/advances `idx_home` (promotable to a register by QBE - never address-taken!) and writes
        the next item directly to `next_slot` (or `range_idx_home`/`float_iter_home` for unboxed iterators) without
        syncing the frame or checking uniqueness.
        """

        mir = self._mir
        assets = self._assets
        b = mir.b
        idx = b.load(idx_home, ty=Ty.L)
        if raw_list_is_float is not None:
            _viter_raw_list_step(
                mir,
                seq_obj,
                raw_list_is_float,
                idx,
                idx_home,
                check.not_none(float_iter_home if raw_list_is_float else range_idx_home),
                body,
                exhausted,
                reverse,
            )
            return
        if kind is array.array:
            if float_iter_home is not None:
                _viter_array_float_step(
                    mir,
                    assets,
                    seq_obj,
                    idx,
                    idx_home,
                    float_iter_home,
                    body,
                    exhausted,
                    check.not_none(leave_lbl),
                )
            else:
                _viter_array_int_step(
                    mir,
                    assets,
                    seq_obj,
                    idx,
                    idx_home,
                    check.not_none(range_idx_home),
                    body,
                    exhausted,
                    check.not_none(leave_lbl),
                )
            return
        if kind is tuple:
            _viter_tuple_step(
                mir,
                seq_obj,
                idx,
                idx_home,
                next_slot,
                body,
                exhausted,
                enum_idx_home,
                reverse,
                end_home=end_home,
            )
            return

        if kind is list:
            _viter_list_step(
                mir,
                assets,
                seq_obj,
                idx,
                idx_home,
                next_slot,
                body,
                exhausted,
                enum_idx_home,
                reverse,
                end_home,
                leave_lbl=leave_lbl,
            )
            return

        if kind is bytes:
            _viter_bytes_step(
                mir,
                seq_obj,
                idx,
                idx_home,
                next_slot,
                body,
                exhausted,
                enum_idx_home,
                reverse,
                end_home,
                range_idx_home=range_idx_home,
            )
            return

        if kind is str:
            _viter_str_step(
                mir,
                assets,
                seq_obj,
                idx,
                idx_home,
                next_slot,
                body,
                exhausted,
                enum_idx_home,
                reverse,
                end_home,
            )
            return

        check.state(kind is None, kind)
        tp = b.load(b.add(seq_obj, _OBJ.ob_type_offset), ty=Ty.L)
        is_list, is_tuple = mir.cont(), mir.cont()
        b.jnz(b.cmp('ceql', tp, _OBJ.list_type_addr, ty=Ty.W), is_list, is_tuple)
        b.block(is_list)
        _viter_list_step(
            mir,
            assets,
            seq_obj,
            idx,
            idx_home,
            next_slot,
            body,
            exhausted,
            enum_idx_home,
            reverse,
            leave_lbl=leave_lbl,
        )
        b.block(is_tuple)
        _viter_tuple_step(
            mir,
            seq_obj,
            idx,
            idx_home,
            next_slot,
            body,
            exhausted,
            enum_idx_home,
            reverse,
        )

    def for_iter_virtual_zip(
            self,
            kinds: ta.Sequence[type | None],
            args: ta.Sequence[Value],
            unboxed_reps: ta.Sequence[Rep | None],
            range_homes: ta.Sequence[tuple[Temp, Temp, Temp] | None],
            idx_home: Temp,
            next_slot: MirValue,
            zip_val_homes: ta.Sequence[Temp],
            body: str,
            exhausted: str,
            *,
            strict: bool = False,
            has_raw_locks: bool = False,
            leave_lbl: str | None = None,
    ) -> None:
        """
        Zero-allocation FOR_ITER for an escape-analyzed 2..4-argument `VirtualZipIter` (`list`, `tuple`, `bytes`,
        `str`, `range`, `array.array`, `VirtualTuple`, `BuildIntList`, or polymorphic `list | tuple`, optional
        `strict=True`): fetches each operand `j` into `next_slot` (boxed slot 0) or `zip_val_homes[j]`.
        """

        mir = self._mir
        assets = self._assets
        mat = self._mat
        b = mir.b
        k = len(args)
        u_reps: tuple[Rep | None, ...] = tuple(unboxed_reps) if unboxed_reps else (None,) * k
        idx = b.load(idx_home, ty=Ty.L)
        done0 = mir.cont()
        done_lbls: list[str] = [done0] + [mir.cont(cold=strict) for _ in range(1, k)]

        def _needs_fetch_leave(j: int) -> bool:
            if kinds[j] is range or kinds[j] is array.array:
                return True
            return (
                has_raw_locks and
                (kinds[j] is list or kinds[j] is None) and
                not is_raw_int_list_val(args[j])
            )

        leave_lbls: list[str | None] = [
            leave_lbl if _needs_fetch_leave(0) else None,
        ]
        for j in range(1, k):
            leave_lbls.append(mir.cont(cold=True) if _needs_fetch_leave(j) else None)

        refs: list[MirValue] = []
        for j in range(k):
            refs.append(_viter_fetch_zip_item(
                mir,
                assets,
                mat,
                kinds[j],
                args[j],
                u_reps[j],
                idx,
                done_lbls[j],
                range_homes=range_homes[j],
                leave_lbl=leave_lbls[j],
            ))

        b.store(b.add(idx, 1), idx_home, ty=Ty.L)
        if u_reps[0] is not None:
            b.store(refs[0], zip_val_homes[0], ty=Ty.D if u_reps[0] is Rep.FLOAT else Ty.L)
        else:
            b.store(refs[0], next_slot, ty=Ty.L)
        for j in range(1, k):
            b.store(refs[j], zip_val_homes[j], ty=Ty.D if u_reps[j] is Rep.FLOAT else Ty.L)
        b.jmp(body)

        for j in range(1, k):
            if (lv := leave_lbls[j]) is not None:
                b.block(lv, cold=True)
                for m in range(j):
                    if u_reps[m] is None:
                        b.sr_xclose(refs[m])
                b.jmp(check.not_none(leave_lbl))

        for j in range(1, k):
            b.block(done_lbls[j], cold=strict)
            for m in range(j):
                if u_reps[m] is None:
                    b.sr_xclose(refs[m])
            if strict:
                b.jmp(check.not_none(leave_lbl))
            else:
                b.jmp(done0)

        b.block(done0)
        if strict:
            s_leave = check.not_none(leave_lbl)
            for j in range(1, k):
                nxt_ok = mir.cont()
                _viter_check_zip_exhausted(
                    mir,
                    kinds[j],
                    args[j],
                    idx,
                    nxt_ok,
                    s_leave,
                    range_homes=range_homes[j],
                )
                b.block(nxt_ok)
        b.store(-1, idx_home, ty=Ty.L)
        b.jmp(exhausted)

    def for_iter_virtual_tuple(
            self,
            elems: list[MirValue],
            idx_home: Temp,
            next_slot: MirValue,
            body: str,
            exhausted: str,
            *,
            reverse: bool = False,
    ) -> None:
        """
        Zero-allocation FOR_ITER for an escape-analyzed `VirtualTupleIter` (`1 <= k <= 4`, forward or reversed):
        unrolled index dispatch selecting directly from SSA element stackrefs with zero tuple allocation or heap loads.
        """

        mir = self._mir
        b = mir.b
        k = len(elems)
        idx = b.load(idx_home, ty=Ty.L)
        order = range(k - 1, -1, -1) if reverse else range(k)
        for pos, i in enumerate(order):
            take = mir.cont()
            nxt_chk = exhausted if pos == k - 1 else mir.cont()
            b.jnz(b.cmp('ceql', idx, i, ty=Ty.W), take, nxt_chk)
            b.block(take)
            b.store(i - 1 if reverse else i + 1, idx_home, ty=Ty.L)
            b.store(b.sr_dup(elems[i]), next_slot, ty=Ty.L)
            b.jmp(body)
            if nxt_chk != exhausted:
                b.block(nxt_chk)

    def for_iter_virtual_range(
            self,
            cur_home: Temp,
            rem_home: Temp,
            step_val: MirValue,
            range_idx_home: Temp,
            body: str,
            exhausted: str,
    ) -> None:
        """
        Zero-allocation FOR_ITER for an escape-analyzed `VirtualRangeIter`: keeps `(cur, rem[, step])` in
        QBE-promotable register allocas and hands the current unboxed int directly to `RangeIdx`.
        """

        mir = self._mir
        b = mir.b
        rem = b.load(rem_home, ty=Ty.L)
        more = mir.cont()
        b.jnz(b.cmp('csgtl', rem, 0, ty=Ty.W), more, exhausted)
        b.block(more)
        cur = b.load(cur_home, ty=Ty.L)
        b.store(cur, range_idx_home, ty=Ty.L)
        b.store(b.add(cur, step_val), cur_home, ty=Ty.L)
        b.store(b.sub(rem, 1), rem_home, ty=Ty.L)
        b.jmp(body)

    def for_iter_virtual_dict(
            self,
            mode: int,
            dict_obj: MirValue,
            pos_home: Temp,
            used_home: Temp,
            rem_home: Temp,
            next_slot: MirValue,
            val_home: Temp | None,
            body: str,
            exhausted: str,
            deopt_lbl: str,
            *,
            frozen: bool = False,
    ) -> None:
        """
        Zero-allocation FOR_ITER for an escape-analyzed `VirtualDictIter` (`mode`: 0=keys, 1=values, 2=unpacked items):
        walks combined (`unicode` or `general`) `PyDictKeys` entries directly for thread-owned dicts (or any thread for
        immutable `frozendict`, skipping ownership, size-mutation, and remaining-count checks), and leaves to the
        interpreter (materializing an exact `dict_*iterator`) on mutation, split table, or cross-thread sharing.
        """

        mir = self._mir
        assets = self._assets
        b = mir.b
        if not frozen:
            tid_ok, uniq_chk, uniq_sh, fast_ok = mir.cont(), mir.cont(), mir.cont(), mir.cont()
            locked = mir.cont(cold=True)
            b.jnz(
                b.cmp('ceql', b.load(b.add(dict_obj, _OBJ.ob_tid_offset), ty=Ty.L, atomic='relaxed'), b.tid, ty=Ty.W),
                tid_ok, locked,
            )
            b.block(tid_ok)
            mtx = b.load(b.add(dict_obj, _LL['ob_mutex_offset']), ty=Ty.W, op='loadub', atomic='relaxed')
            b.jnz(b.cmp('ceqw', mtx, 0, ty=Ty.W), uniq_chk, locked)
            b.block(uniq_chk)
            ref_loc = b.load_u32(b.add(dict_obj, _OBJ.ob_ref_local_offset), atomic='relaxed')
            b.jnz(b.cmp('ceql', ref_loc, 1, ty=Ty.W), uniq_sh, locked)
            b.block(uniq_sh)
            ref_sh = b.load(b.add(dict_obj, _OBJ.ob_ref_shared_offset), ty=Ty.L, atomic='relaxed')
            b.jnz(b.cmp('ceql', ref_sh, 0, ty=Ty.W), fast_ok, locked)
            b.block(locked, cold=True)
            step_rc = check.not_none(b.call(
                assets.helper('ll_dict_iter_step'),
                [
                    (Ty.L, dict_obj),
                    (Ty.W, MirConst(mode)),
                    (Ty.L, pos_home),
                    (Ty.L, used_home),
                    (Ty.L, rem_home),
                    (Ty.L, next_slot),
                    (Ty.L, val_home if val_home is not None else MirConst(0)),
                    (Ty.L, b.tid),
                ],
                ty=Ty.W,
            ))
            not_hit = mir.cont(cold=True)
            b.jnz(b.cmp('ceqw', step_rc, 1, ty=Ty.W), body, not_hit)
            b.block(not_hit, cold=True)
            b.jnz(b.cmp('ceqw', step_rc, 0, ty=Ty.W), exhausted, deopt_lbl)
            b.block(fast_ok)
            used = b.load(b.add(dict_obj, _OBJ.dict_used_offset), ty=Ty.L)
            start_used = b.load(used_home, ty=Ty.L)
            used_ok = mir.cont()
            b.jnz(b.cmp('ceql', used, start_used, ty=Ty.W), used_ok, deopt_lbl)
            b.block(used_ok)
        keys = b.load(b.add(dict_obj, _OBJ.dict_keys_offset), ty=Ty.L)
        values = b.load(b.add(dict_obj, _LL['dict_values_offset']), ty=Ty.L)
        nentries = b.load(b.add(keys, _LL['dictkeys_nentries_offset']), ty=Ty.L)
        log2_ib = b.load(b.add(keys, _LL['dictkeys_log2_index_bytes_offset']), ty=Ty.W, op='loadub')
        entries = b.add(b.add(keys, _LL['dictkeys_indices_offset']), b.shl(1, b.extuw(log2_ib)))
        dk_kind = b.load(b.add(keys, _LL['dictkeys_kind_offset']), ty=Ty.W, op='loadub')
        rem = b.load(rem_home, ty=Ty.L)

        def _emit_scan(stride: int, key_off: int, val_off: int, *, is_split: bool) -> None:
            scan = mir.cont()
            in_bounds = mir.cont()
            done_chk = mir.cont()
            hit = mir.cont()
            skip = mir.cont()
            b.jmp(scan)
            b.block(scan)
            pos = b.load(pos_home, ty=Ty.L)
            b.jnz(b.cmp('cultl', pos, nentries, ty=Ty.W), in_bounds, done_chk)
            b.block(in_bounds)
            if is_split:
                val = b.load(b.add(b.add(values, _LL['dictvalues_values_offset']), b.mul(pos, 8)), ty=Ty.L)
            else:
                entry = b.add(entries, b.mul(pos, stride))
                val = b.load(b.add(entry, val_off) if val_off else entry, ty=Ty.L)

            b.jnz_nonnull(val, hit, skip)
            b.block(skip)
            b.store(b.add(pos, 1), pos_home, ty=Ty.L)
            b.jmp(scan)
            b.block(hit)
            if not frozen:
                rem_ok = mir.cont()
                b.jnz(b.cmp('csgtl', rem, 0, ty=Ty.W), rem_ok, deopt_lbl)
                b.block(rem_ok)
            b.store(b.add(pos, 1), pos_home, ty=Ty.L)
            b.store(b.sub(rem, 1), rem_home, ty=Ty.L)
            if mode == 1:
                b.store(b.sr_new(val), next_slot, ty=Ty.L)
            else:
                k_entry = b.add(entries, b.mul(pos, stride))
                key = b.load(b.add(k_entry, key_off) if key_off else k_entry, ty=Ty.L)
                b.store(b.sr_new(key), next_slot, ty=Ty.L)
                if mode == 2:
                    b.store(b.sr_new(val), check.not_none(val_home), ty=Ty.L)

            b.jmp(body)
            b.block(done_chk)
            if not frozen:
                ex_ok = mir.cont()
                b.jnz(b.cmp('ceql', rem, 0, ty=Ty.W), ex_ok, deopt_lbl)
                b.block(ex_ok)
            b.store(-1, pos_home, ty=Ty.L)
            b.store(0, rem_home, ty=Ty.L)
            b.jmp(exhausted)

        uni_stride = _LL['dict_unicode_entry_size']
        uni_koff = _LL['dict_unicode_entry_key_offset']
        uni_voff = _LL['dict_unicode_entry_value_offset']
        gen_stride = _LL['dict_key_entry_size']
        gen_koff = _LL['dict_key_entry_key_offset']
        gen_voff = _LL['dict_key_entry_value_offset']

        combined_blk, split_blk = mir.cont(), mir.cont()
        b.jnz_nonnull(values, split_blk, combined_blk)
        b.block(combined_blk)
        is_uni, is_gen = mir.cont(), mir.cont()
        b.jnz(b.cmp('ceqw', dk_kind, _LL['dict_keys_unicode'], ty=Ty.W), is_uni, is_gen)
        b.block(is_uni)
        _emit_scan(uni_stride, uni_koff, uni_voff, is_split=False)
        b.block(is_gen)
        gen_ok = mir.cont()
        b.jnz(b.cmp('ceqw', dk_kind, _LL['dict_keys_general'], ty=Ty.W), gen_ok, deopt_lbl)
        b.block(gen_ok)
        _emit_scan(gen_stride, gen_koff, gen_voff, is_split=False)
        b.block(split_blk)
        sp_uni, sp_cap_ok = mir.cont(), mir.cont()
        b.jnz(b.cmp('ceqw', dk_kind, _LL['dict_keys_unicode'], ty=Ty.W), sp_uni, deopt_lbl)
        b.block(sp_uni)
        cap = b.extuw(b.load(b.add(values, _LL['dictvalues_capacity_offset']), ty=Ty.W, op='loadub'))
        b.jnz(b.cmp('culel', nentries, cap, ty=Ty.W), sp_cap_ok, deopt_lbl)
        b.block(sp_cap_ok)
        _emit_scan(uni_stride, uni_koff, 0, is_split=True)

    def for_iter_virtual_set(
            self,
            set_obj: MirValue,
            pos_home: MirValue,
            used_home: MirValue,
            rem_home: MirValue,
            next_slot: MirValue,
            body: str,
            exhausted: str,
            deopt_lbl: str,
            *,
            frozen: bool = False,
    ) -> None:
        """
        Zero-allocation FOR_ITER for an escape-analyzed `VirtualSetIter` on exact `set` (`frozen=False`) or `frozenset`
        (`frozen=True`): walks `PySetObject.table` directly (lock-free for `frozenset` or thread-unique `set`,
        free-threaded `ll_set_iter_step` fallback with `mutex_trylock` for shared `set`), matching CPython's
        `setiter_iternext` semantics identically and leaving to the interpreter only on size mutation or contention.
        """

        mir = self._mir
        assets = self._assets
        b = mir.b
        if not frozen:
            if mir.inline_fast:
                step_rc = check.not_none(mir.emit_ll(
                    _ll_set_iter_step_inline,
                    [
                        (set_obj, _LL_MTYPES['ptr']),
                        (pos_home, _LL_MTYPES['ptr']),
                        (used_home, _LL_MTYPES['ptr']),
                        (rem_home, _LL_MTYPES['ptr']),
                        (next_slot, _LL_MTYPES['ptr']),
                        (b.tid, _LL_MTYPES['u64']),
                    ],
                    syms={'PyMutex_Unlock': assets.address('PyMutex_Unlock')},
                ))
                not_hit = mir.cont()
                b.jnz(b.cmp('ceqw', step_rc, 1, ty=Ty.W), body, not_hit)
                b.block(not_hit)
                b.jnz(b.cmp('ceqw', step_rc, 0, ty=Ty.W), exhausted, deopt_lbl)
                return

            step_rc = check.not_none(b.call(
                assets.helper('ll_set_iter_step'),
                [
                    (Ty.L, set_obj),
                    (Ty.L, pos_home),
                    (Ty.L, used_home),
                    (Ty.L, rem_home),
                    (Ty.L, next_slot),
                    (Ty.L, b.tid),
                ],
                ty=Ty.W,
            ))
            not_hit = mir.cont()
            b.jnz(b.cmp('ceqw', step_rc, 1, ty=Ty.W), body, not_hit)
            b.block(not_hit)
            b.jnz(b.cmp('ceqw', step_rc, 0, ty=Ty.W), exhausted, deopt_lbl)
            return

        done_blk = mir.cont()
        non_empty = mir.cont()
        rem0 = b.load(rem_home, ty=Ty.L)
        b.jnz(b.cmp('csgtl', rem0, 0, ty=Ty.W), non_empty, done_blk)
        b.block(non_empty)

        mask = b.load(b.add(set_obj, _LL['set_mask_offset']), ty=Ty.L)
        table = b.load(b.add(set_obj, _LL['set_table_offset']), ty=Ty.L)
        stride = _LL['setentry_size']
        key_off = _LL['setentry_key_offset']
        dummy_addr = MirConst(_LL['set_dummy_addr'])

        scan = mir.cont()
        in_bounds = mir.cont()
        non_null = mir.cont()
        hit = mir.cont()
        skip = mir.cont()
        b.jmp(scan)
        b.block(scan)
        pos = b.load(pos_home, ty=Ty.L)
        b.jnz(b.cmp('culel', pos, mask, ty=Ty.W), in_bounds, done_blk)
        b.block(in_bounds)
        entry = b.add(table, b.mul(pos, stride))
        key = b.load(b.add(entry, key_off) if key_off else entry, ty=Ty.L)
        b.jnz_nonnull(key, non_null, skip)
        b.block(non_null)
        b.jnz(b.cmp('cnel', key, dummy_addr, ty=Ty.W), hit, skip)
        b.block(skip)
        b.store(b.add(pos, 1), pos_home, ty=Ty.L)
        b.jmp(scan)
        b.block(hit)
        rem = b.load(rem_home, ty=Ty.L)
        b.store(b.add(pos, 1), pos_home, ty=Ty.L)
        b.store(b.sub(rem, 1), rem_home, ty=Ty.L)
        b.store(b.sr_new(key), next_slot, ty=Ty.L)
        b.jmp(body)
        b.block(done_blk)
        b.store(-1, pos_home, ty=Ty.L)
        b.store(0, rem_home, ty=Ty.L)
        b.jmp(exhausted)

    def back_edge(self, op: BackEdge) -> MirValue | None:
        # The built-in tier's (docs/40, docs/41), on this engine's frame. Three tests, three branches: the breaker is
        # the version when nothing is pending - one compare for "pending or moved" - and the count's own. The full
        # check is the runtime's (ll_check_periodic: the quiescent state is a release store): on the first trip of
        # an invocation and every PERIODIC_EVERY after, or at once when the breaker says so.
        mir = self._mir
        assets = self._assets
        deps = self._deps
        guards = self._guards
        callouts = self._callouts
        b = mir.b
        state = check.not_none(op.state)
        instr = op.instr
        breaker = b.load(b.add(mir.tstate, _OBJ.tstate_eval_breaker_offset), ty=Ty.L, atomic='relaxed')
        left = b.sub(b.load(mir.trips, ty=Ty.L), 1)
        b.store(left, mir.trips, ty=Ty.L)
        slow, counted, cont = mir.cont(cold=True), mir.cont(), mir.cont()
        b.jnz(b.cmp('cnel', breaker, mir.entry_breaker, ty=Ty.W), slow, counted)
        b.block(counted)
        b.jnz(b.cmp('cnel', left, 0, ty=Ty.W), cont, slow)

        b.block(slow, cold=True)
        b.store(PERIODIC_EVERY, mir.trips, ty=Ty.L)
        if callouts.frameless is not None:
            leave_lbl = guards.leave(state)
            brk_ok = mir.cont(cold=True)
            b.jnz(b.cmp('cnel', breaker, mir.entry_breaker, ty=Ty.W), leave_lbl, brk_ok)
            b.block(brk_ok, cold=True)
            emit_code_local_monitors_check(
                b,
                mir.cont,
                mir.tstate,
                id(mir.code),
                assets.helper('ll_code_local_monitors_active'),
                leave_lbl,
                eval_breaker=breaker,
                ok_cold=True,
            )
            deps.emit_deps_cold_check(leave_lbl)
            b.jmp(cont)
            b.block(cont)
            return None

        if state.callee is not None:
            callouts.callee_periodic(instr, state, cont, deopt_on_pending=op.deopt_on_pending)
            b.block(cont)
            return None

        if op.deopt_on_pending:
            # An array lock is held, so Python cannot run here: advance QSBR / check monitoring directly without
            # flushing the frame, and leave cleanly via `guards.leave(state)` (which unlocks locks & flushes) only if
            # an event, monitoring, or invalidated dep requires handover.
            leave_lbl = guards.leave(state)
            use_pm = assets.can_resolve_helper('pm_all_ll_check_periodic_no_python')
            went = check.not_none(b.call(
                assets.helper('pm_all_ll_check_periodic_no_python' if use_pm else 'll_check_periodic_no_python'),
                [(Ty.L, mir.tstate), (Ty.L, mir.frame)],
                ty=Ty.L,
                cc=CC_PRESERVE_ALL if use_pm else CC_DEFAULT,
            ))
            go_on = mir.cont(cold=True)
            b.jnz(b.cmp('ceql', went, 2, ty=Ty.W), leave_lbl, go_on)
            b.block(go_on, cold=True)
            deps.emit_deps_cold_check(leave_lbl)
            b.jmp(cont)
            b.block(cont)
            return None

        # a side path: what is pending - a signal's handler, handed this very frame - is Python, which may read the
        # frame's locals or, through a frame object, write them. Pending locals are given their objects before it.
        made = callouts.call_out_aside(instr, state)

        # 0: the pending work raised; 2: monitoring now wants this frame's events; 1: go on
        use_pm = assets.can_resolve_helper('pm_all_ll_check_periodic')
        went = check.not_none(b.call(
            assets.helper('pm_all_ll_check_periodic' if use_pm else 'll_check_periodic'),
            [(Ty.L, mir.tstate), (Ty.L, mir.frame)],
            ty=Ty.L,
            cc=CC_PRESERVE_ALL if use_pm else CC_DEFAULT,
        ))
        checked, hand_over, go_on = mir.cont(cold=True), mir.cont(cold=True), mir.cont(cold=True)
        b.jnz_nonnull(went, checked, self._exc.raised(instr, state))
        b.block(checked, cold=True)
        b.jnz(b.cmp('ceql', went, 2, ty=Ty.W), hand_over, go_on)
        b.block(go_on, cold=True)
        if state.pending:
            # (locals were pending: if that Python took a frame object it may have written one)
            frame_obj = b.load(b.add(mir.frame, _OBJ.frame_frame_obj_offset), ty=Ty.L)
            untouched = mir.cont(cold=True)
            b.jnz_nonnull(frame_obj, hand_over, untouched)
            b.block(untouched, cold=True)

        deps.emit_deps_cold_check(hand_over)
        for form in made:
            b.sr_close(form)
        b.jmp(cont)
        b.block(hand_over, cold=True)
        self._locks.emit_unlock_all_array_locks()

        # the frame is in order as it stands - the interpreter's, at this instruction (what was made for the stack's
        # numbers goes with it)
        self._mat.materialize_viter_slots(state)
        self._mat.close_owned_vrs(state)
        for v in state.drops:
            b.sr_xclose(mir.val(v))
        b.set_instr_ptr(instr.resume_offset)
        self._locks.emit_free_all_int_lists()
        b.ret(DEOPT_SENTINEL)
        b.block(cont)
        return None


@lowers(BackEdge)
def _back_edge(lo: LowerRuleCtx, op: BackEdge) -> MirValue | None:
    return lo.loops.back_edge(op)
