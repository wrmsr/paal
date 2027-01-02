"""
Frameless (`fl`, `ub`, `coro_sync`) HIR-to-Deopt-Mini-VM emitter helpers.

Split out from `deoptemit.py` so frameless register-passing cold exit encoding (`emit_frameless_resume_exit`)
stays cleanly separated from framed leave, Release slow-path, and spliced-callee resuming emission.
"""
import typing as ta

from ...mir.nodes import Ty
from ...mir.nodes import Value as MirValue
from ...utils import check
from ..ir.ops import BoxBool
from ..ir.ops import BoxFloat
from ..ir.ops import BoxInt
from ..ir.ops import ConstInt
from ..ir.ops import LoadLocal
from ..ir.ops import Null
from ..ir.ops import VirtualBoundMethod
from ..ir.ops import VirtualDictIter
from ..ir.ops import VirtualEnumIter
from ..ir.ops import VirtualRangeIter
from ..ir.ops import VirtualRecord
from ..ir.ops import VirtualSeqIter
from ..ir.ops import VirtualSetIter
from ..ir.ops import VirtualTuple
from ..ir.ops import VirtualTupleIter
from ..ir.ops import VirtualZipIter
from ..ir.ops import is_raw_int_list_val
from ..ir.ops import viter_owned_ref_args
from ..ir.optraits import NO_RELEASE_REF_OPS
from ..ir.optraits import NO_RELEASE_REF_OR_RANGE_OPS
from ..ir.optraits import is_virtual_composite
from ..ir.optraits import is_virtual_ref_iter
from ..ir.optraits import is_virtual_value
from ..ir.reps import Rep
from ..ir.states import CalleeFrame
from ..ir.states import FrameState
from ..ir.states import StackEntry
from ..ir.values import Value
from .deoptvm import DEOPT_TABLE_PLACEHOLDER
from .deoptvm import SR_SUB_BORROW
from .deoptvm import V_FL_DEOPT
from .deoptvm import V_FL_RESUME
from .deoptvm import V_NULL
from .deoptvm import V_SR_NULL
from .deoptvm import V_UB_INT_RESUME
from .deoptvm import SiteProgram
from .deoptvm import vref_temp


if ta.TYPE_CHECKING:
    from .deoptvirtuals import DeoptVirtualEmitter
    from .lowerrecords import MissTarget


##


_DISCARD_RESULT: int = 1 << 29
_PUSH_NULL: int = 1 << 30


##
# Frameless deopt-VM value packing


def _fl_pack_viter_int_list(
        emit: DeoptVirtualEmitter,
        prog: SiteProgram,
        v: Value,
        virt_cache: dict[Value, int] | None,
        pack_temps: list[int],
) -> int:
    if virt_cache is not None and v in virt_cache:
        return emit.emit_materialize_int_list(prog, v, virt_cache)
    t = emit.emit_materialize_int_list(prog, v, virt_cache)
    if virt_cache is not None:
        pack_temps.append(t)
        return prog.sr_op(t, SR_SUB_BORROW)
    return t


