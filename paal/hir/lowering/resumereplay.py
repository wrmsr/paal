"""
Inline MIR fallback replayer for undone spliced-callee calls and done-chain pushes (`UndoneOpReplayer`).

Used when `use_deopt_vm=False` to emit direct MIR replay of undone call/compare/contains/getter/store/binop
operations and pushed callee frame chains via `CalleeFramePusher`.
"""
import typing as ta

from ... import _rt
from ...mir import Ty
from ...mir.nodes import Const as MirConst
from ...mir.nodes import Value as MirValue
from ...utils import check
from ..ir.states import CalleeFrame
from ..ir.states import FrameState
from .assets import RuntimeAssets
from .frameaddr import FrameAddressing
from .mirstate import MirEmitter
from .resumeframes import NO_RESULT
from .resumeframes import CalleeFramePusher


##


_RESUMING_BINOPS: ta.Mapping[int, str] = frozendict({
    0: 'PyNumber_Add',
    5: 'PyNumber_Multiply',
    10: 'PyNumber_Subtract',
    11: 'PyNumber_TrueDivide',
    26: 'PyObject_GetItem',
})


class UndoneOpReplayer:
    """Emits direct MIR replays of undone operations and done-chain frame pushes for spliced callees."""

    def __init__(
            self,
            mir: MirEmitter,
            assets: RuntimeAssets,
            addr: FrameAddressing,
            pusher: CalleeFramePusher,
    ) -> None:
        super().__init__()

        self._mir = mir
        self._assets = assets
        self._addr = addr
        self._pusher = pusher

    def emit_note_resume(self, callee: CalleeFrame, outermost: CalleeFrame) -> None:
        if outermost.quiet:
            return
        mir = self._mir
        # (counted as a leave of this code is, at the call - until the engine has held the count against
        # the site's executions and kept the splice: docs/81; also credit the spliced callee's own site
        # so cold-branch / guard exits inside spliced bodies propagate despecialization cleanly, except
        # under synthetic `Forcing` test builds so forced leaves do not pollute shared callee states!)
        callee_sa = 0 if mir.is_forced else _rt.code_state_addr(callee.func.__code__)
        mir.b.call(
            self._assets.helper('hir_note_resume'),
            [
                (Ty.L, mir.tstate),
                (Ty.L, mir.caller_frame),
                (Ty.L, mir.b.copy(callee_sa) if callee_sa else MirConst(0)),
                (Ty.W, MirConst(callee.instr.offset if callee_sa else 0)),
            ],
            ty=None,
        )

    def _emit_replay_compare(
            self,
            state: FrameState,
            outermost: CalleeFrame,
            made_window: list[MirValue],
            made: list[MirValue],
            base: int,
            window: int,
    ) -> MirValue | None:
        mir = self._mir
        assets = self._assets
        addr = self._addr
        b = mir.b
        call = state.instr
        check.state(window == 2)
        cmp_res = check.not_none(b.call(
            assets.helper('PyObject_RichCompare'),
            [
                (Ty.L, b.sr_as_obj_borrow(made_window[0])),
                (Ty.L, b.sr_as_obj_borrow(made_window[1])),
                (Ty.W, MirConst(call.oparg >> 5)),
            ],
            ty=Ty.L,
        ))
        b.call(assets.helper('ll_close_slots'), [(Ty.L, addr.slot(mir.nlp + base)), (Ty.L, MirConst(window))], ty=None)
        addr.set_sp(base)
        if not (call.oparg & 16):
            return cmp_res

        ok_cmp, bad_cmp = mir.cont(cold=True), mir.cont(cold=True)
        b.jnz_nonnull(cmp_res, ok_cmp, bad_cmp)
        b.block(bad_cmp, cold=True)
        self._pusher.emit_resumed_exit(state, outermost, MirConst(0), made)
        b.block(ok_cmp, cold=True)
        truth = check.not_none(b.call(assets.helper('PyObject_IsTrue'), [(Ty.L, cmp_res)], ty=Ty.W))
        b.call(assets.helper('Py_DecRef'), [(Ty.L, cmp_res)], ty=None)
        good_t, err_t = mir.cont(cold=True), mir.cont(cold=True)
        b.jnz(b.cmp('csltw', truth, 0, ty=Ty.W), err_t, good_t)
        b.block(err_t, cold=True)
        self._pusher.emit_resumed_exit(state, outermost, MirConst(0), made)
        b.block(good_t, cold=True)
        true_lbl, false_lbl = mir.cont(cold=True), mir.cont(cold=True)
        b.jnz(truth, true_lbl, false_lbl)
        b.block(true_lbl, cold=True)
        self._pusher.emit_resumed_exit(state, outermost, b.copy(id(True)), made)
        b.block(false_lbl, cold=True)
        self._pusher.emit_resumed_exit(state, outermost, b.copy(id(False)), made)
        return None

    def _emit_replay_contains(
            self,
            state: FrameState,
            outermost: CalleeFrame,
            made_window: list[MirValue],
            made: list[MirValue],
            base: int,
            window: int,
    ) -> None:
        mir = self._mir
        assets = self._assets
        addr = self._addr
        b = mir.b
        call = state.instr
        check.state(window == 2)
        present = check.not_none(b.call(
            assets.helper('PySequence_Contains'),
            [
                (Ty.L, b.sr_as_obj_borrow(made_window[1])),
                (Ty.L, b.sr_as_obj_borrow(made_window[0])),
            ],
            ty=Ty.W,
        ))
        b.call(assets.helper('ll_close_slots'), [(Ty.L, addr.slot(mir.nlp + base)), (Ty.L, MirConst(window))], ty=None)
        addr.set_sp(base)
        good_c, err_c = mir.cont(cold=True), mir.cont(cold=True)
        b.jnz(b.cmp('csltw', present, 0, ty=Ty.W), err_c, good_c)
        b.block(err_c, cold=True)
        self._pusher.emit_resumed_exit(state, outermost, MirConst(0), made)
        b.block(good_c, cold=True)
        flag = b.cmp('cnew', present, 0, ty=Ty.W)
        if call.oparg & 1:
            flag = b.cmp('ceqw', flag, 0, ty=Ty.W)
        true_lbl, false_lbl = mir.cont(cold=True), mir.cont(cold=True)
        b.jnz(flag, true_lbl, false_lbl)
        b.block(true_lbl, cold=True)
        self._pusher.emit_resumed_exit(state, outermost, b.copy(id(True)), made)
        b.block(false_lbl, cold=True)
        self._pusher.emit_resumed_exit(state, outermost, b.copy(id(False)), made)

    def _emit_replay_getter(
            self,
            state: FrameState,
            outermost: CalleeFrame,
            made_window: list[MirValue],
            base: int,
            window: int,
    ) -> MirValue:
        mir = self._mir
        assets = self._assets
        addr = self._addr
        b = mir.b
        call = state.instr
        check.state(
            (call.opinfo.name == 'LOAD_ATTR' and window == 1) or
            (call.opinfo.name == 'LOAD_SUPER_ATTR' and window == 3),
        )
        entered_through = _rt.code_state_addr(outermost.func.__code__)
        if call.opinfo.name == 'LOAD_SUPER_ATTR':
            check.state(bool(entered_through))
            b.call(assets.helper('ll_close_slots'), [(Ty.L, addr.slot(mir.nlp + base)), (Ty.L, MirConst(2))], ty=None)
            me_sr = b.load(addr.slot(mir.nlp + base + 2), ty=Ty.L)
            b.store(b.sr_null(), addr.slot(mir.nlp + base + 2), ty=Ty.L)
            b.store(me_sr, addr.slot(mir.nlp + base), ty=Ty.L)

        if entered_through:
            return check.not_none(b.call(
                assets.helper('ll_call_getter'),
                [
                    (Ty.L, mir.tstate),
                    (Ty.L, mir.caller_frame),
                    (Ty.L, addr.slot(mir.nlp + base)),
                    (Ty.L, b.copy(id(outermost.func))),
                    (Ty.L, b.copy(entered_through)),
                ],
                ty=Ty.L,
            ))

        result = check.not_none(b.call(
            assets.helper('ll_getattr'),
            [
                (Ty.L, mir.tstate),
                (Ty.L, mir.caller_frame),
                (Ty.L, mir.obj(state.stack[base].value)),
                (Ty.W, MirConst(call.oparg)),
            ],
            ty=Ty.L,
        ))
        b.store(b.sr_null(), addr.slot(mir.nlp + base), ty=Ty.L)
        addr.set_sp(base)
        b.sr_close(made_window[0])
        return result

    def _emit_replay_store_or_binop(
            self,
            opname: str,
            oparg: int,
            made_window: list[MirValue],
            base: int,
            window: int,
    ) -> MirValue | None:
        mir = self._mir
        assets = self._assets
        addr = self._addr
        b = mir.b
        if opname == 'STORE_ATTR':
            check.state(window == 2)
            rc = check.not_none(b.call(
                assets.helper('PyObject_SetAttr'),
                [
                    (Ty.L, b.sr_as_obj_borrow(made_window[1])),
                    (Ty.L, b.copy(id(mir.names[oparg]))),
                    (Ty.L, b.sr_as_obj_borrow(made_window[0])),
                ],
                ty=Ty.W,
            ))
            b.call(
                assets.helper('ll_close_slots'),
                [(Ty.L, addr.slot(mir.nlp + base)), (Ty.L, MirConst(window))],
                ty=None,
            )
            addr.set_sp(base)
            return b.mul(b.cmp('ceqw', rc, 0, ty=Ty.L), b.copy(id(None)))

        if opname == 'STORE_SUBSCR':
            check.state(window == 3)
            rc = check.not_none(b.call(
                assets.helper('PyObject_SetItem'),
                [
                    (Ty.L, b.sr_as_obj_borrow(made_window[1])),
                    (Ty.L, b.sr_as_obj_borrow(made_window[2])),
                    (Ty.L, b.sr_as_obj_borrow(made_window[0])),
                ],
                ty=Ty.W,
            ))
            b.call(
                assets.helper('ll_close_slots'),
                [(Ty.L, addr.slot(mir.nlp + base)), (Ty.L, MirConst(window))],
                ty=None,
            )
            addr.set_sp(base)
            return b.mul(b.cmp('ceqw', rc, 0, ty=Ty.L), b.copy(id(None)))

        if opname == 'BINARY_OP' and (binop_sym := _RESUMING_BINOPS.get(oparg)) is not None:
            check.state(window == 2)
            result = check.not_none(b.call(
                assets.helper(binop_sym),
                [
                    (Ty.L, b.sr_as_obj_borrow(made_window[0])),
                    (Ty.L, b.sr_as_obj_borrow(made_window[1])),
                ],
                ty=Ty.L,
            ))
            b.call(
                assets.helper('ll_close_slots'),
                [(Ty.L, addr.slot(mir.nlp + base)), (Ty.L, MirConst(window))],
                ty=None,
            )
            addr.set_sp(base)
            return result

        return None

    def emit_replay_undone_call(
            self,
            state: FrameState,
            callee: CalleeFrame,
            outermost: CalleeFrame,
            made: list[MirValue],
            base: int,
            window: int,
    ) -> None:
        mir = self._mir
        assets = self._assets
        addr = self._addr
        b = mir.b
        call = state.instr
        tstate, frame = mir.tstate, mir.caller_frame
        made_window = [self._pusher.own_value(entry.value) for entry in state.stack[base:]]
        for at, ref in enumerate(made_window):
            b.store(ref, addr.slot(mir.nlp + base + at), ty=Ty.L)
        addr.set_sp(len(state.stack))
        self.emit_note_resume(callee, outermost)

        opname = call.opinfo.name
        result: MirValue
        if opname == 'CALL':
            result = check.not_none(b.call(
                assets.helper('rt_call_py'),
                [(Ty.L, tstate), (Ty.L, frame), (Ty.L, addr.slot(mir.nlp + base)), (Ty.W, MirConst(call.oparg))],
                ty=Ty.L,
            ))

        elif opname == 'CALL_KW':
            result = check.not_none(b.call(
                assets.helper('rt_call_kw_py'),
                [(Ty.L, tstate), (Ty.L, frame), (Ty.L, addr.slot(mir.nlp + base)), (Ty.W, MirConst(call.oparg))],
                ty=Ty.L,
            ))

        elif opname == 'CALL_FUNCTION_EX':
            result = check.not_none(b.call(
                assets.helper('rt_call_function_ex'),
                [(Ty.L, tstate), (Ty.L, frame), (Ty.L, addr.slot(mir.nlp + base))],
                ty=Ty.L,
            ))
            b.call(
                assets.helper('ll_close_slots'),
                [(Ty.L, addr.slot(mir.nlp + base)), (Ty.L, MirConst(window))],
                ty=None,
            )
            addr.set_sp(base)

        elif (sb_res := self._emit_replay_store_or_binop(opname, call.oparg, made_window, base, window)) is not None:
            result = sb_res

        elif opname == 'COMPARE_OP':
            cmp_out = self._emit_replay_compare(state, outermost, made_window, made, base, window)
            if cmp_out is None:
                return
            result = cmp_out

        elif opname == 'CONTAINS_OP':
            self._emit_replay_contains(state, outermost, made_window, made, base, window)
            return

        else:
            result = self._emit_replay_getter(state, outermost, made_window, base, window)

        self._pusher.emit_resumed_exit(state, outermost, result, made)

    def emit_push_done_chain(
            self,
            state: FrameState,
            callee: CalleeFrame,
            chain: list[CalleeFrame],
            outermost: CalleeFrame,
            base: int,
            made: list[MirValue],
    ) -> None:
        mir = self._mir
        b = mir.b
        self._addr.set_sp(base)
        self.emit_note_resume(callee, outermost)
        prev: MirValue = mir.caller_frame
        callee_temps: list[MirValue] = []
        for idx, cf in enumerate(chain):
            off = cf.instr.resume_offset if idx == len(chain) - 1 else cf.instr.offset
            pushed, _ = self._pusher.push_callee_frame(prev, cf, off, temps_out=callee_temps)
            ok, fail = mir.cont(cold=True), mir.cont(cold=True)
            b.jnz_nonnull(pushed, ok, fail)
            b.block(fail, cold=True)
            if idx == 0:
                self._pusher.emit_resumed_exit(state, outermost, MirConst(0), made, callee_temps)
            else:
                unwound = self._pusher.finish_pushed(state, prev, chain[:idx], MirConst(0))
                self._pusher.emit_resumed_exit(state, outermost, unwound, made, callee_temps, dropped=True)

            b.block(ok, cold=True)
            prev = pushed

        finished = self._pusher.finish_pushed(state, prev, chain, MirConst(NO_RESULT), leaf_start=True)
        self._pusher.emit_resumed_exit(state, outermost, finished, made, callee_temps, dropped=True)
