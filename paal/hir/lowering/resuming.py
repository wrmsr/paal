"""
Spliced-callee frame materialization, resuming, in-body call-outs, in-body releases, and in-body ForIter (docs/79).

Composes `CalleeFramePusher` (`resumeframes.py`) and `UndoneOpReplayer` (`resumereplay.py`) so `CalleeResumer`
focuses on in-body call-out lifecycle, periodic checks, releases, and spliced-callee loop steps.
"""
import typing as ta

from ...bytecode.codeattrs import code_nlocalsplus
from ...bytecode.decoding import DecodedInstr
from ...cpy.layout import object_layout
from ...mir import Ty
from ...mir.nodes import CC_DEFAULT
from ...mir.nodes import CC_PRESERVE_ALL
from ...mir.nodes import Const as MirConst
from ...mir.nodes import Value as MirValue
from ...utils import check
from ...utils import dataclasses as dc
from ..ir.graphs import ForIter
from ..ir.ops import Call
from ..ir.ops import CallGetter
from ..ir.ops import Op
from ..ir.ops import Release
from ..ir.optraits import VIRTUAL_STATIC_VALUE_OPS
from ..ir.optraits import is_virtual_value
from ..ir.reps import Rep
from ..ir.states import CalleeFrame
from ..ir.states import FrameState
from ..ir.states import StackEntry
from ..ir.values import Value
from .arraylocks import ArrayLocks
from .assets import RuntimeAssets
from .depstracker import DepsTracker
from .entrymeta import FOR_ITER_STUB
from .excpads import ExceptionPads
from .frameaddr import FrameAddressing
from .framesync import FrameSync
from .guardsink import GuardDeoptSink
from .loops import Step
from .loops import for_iter
from .materializer import ValueMaterializer
from .mirstate import MirEmitter
from .releases import emit_close_if_nofin
from .releases import release_val_type
from .resumeframes import NO_RESULT
from .resumeframes import CalleeFramePusher
from .resumereplay import UndoneOpReplayer


##


_OBJ = object_layout()


@dc.dataclass(slots=True)
class ActiveCallee:
    """A lazily materialized spliced callee frame chain active across a single call-out instruction."""

    state: FrameState = dc.field() | dc.field_options(repr_fn='short')
    # outermost (depth 1) to innermost
    chain: list[CalleeFrame] = dc.field() | dc.field_options(repr_fn='short')
    ck_frame: MirValue
    ck_lp: MirValue
    ck_nlp: int
    # boxed machine numbers placed in caller's stack below base
    made: list[MirValue] = dc.field() | dc.field_options(repr_fn='short')
    callee_temps: list[MirValue] = (
        dc.field(default_factory=list) | dc.field_options(repr_fn='short')
    )  # temps kept alive for borrowed callee frame slots
    virt_ctors: tuple[MirValue | None, ...] = (
        dc.field(default=()) | dc.field_options(repr_fn='short')
    )  # materialized virtual ctor_inst refs (stolen by finish_pushed, closed on normal return)
    has_virt: bool = False    # any frame in chain materialized a pooled VirtualEmptyDict / VirtualTuple
    pops: int = 0             # lent inputs left on ck_frame to close & pop on cold finish
    raised_label: str | None = None