def _emit_fl_pack_virtual_iter(
        emit: DeoptVirtualEmitter,
        prog: SiteProgram,
        v: Value,
        virt_cache: dict[Value, int] | None,
        viter_loads: ta.Mapping[tuple[str, Value], MirValue],
        pack_temps: list[int],
) -> int | None:
    assets = emit.assets

    if isinstance(v, VirtualSeqIter):
        v_seq = (
            _fl_pack_viter_int_list(emit, prog, v.args[0], virt_cache, pack_temps)
            if is_raw_int_list_val(v.args[0]) else
            prog.sr_op(emit.hir_val(prog, v.args[0]), SR_SUB_BORROW)
        )
        v_idx = prog.val(viter_loads[('idx', v)])
        if v.sliced:
            v_end = prog.val(viter_loads[('end', v)])
            sl_helper = (
                'll_make_bytes_slice_iter_steal' if v.kind is bytes else
                'll_make_tuple_slice_iter_steal' if v.kind is tuple else
                'll_make_list_slice_iter_steal'
            )
            t_it = prog.call_helper(
                prog.const_addr(assets.address(sl_helper)),
                [v_seq, v_idx, v_end],
                want_result=True,
                oom_fatal=True,
                wrap_sr_steal=True,
            )
        else:
            helper = 'll_make_rev_iter_steal' if v.reverse else 'll_make_seq_iter_steal'
            t_it = prog.call_helper(
                prog.const_addr(assets.address(helper)),
                [v_seq, v_idx],
                want_result=True,
                oom_fatal=True,
                wrap_sr_steal=True,
            )
        pack_temps.append(t_it)
        return t_it

    if isinstance(v, VirtualEnumIter):
        v_seq = prog.sr_op(emit.hir_val(prog, v.args[0]), SR_SUB_BORROW)
        v_idx = prog.val(viter_loads[('idx', v)])
        t_it = prog.call_helper(
            prog.const_addr(assets.address('ll_make_enum_iter_steal')),
            [v_seq, v_idx],
            want_result=True,
            oom_fatal=True,
            wrap_sr_steal=True,
        )
        pack_temps.append(t_it)
        return t_it

    if isinstance(v, VirtualDictIter):
        v_d = prog.sr_op(emit.hir_val(prog, v.args[0]), SR_SUB_BORROW)
        t_it = prog.call_helper(
            prog.const_addr(assets.address('ll_make_dict_iter_steal')),
            [
                v_d,
                prog.const_scalar(v.mode | (4 if v.frozen else 0)),
                prog.val(viter_loads[('pos', v)]),
                prog.val(viter_loads[('used', v)]),
                prog.val(viter_loads[('rem', v)]),
            ],
            want_result=True,
            oom_fatal=True,
            wrap_sr_steal=True,
        )
        pack_temps.append(t_it)
        return t_it

    if isinstance(v, VirtualSetIter):
        v_s = prog.sr_op(emit.hir_val(prog, v.args[0]), SR_SUB_BORROW)
        t_it = prog.call_helper(
            prog.const_addr(assets.address('ll_make_set_iter_steal')),
            [
                v_s,
                prog.val(viter_loads[('pos', v)]),
                prog.val(viter_loads[('used', v)]),
                prog.val(viter_loads[('rem', v)]),
            ],
            want_result=True,
            oom_fatal=True,
            wrap_sr_steal=True,
        )
        pack_temps.append(t_it)
        return t_it

    if isinstance(v, VirtualTupleIter):
        v_idx = prog.val(viter_loads[('idx', v)])
        t_tup = prog.mat_tuple([emit.hir_val(prog, a) for a in v.args])
        helper = 'll_make_rev_iter_steal' if v.reverse else 'll_make_seq_iter_steal'
        t_it = prog.call_helper(
            prog.const_addr(assets.address(helper)),
            [t_tup, v_idx],
            want_result=True,
            oom_fatal=True,
            wrap_sr_steal=True,
        )
        pack_temps.append(t_it)
        return t_it

    if isinstance(v, VirtualZipIter):
        seq_vrefs: list[int] = []
        for a in v.args:
            if isinstance(a, VirtualTuple):
                seq_vrefs.append(emit.emit_materialize_virtual(prog, a, None))
            elif is_raw_int_list_val(a):
                seq_vrefs.append(_fl_pack_viter_int_list(emit, prog, a, virt_cache, pack_temps))
            else:
                seq_vrefs.append(prog.sr_op(emit.hir_val(prog, a), SR_SUB_BORROW))
        while len(seq_vrefs) < 4:
            seq_vrefs.append(V_SR_NULL)
        v_idx = prog.val(viter_loads[('idx', v)])
        flags = len(v.args) | (8 if v.strict else 0)
        t_it = prog.call_helper(
            prog.const_addr(assets.address('ll_make_zip_iter_steal')),
            [*seq_vrefs, v_idx, prog.const_scalar(flags)],
            want_result=True,
            oom_fatal=True,
            wrap_sr_steal=True,
        )
        pack_temps.append(t_it)
        return t_it

    if isinstance(v, VirtualRangeIter):
        v_step = (
            emit.hir_val(prog, v.args[2])
            if isinstance(v.args[2], ConstInt) else
            prog.val(viter_loads[('step', v)])
        )
        t_it = prog.call_helper(
            prog.const_addr(assets.address('ll_make_range_iter')),
            [prog.val(viter_loads[('cur', v)]), prog.val(viter_loads[('rem', v)]), v_step],
            want_result=True,
            oom_fatal=True,
            wrap_sr_steal=True,
        )
        pack_temps.append(t_it)
        return t_it

    return None


