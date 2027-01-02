"""
Spliced-callee resuming deopt-VM emitter (`DeoptSplicedEmitter`).

Encodes undone-op replays, pushed callee frame chains, and unified resumed exit tails into compact `SiteProgram`
bytecode targeting `hir_deopt_vm`.
"""
import typing as ta

from ... import _rt
from ...mir.nodes import Ty
from ...mir.nodes import Value as MirValue
from ...utils import check
from ..ir.graphs import Leave
from ..ir.ops import Null
from ..ir.ops import VirtualBoundMethod
from ..ir.ops import VirtualRecord
from ..ir.ops import is_raw_int_list_val
from ..ir.optraits import NO_RELEASE_REF_OPS
from ..ir.optraits import is_virtual_value
from ..ir.reps import Rep
from ..ir.states import CalleeFrame
from ..ir.states import FrameState
from ..ir.states import StackEntry
from ..ir.values import Value
from .assets import RuntimeAssets
from .deoptvirtuals import DeoptVirtualEmitter
from .deoptvm import DEOPT_TABLE_PLACEHOLDER
from .deoptvm import RERUN_BINOP_ADD
from .deoptvm import RERUN_BINOP_GETITEM
from .deoptvm import RERUN_BINOP_MUL
from .deoptvm import RERUN_BINOP_SUB
from .deoptvm import RERUN_BINOP_TRUEDIV
from .deoptvm import RERUN_CALL
from .deoptvm import RERUN_CALL_EX
from .deoptvm import RERUN_CALL_KW
from .deoptvm import RERUN_COMPARE_OP
from .deoptvm import RERUN_CONTAINS_OP
from .deoptvm import RERUN_LOAD_ATTR_GENERIC
from .deoptvm import RERUN_LOAD_ATTR_GETTER
from .deoptvm import RERUN_STORE_ATTR
from .deoptvm import RERUN_STORE_SUBSCR
from .deoptvm import SR_SUB_NEW_NULLABLE
from .deoptvm import SR_SUB_STEAL_OBJ
from .deoptvm import STORE_MODE_RAW
from .deoptvm import STORE_MODE_STEAL_OBJ
from .deoptvm import V_DEOPT_SENTINEL
from .deoptvm import V_FRAME
from .deoptvm import V_NO_RESULT
from .deoptvm import V_NULL
from .deoptvm import V_SR_NULL
from .deoptvm import VREF_NONE
from .deoptvm import SiteProgram
from .deoptvm import vref_temp
from .lowerrecords import MissTarget
from .mirstate import MirEmitter


if ta.TYPE_CHECKING:
    from .resuming import CalleeResumer


##


_DISCARD_RESULT: int = 1 << 29
_PUSH_NULL: int = 1 << 30
_HAS_CTORS: int = 2

_BINOP_RERUN_KIND: ta.Mapping[int, int] = frozendict({
    0: RERUN_BINOP_ADD,
    5: RERUN_BINOP_MUL,
    10: RERUN_BINOP_SUB,
    11: RERUN_BINOP_TRUEDIV,
    26: RERUN_BINOP_GETITEM,
})