class CalleeResumer:
    """Lowering helpers for spliced-callee frame chains, call-outs, releases, loops, and resuming exits."""

    def __init__(
            self,
            mir: MirEmitter,
            assets: RuntimeAssets,
            addr: FrameAddressing,
            deps: DepsTracker,
            locks: ArrayLocks,
            mat: ValueMaterializer,
            frames: FrameSync,
            exc: ExceptionPads,
    ) -> None:
        super().__init__()

        self._mir = mir
        self._assets = assets
        self._addr = addr
        self._deps = deps
        self._locks = locks
        self._mat = mat
        self._frames = frames
        self._pusher = CalleeFramePusher(mir, assets, mat, frames, exc)
        self._replayer = UndoneOpReplayer(mir, assets, addr, self._pusher)

    def shared_exit_label(
            self,
            state: FrameState,
            outermost: CalleeFrame,
            caller_drops: tuple[Value, ...],
            *,
            vm_fo_handled: bool = False,
    ) -> str:
        return self._pusher.shared_exit_label(
            state,
            outermost,
            caller_drops,
            vm_fo_handled=vm_fo_handled,
        )

    def emit_shared_exits(self) -> None:
        """Emit deduplicated cold resumed-exit tails shared across all exits of each outermost spliced call site."""

        self._pusher.emit_shared_exits()

    def begin_call_out(
            self,
            state: FrameState,
            *,
            take: int = 0,
            pop: int = 0,
            aside: bool = False,
            saved_exc: MirValue | None = None,
    ) -> None:
        mir = self._mir
        addr = self._addr
        mat = self._mat
        frames = self._frames
        pusher = self._pusher
        b = mir.b
        chain = check.not_none(state.callee).chain()
        outermost = chain[0]
        base = len(state.stack) - outermost.window
        mat.begin_virt_cache()
        try:
            objects = frames.flush(state)
            made: list[MirValue] = []
            for depth, entry in enumerate(state.stack[:base]):
                if frames.held.get(mir.nlp + depth) != entry:
                    form = mat.frame_form(entry, objects)
                    b.store(form, addr.slot(mir.nlp + depth), ty=Ty.L)
                    if (
                        entry.dup or
                        (
                            entry.local is None and
                            (
                                entry.value.rep in (Rep.INT, Rep.FLOAT) or
                                type(entry.value) in VIRTUAL_STATIC_VALUE_OPS
                            )
                        )
                    ):
                        made.append(form)

            if not aside:
                frames.forget_from(base)
            addr.set_sp(base)
            mat.materialize_viter_slots(state, limit=base, sliced_only=True)
            b.set_instr_ptr(state.instr.offset)
            prev: MirValue = mir.caller_frame
            callee_temps: list[MirValue] = []
            virt_ctors: list[MirValue | None] = []
            chain_has_virt = False
            in_cold = aside or bool(b.cur_block and b.cur_block.cold)
            for idx, cf in enumerate(chain):
                cf_take = take if idx == len(chain) - 1 else 0
                cf_pop = pop if idx == len(chain) - 1 else 0
                pushed, frame_has_virt = pusher.push_callee_frame(
                    prev,
                    cf,
                    cf.instr.offset,
                    take=cf_take,
                    pop=cf_pop,
                    temps_out=callee_temps,
                )
                if frame_has_virt:
                    chain_has_virt = True
                ok, fail = mir.cont(cold=in_cold), mir.cont(cold=True)
                b.jnz_nonnull(pushed, ok, fail)
                b.block(fail, cold=True)
                if saved_exc is not None:
                    b.sr_xclose(b.sr_steal(saved_exc))

                if idx == 0:
                    pusher.emit_resumed_exit(state, outermost, MirConst(0), made, callee_temps)
                else:
                    unwound = pusher.finish_pushed(
                        state,
                        prev,
                        chain[:idx],
                        MirConst(0),
                        virt_ctors=virt_ctors,
                    )
                    pusher.emit_resumed_exit(state, outermost, unwound, made, callee_temps, dropped=True)

                b.block(ok, cold=in_cold)
                if cf.ctor_inst is not None and is_virtual_value(cf.ctor_inst):
                    virt_ctors.append(mat.materialize_virtual(cf.ctor_inst))
                else:
                    virt_ctors.append(None)
                prev = pushed
        finally:
            mat.end_virt_cache()

        ck_lp = b.add(prev, _OBJ.frame_localsplus_offset)
        ck_nlp = code_nlocalsplus(chain[-1].func.__code__)
        mir.active_callee = ActiveCallee(
            state=state,
            chain=chain,
            ck_frame=prev,
            ck_lp=ck_lp,
            ck_nlp=ck_nlp,
            made=made,
            callee_temps=callee_temps,
            virt_ctors=tuple(virt_ctors),
            has_virt=chain_has_virt,
        )

    def end_call_out(self, op: Op, out: MirValue | None) -> None:
        mir = self._mir
        pusher = self._pusher
        ac = check.not_none(mir.active_callee)
        mir.active_callee = None
        b = mir.b
        state = ac.state
        chain = ac.chain
        outermost = chain[0]
        check_breaker = 1 if isinstance(op, (Call, CallGetter)) else 0
        flags = check_breaker | (0 if mir.graph.observed else 2) | (4 if ac.has_virt else 0)
        cont = mir.cont()
        cold = mir.cont(cold=True)
        if mir.sides == mir.force_side:
            b.jmp(cold)
        else:
            left = check.not_none(b.call(
                self._assets.helper('hir_leave_callee'),
                [
                    (Ty.L, mir.tstate),
                    (Ty.L, mir.caller_frame),
                    (Ty.L, ac.ck_frame),
                    (Ty.L, mir.entry_breaker),
                    (Ty.W, MirConst(flags)),
                ],
                ty=Ty.W,
            ))
            b.jnz(left, cold, cont)

        mir.sides += 1

        finished = mir.cont(cold=True)
        b.block(cold, cold=True)
        res_arg: MirValue
        if op.rep is None:
            res_arg = MirConst(NO_RESULT)

        elif op.rep is Rep.BOOL:
            res_arg = b.sr_as_obj_steal(mir.bool_ref(check.not_none(out)))

        else:
            res_arg = b.sr_as_obj_steal(check.not_none(out))

        res_cold = pusher.finish_pushed(
            state,
            ac.ck_frame,
            chain,
            res_arg,
            pops=ac.pops,
            flags=check_breaker,
            virt_ctors=ac.virt_ctors,
        )
        b.store(res_cold, check.not_none(mir.resumed_home), ty=Ty.L)
        b.jmp(finished)

        if ac.raised_label is not None:
            b.block(ac.raised_label, cold=True)
            res_exc = pusher.finish_pushed(state, ac.ck_frame, chain, MirConst(0), virt_ctors=ac.virt_ctors)
            b.store(res_exc, check.not_none(mir.resumed_home), ty=Ty.L)
            b.jmp(finished)

        b.block(finished, cold=True)
        final_res = b.load(check.not_none(mir.resumed_home), ty=Ty.L)
        pusher.emit_resumed_exit(state, outermost, final_res, ac.made, ac.callee_temps, dropped=True)

        b.block(cont)
        for form in ac.made:
            b.sr_close(form)
        for tmp in ac.callee_temps:
            b.sr_close(tmp)
        for vc in ac.virt_ctors:
            if vc is not None:
                b.sr_close(vc)

    def emit_pure_callee_raised(self, instr: DecodedInstr, state: FrameState) -> None:
        mir = self._mir
        assets = self._assets
        pusher = self._pusher
        b = mir.b
        self._locks.emit_unlock_all_array_locks()
        exc = check.not_none(b.call(assets.helper('PyErr_GetRaisedException'), [], ty=Ty.L))
        self.begin_call_out(state, aside=True, saved_exc=exc)
        ac = check.not_none(mir.active_callee)
        mir.active_callee = None
        outermost = ac.chain[0]
        b.call(assets.helper('PyErr_SetRaisedException'), [(Ty.L, exc)], ty=None)
        res_exc = pusher.finish_pushed(state, ac.ck_frame, ac.chain, MirConst(0), virt_ctors=ac.virt_ctors)
        pusher.emit_resumed_exit(state, outermost, res_exc, ac.made, ac.callee_temps, dropped=True)

    def callee_periodic(
            self,
            instr: DecodedInstr,
            state: FrameState,
            cont: str,
            *,
            deopt_on_pending: bool = False,
    ) -> None:
        mir = self._mir
        assets = self._assets
        pusher = self._pusher
        b = mir.b
        self.begin_call_out(state, aside=True)
        ac = check.not_none(mir.active_callee)
        mir.active_callee = None
        outermost = ac.chain[0]
        periodic_sym = 'll_check_periodic_no_python' if deopt_on_pending else 'll_check_periodic'
        pm_sym = f'pm_all_{periodic_sym}'
        use_pm = assets.can_resolve_helper(pm_sym)
        went = check.not_none(b.call(
            assets.helper(pm_sym if use_pm else periodic_sym),
            [(Ty.L, mir.tstate), (Ty.L, ac.ck_frame)],
            ty=Ty.L,
            cc=CC_PRESERVE_ALL if use_pm else CC_DEFAULT,
        ))
        checked, raised_lbl, hand_over, go_on = (
            mir.cont(cold=True), mir.cont(cold=True), mir.cont(cold=True), mir.cont(cold=True))
        b.jnz_nonnull(went, checked, raised_lbl)
        b.block(raised_lbl, cold=True)
        self._locks.emit_unlock_all_array_locks()
        res_exc = pusher.finish_pushed(state, ac.ck_frame, ac.chain, MirConst(0), virt_ctors=ac.virt_ctors)
        pusher.emit_resumed_exit(state, outermost, res_exc, ac.made, ac.callee_temps, dropped=True)
        b.block(checked, cold=True)
        b.jnz(b.cmp('ceql', went, 2, ty=Ty.W), hand_over, go_on)
        b.block(go_on, cold=True)
        back_lbl = mir.cont(cold=True)
        if mir.sides == mir.force_side:
            b.jmp(hand_over)
        else:
            left = check.not_none(b.call(
                assets.helper('hir_leave_callee'),
                [
                    (Ty.L, mir.tstate),
                    (Ty.L, mir.caller_frame),
                    (Ty.L, ac.ck_frame),
                    (Ty.L, mir.entry_breaker),
                    (Ty.W, MirConst((0 if mir.graph.observed else 2) | (4 if ac.has_virt else 0))),
                ],
                ty=Ty.W,
            ))
            b.jnz(left, hand_over, back_lbl)

        mir.sides += 1
        b.block(back_lbl, cold=True)
        self._deps.emit_deps_cold_check(hand_over)
        for form in ac.made:
            b.sr_close(form)
        for tmp in ac.callee_temps:
            b.sr_close(tmp)
        for vc in ac.virt_ctors:
            if vc is not None:
                b.sr_close(vc)
        b.jmp(cont)
        b.block(hand_over, cold=True)
        self._locks.emit_unlock_all_array_locks()
        res_cold = pusher.finish_pushed(
            state,
            ac.ck_frame,
            ac.chain,
            MirConst(NO_RESULT),
            leaf_offset=instr.resume_offset,
            virt_ctors=ac.virt_ctors,
        )
        pusher.emit_resumed_exit(state, outermost, res_cold, ac.made, ac.callee_temps, dropped=True)

    def emit_resuming(
            self,
            label: str,
            state: FrameState,
            held: ta.Mapping[int, StackEntry],
            refill: tuple[int, int, int, int] | None,
    ) -> None:
        mir = self._mir
        addr = self._addr
        mat = self._mat
        b = mir.b
        callee = check.not_none(state.callee)
        chain = callee.chain()
        outermost = chain[0]
        call = state.instr
        window = outermost.window
        base = len(state.stack) - window

        b.heading('hir (way out)', here=False)
        b.block(label, cold=True)
        self._locks.emit_unlock_all_array_locks()
        mat.begin_virt_cache()
        try:
            objects = self._frames.flush(state)
            made: list[MirValue] = []  # the objects made of the stack's machine numbers, for as long as the callee runs
            for depth, entry in enumerate(state.stack[:base]):
                if held.get(mir.nlp + depth) != entry:
                    form = mat.frame_form(entry, objects)
                    b.store(form, addr.slot(mir.nlp + depth), ty=Ty.L)
                    if (
                        entry.dup or
                        (
                            entry.local is None and
                            (
                                entry.value.rep in (Rep.INT, Rep.FLOAT) or
                                type(entry.value) in VIRTUAL_STATIC_VALUE_OPS
                            )
                        )
                    ):
                        made.append(form)

            b.set_instr_ptr(call.offset)
            mat.materialize_viter_slots(state, limit=base, sliced_only=True)
            if refill is not None:
                globals_addr, builtins_addr, name_addr, cell = refill
                addr.set_sp(base)
                b.call(
                    self._assets.helper('rt_global_watch_refill_in'),
                    [
                        (Ty.L, b.copy(globals_addr)),
                        (Ty.L, b.copy(builtins_addr)),
                        (Ty.L, MirConst(name_addr)),
                        (Ty.L, MirConst(cell)),
                    ],
                    ty=None,
                )

            if not callee.done:
                self._replayer.emit_replay_undone_call(state, callee, outermost, made, base, window)
                return

            self._replayer.emit_push_done_chain(state, callee, chain, outermost, base, made)
        finally:
            mat.end_virt_cache()

    def release_in_body(self, op: Release, *, leave: bool) -> None:
        mir = self._mir
        assets = self._assets
        pusher = self._pusher
        b = mir.b
        state = check.not_none(op.state)
        ref = mir.val(op.args[0])
        slow = mir.cont(cold=True)
        cont = mir.cont()
        if leave or mir.sides == mir.force_side:
            b.jmp(slow)
        else:
            emit_close_if_nofin(mir, assets, ref, slow, cont, val_type=release_val_type(op.args[0]))

        mir.sides += 1

        b.block(slow, cold=True)
        self.begin_call_out(state, aside=True)
        ac = check.not_none(mir.active_callee)
        mir.active_callee = None
        outermost = ac.chain[0]
        b.sr_xclose(ref)
        if leave or op.quiet:
            for other in op.args[1:]:
                b.sr_xclose(mir.val(other))
            res_cold = pusher.finish_pushed(
                state,
                ac.ck_frame,
                ac.chain,
                MirConst(NO_RESULT),
                virt_ctors=ac.virt_ctors,
            )
            pusher.emit_resumed_exit(state, outermost, res_cold, ac.made, ac.callee_temps, dropped=True)
            b.block(cont)
            return

        left_lbl, back_lbl = mir.cont(cold=True), mir.cont(cold=True)
        went = check.not_none(b.call(
            assets.helper('hir_leave_callee'),
            [
                (Ty.L, mir.tstate),
                (Ty.L, mir.caller_frame),
                (Ty.L, ac.ck_frame),
                (Ty.L, mir.entry_breaker),
                (Ty.W, MirConst((0 if mir.graph.observed else 2) | (4 if ac.has_virt else 0))),
            ],
            ty=Ty.W,
        ))
        b.jnz(went, left_lbl, back_lbl)

        b.block(left_lbl, cold=True)
        for other in op.args[1:]:
            b.sr_xclose(mir.val(other))
        res_cold = pusher.finish_pushed(
            state,
            ac.ck_frame,
            ac.chain,
            MirConst(NO_RESULT),
            virt_ctors=ac.virt_ctors,
        )
        pusher.emit_resumed_exit(state, outermost, res_cold, ac.made, ac.callee_temps, dropped=True)
        b.block(back_lbl, cold=True)
        self._deps.emit_deps_cold_check(left_lbl)
        for form in ac.made:
            b.sr_close(form)
        for tmp in ac.callee_temps:
            b.sr_close(tmp)
        for vc in ac.virt_ctors:
            if vc is not None:
                b.sr_close(vc)
        b.jmp(cont)
        b.block(cont)

    def _emit_for_iter_callee_branch_exit(
            self,
            state: FrameState,
            ac: ActiveCallee,
            *,
            finish_result: MirValue,
            leaf_offset: int,
            target_lbl: str,
    ) -> None:
        mir = self._mir
        pusher = self._pusher
        b = mir.b
        outermost = ac.chain[0]
        cold_lbl, back_lbl = mir.cont(cold=True), mir.cont()

        if mir.sides == mir.force_side:
            b.jmp(cold_lbl)
        else:
            went = check.not_none(b.call(
                self._assets.helper('hir_leave_callee'),
                [
                    (Ty.L, mir.tstate),
                    (Ty.L, mir.caller_frame),
                    (Ty.L, ac.ck_frame),
                    (Ty.L, mir.entry_breaker),
                    (Ty.W, MirConst((0 if mir.graph.observed else 2) | (4 if ac.has_virt else 0))),
                ],
                ty=Ty.W,
            ))
            b.jnz(went, cold_lbl, back_lbl)

        mir.sides += 1
        b.block(cold_lbl, cold=True)
        res = pusher.finish_pushed(
            state,
            ac.ck_frame,
            ac.chain,
            finish_result,
            leaf_offset=leaf_offset,
            virt_ctors=ac.virt_ctors,
        )
        pusher.emit_resumed_exit(state, outermost, res, ac.made, ac.callee_temps, dropped=True)

        b.block(back_lbl)
        self._deps.emit_deps_cold_check(cold_lbl)
        for form in ac.made:
            b.sr_close(form)
        for tmp in ac.callee_temps:
            b.sr_close(tmp)
        for vc in ac.virt_ctors:
            if vc is not None:
                b.sr_close(vc)
        b.jmp(target_lbl)

    def for_iter_callee(self, term: ForIter, guards: GuardDeoptSink | None = None) -> None:
        mir = self._mir
        assets = self._assets
        pusher = self._pusher
        b = mir.b
        state = term.state
        callee = check.not_none(state.callee)
        iter_val = mir.val(callee.stack[-2].value)
        iter_home = check.not_none(mir.iter_home)
        iter_idx_home = check.not_none(mir.iter_idx_home)
        exhausted, body = mir.label(term.exhausted), mir.label(term.body)

        def callee_generic(iter_ref: MirValue) -> None:
            if self._locks.has_raw_locks and guards is not None:
                b.jmp(guards.leave(state))
                return
            self.begin_call_out(state, aside=True)
            ac = check.not_none(mir.active_callee)
            mir.active_callee = None
            outermost = ac.chain[0]
            b.store(b.sr_null(), iter_idx_home, ty=Ty.L)
            helper = FOR_ITER_STUB if term.kind == 'generator' and assets.has_helper(FOR_ITER_STUB) else 'll_for_iter'
            next_o = check.not_none(b.call(
                assets.helper(helper),
                [(Ty.L, mir.tstate), (Ty.L, ac.ck_frame), (Ty.L, iter_ref), (Ty.L, iter_idx_home)],
                ty=Ty.L,
            ))
            got, no_next = mir.cont(), mir.cont()
            b.jnz_nonnull(next_o, got, no_next)

            b.block(got)
            b.store(b.sr_steal(next_o), iter_home, ty=Ty.L)
            self._emit_for_iter_callee_branch_exit(
                state,
                ac,
                finish_result=next_o,
                leaf_offset=term.body_at.resume_offset,
                target_lbl=body,
            )

            b.block(no_next)
            err = check.not_none(b.call(assets.helper('ll_err_occurred'), [(Ty.L, mir.tstate)], ty=Ty.L))
            raised_lbl, gone = mir.cont(cold=True), mir.cont()
            b.jnz_nonnull(err, raised_lbl, gone)
            b.block(raised_lbl, cold=True)
            res_exc = pusher.finish_pushed(state, ac.ck_frame, ac.chain, MirConst(0), virt_ctors=ac.virt_ctors)
            pusher.emit_resumed_exit(state, outermost, res_exc, ac.made, ac.callee_temps, dropped=True)

            b.block(gone)
            self._emit_for_iter_callee_branch_exit(
                state,
                ac,
                finish_result=MirConst(NO_RESULT),
                leaf_offset=term.exhausted_at.resume_offset,
                target_lbl=exhausted,
            )

        for_iter(
            mir,
            assets,
            self._addr,
            self._deps,
            self._locks,
            self._mat,
            guards,
            Step(
                instr=term.instr,
                depth=term.instr.stack_depth,
                exhausted=exhausted,
                body=body,
                exhausted_at=term.exhausted_at,
                body_at=term.body_at,
                kind=term.kind,
                raised=mir.oom(),
                flush=None,
                iter_ref=iter_val,
                idx_slot=iter_idx_home,
                next_slot=iter_home,
                callee_generic=callee_generic,
            ),
        )