def _emit_fl_pack_value(
        emit: DeoptVirtualEmitter,
        prog: SiteProgram,
        v: Value,
        virt_cache: dict[Value, int] | None,
        viter_loads: ta.Mapping[tuple[str, Value], MirValue],
        pack_temps: list[int],
) -> int:
    fl = check.not_none(emit.mir.fl_state)

    if is_virtual_value(v):
        t = emit.emit_materialize_virtual(prog, v, virt_cache)
        pack_temps.append(t)
        return t

    if is_raw_int_list_val(v):
        t = emit.emit_materialize_int_list(prog, v, virt_cache)
        pack_temps.append(t)
        return t

    if (viter_v := _emit_fl_pack_virtual_iter(emit, prog, v, virt_cache, viter_loads, pack_temps)) is not None:
        return viter_v

    if isinstance(v, LoadLocal) and v.index in fl.unboxed_int_arg_set:
        t = prog.box_int(prog.val(fl.arg_params[v.index]), as_sr=True)
        pack_temps.append(t)
        return t

    if isinstance(v, LoadLocal) and v.index in fl.unboxed_float_arg_set:
        t = prog.box_float(prog.val(fl.arg_params[v.index]), as_sr=True)
        pack_temps.append(t)
        return t

    if isinstance(v, (BoxInt, BoxFloat, BoxBool)) and v in fl.skip_return_mats:
        inner = v.args[0]
        if inner.rep is Rep.INT:
            t = prog.box_int(emit.hir_val(prog, inner), as_sr=True)
            pack_temps.append(t)
            return t
        if inner.rep is Rep.FLOAT:
            t = prog.box_float(emit.hir_val(prog, inner), as_sr=True)
            pack_temps.append(t)
            return t
        return prog.box_bool(emit.hir_val(prog, inner), as_sr=True)

    if v.rep is Rep.INT:
        t = prog.box_int(emit.hir_val(prog, v), as_sr=True)
        pack_temps.append(t)
        return t

    if v.rep is Rep.FLOAT:
        t = prog.box_float(emit.hir_val(prog, v), as_sr=True)
        pack_temps.append(t)
        return t

    if v.rep is Rep.BOOL:
        return prog.box_bool(emit.hir_val(prog, v), as_sr=True)

    if isinstance(v, Null):
        return V_SR_NULL

    return emit.hir_val(prog, v)


def _emit_fl_pack_and_push_callee(
        emit: DeoptVirtualEmitter,
        prog: SiteProgram,
        cf: CalleeFrame,
        offset: int,
        *,
        is_leaf: bool,
        next_offset: int,
        v_pending_drop: int,
        pop_stack: int,
        virt_cache: dict[Value, int] | None,
        viter_loads: ta.Mapping[tuple[str, Value], MirValue],
) -> None:
    pack_temps: list[int] = []
    vals: list[int] = []
    for lv in cf.locals:
        if lv is None:
            vals.append(V_SR_NULL)
        else:
            vals.append(_emit_fl_pack_value(emit, prog, lv, virt_cache, viter_loads, pack_temps))

    stk = cf.stack[:len(cf.stack) - pop_stack] if pop_stack else cf.stack
    for se in stk:
        vals.append(_emit_fl_pack_value(emit, prog, se.value, virt_cache, viter_loads, pack_temps))

    shape = len(cf.locals) | (len(stk) << 16) | (offset << 32) | ((1 << 63) if is_leaf else 0)
    prog.fl_push_deopt(
        prog.const_addr(id(cf.func)),
        prog.const_scalar(shape),
        prog.const_scalar(next_offset),
        v_pending_drop,
        vals,
    )
    prog.xclose_many(pack_temps)


