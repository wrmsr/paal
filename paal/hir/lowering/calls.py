"""
Python call dispatch lowering rules (`Call`, `CallGetter`, `CallKnown`, `CallBound`, `CallEx`, `ResolveMethod`,
`CheckBreaker`).

Companion modules:
- `typechecks.py`: `TypeOf`, `IsInstance*`, `IsSubclass*`, `WeakrefGet`, `WeakrefNew`
- `callframeless.py`: shared call-window helpers & frameless/unboxed direct-call prefix dispatch
- `callc.py`: `CallC`, `CallLruCache`, `CallBuiltin`, `CallRecord`, `CallMapCtor`
"""
import typing as ta

from ... import _rt
from ...cpy.layout import object_layout
from ...mir.nodes import Const as MirConst
from ...mir.nodes import ScalarConst
from ...mir.nodes import Ty
from ...mir.nodes import Value as MirValue
from ...utils import check
from ..ir.ops import UNBOXED_RET_FLOAT
from ..ir.ops import UNBOXED_RET_INT
from ..ir.ops import UNBOXED_RET_MULTI
from ..ir.ops import UNBOXED_RET_OBJ
from ..ir.ops import Call
from ..ir.ops import CallBound
from ..ir.ops import CallEx
from ..ir.ops import CallGetter
from ..ir.ops import CallKnown
from ..ir.ops import CheckBreaker
from ..ir.ops import ResolveMethod
from ..ir.ops import unpack_unboxed_sig_full
from ..ir.reps import Rep
from ..ir.states import FrameState
from .assets import RuntimeAssets
from .callframeless import CallDispatchHelper
from .callframeless import ensure_partial_setup as _ensure_partial_setup  # noqa: F401
from .callouts import CallOutCoordinator
from .deoptemit import DeoptEmitter
from .depstracker import DepsTracker
from .entries import CALL_BOUND
from .entries import CALL_FOUND
from .entries import CALL_KNOWN
from .entries import CALL_VEC
from .excpads import ExceptionPads
from .frameaddr import FrameAddressing
from .framelessplan import FRAMELESS_BOOL_NOT_RESULT
from .framelessplan import FRAMELESS_BOOL_RESULT
from .framelessplan import FRAMELESS_DISCARD_RESULT
from .framelessplan import FRAMELESS_LEN_RESULT
from .framelessplan import FRAMELESS_MAX_ARGS
from .framelessplan import FRAMELESS_POST_POP_SHIFT
from .framelessplan import FRAMELESS_RESUME
from .framelessplan import FRAMELESS_SOFT_DEOPT
from .framesync import FrameSync
from .guardsink import GuardDeoptSink
from .mirstate import MirEmitter
from .rules import lowers


if ta.TYPE_CHECKING:
    from .mirlowering import Lowerer


##


_OBJ = object_layout()
_LONG = _rt.get_long_layout()