class DeoptSplicedEmitter:
    """Emits `hir_deopt_vm` programs for spliced-callee resuming exits."""

    def __init__(
            self,
            mir: MirEmitter,
            assets: RuntimeAssets,
            virtuals: DeoptVirtualEmitter,
            resuming: CalleeResumer,
    ) -> None:
        super().__init__()

        self._mir = mir
        self._assets = assets
        self._virtuals = virtuals
        self._resuming = resuming

    def _emit_own_value(
            self,
            prog: SiteProgram,
            v: Value,
            virt_cache: dict[Value, int] | None,
    ) -> int:
        virt = self._virtuals
        if is_virtual_value(v):
            return virt.emit_materialize_virtual(prog, v, virt_cache)

        if is_raw_int_list_val(v):
            return virt.emit_materialize_int_list(prog, v, virt_cache)

        if v.rep is Rep.INT:
            return prog.box_int(virt.hir_val(prog, v), as_sr=True)

        if v.rep is Rep.FLOAT:
            return prog.box_float(virt.hir_val(prog, v), as_sr=True)

        if v.rep is Rep.BOOL:
            return prog.box_bool(virt.hir_val(prog, v), as_sr=True)

        if isinstance(v, Null):
            return V_SR_NULL

        return prog.sr_op(virt.hir_val(prog, v), SR_SUB_NEW_NULLABLE)

    def _emit_callee_push_value(
            self,
            prog: SiteProgram,
            v: Value,
            virt_cache: dict[Value, int] | None,
            callee_temps: list[int],
    ) -> int:
        virt = self._virtuals
        if is_virtual_value(v):
            t = virt.emit_materialize_virtual(prog, v, virt_cache)
            callee_temps.append(t)
            return t

        if is_raw_int_list_val(v):
            t = virt.emit_materialize_int_list(prog, v, virt_cache)
            callee_temps.append(t)
            return t

        if v.rep is Rep.INT:
            t = prog.box_int(virt.hir_val(prog, v), as_sr=True)
            callee_temps.append(t)
            return t

        if v.rep is Rep.FLOAT:
            t = prog.box_float(virt.hir_val(prog, v), as_sr=True)
            callee_temps.append(t)
            return t

        if v.rep is Rep.BOOL:
            return prog.box_bool(virt.hir_val(prog, v), as_sr=True)

        if isinstance(v, Null):
            return V_SR_NULL

        return virt.hir_val(prog, v)

    def _emit_finish_pushed_chain(
            self,
            prog: SiteProgram,
            v_ck_frame: int,
            chain: ta.Sequence[CalleeFrame],
            v_result: int,
            callee_drops: ta.Sequence[Value],
            *,
            leaf_start: bool,
            dst_tmp: int,
            virt_cache: dict[Value, int] | None = None,
    ) -> None:
        virt = self._virtuals
        has_ctors = any(cf.ctor_inst is not None for cf in chain)
        active_ctors = [cf.ctor_inst for cf in chain if cf.ctor_inst is not None]
        skipped: set[int] = set()
        drop_vrefs: list[int] = []
        for v in callee_drops:
            if any(v is ci for ci in active_ctors) and id(v) not in skipped:
                skipped.add(id(v))
            else:
                drop_vrefs.append(virt.hir_val(prog, v))

        levels: list[tuple[int, int]] = []
        for level, cf in enumerate(reversed(chain)):
            if level == 0 and leaf_start:
                raw = -1
            elif cf.next_offset >= 0:
                raw = (
                    cf.next_offset |
                    (_PUSH_NULL if cf.push_null else 0) |
                    (_DISCARD_RESULT if cf.discard_result else 0)
                )
            else:
                raw = -1

            v_off = prog.const_scalar(raw)
            if has_ctors and cf.ctor_inst is not None:
                v_ci = (
                    virt.emit_materialize_virtual(prog, cf.ctor_inst, virt_cache)
                    if is_virtual_value(cf.ctor_inst) else
                    virt.hir_val(prog, cf.ctor_inst)
                )
            else:
                v_ci = VREF_NONE
            levels.append((v_off, v_ci))

        prog.finish_pushed(
            v_ck_frame,
            v_result,
            pops=0,
            flags=_HAS_CTORS if has_ctors else 0,
            levels=levels,
            drops=drop_vrefs,
            dst_tmp=dst_tmp,
        )

    def _emit_spliced_rerun_undone(
            self,
            prog: SiteProgram,
            state: FrameState,
            callee: CalleeFrame,
            outermost: CalleeFrame,
            base: int,
            window: int,
            virt_cache: dict[Value, int],
            callee_drops: ta.Sequence[Value],
            res_tmp: int,
    ) -> None:
        mir = self._mir
        assets = self._assets
        virt = self._virtuals
        call = state.instr
        made_win = [self._emit_own_value(prog, entry.value, virt_cache) for entry in state.stack[base:]]
        for at, ref_v in enumerate(made_win):
            prog.store_frame(mir.nlp + base + at, ref_v, STORE_MODE_RAW)
        prog.set_sp_ip(depth=len(state.stack))

        if not outermost.quiet:
            callee_sa = 0 if mir.is_forced else _rt.code_state_addr(callee.func.__code__)
            prog.note_resume(
                prog.const_addr(callee_sa) if callee_sa else V_NULL,
                callee.instr.offset if callee_sa else 0,
            )

        opname = call.opinfo.name
        if opname == 'CALL':
            prog.rerun_call(RERUN_CALL, base, window, call.oparg, dst_tmp=res_tmp)

        elif opname == 'CALL_KW':
            prog.rerun_call(RERUN_CALL_KW, base, window, call.oparg, dst_tmp=res_tmp)

        elif opname == 'CALL_FUNCTION_EX':
            prog.rerun_call(RERUN_CALL_EX, base, window, 0, dst_tmp=res_tmp)

        elif opname == 'STORE_ATTR':
            check.state(window == 2)
            prog.rerun_call(
                RERUN_STORE_ATTR,
                base,
                window,
                0,
                v_e0=prog.const_addr(id(mir.names[call.oparg])),
                dst_tmp=res_tmp,
            )

        elif opname == 'STORE_SUBSCR':
            check.state(window == 3)
            prog.rerun_call(RERUN_STORE_SUBSCR, base, window, 0, dst_tmp=res_tmp)

        elif opname == 'BINARY_OP' and (bkind := _BINOP_RERUN_KIND.get(call.oparg)) is not None:
            check.state(window == 2)
            prog.rerun_call(bkind, base, window, 0, dst_tmp=res_tmp)

        elif opname == 'COMPARE_OP':
            check.state(window == 2)
            prog.rerun_call(RERUN_COMPARE_OP, base, window, call.oparg, dst_tmp=res_tmp)

        elif opname == 'CONTAINS_OP':
            check.state(window == 2)
            prog.rerun_call(RERUN_CONTAINS_OP, base, window, call.oparg, dst_tmp=res_tmp)

        else:
            check.state(
                (opname == 'LOAD_ATTR' and window == 1) or
                (opname == 'LOAD_SUPER_ATTR' and window == 3),
            )
            entered_through = _rt.code_state_addr(outermost.func.__code__)
            if opname == 'LOAD_SUPER_ATTR':
                check.state(bool(entered_through))

            if entered_through:
                prog.rerun_call(
                    RERUN_LOAD_ATTR_GETTER,
                    base,
                    window,
                    1 if opname == 'LOAD_SUPER_ATTR' else 0,
                    v_e0=prog.const_addr(assets.address('ll_call_getter')),
                    v_e1=prog.const_addr(id(outermost.func)),
                    v_e2=prog.const_addr(entered_through),
                    dst_tmp=res_tmp,
                )
            else:
                prog.rerun_call(
                    RERUN_LOAD_ATTR_GENERIC,
                    base,
                    window,
                    call.oparg,
                    v_e0=prog.const_addr(assets.address('ll_getattr')),
                    v_e1=virt.hir_val(prog, state.stack[base].value),
                    dst_tmp=res_tmp,
                )

        prog.xclose_many([virt.hir_val(prog, dv) for dv in callee_drops])

    def _emit_spliced_push_done_chain(
            self,
            prog: SiteProgram,
            callee: CalleeFrame,
            chain: ta.Sequence[CalleeFrame],
            outermost: CalleeFrame,
            base: int,
            virt_cache: dict[Value, int],
            callee_drops: ta.Sequence[Value],
            res_tmp: int,
    ) -> None:
        mir = self._mir
        virt = self._virtuals
        prog.set_sp_ip(depth=base)
        if not outermost.quiet:
            callee_sa = 0 if mir.is_forced else _rt.code_state_addr(callee.func.__code__)
            prog.note_resume(
                prog.const_addr(callee_sa) if callee_sa else V_NULL,
                callee.instr.offset if callee_sa else 0,
            )

        prev_tmp = prog.alloc_tmp()
        prog.mov(prev_tmp, V_FRAME)
        callee_temps: list[int] = []
        done_jumps: list[int] = []

        for idx, cf in enumerate(chain):
            off = cf.instr.resume_offset if idx == len(chain) - 1 else cf.instr.offset
            cf_vals: list[int] = []
            for lv in cf.locals:
                if lv is None:
                    cf_vals.append(V_SR_NULL)
                else:
                    cf_vals.append(self._emit_callee_push_value(prog, lv, virt_cache, callee_temps))

            for se in cf.stack:
                cf_vals.append(self._emit_callee_push_value(prog, se.value, virt_cache, callee_temps))

            shape = len(cf.locals) | (len(cf.stack) << 16) | (off << 32)
            t_pushed = prog.push_callee_frame(
                vref_temp(prev_tmp),
                prog.const_addr(id(cf.func)),
                prog.const_scalar(shape),
                cf_vals,
            )
            j_ok = prog.jump_if_nonzero_placeholder(t_pushed)
            if idx == 0:
                prog.mov(res_tmp, V_NULL)
                prog.xclose_many(callee_temps)
                prog.xclose_many([virt.hir_val(prog, dv) for dv in callee_drops])
            else:
                self._emit_finish_pushed_chain(
                    prog,
                    vref_temp(prev_tmp),
                    chain[:idx],
                    V_NULL,
                    callee_drops,
                    leaf_start=False,
                    dst_tmp=res_tmp,
                    virt_cache=virt_cache,
                )
                prog.xclose_many(callee_temps)

            done_jumps.append(prog.jump_placeholder())
            prog.patch_jump(j_ok)
            prog.mov(prev_tmp, t_pushed)

        self._emit_finish_pushed_chain(
            prog,
            vref_temp(prev_tmp),
            chain,
            V_NO_RESULT,
            callee_drops,
            leaf_start=True,
            dst_tmp=res_tmp,
            virt_cache=virt_cache,
        )
        prog.xclose_many(callee_temps)
        for jp in done_jumps:
            prog.patch_jump(jp)

    def _emit_spliced_resumed_tail(
            self,
            prog: SiteProgram,
            state: FrameState,
            base: int,
            made: ta.Sequence[int],
            caller_drops: ta.Sequence[Value],
            viter_loads: ta.Mapping[tuple[str, Value], MirValue],
            virt_cache: dict[Value, int],
            res_tmp: int,
            *,
            check_fo_leave: bool,
    ) -> None:
        mir = self._mir
        virt = self._virtuals
        call = state.instr

        # Unified resumed exit tail inside the VM:
        # - result == NULL -> leave `made` on frame stack for unwinder, return 0
        # - result != NULL & check_fo_leave & frame->frame_obj != NULL -> run leave_after_op & return DEOPT_SENTINEL
        # - otherwise -> close `made` and return `result`
        v_res = vref_temp(res_tmp)
        j_raised = prog.jump_if_zero_placeholder(v_res)

        if check_fo_leave:
            t_fo = prog.check_frame_or_deps(check_frame_obj=True)
            j_no_fo = prog.jump_if_zero_placeholder(t_fo)

            next_off = mir.next_offset_of(call.offset)
            fo_closes = [virt.hir_val(prog, dv) for dv in caller_drops]
            fo_closes.extend(virt.collect_owned_vr_closes(prog, state, stack_limit=base))
            drop_ids = {id(dv) for dv in state.drops}
            for entry in state.stack[base:]:
                ev = entry.value
                if isinstance(ev, VirtualBoundMethod):
                    if id(ev.args[0]) not in drop_ids:
                        fo_closes.append(virt.hir_val(prog, ev.args[0]))
                    if ev.obj_owned and id(ev.args[1]) not in drop_ids:
                        fo_closes.append(virt.hir_val(prog, ev.args[1]))

                elif isinstance(ev, VirtualRecord) and entry.owned and not entry.dup and ev.owned_mask:
                    for k, a in enumerate(ev.args[1:]):
                        if ev.owned_mask & (1 << k):
                            fo_closes.append(virt.hir_val(prog, a))

                elif (
                    entry.owned and
                    not entry.dup and
                    ev.rep is Rep.REF and
                    type(ev) not in NO_RELEASE_REF_OPS and
                    not is_raw_int_list_val(ev)
                ):
                    fo_closes.append(virt.hir_val(prog, ev))

            virt.emit_materialize_viter_slots(
                prog,
                state,
                viter_loads,
                limit=base,
                non_sliced_only=True,
                virt_cache=virt_cache,
            )
            prog.xclose_many(fo_closes)
            if call.opinfo.pushes(call.oparg) == 1:
                prog.store_frame(mir.nlp + base, v_res, STORE_MODE_STEAL_OBJ)
                prog.set_sp_ip(depth=base + 1, ip_off=next_off)
            else:
                t_rsr = prog.sr_op(v_res, SR_SUB_STEAL_OBJ)
                prog.xclose(t_rsr)
                prog.set_sp_ip(depth=base, ip_off=next_off)

            virt.emit_free_int_lists(prog)
            prog.ret(V_DEOPT_SENTINEL)
            prog.patch_jump(j_no_fo)

        prog.xclose_many(made)
        prog.ret(v_res)

        prog.patch_jump(j_raised)
        prog.ret(V_NULL)

    def emit_spliced_resuming(
            self,
            label: str,
            state: FrameState,
            held: ta.Mapping[int, StackEntry],
            refill: tuple[int, int, int, int] | None,
            miss_targets: ta.Sequence[MissTarget] = (),
    ) -> None:
        mir = self._mir
        assets = self._assets
        virt = self._virtuals
        b = mir.b
        resuming = self._resuming
        callee = check.not_none(state.callee)
        chain = callee.chain()
        outermost = chain[0]
        call = state.instr
        window = outermost.window
        base = len(state.stack) - window

        callee_drops, caller_drops = mir.resumed_liveness.split_drops(state, outermost)
        check_fo_leave = (
            mir.fl_state is None and
            bool(state.pending) and
            not isinstance(outermost.resumed.term, Leave) and
            call.opinfo.pushes(call.oparg) in (0, 1)
        )

        b.heading('hir (way out)', here=False)
        b.block(label, cold=True)

        # Preload sliced viter end slots (idx uses LOC_SLOT_ADDR so we can write -2 back), and non-sliced viters
        # below `base` if `check_fo_leave` may need them.
        viter_loads = virt.preload_viter_slots(
            state.stack[:base],
            sliced_only=not check_fo_leave,
            skip_sliced_idx=True,
        )

        prog = assets.deopt_table.new_site()
        prog.set_ctx(prog.val(mir.tstate), prog.val(mir.caller_frame), prog.val(b.bytecode), mir.nlp)

        if miss_targets:
            virt.emit_miss_targets(prog, miss_targets)
        virt.emit_unlock_arrays(prog)

        virt_cache: dict[Value, int] = {}
        virt.emit_flush(prog, state, virt_cache)

        made: list[int] = []
        for depth, entry in enumerate(state.stack[:base]):
            slot = mir.nlp + depth
            if held.get(slot) != entry:
                v_form, mode, is_made = virt.emit_frame_form(prog, entry, virt_cache, track_made=True)
                virt.emit_store_viter_slot(prog, slot, entry, v_form, mode, viter_loads, sliced_use_ptr=True)
                if is_made:
                    made.append(v_form)

        prog.set_sp_ip(ip_off=call.offset)
        virt.emit_materialize_viter_slots(
            prog,
            state,
            viter_loads,
            limit=base,
            sliced_only=True,
            write_minus2=True,
        )

        if refill is not None:
            g_addr, b_addr, nm_addr, cell_addr = refill
            prog.set_sp_ip(depth=base)
            prog.refill_global(
                prog.const_addr(g_addr),
                prog.const_addr(b_addr),
                prog.const_addr(nm_addr),
                prog.const_addr(cell_addr),
            )

        res_tmp = prog.alloc_tmp()
        if not callee.done:
            self._emit_spliced_rerun_undone(
                prog,
                state,
                callee,
                outermost,
                base,
                window,
                virt_cache,
                callee_drops,
                res_tmp,
            )
        else:
            self._emit_spliced_push_done_chain(
                prog,
                callee,
                chain,
                outermost,
                base,
                virt_cache,
                callee_drops,
                res_tmp,
            )

        self._emit_spliced_resumed_tail(
            prog,
            state,
            base,
            made,
            caller_drops,
            viter_loads,
            virt_cache,
            res_tmp,
            check_fo_leave=check_fo_leave,
        )

        sid, svals = assets.deopt_table.finish_site(prog)
        res_mir = check.not_none(b.cold_call(
            sid, assets.address('hir_deopt_vm'), DEOPT_TABLE_PLACEHOLDER, svals, sparse_regs=True,
        ))
        shared_lbl = resuming.shared_exit_label(state, outermost, caller_drops, vm_fo_handled=True)
        b.store(res_mir, check.not_none(mir.resumed_home), ty=Ty.L)
        b.jmp(shared_lbl)