def _emit_fl_pack_local(
        emit: DeoptVirtualEmitter,
        prog: SiteProgram,
        idx: int,
        pending_map: ta.Mapping[int, Value],
        live_map: ta.Mapping[int, Value],
        written_vals: ta.Mapping[int, MirValue],
        virt_cache: dict[Value, int] | None,
        pack_temps: list[int],
) -> int:
    fl = check.not_none(emit.mir.fl_state)

    if idx in pending_map:
        pv = pending_map[idx]
        if idx in live_map:
            out_t = prog.alloc_tmp()
            own_t = prog.alloc_tmp()
            prog.mov(own_t, V_SR_NULL)
            j_not_live = prog.jump_if_zero_placeholder(emit.hir_val(prog, live_map[idx]))
            if is_virtual_composite(pv):
                v_mat = emit.emit_materialize_virtual(prog, pv, None)
            elif is_raw_int_list_val(pv):
                v_mat = emit.emit_materialize_int_list(prog, pv, None)
            elif pv.rep is Rep.INT:
                v_mat = prog.box_int(emit.hir_val(prog, pv), as_sr=True)
            else:
                v_mat = prog.box_float(emit.hir_val(prog, pv), as_sr=True)

            prog.mov(out_t, v_mat)
            prog.mov(own_t, v_mat)
            j_done = prog.jump_placeholder()
            prog.patch_jump(j_not_live)

            if idx in fl.unboxed_int_arg_set:
                v_ab = prog.box_int(prog.val(fl.arg_params[idx]), as_sr=True)
                prog.mov(out_t, v_ab)
                prog.mov(own_t, v_ab)
            elif idx in fl.unboxed_float_arg_set:
                v_ab = prog.box_float(prog.val(fl.arg_params[idx]), as_sr=True)
                prog.mov(out_t, v_ab)
                prog.mov(own_t, v_ab)
            elif idx in written_vals:
                prog.mov(out_t, prog.val(written_vals[idx]))
            elif idx < fl.argcount:
                prog.mov(out_t, prog.sr_op(prog.val(fl.arg_params[idx]), SR_SUB_BORROW))
            else:
                prog.mov(out_t, V_SR_NULL)

            prog.patch_jump(j_done)
            pack_temps.append(vref_temp(own_t))
            return vref_temp(out_t)

        if is_virtual_composite(pv):
            v_mat = emit.emit_materialize_virtual(prog, pv, virt_cache)
        elif is_raw_int_list_val(pv):
            v_mat = emit.emit_materialize_int_list(prog, pv, virt_cache)
        elif pv.rep is Rep.INT:
            v_mat = prog.box_int(emit.hir_val(prog, pv), as_sr=True)
        else:
            v_mat = prog.box_float(emit.hir_val(prog, pv), as_sr=True)

        pack_temps.append(v_mat)
        return v_mat

    if idx in fl.unboxed_int_arg_set:
        v_ab = prog.box_int(prog.val(fl.arg_params[idx]), as_sr=True)
        pack_temps.append(v_ab)
        return v_ab

    if idx in fl.unboxed_float_arg_set:
        v_ab = prog.box_float(prog.val(fl.arg_params[idx]), as_sr=True)
        pack_temps.append(v_ab)
        return v_ab

    if idx in written_vals:
        return prog.val(written_vals[idx])

    if idx < fl.argcount:
        return prog.sr_op(prog.val(fl.arg_params[idx]), SR_SUB_BORROW)

    return V_SR_NULL


def _emit_fl_pack_and_push_self(
        emit: DeoptVirtualEmitter,
        prog: SiteProgram,
        state: FrameState,
        offset: int,
        *,
        is_leaf: bool,
        next_offset: int,
        v_pending_drop: int,
        pop_stack: int,
        written_vals: ta.Mapping[int, MirValue],
        virt_cache: dict[Value, int] | None,
        viter_loads: ta.Mapping[tuple[str, Value], MirValue],
) -> None:
    mir = emit.mir
    fl = check.not_none(mir.fl_state)
    pack_temps: list[int] = []
    pending_map = dict(state.pending)
    live_map = dict(state.live)

    local_vrefs = [
        _emit_fl_pack_local(emit, prog, idx, pending_map, live_map, written_vals, virt_cache, pack_temps)
        for idx in range(mir.nlp)
    ]

    stk = state.stack[:len(state.stack) - pop_stack] if pop_stack else state.stack
    stk_vrefs: list[int] = []
    for entry in stk:
        if entry.local is not None:
            stk_vrefs.append(prog.sr_op(local_vrefs[entry.local], SR_SUB_BORROW))
        else:
            stk_vrefs.append(_emit_fl_pack_value(emit, prog, entry.value, virt_cache, viter_loads, pack_temps))

    shape = mir.nlp | (len(stk) << 16) | (offset << 32) | ((1 << 63) if is_leaf else 0)
    prog.fl_push_deopt(
        prog.val(fl.func),
        prog.const_scalar(shape),
        prog.const_scalar(next_offset),
        v_pending_drop,
        local_vrefs + stk_vrefs,
    )
    prog.xclose_many(pack_temps)