class CallLowering:
    """Capability-injected lowering collaborator for Python call dispatch ops."""

    def __init__(
            self,
            mir: MirEmitter,
            assets: RuntimeAssets,
            addr: FrameAddressing,
            deps: DepsTracker,
            frames: FrameSync,
            guards: GuardDeoptSink,
            exc: ExceptionPads,
            callouts: CallOutCoordinator,
            dispatch: CallDispatchHelper,
            deopt_emit: DeoptEmitter,
    ) -> None:
        super().__init__()

        self._mir = mir
        self._assets = assets
        self._addr = addr
        self._deps = deps
        self._frames = frames
        self._guards = guards
        self._exc = exc
        self._callouts = callouts
        self._dispatch = dispatch
        self._deopt_emit = deopt_emit

    #
    # General & getter Python calls

    def _emit_call_getter_frameless(self, op: CallGetter, state: FrameState, n_in: int) -> MirValue | None:
        mir = self._mir
        assets = self._assets
        callouts = self._callouts
        dispatch = self._dispatch
        b = mir.b
        fl = callouts.frameless
        func_val = b.copy(op.func_addr)
        steals_inputs = state.callee is None
        needs_post = op.result_kind in ('discard', 'bool', 'bool_not', 'len')
        raw_done = mir.cont()
        post_done = mir.cont() if needs_post else raw_done

        fallback = dispatch.emit_frameless_prefix(
            op,
            state,
            n_in,
            func_val,
            list(op.args),
            state_addr=op.state_addr,
            code_addr=op.code_addr,
            is_function=True,
            steals_inputs=steals_inputs,
            done=raw_done,
            post_done=post_done,
        )
        b.block(fallback, cold=True)
        if fl is not None:
            fl.emit_resume_exit(state, offset=op.instr.offset, is_leaf=True)
        else:
            made = callouts.call_out_side(op.instr, state, pop=n_in)
            for k, a in enumerate(op.args):
                b.store(mir.val(a), b.add(mir.scratch, 8 * k), ty=Ty.L)
            res = check.not_none(b.call(
                assets.helper('ll_call_dunder'),
                [
                    (Ty.L, mir.tstate),
                    (Ty.L, mir.frame),
                    (Ty.L, mir.scratch),
                    (Ty.W, MirConst(len(op.args))),
                    (Ty.L, b.copy(op.func_addr)),
                    (Ty.L, b.copy(op.state_addr)),
                    (Ty.L, b.copy(op.getattr_addr) if op.getattr_addr else MirConst(0)),
                ],
                ty=Ty.L,
            ))
            fb_ok, fb_err = mir.cont(cold=True), mir.cont(cold=True)
            b.jnz_nonnull(res, fb_ok, fb_err)
            b.block(fb_err, cold=True)
            if steals_inputs:
                dispatch.close_active_inputs(state, n_in)
            exc_lbl = self._exc.raised(op.instr, state, taken=n_in)
            b.jmp(exc_lbl)

            b.block(fb_ok, cold=True)
            post_out, meet_v, meet_ty = dispatch.post_process_getter(op, res, on_error=fb_err, cold=True)
            if steals_inputs:
                dispatch.close_active_inputs(state, n_in)
            callouts.end_call_out_side(op, post_out, made)
            if meet_v is not None and meet_ty is not None:
                b.store(meet_v, mir.meet_w if meet_ty is Ty.W else mir.meet, ty=meet_ty)
            b.jmp(post_done)

        if needs_post:
            b.block(raw_done)
            raw_res = b.load(mir.meet, ty=Ty.L)
            rk = op.result_kind
            fast_ok = mir.cont()
            cold_post = mir.cont(cold=True)
            if rk == 'discard':
                chk_close = mir.cont()
                b.jnz(b.cmp('ceql', raw_res, MirConst(id(None)), ty=Ty.W), fast_ok, chk_close)
                b.block(chk_close)
                need = check.not_none(b.call(
                    assets.helper('ll_close_sr_if_nofin'),
                    [(Ty.L, b.sr_steal(raw_res)), (Ty.L, mir.tstate), (Ty.L, mir.tid)],
                    ty=Ty.W,
                ))
                b.jnz(need, cold_post, fast_ok)
            elif rk in ('bool', 'bool_not'):
                is_true = mir.cont()
                chk_false = mir.cont()
                is_false = mir.cont()
                b.jnz(b.cmp('ceql', raw_res, MirConst(id(True)), ty=Ty.W), is_true, chk_false)
                b.block(is_true)
                b.store(MirConst(0 if rk == 'bool_not' else 1), mir.meet_w, ty=Ty.W)
                b.jmp(fast_ok)
                b.block(chk_false)
                b.jnz(b.cmp('ceql', raw_res, MirConst(id(False)), ty=Ty.W), is_false, cold_post)
                b.block(is_false)
                b.store(MirConst(1 if rk == 'bool_not' else 0), mir.meet_w, ty=Ty.W)
                b.jmp(fast_ok)
            else:
                chk_tag = mir.cont()
                chk_lim = mir.cont()
                tp = b.load(b.add(raw_res, _OBJ.ob_type_offset), ty=Ty.L)
                b.jnz(b.cmp('ceql', tp, MirConst(id(int)), ty=Ty.W), chk_tag, cold_post)
                b.block(chk_tag)
                tag = b.load(b.add(raw_res, _LONG['tag_offset']), ty=Ty.L)
                sign = b.and_(tag, ScalarConst(_LONG['sign_mask']), ty=Ty.L)
                b.jnz(b.cmp('cnel', sign, ScalarConst(2), ty=Ty.W), chk_lim, cold_post)
                b.block(chk_lim)
                three_digit_limit = (_LONG['both_compact_limit'] >> 1) * 3
                b.jnz(b.cmp('cultl', tag, ScalarConst(three_digit_limit), ty=Ty.W), fast_ok, cold_post)

            b.block(fast_ok)
            if steals_inputs:
                dispatch.close_active_inputs(state, n_in)
            b.jmp(post_done)

            b.block(cold_post, cold=True)
            if fl is not None:
                fl_next = fl.next_offset_of(op.instr.offset)
                if rk == 'discard':
                    fl_next |= FRAMELESS_DISCARD_RESULT
                elif rk == 'bool':
                    fl_next |= FRAMELESS_BOOL_RESULT
                elif rk == 'bool_not':
                    fl_next |= FRAMELESS_BOOL_NOT_RESULT
                else:
                    fl_next |= FRAMELESS_LEN_RESULT
                fl_next |= n_in << FRAMELESS_POST_POP_SHIFT
                fl.emit_resume_exit(
                    state,
                    offset=op.instr.offset,
                    next_offset=fl_next,
                    pending_drop=b.sr_steal(raw_res),
                    pop_stack=0,
                    is_leaf=True,
                    close_popped=True,
                )
            else:
                made_c = callouts.call_out_side(op.instr, state, pop=n_in)
                can_post_err = rk in ('bool', 'bool_not', 'len')
                cold_err = mir.cont(cold=True) if can_post_err else ''
                cold_ok = mir.cont(cold=True)
                post_out, c_meet_v, c_meet_ty = dispatch.post_process_getter(
                    op, raw_res, on_error=cold_err, cold=True,
                )
                b.jmp(cold_ok)

                if can_post_err:
                    b.block(cold_err, cold=True)
                    if steals_inputs:
                        dispatch.close_active_inputs(state, n_in)
                    b.jmp(self._exc.raised(op.instr, state, taken=n_in))

                b.block(cold_ok, cold=True)
                if steals_inputs:
                    dispatch.close_active_inputs(state, n_in)
                callouts.end_call_out_side(op, post_out, made_c)
                if c_meet_v is not None and c_meet_ty is not None:
                    b.store(c_meet_v, mir.meet_w if c_meet_ty is Ty.W else mir.meet, ty=c_meet_ty)
                b.jmp(post_done)

        b.block(post_done)
        self._frames.consumed(state, n_in)
        if op.rep is None:
            return None
        if op.rep is Rep.BOOL:
            return b.load(mir.meet_w, ty=Ty.W)
        return b.sr_steal(b.load(mir.meet, ty=Ty.L))

    def call_getter(self, op: CallGetter) -> MirValue | None:
        mir = self._mir
        assets = self._assets
        callouts = self._callouts
        dispatch = self._dispatch
        b = mir.b
        fl = callouts.frameless
        state = check.not_none(op.state)
        n_in = op.window

        can_try_fl = (
            mir.direct_entries and
            op.code_addr != 0 and
            not op.observed and
            1 <= len(op.args) <= FRAMELESS_MAX_ARGS and
            (fl is not None or state.callee is not None or not self._frames.has_held_from(len(state.stack) - n_in)) and
            (fl is not None or op.code_addr == id(mir.code) or _rt.state_frameless_status(op.state_addr) != -1)
        )
        if can_try_fl:
            return self._emit_call_getter_frameless(op, state, n_in)

        callouts.call_out(op.instr, state, pop=n_in)
        for k, a in enumerate(op.args):
            b.store(mir.val(a), b.add(mir.scratch, 8 * k), ty=Ty.L)
        res = check.not_none(b.call(
            assets.helper('ll_call_dunder'),
            [
                (Ty.L, mir.tstate),
                (Ty.L, mir.frame),
                (Ty.L, mir.scratch),
                (Ty.W, MirConst(len(op.args))),
                (Ty.L, b.copy(op.func_addr)),
                (Ty.L, b.copy(op.state_addr)),
                (Ty.L, b.copy(op.getattr_addr) if op.getattr_addr else MirConst(0)),
            ],
            ty=Ty.L,
        ))
        ok, err = mir.cont(), mir.cont(cold=True)
        b.jnz_nonnull(res, ok, err)
        b.block(err, cold=True)
        if state.callee is None:
            dispatch.close_active_inputs(state, n_in)
        exc_lbl = self._exc.raised(op.instr, state, taken=n_in)
        b.jmp(exc_lbl)

        b.block(ok)
        post_out, _, _ = dispatch.post_process_getter(op, res, on_error=err, cold=False)
        if state.callee is None:
            dispatch.close_active_inputs(state, n_in)
        self._frames.consumed(state, n_in)
        if op.observed and op.rep is Rep.REF and post_out is not None:
            self._frames.left(state.active_depth() - n_in, op, post_out)
        return post_out

    def _emit_call_dynamic_frameless(self, op: Call) -> MirValue:
        mir = self._mir
        dispatch = self._dispatch
        b = mir.b
        fl = check.not_none(self._callouts.frameless)
        state = check.not_none(op.state)
        n_in = op.window
        call_args = list(op.args[2:])
        nargs = len(call_args)

        fast_fn = check.not_none(b.call(
            self._assets.helper('ll_resolve_frameless_call'),
            [
                (Ty.L, mir.tstate),
                (Ty.L, mir.entry_breaker),
                (Ty.L, mir.obj(op.args[0])),
                (Ty.W, MirConst(nargs)),
                (Ty.L, mir.scratch),
                (Ty.L, b.add(mir.scratch, 8)),
            ],
            ty=Ty.L,
        ))
        has_fn, hard_fb, soft_fb, done = mir.cont(), mir.cont(cold=True), mir.cont(cold=True), mir.cont()
        check_soft = mir.cont(cold=True)
        b.jnz(b.cmp('cugtl', fast_fn, 1, ty=Ty.W), has_fn, check_soft)

        b.block(check_soft, cold=True)
        b.jnz(b.cmp('ceql', fast_fn, 1, ty=Ty.W), soft_fb, hard_fb)

        b.block(soft_fb, cold=True)
        fl.emit_resume_exit(state, offset=op.instr.offset, next_offset=FRAMELESS_SOFT_DEOPT, is_leaf=True)

        b.block(hard_fb, cold=True)
        fl.emit_resume_exit(state, offset=op.instr.offset, is_leaf=True)

        b.block(has_fn)
        func_val = b.load(mir.scratch, ty=Ty.L)
        self_val = b.load(b.add(mir.scratch, 8), ty=Ty.L)
        cargs_plain, boxed_temps = dispatch.prepare_frameless_call_args(func_val, call_args, 0)
        if nargs < FRAMELESS_MAX_ARGS:
            plain_lbl, meth_lbl, after_call = mir.cont(), mir.cont(), mir.cont()
            b.jnz_nonnull(self_val, meth_lbl, plain_lbl)
            b.block(plain_lbl)
            b.store(check.not_none(b.call(fast_fn, cargs_plain, ty=Ty.L)), mir.meet, ty=Ty.L)
            b.jmp(after_call)
            b.block(meth_lbl)
            cargs_meth = [cargs_plain[0], cargs_plain[1], cargs_plain[2], (Ty.L, self_val), *cargs_plain[3:]]
            b.store(check.not_none(b.call(fast_fn, cargs_meth, ty=Ty.L)), mir.meet, ty=Ty.L)
            b.jmp(after_call)
            b.block(after_call)
            res = b.load(mir.meet, ty=Ty.L)
        else:
            res = check.not_none(b.call(fast_fn, cargs_plain, ty=Ty.L))

        for t in boxed_temps:
            b.sr_close(t)

        fl_ok, fl_slow = mir.cont(), mir.cont(cold=True)
        b.jnz(b.cmp('cugtl', res, FRAMELESS_RESUME, ty=Ty.W), fl_ok, fl_slow)

        b.block(fl_ok)
        dispatch.close_active_inputs(state, n_in)
        b.store(res, mir.meet, ty=Ty.L)
        b.jmp(done)

        b.block(fl_slow, cold=True)
        dispatch.emit_frameless_resume_path(
            op,
            state,
            n_in,
            res,
            fallback=soft_fb,
            done=done,
            steals_inputs=True,
            unboxed_ret_int=False,
        )

        b.block(done)
        return dispatch.call_result(op, state, n_in, b.sr_steal(b.load(mir.meet, ty=Ty.L)), lent=False)

    def call(self, op: Call) -> MirValue | None:
        if self._callouts.frameless is not None:
            return self._emit_call_dynamic_frameless(op)

        mir = self._mir
        assets = self._assets
        dispatch = self._dispatch
        b = mir.b
        state, n_in, window = dispatch.call_window(op, taking=True)
        if op.vectorcall:
            res = dispatch.call_taking(op, 'll_call_vectorcall', window, (Ty.L, b.copy(op.vectorcall)))

        elif not op.kw and assets.has_helper(CALL_FOUND):
            res = dispatch.call_taking(op, CALL_FOUND, window, (Ty.L, mir.tid))

        else:
            res = dispatch.call_taking(op, 'rt_call_kw_py' if op.kw else 'rt_call_py', window)

        ok = mir.cont()
        b.jnz_nonnull(res, ok, self._exc.raised(op.instr, state, taken=n_in))
        b.block(ok)
        dispatch.check_pending_frame_obj(op, state, n_in, res, taken=True, cold=False)
        return dispatch.call_result(op, state, n_in, b.sr_steal(res), lent=False)

    #
    # Known Python function calls

    def _emit_call_known_unboxed_or_coro(
            self,
            op: CallKnown,
            state: FrameState,
            n_in: int,
            callee: MirValue,
    ) -> MirValue:
        mir = self._mir
        fl = self._callouts.frameless
        b = mir.b
        is_ub = not op.await_coro
        info = unpack_unboxed_sig_full(op.unboxed_sig) if is_ub else None
        ret_kind = info.ret_kind if info is not None else UNBOXED_RET_OBJ
        call_args = [op.args[1], *op.args[2:]] if op.has_self else list(op.args[2:])
        if is_ub and fl is None and self._frames.has_held_from(len(state.stack) - n_in):
            depth = len(state.stack) - n_in
            self._addr.set_sp(depth)
            self._frames.forget_from(depth)

        out_buf: MirValue | None = None
        if ret_kind == UNBOXED_RET_FLOAT:
            out_buf = b.alloc8(8)
        elif ret_kind == UNBOXED_RET_MULTI:
            out_buf = b.alloc8(8 * check.not_none(info).n_out)

        done = mir.cont()
        fallback = self._dispatch.emit_frameless_prefix(
            op,
            state,
            n_in,
            callee,
            call_args,
            state_addr=op.state_addr,
            code_addr=None if self._deps.is_watched(op) else op.code_addr,
            is_function=op.is_function,
            steals_inputs=True,
            done=done,
            await_coro=op.await_coro,
            unboxed_sig=op.unboxed_sig if is_ub else 0,
            unboxed_ret_kind=ret_kind,
            out_buf=out_buf,
        )
        b.block(fallback, cold=True)
        if fl is not None:
            fl.emit_resume_exit(state, offset=op.instr.offset, is_leaf=True)
        else:
            b.jmp(self._guards.leave(state))

        b.block(done)
        if ret_kind == UNBOXED_RET_FLOAT:
            return b.load(check.not_none(out_buf), ty=Ty.D)
        if ret_kind == UNBOXED_RET_MULTI:
            return check.not_none(out_buf)
        raw_out = b.load(mir.meet, ty=Ty.L)
        return raw_out if ret_kind == UNBOXED_RET_INT else b.sr_steal(raw_out)

    def _emit_call_known_frameless(
            self,
            op: CallKnown,
            state: FrameState,
            n_in: int,
            callee: MirValue,
    ) -> MirValue | None:
        mir = self._mir
        assets = self._assets
        callouts = self._callouts
        dispatch = self._dispatch
        b = mir.b
        call_args = [op.args[1], *op.args[2:]] if op.has_self else list(op.args[2:])
        ub_sig = dispatch.pick_unboxed_obj_sig(op.state_addr, op.code_addr == id(mir.code), call_args)
        done = mir.cont()
        fallback = dispatch.emit_frameless_prefix(
            op,
            state,
            n_in,
            callee,
            call_args,
            state_addr=op.state_addr,
            code_addr=None if self._deps.is_watched(op) else op.code_addr,
            is_function=op.is_function,
            steals_inputs=state.callee is None,
            done=done,
            unboxed_sig=ub_sig,
        )
        b.block(fallback, cold=True)

        if callouts.frameless is not None:
            callouts.frameless.emit_resume_exit(state, offset=op.instr.offset, is_leaf=True)
        else:
            made = callouts.call_out_side(op.instr, state, take=n_in)
            window = self._addr.stack_slot(state.active_depth() - n_in)

            if self._deps.is_watched(op):
                helper = CALL_KNOWN if assets.has_helper(CALL_KNOWN) else 'll_call_known'
                more_w: list[tuple[Ty, MirValue]] = [(Ty.L, b.copy(op.state_addr))]
                if helper == CALL_KNOWN:
                    more_w.append((Ty.L, mir.tid))
                res = dispatch.call_taking(op, helper, window, *more_w)
                ok = mir.cont(cold=True)
                b.jnz_nonnull(res, ok, self._exc.raised(op.instr, state, taken=n_in))
                b.block(ok, cold=True)
                dispatch.check_pending_frame_obj(op, state, n_in, res, taken=True, cold=True)
                callouts.end_call_out_side(op, b.sr_steal(res), made)
                b.store(res, mir.meet, ty=Ty.L)
                b.jmp(done)
            else:
                general = mir.cont(cold=True)
                fb_done = mir.cont(cold=True)
                if not op.is_function:
                    is_fn = mir.cont(cold=True)
                    b.jnz(
                        b.cmp('ceql', dispatch.load_ob_type(callee), _OBJ.function_type_addr, ty=Ty.W),
                        is_fn,
                        general,
                    )
                    b.block(is_fn, cold=True)

                code = b.load(b.add(callee, _OBJ.function_code_offset), ty=Ty.L)
                known = mir.cont(cold=True)
                b.jnz(b.cmp('ceql', code, op.code_addr, ty=Ty.W), known, general)
                for lbl, hname, pinned in (
                    (known, CALL_KNOWN if assets.has_helper(CALL_KNOWN) else 'll_call_known', True),
                    (general, 'rt_call_py', False),
                ):
                    b.block(lbl, cold=True)
                    more_f: list[tuple[Ty, MirValue]] = [(Ty.L, b.copy(op.state_addr))] if pinned else []
                    if hname == CALL_KNOWN:
                        more_f.append((Ty.L, mir.tid))
                    res = dispatch.call_taking(op, hname, window, *more_f)
                    ok = mir.cont(cold=True)
                    b.jnz_nonnull(res, ok, self._exc.raised(op.instr, state, taken=n_in))
                    b.block(ok, cold=True)
                    b.store(res, mir.meet, ty=Ty.L)
                    b.jmp(fb_done)

                b.block(fb_done, cold=True)
                res_fb = b.load(mir.meet, ty=Ty.L)
                dispatch.check_pending_frame_obj(op, state, n_in, res_fb, taken=True, cold=True)
                callouts.end_call_out_side(op, b.sr_steal(res_fb), made)
                b.jmp(done)

        b.block(done)
        return dispatch.call_result(op, state, n_in, b.sr_steal(b.load(mir.meet, ty=Ty.L)), lent=False)

    def call_known(self, op: CallKnown) -> MirValue | None:
        mir = self._mir
        assets = self._assets
        dispatch = self._dispatch
        fl = self._callouts.frameless
        b = mir.b
        callee = mir.obj(op.args[0])
        state = check.not_none(op.state)
        n_in = op.window
        total_args = op.instr.oparg + (1 if op.has_self else 0)

        if op.await_coro or (op.unboxed_sig and op.rep in (Rep.INT, Rep.FLOAT)):
            return self._emit_call_known_unboxed_or_coro(op, state, n_in, callee)

        can_try_fl = (
            mir.direct_entries and
            op.exact and
            not op.is_generator and
            op.self_known and
            not op.observed and
            0 <= total_args <= FRAMELESS_MAX_ARGS and
            (fl is not None or state.callee is not None or not self._frames.has_held_from(len(state.stack) - n_in)) and
            (fl is not None or op.code_addr == id(mir.code) or _rt.state_frameless_status(op.state_addr) != -1)
        )
        if can_try_fl:
            return self._emit_call_known_frameless(op, state, n_in, callee)

        state, n_in, window = dispatch.call_window(op, taking=True)
        watched = self._deps.is_watched(op)
        if watched and (not op.exact or op.self_known):
            if op.exact:
                if not op.is_generator and assets.has_helper(CALL_KNOWN):
                    res = dispatch.call_taking(op, CALL_KNOWN, window, (Ty.L, b.copy(op.state_addr)), (Ty.L, mir.tid))
                else:
                    res = dispatch.call_taking(op, 'll_call_known', window, (Ty.L, b.copy(op.state_addr)))
            else:
                res = dispatch.call_taking(op, 'll_call_known_defaults', window, (Ty.L, b.copy(op.state_addr)))

            ok = mir.cont()
            b.jnz_nonnull(res, ok, self._exc.raised(op.instr, state, taken=n_in))
            b.block(ok)
            dispatch.check_pending_frame_obj(op, state, n_in, res, taken=True, cold=False)
            return dispatch.call_result(op, state, n_in, b.sr_steal(res), lent=False)

        general = mir.cont(cold=True)
        done = mir.cont()
        if watched:
            known = mir.cont()
            binds = mir.cont(cold=True)
            no_self = b.cmp('ceql', mir.val(op.args[1]), b.sr_null(), ty=Ty.W)
            b.jnz(b.cmp('ceqw', no_self, 0 if op.has_self else 1, ty=Ty.W), known, binds)
            arms: list[tuple[str, bool, str, bool]] = [
                (known, False, 'll_call_known', True),
                (binds, True, 'll_call_known_defaults', True),
            ]
        else:
            if not op.is_function:
                is_function = mir.cont()
                b.jnz(
                    b.cmp('ceql', dispatch.load_ob_type(callee), _OBJ.function_type_addr, ty=Ty.W),
                    is_function,
                    general,
                )
                b.block(is_function)

            code = b.load(b.add(callee, _OBJ.function_code_offset), ty=Ty.L)
            right_code = b.cmp('ceql', code, op.code_addr, ty=Ty.W)
            arms = []

            if op.exact:
                known = mir.cont()
                if op.self_known:
                    b.jnz(right_code, known, general)
                else:
                    is_code = mir.cont()
                    binds = mir.cont(cold=True)
                    b.jnz(right_code, is_code, general)
                    b.block(is_code)
                    no_self = b.cmp('ceql', mir.val(op.args[1]), b.sr_null(), ty=Ty.W)
                    b.jnz(b.cmp('ceqw', no_self, 0 if op.has_self else 1, ty=Ty.W), known, binds)
                    arms.append((binds, True, 'll_call_known_defaults', True))

                arms.insert(0, (known, False, 'll_call_known', True))
            else:
                binds = mir.cont()
                b.jnz(right_code, binds, general)
                arms.append((binds, False, 'll_call_known_defaults', True))

            arms.append((general, True, 'rt_call_py', False))

        for label, cold, helper, pinned in arms:
            b.block(label, cold=cold)
            more: list[tuple[Ty, MirValue]] = [(Ty.L, b.copy(op.state_addr))] if pinned else []
            if helper == 'll_call_known' and not op.is_generator and assets.has_helper(CALL_KNOWN):
                helper = CALL_KNOWN
                more.append((Ty.L, mir.tid))

            res = dispatch.call_taking(op, helper, window, *more)
            ok = mir.cont(cold=cold)
            b.jnz_nonnull(res, ok, self._exc.raised(op.instr, state, taken=n_in))
            b.block(ok, cold=cold)
            b.store(res, mir.meet, ty=Ty.L)
            b.jmp(done)

        b.block(done)
        res_done = b.load(mir.meet, ty=Ty.L)
        dispatch.check_pending_frame_obj(op, state, n_in, res_done, taken=True, cold=False)
        return dispatch.call_result(op, state, n_in, b.sr_steal(res_done), lent=False)

    #
    # Method resolution, bound calls, CallEx, and eval-breaker check

    def resolve_method(self, op: ResolveMethod) -> MirValue | None:
        mir = self._mir
        b = mir.b
        state = check.not_none(op.state)
        res = check.not_none(b.call(
            self._assets.helper('ll_resolve_method'),
            [(Ty.L, mir.obj(op.args[0])), (Ty.L, mir.obj(op.args[1])), (Ty.L, mir.tid)],
            ty=Ty.L,
        ))
        self._guards.must(b.cmp('cnel', res, 0, ty=Ty.W), state)
        return b.sr_steal(res)

    def _emit_call_bound_helper(self, op: CallBound, nparams: int) -> MirValue:
        mir = self._mir
        assets = self._assets
        b = mir.b
        for k, a in enumerate(op.args):
            b.store(mir.val(a), b.add(mir.scratch, 8 * k), ty=Ty.L)

        if assets.has_helper(CALL_BOUND) and not op.is_generator:
            return check.not_none(b.call(
                assets.helper(CALL_BOUND),
                [
                    (Ty.L, mir.tstate),
                    (Ty.L, mir.frame),
                    (Ty.L, mir.scratch),
                    (Ty.W, MirConst(nparams)),
                    (Ty.L, b.copy(op.state_addr)),
                    (Ty.L, mir.tid),
                ],
                ty=Ty.L,
            ))

        return check.not_none(b.call(
            assets.helper('ll_call_bound'),
            [
                (Ty.L, mir.tstate),
                (Ty.L, mir.frame),
                (Ty.L, mir.scratch),
                (Ty.W, MirConst(nparams)),
                (Ty.L, b.copy(op.state_addr)),
            ],
            ty=Ty.L,
        ))

    def _emit_call_bound_frameless(
            self,
            op: CallBound,
            state: FrameState,
            n_in: int,
            base: int,
            nparams: int,
    ) -> MirValue:
        mir = self._mir
        callouts = self._callouts
        dispatch = self._dispatch
        b = mir.b
        call_args = list(op.args[1:])
        ctor_inst = mir.val(op.args[1]) if op.ctor else None
        ub_sig = (
            0
            if op.ctor else
            dispatch.pick_unboxed_obj_sig(op.state_addr, op.state_addr == _rt.code_state_addr(mir.code), call_args)
        )
        done = mir.cont()
        fallback = dispatch.emit_frameless_prefix(
            op,
            state,
            n_in,
            mir.obj(op.args[0]),
            call_args,
            state_addr=op.state_addr,
            code_addr=None,
            is_function=True,
            steals_inputs=False,
            done=done,
            unboxed_sig=ub_sig,
            ctor_inst=ctor_inst,
        )
        b.block(fallback, cold=True)

        if callouts.frameless is not None:
            callouts.frameless.emit_resume_exit(
                state,
                offset=op.instr.offset,
                pending_drop=ctor_inst,
                is_leaf=True,
            )
        else:
            made = callouts.call_out_side(op.instr, state, pop=n_in)
            res = self._emit_call_bound_helper(op, nparams)
            ok, err = mir.cont(cold=True), mir.cont(cold=True)
            b.jnz_nonnull(res, ok, err)
            b.block(err, cold=True)
            if ctor_inst is not None:
                b.sr_close(ctor_inst)
            if state.callee is None:
                dispatch.close_popped_inputs(state, base)
            b.jmp(self._exc.raised(op.instr, state, taken=n_in))

            b.block(ok, cold=True)
            if ctor_inst is not None:
                fb_none, fb_bad = mir.cont(cold=True), mir.cont(cold=True)
                b.jnz(b.cmp('ceql', res, id(None), ty=Ty.W), fb_none, fb_bad)
                b.block(fb_bad, cold=True)
                b.call(self._assets.helper('ll_init_non_none_error'), [(Ty.L, res)], ty=None)
                b.jmp(err)
                b.block(fb_none, cold=True)
                dispatch.check_pending_frame_obj(op, state, n_in, b.sr_as_obj_borrow(ctor_inst), taken=False, cold=True)
                callouts.end_call_out_side(op, ctor_inst, made)
                b.jmp(done)
            else:
                dispatch.check_pending_frame_obj(op, state, n_in, res, taken=False, cold=True)
                callouts.end_call_out_side(op, b.sr_steal(res), made)
                b.store(res, mir.meet, ty=Ty.L)
                b.jmp(done)

        b.block(done)
        out = ctor_inst if ctor_inst is not None else b.sr_steal(b.load(mir.meet, ty=Ty.L))
        return dispatch.call_result(op, state, n_in, out, lent=False)

    def call_bound(self, op: CallBound) -> MirValue | None:
        mir = self._mir
        callouts = self._callouts
        dispatch = self._dispatch
        fl = callouts.frameless
        b = mir.b
        state = check.not_none(op.state)
        n_in = op.window
        base = state.active_depth() - n_in
        nparams = len(op.args) - 1

        if op.unboxed_sig and op.rep in (Rep.INT, Rep.FLOAT):
            info = unpack_unboxed_sig_full(op.unboxed_sig)
            ret_kind = info.ret_kind
            call_args = list(op.args[1:])
            if fl is None and self._frames.has_held_from(len(state.stack) - n_in):
                depth = len(state.stack) - n_in
                self._addr.set_sp(depth)
                self._frames.forget_from(depth)

            out_buf: MirValue | None = None
            if ret_kind == UNBOXED_RET_FLOAT:
                out_buf = b.alloc8(8)
            elif ret_kind == UNBOXED_RET_MULTI:
                out_buf = b.alloc8(8 * info.n_out)

            done = mir.cont()
            fallback = dispatch.emit_frameless_prefix(
                op,
                state,
                n_in,
                mir.obj(op.args[0]),
                call_args,
                state_addr=op.state_addr,
                code_addr=None,
                is_function=True,
                steals_inputs=False,
                done=done,
                unboxed_sig=op.unboxed_sig,
                unboxed_ret_kind=ret_kind,
                out_buf=out_buf,
            )
            b.block(fallback, cold=True)
            if fl is not None:
                fl.emit_resume_exit(state, offset=op.instr.offset, is_leaf=True)
            else:
                b.jmp(self._guards.leave(state))
            b.block(done)
            if ret_kind == UNBOXED_RET_FLOAT:
                return b.load(check.not_none(out_buf), ty=Ty.D)
            if ret_kind == UNBOXED_RET_MULTI:
                return check.not_none(out_buf)
            return b.load(mir.meet, ty=Ty.L)

        can_try_fl = (
            mir.direct_entries and
            not op.is_generator and
            not op.observed and
            0 <= nparams <= FRAMELESS_MAX_ARGS and
            (fl is not None or state.callee is not None or not self._frames.has_held_from(len(state.stack) - n_in)) and
            (
                fl is not None or
                op.state_addr == _rt.code_state_addr(mir.code) or
                _rt.state_frameless_status(op.state_addr) != -1
            )
        )
        if can_try_fl:
            return self._emit_call_bound_frameless(op, state, n_in, base, nparams)

        callouts.call_out(op.instr, state, pop=n_in)
        res = self._emit_call_bound_helper(op, nparams)
        ok = mir.cont()
        err = mir.cont(cold=True)
        b.jnz_nonnull(res, ok, err)
        b.block(err, cold=True)
        if op.ctor:
            b.sr_close(mir.val(op.args[1]))
        if state.callee is None:
            dispatch.close_popped_inputs(state, base)
        b.jmp(self._exc.raised(op.instr, state, taken=n_in))
        b.block(ok)

        if op.ctor:
            is_none = mir.cont()
            bad_ret = mir.cont(cold=True)
            b.jnz(b.cmp('ceql', res, id(None), ty=Ty.W), is_none, bad_ret)
            b.block(bad_ret, cold=True)
            b.call(self._assets.helper('ll_init_non_none_error'), [(Ty.L, res)], ty=None)
            b.jmp(err)
            b.block(is_none)
            out = mir.val(op.args[1])
        else:
            dispatch.check_pending_frame_obj(op, state, n_in, res, taken=False, cold=False)
            out = b.sr_steal(res)

        return dispatch.call_result(op, state, n_in, out, lent=False)

    def call_ex(self, op: CallEx) -> MirValue | None:
        mir = self._mir
        assets = self._assets
        callouts = self._callouts
        dispatch = self._dispatch
        b = mir.b
        state = check.not_none(op.state)
        n_in = op.window
        base = state.active_depth() - n_in

        if op.virtual:
            callouts.call_out(op.instr, state, pop=n_in)
            for k, a in enumerate(op.args):
                b.store(mir.val(a), b.add(mir.scratch, 8 * k), ty=Ty.L)

            if assets.has_helper(CALL_VEC):
                res = check.not_none(b.call(
                    assets.helper(CALL_VEC),
                    [
                        (Ty.L, mir.tstate),
                        (Ty.L, mir.frame),
                        (Ty.L, mir.scratch),
                        (Ty.W, MirConst(len(op.args) - 1)),
                        (Ty.L, mir.tid),
                    ],
                    ty=Ty.L,
                ))
            else:
                res = check.not_none(b.call(
                    assets.helper('rt_call_vec'),
                    [
                        (Ty.L, mir.tstate),
                        (Ty.L, mir.frame),
                        (Ty.L, mir.scratch),
                        (Ty.W, MirConst(len(op.args) - 1)),
                    ],
                    ty=Ty.L,
                ))

            ok, err = mir.cont(), mir.cont(cold=True)
            b.jnz_nonnull(res, ok, err)
            b.block(err, cold=True)
            if state.callee is None:
                dispatch.close_popped_inputs(state, base)
            b.jmp(self._exc.raised(op.instr, state, taken=n_in))
            b.block(ok)
            return dispatch.call_result(op, state, n_in, b.sr_steal(res), lent=False)

        if op.bound:
            callouts.call_out(op.instr, state, pop=n_in)
            for k, a in enumerate(op.args):
                b.store(mir.val(a), b.add(mir.scratch, 8 * k), ty=Ty.L)
            res = check.not_none(b.call(
                assets.helper('rt_call_ex'),
                [(Ty.L, mir.tstate), (Ty.L, mir.frame), (Ty.L, mir.scratch)],
                ty=Ty.L,
            ))
            ok, err = mir.cont(), mir.cont(cold=True)
            b.jnz_nonnull(res, ok, err)
            b.block(err, cold=True)
            if state.callee is None:
                dispatch.close_popped_inputs(state, base)
            b.jmp(self._exc.raised(op.instr, state, taken=n_in))
            b.block(ok)
            return dispatch.call_result(op, state, n_in, b.sr_steal(res), lent=False)

        callouts.call_out(op.instr, state, take=0)
        window = self._addr.stack_slot(base)
        res = check.not_none(b.call(
            assets.helper('rt_call_ex'),
            [(Ty.L, mir.tstate), (Ty.L, mir.frame), (Ty.L, window)],
            ty=Ty.L,
        ))
        ok = mir.cont()
        b.jnz_nonnull(res, ok, self._exc.raised(op.instr, state, taken=0))
        b.block(ok)
        return dispatch.call_result(op, state, n_in, b.sr_steal(res), lent=True)

    def check_breaker(self, op: CheckBreaker) -> MirValue | None:
        mir = self._mir
        callouts = self._callouts
        b = mir.b
        state = check.not_none(op.state)
        breaker = b.load(b.add(mir.tstate, _OBJ.tstate_eval_breaker_offset), ty=Ty.L, atomic='relaxed')
        cont = mir.cont()
        leave = self._guards.leave(state)
        if callouts.frameless is not None or (state.callee is None and state.pending):
            b.jnz(b.cmp('cnel', breaker, mir.entry_breaker, ty=Ty.W), leave, cont)
            b.block(cont)
            return None

        if self._assets.use_deopt_vm:
            pending, checked = mir.cont(cold=True), mir.cont(cold=True)
            b.jnz(b.cmp('cnel', breaker, mir.entry_breaker, ty=Ty.W), pending, cont)
            b.block(pending, cold=True)
            went = self._deopt_emit.emit_framed_check_breaker_pending(op, state)
            b.jnz_nonnull(went, checked, self._exc.raised(op.instr, state))
            b.block(checked, cold=True)
            b.jnz(b.cmp('ceql', went, 2, ty=Ty.W), leave, cont)
            b.block(cont)
            return None

        moved, pending, checked = mir.cont(cold=True), mir.cont(cold=True), mir.cont(cold=True)
        b.jnz(b.cmp('cnel', breaker, mir.entry_breaker, ty=Ty.W), moved, cont)
        b.block(moved, cold=True)
        version = b.and_(breaker, ScalarConst(~_OBJ.eval_events_mask))
        b.jnz(b.cmp('cnel', version, mir.entry_breaker, ty=Ty.W), leave, pending)
        b.block(pending, cold=True)
        made = callouts.call_out_aside(op.instr, state)
        went = check.not_none(b.call(self._assets.helper('ll_check_pending'), [(Ty.L, mir.tstate)], ty=Ty.L))
        b.jnz_nonnull(went, checked, self._exc.raised(op.instr, state))
        b.block(checked, cold=True)
        for form in made:
            b.sr_close(form)
        b.jnz(b.cmp('ceql', went, 2, ty=Ty.W), leave, cont)
        b.block(cont)
        return None


##
# Rule registrations


@lowers(CallGetter)
def _call_getter(lo: Lowerer, op: CallGetter) -> MirValue | None:
    return lo.calls.call_getter(op)


@lowers(Call)
def _call(lo: Lowerer, op: Call) -> MirValue | None:
    return lo.calls.call(op)


@lowers(CallKnown)
def _call_known(lo: Lowerer, op: CallKnown) -> MirValue | None:
    return lo.calls.call_known(op)


@lowers(ResolveMethod)
def _resolve_method(lo: Lowerer, op: ResolveMethod) -> MirValue | None:
    return lo.calls.resolve_method(op)


@lowers(CallBound)
def _call_bound(lo: Lowerer, op: CallBound) -> MirValue | None:
    return lo.calls.call_bound(op)


@lowers(CallEx)
def _call_ex(lo: Lowerer, op: CallEx) -> MirValue | None:
    return lo.calls.call_ex(op)


@lowers(CheckBreaker)
def _check_breaker(lo: Lowerer, op: CheckBreaker) -> MirValue | None:
    return lo.calls.check_breaker(op)