##
# Frameless deopt-VM exit orchestration


def _emit_fl_coro_sync_deopt(
        emit: DeoptVirtualEmitter,
        prog: SiteProgram,
        state: FrameState,
        written_vals: ta.Mapping[int, MirValue],
        pending_drop: MirValue | None,
        extra_drops: ta.Sequence[MirValue],
) -> None:
    mir = emit.mir
    assets = emit.assets
    fl = check.not_none(mir.fl_state)
    closes: list[int] = []
    seen_vr: set[int] = set()
    drop_ids = {id(dv) for dv in state.drops}

    for entry in state.stack:
        v = entry.value
        if isinstance(v, VirtualBoundMethod):
            if id(v.args[0]) not in drop_ids:
                closes.append(emit.hir_val(prog, v.args[0]))
            if v.obj_owned and id(v.args[1]) not in drop_ids:
                closes.append(emit.hir_val(prog, v.args[1]))

        elif (
            entry.owned and
            not entry.dup and
            isinstance(v, VirtualRecord) and
            v.owned_mask and
            id(v) not in seen_vr
        ):
            seen_vr.add(id(v))
            for k, a in enumerate(v.args[1:]):
                if v.owned_mask & (1 << k):
                    closes.append(emit.hir_val(prog, a))

        elif (
            entry.owned and
            not entry.dup and
            entry.local is None and
            v.rep is Rep.REF and
            type(v) not in NO_RELEASE_REF_OPS and
            not is_raw_int_list_val(v)
        ):
            closes.append(emit.hir_val(prog, v))

    for _, v in state.pending:
        if isinstance(v, VirtualRecord) and v.owned_mask and id(v) not in seen_vr:
            seen_vr.add(id(v))
            for k, a in enumerate(v.args[1:]):
                if v.owned_mask & (1 << k):
                    closes.append(emit.hir_val(prog, a))

    for dv in state.drops:
        closes.append(emit.hir_val(prog, dv))

    if pending_drop is not None:
        closes.append(prog.val(pending_drop))

    for ed in extra_drops:
        closes.append(prog.val(ed))

    for idx in fl.written_locals:
        closes.append(prog.val(written_vals[idx]))

    prog.xclose_many(closes)
    emit.emit_free_int_lists(prog)
    prog.inc_py_rec_depth()
    prog.ret(V_FL_DEOPT)
    sid, svals = assets.deopt_table.finish_site(prog)
    mir.b.cold_exit(sid, assets.address('hir_deopt_vm'), DEOPT_TABLE_PLACEHOLDER, svals, sparse_regs=True)


def _emit_fl_push_frames(
        emit: DeoptVirtualEmitter,
        prog: SiteProgram,
        state: FrameState,
        *,
        offset: int | None,
        next_offset: int,
        v_pdrop: int,
        pop_stack: int,
        is_leaf: bool,
        written_vals: ta.Mapping[int, MirValue],
        virt_cache: dict[Value, int],
        viter_loads: ta.Mapping[tuple[str, Value], MirValue],
) -> None:
    fl = check.not_none(emit.mir.fl_state)

    if (
        state.callee is not None and
        not state.callee.done and
        is_leaf and
        offset is None and
        v_pdrop == V_SR_NULL and
        pop_stack == 0
    ):
        _emit_fl_pack_and_push_self(
            emit,
            prog,
            state,
            state.instr.offset,
            is_leaf=True,
            next_offset=-1,
            v_pending_drop=V_SR_NULL,
            pop_stack=0,
            written_vals=written_vals,
            virt_cache=virt_cache,
            viter_loads=viter_loads,
        )
        return

    if state.callee is not None:
        chain = state.callee.chain()
        outermost = chain[0]
        for rev_i, cf in enumerate(reversed(chain)):
            cf_leaf = is_leaf and rev_i == 0
            if rev_i == 0:
                cf_off = offset if offset is not None else cf.instr.resume_offset
                cf_next = (
                    (next_offset | (_PUSH_NULL if cf.push_null else 0))
                    if next_offset >= 0 else next_offset
                )
                cf_drop = v_pdrop
                cf_pop = pop_stack
            else:
                cf_off = cf.instr.offset
                cf_next = (
                    cf.next_offset |
                    (_PUSH_NULL if cf.push_null else 0) |
                    (_DISCARD_RESULT if cf.discard_result else 0)
                ) if cf.next_offset >= 0 else -1
                cf_drop = V_SR_NULL
                cf_pop = 0

            _emit_fl_pack_and_push_callee(
                emit,
                prog,
                cf,
                cf_off,
                is_leaf=cf_leaf,
                next_offset=cf_next,
                v_pending_drop=cf_drop,
                pop_stack=cf_pop,
                virt_cache=virt_cache,
                viter_loads=viter_loads,
            )

        self_next = fl.next_offset_of(state.instr.offset)
        if self_next >= 0:
            sname = state.instr.opinfo.name
            if sname in ('STORE_ATTR', 'STORE_SUBSCR'):
                self_next |= _DISCARD_RESULT
            elif sname == 'LOAD_ATTR' and bool(state.instr.oparg & 1):
                self_next |= _PUSH_NULL

        _emit_fl_pack_and_push_self(
            emit,
            prog,
            state,
            state.instr.offset,
            is_leaf=False,
            next_offset=self_next,
            v_pending_drop=V_SR_NULL,
            pop_stack=outermost.window,
            written_vals=written_vals,
            virt_cache=virt_cache,
            viter_loads=viter_loads,
        )
        return

    self_off = offset if offset is not None else state.instr.resume_offset
    _emit_fl_pack_and_push_self(
        emit,
        prog,
        state,
        self_off,
        is_leaf=is_leaf,
        next_offset=next_offset,
        v_pending_drop=v_pdrop,
        pop_stack=pop_stack,
        written_vals=written_vals,
        virt_cache=virt_cache,
        viter_loads=viter_loads,
    )


def _collect_fl_deopt_closes(
        emit: DeoptVirtualEmitter,
        prog: SiteProgram,
        state: FrameState,
        *,
        pop_stack: int,
        close_popped: bool,
        extra_drops: ta.Sequence[MirValue],
        written_vals: ta.Mapping[int, MirValue],
) -> list[int]:
    fl = check.not_none(emit.mir.fl_state)
    drop_ids: set[int] = {id(v) for v in state.drops}
    stack_to_close = (
        state.stack[:len(state.stack) - pop_stack]
        if (state.callee is None and pop_stack > 0 and not close_popped) else
        state.stack
    )
    fl_closes: list[int] = []
    seen_vr_n: set[int] = set()
    seen_viter: set[int] = set()

    for _, v in state.pending:
        if isinstance(v, VirtualRecord) and v.owned_mask and id(v) not in seen_vr_n:
            seen_vr_n.add(id(v))
            for k, a in enumerate(v.args[1:]):
                if (v.owned_mask & (1 << k)) and id(a) not in drop_ids:
                    fl_closes.append(emit.hir_val(prog, a))

    for entry in stack_to_close:
        v = entry.value
        if isinstance(v, VirtualBoundMethod):
            if id(v.args[0]) not in drop_ids:
                fl_closes.append(emit.hir_val(prog, v.args[0]))
            if v.obj_owned and id(v.args[1]) not in drop_ids:
                fl_closes.append(emit.hir_val(prog, v.args[1]))

        elif (
            entry.owned and
            not entry.dup and
            isinstance(v, VirtualRecord) and
            v.owned_mask and
            id(v) not in seen_vr_n
        ):
            seen_vr_n.add(id(v))
            for k, a in enumerate(v.args[1:]):
                if (v.owned_mask & (1 << k)) and id(a) not in drop_ids:
                    fl_closes.append(emit.hir_val(prog, a))

        elif (
            entry.owned and
            not entry.dup and
            is_virtual_ref_iter(v) and
            id(v) not in seen_viter
        ):
            seen_viter.add(id(v))
            if not is_raw_int_list_val(v.args[0]) and id(v.args[0]) not in drop_ids:
                fl_closes.append(emit.hir_val(prog, v.args[0]))

        elif (
            entry.owned and
            not entry.dup and
            isinstance(v, (VirtualTupleIter, VirtualZipIter)) and
            id(v) not in seen_viter
        ):
            seen_viter.add(id(v))
            for a in viter_owned_ref_args(v):
                if id(a) not in drop_ids:
                    fl_closes.append(emit.hir_val(prog, a))

        elif (
            entry.owned and
            not entry.dup and
            entry.local is None and
            v.rep is Rep.REF and
            id(v) not in drop_ids and
            not (isinstance(v, LoadLocal) and v.index in fl.unboxed_arg_set) and
            v not in fl.skip_return_mats and
            type(v) not in NO_RELEASE_REF_OR_RANGE_OPS and
            not is_raw_int_list_val(v)
        ):
            fl_closes.append(emit.hir_val(prog, v))

    for dv in state.drops:
        fl_closes.append(emit.hir_val(prog, dv))

    for ed in extra_drops:
        fl_closes.append(prog.val(ed))

    for idx in fl.written_locals:
        fl_closes.append(prog.val(written_vals[idx]))

    return fl_closes


def emit_frameless_resume_exit(
        emit: DeoptVirtualEmitter,
        state: FrameState,
        *,
        offset: int | None = None,
        next_offset: int = -1,
        pending_drop: MirValue | None = None,
        pop_stack: int = 0,
        is_leaf: bool = True,
        extra_drops: ta.Sequence[MirValue] = (),
        close_popped: bool = False,
        miss_targets: ta.Sequence[MissTarget] = (),
) -> None:
    mir = emit.mir
    assets = emit.assets
    b = mir.b
    fl = check.not_none(mir.fl_state)

    # Load written local slots & any virtual-iter slots before `ColdExit` so QBE `promote()` keeps them in regs!
    written_vals: dict[int, MirValue] = {idx: b.load(fl.local_slots[idx], ty=Ty.L) for idx in fl.written_locals}
    viter_loads: dict[tuple[str, Value], MirValue] = {}
    if not fl.coro_sync:
        all_stacks: list[StackEntry] = list(state.stack)
        if state.callee is not None:
            for cf in state.callee.chain():
                all_stacks.extend(cf.stack)
        viter_loads = emit.preload_viter_slots(all_stacks)

    prog = assets.deopt_table.new_site()
    prog.set_ctx(prog.val(mir.tstate), V_NULL, V_NULL, mir.nlp)

    if miss_targets:
        emit.emit_miss_targets(prog, miss_targets)
    emit.emit_unlock_arrays(prog)

    if fl.coro_sync:
        _emit_fl_coro_sync_deopt(emit, prog, state, written_vals, pending_drop, extra_drops)
        return

    v_pdrop = prog.val(pending_drop) if pending_drop is not None else V_SR_NULL
    virt_cache: dict[Value, int] = {}
    _emit_fl_push_frames(
        emit,
        prog,
        state,
        offset=offset,
        next_offset=next_offset,
        v_pdrop=v_pdrop,
        pop_stack=pop_stack,
        is_leaf=is_leaf,
        written_vals=written_vals,
        virt_cache=virt_cache,
        viter_loads=viter_loads,
    )

    fl_closes = _collect_fl_deopt_closes(
        emit,
        prog,
        state,
        pop_stack=pop_stack,
        close_popped=close_popped,
        extra_drops=extra_drops,
        written_vals=written_vals,
    )
    prog.xclose_many(fl_closes)
    emit.emit_free_int_lists(prog)
    prog.inc_py_rec_depth()
    prog.ret(V_UB_INT_RESUME if fl.unboxed_ret_int else V_FL_RESUME)

    sid, svals = assets.deopt_table.finish_site(prog)
    b.cold_exit(sid, assets.address('hir_deopt_vm'), DEOPT_TABLE_PLACEHOLDER, svals, sparse_regs=True)
