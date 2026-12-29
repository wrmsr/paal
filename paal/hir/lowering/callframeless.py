"""
Shared call-window utilities and frameless / typed unboxed-int direct-call dispatch collaborator (`CallDispatchHelper`).

Leaf collaborator shared by `calls.py` (Python calls), `callc.py` (C/builtin/record/lru calls), and `builtinlower.py`
with zero cycles.
"""
import functools
import typing as ta

from ... import _rt
from ...cpy.layout import object_layout
from ...mir.nodes import Const as MirConst
from ...mir.nodes import Phi as MirPhi
from ...mir.nodes import ScalarConst
from ...mir.nodes import Temp
from ...mir.nodes import Ty
from ...mir.nodes import Value as MirValue
from ...utils import check
from ..ir.ops import UNBOXED_RET_FLOAT
from ..ir.ops import UNBOXED_RET_INT
from ..ir.ops import UNBOXED_RET_MULTI
from ..ir.ops import BoxFloat
from ..ir.ops import BoxInt
from ..ir.ops import Call
from ..ir.ops import CallBuiltin
from ..ir.ops import CallC
from ..ir.ops import CallGetter
from ..ir.ops import Const
from ..ir.ops import LoadLocal
from ..ir.ops import MaterializeLocal
from ..ir.ops import VirtualBoundMethod
from ..ir.ops import VirtualRecord
from ..ir.ops import unpack_unboxed_sig_full
from ..ir.optraits import NO_RELEASE_STATIC_OPS
from ..ir.optraits import is_virtual_static_value
from ..ir.reps import Rep
from ..ir.states import FrameState
from ..ir.values import Value
from .assets import RuntimeAssets
from .callouts import CallOutCoordinator
from .depstracker import DepsTracker
from .entries import layout as entry_layout
from .excpads import ExceptionPads
from .frameaddr import FrameAddressing
from .framelessplan import FRAMELESS_BOOL_NOT_RESULT
from .framelessplan import FRAMELESS_BOOL_RESULT
from .framelessplan import FRAMELESS_CTOR_RESULT
from .framelessplan import FRAMELESS_DEOPT
from .framelessplan import FRAMELESS_DISCARD_RESULT
from .framelessplan import FRAMELESS_GETATTR_HOOK
from .framelessplan import FRAMELESS_LEN_RESULT
from .framelessplan import FRAMELESS_POST_POP_SHIFT
from .framelessplan import FRAMELESS_PUSH_NULL
from .framelessplan import FRAMELESS_RESUME
from .framelessplan import FRAMELESS_THROW_LEAF
from .framelessplan import UNBOXED_INT_DEOPT
from .framelessplan import UNBOXED_INT_OK_MIN
from .framelessplan import UNBOXED_RET_OBJ
from .framelessplan import is_s59_int
from .framesync import FrameSync
from .guardsink import GuardDeoptSink
from .materializer import ValueMaterializer
from .mirstate import MirEmitter


##


_OBJ = object_layout()
_LONG = _rt.get_long_layout()
_FLOAT = _rt.get_float_layout()
_TYPE = _rt.get_type_layout()

_partial_inited = False


def ensure_partial_setup() -> None:
    global _partial_inited
    if not _partial_inited:
        _rt.partial_setup(functools.partial)
        _partial_inited = True


class CallDispatchHelper:
    """Shared capability-injected helper for call windows, input cleanup, and frameless/unboxed call prefixes."""

    def __init__(
            self,
            mir: MirEmitter,
            assets: RuntimeAssets,
            addr: FrameAddressing,
            deps: DepsTracker,
            mat: ValueMaterializer,
            frames: FrameSync,
            guards: GuardDeoptSink,
            exc: ExceptionPads,
            callouts: CallOutCoordinator,
    ) -> None:
        super().__init__()

        self._mir = mir
        self._assets = assets
        self._addr = addr
        self._deps = deps
        self._mat = mat
        self._frames = frames
        self._guards = guards
        self._exc = exc
        self._callouts = callouts

    #
    # Shared call-window & input-cleanup helpers

    def call_window(self, op: Call, *, taking: bool = False) -> tuple[FrameState, int, Temp]:
        """Bring the active frame in order for `op` and return its state, window size, and window slot address."""

        state = check.not_none(op.state)
        n_in = op.window
        self._callouts.call_out(op.instr, state, take=n_in if taking else 0)
        return state, n_in, self._addr.stack_slot(state.active_depth() - n_in)

    def load_ob_type(self, obj: MirValue) -> MirValue:
        b = self._mir.b
        return b.load(b.add(obj, _TYPE['ob_type_offset']), ty=Ty.L)

    def call_taking(self, op: Call, helper: str, window: Temp, *more: tuple[Ty, MirValue]) -> MirValue:
        """
        One of the runtime's calls that take the window over (`rt_call_py`'s contract): the arguments moved into the
        callee's frame or given up, the frame's stack pointer below them, on an error too.
        """

        mir = self._mir
        return check.not_none(mir.b.call(
            self._assets.helper(helper),
            [(Ty.L, mir.tstate), (Ty.L, mir.frame), (Ty.L, window), (Ty.W, MirConst(op.instr.oparg)), *more],
            ty=Ty.L,
        ))

    def call_lending(self, op: Call, window: Temp) -> MirValue:
        """The callable's vectorcall, the window lent to it (`ll_call`): the caller's still, whatever comes back."""

        mir = self._mir
        return check.not_none(mir.b.call(
            self._assets.helper('ll_call'),
            [(Ty.L, mir.tstate), (Ty.L, window), (Ty.W, MirConst(op.instr.oparg))],
            ty=Ty.L,
        ))

    def call_result(self, op: Call, state: FrameState, n_in: int, ref: MirValue, *, lent: bool) -> MirValue:
        self._frames.consumed(state, n_in, popped=lent and not op.observed)
        if op.observed:
            self._frames.left(state.active_depth() - n_in, op, ref)
        return ref

    def emit_stop_iter_landing(
            self,
            op: CallC | CallBuiltin,
            state: FrameState,
            out_slot: MirValue,
            rc: MirValue,
            error: str,
    ) -> MirValue:
        """
        Dispatch status `rc` from `ll_gen_send_val` / `ll_builtin_next1_val`:
          - `0`: yielded / next item in `*out_slot` (returns stolen stackref)
          - `1`: `StopIteration` return value in `*out_slot` -> verifies `frame_obj == NULL`,
                 `breaker == entry_breaker`, watched deps, and (if `exc_needs_int`) exact `int` type before jumping
                 directly to `op.landing` without allocating `StopIteration` or `PyTracebackObject`; falls back to
                 `ll_set_stop_iteration` + `error`
          - `-1`: real exception raised -> jumps to `error`
        """

        mir = self._mir
        b = mir.b
        landing = check.not_none(op.landing)
        ok = mir.cont()
        not_ok = mir.cont(cold=True)
        stopped = mir.cont()
        slow_stop = mir.cont(cold=True)
        b.jnz(b.cmp('ceqw', rc, 0, ty=Ty.W), ok, not_ok)

        b.block(not_ok, cold=True)
        b.jnz(b.cmp('ceqw', rc, 1, ty=Ty.W), stopped, error)

        b.block(stopped)
        stop_val = b.load(out_slot, ty=Ty.L)
        chk_brk = mir.cont()
        frame_obj = b.load(b.add(mir.frame, _OBJ.frame_frame_obj_offset), ty=Ty.L)
        b.jnz_nonnull(frame_obj, slow_stop, chk_brk)
        b.block(chk_brk)
        breaker = b.load(b.add(mir.tstate, _OBJ.tstate_eval_breaker_offset), ty=Ty.L, atomic='relaxed')
        chk_deps = mir.cont()
        b.jnz(b.cmp('cnel', breaker, mir.entry_breaker, ty=Ty.W), slow_stop, chk_deps)
        b.block(chk_deps)
        self._deps.emit_deps_cold_check(slow_stop)
        if landing.exc_needs_int:
            is_int_ok = mir.cont()
            b.jnz(b.cmp('ceql', self.load_ob_type(stop_val), MirConst(id(int)), ty=Ty.W), is_int_ok, slow_stop)
            b.block(is_int_ok)

        if landing.exc_value:
            self._callouts.land(landing, state, after_call_out=True, exc_val=b.sr_steal(stop_val))
        else:
            b.sr_close(b.sr_steal(stop_val))
            self._callouts.land(landing, state, after_call_out=True)

        b.block(slow_stop, cold=True)
        b.call(self._assets.helper('ll_set_stop_iteration'), [(Ty.L, mir.tstate), (Ty.L, stop_val)], ty=None)
        b.jmp(error)

        b.block(ok)
        return b.sr_steal(b.load(out_slot, ty=Ty.L))

    def close_active_inputs(self, state: FrameState, n_in: int) -> None:
        mir = self._mir
        b = mir.b
        stk = state.callee.stack if state.callee is not None else state.stack
        base = len(stk) - n_in
        drop_ids = {id(d) for d in state.drops}
        for entry in stk[base:]:
            v = entry.value

            if isinstance(v, VirtualBoundMethod):
                if id(v.args[0]) not in drop_ids:
                    b.sr_xclose(mir.val(v.args[0]))
                if v.obj_owned and id(v.args[1]) not in drop_ids:
                    b.sr_xclose(mir.val(v.args[1]))

            elif isinstance(v, VirtualRecord) and entry.owned and not entry.dup and v.owned_mask:
                for k, a in enumerate(v.args[1:]):
                    if v.owned_mask & (1 << k):
                        b.sr_xclose(mir.val(a))

            elif (
                entry.owned and
                not entry.dup and
                v.rep is Rep.REF and
                type(v) not in NO_RELEASE_STATIC_OPS
            ):
                b.sr_xclose(mir.val(v))

    def close_popped_inputs(self, state: FrameState, base: int) -> None:
        mir = self._mir
        b = mir.b
        drop_ids = {id(d) for d in state.drops}
        for entry in state.stack[base:]:
            v = entry.value
            if isinstance(v, VirtualBoundMethod):
                if id(v.args[0]) not in drop_ids:
                    b.sr_xclose(mir.val(v.args[0]))
                if v.obj_owned and id(v.args[1]) not in drop_ids:
                    b.sr_xclose(mir.val(v.args[1]))

            elif isinstance(v, VirtualRecord) and entry.owned and not entry.dup and v.owned_mask:
                for k, a in enumerate(v.args[1:]):
                    if v.owned_mask & (1 << k):
                        b.sr_xclose(mir.val(a))

            elif (
                entry.owned and
                not entry.dup and
                v.rep is Rep.REF and
                type(v) not in NO_RELEASE_STATIC_OPS
            ):
                b.sr_xclose(mir.val(v))

    def check_pending_frame_obj(
            self,
            op: Call | CallGetter,
            state: FrameState,
            n_in: int,
            res_obj: MirValue,
            *,
            taken: bool,
            cold: bool,
    ) -> None:
        """
        When `state.pending` was kept live across a frameless-eligible call (`keep_locals=True`), a cold framed/resumed
        Python execution may have materialized `frame->frame_obj` and mutated `f_locals`. Hand off immediately to the
        interpreter at `next_off` without re-flushing stale `state.pending` over the mutated frame locals.
        """

        if self._callouts.frameless is None and state.callee is None and state.pending:
            mir = self._mir
            b = mir.b
            fo_ok, fo_leave = mir.cont(cold=cold), mir.cont(cold=True)
            frame_obj = b.load(b.add(mir.frame, _OBJ.frame_frame_obj_offset), ty=Ty.L)
            b.jnz_nonnull(frame_obj, fo_leave, fo_ok)
            b.block(fo_leave, cold=True)
            self._frames.emit_leave_after_call(op.instr, state, n_in, res_obj, taken=taken)
            b.block(fo_ok, cold=cold)

    #
    # Frameless & typed unboxed-int direct-call dispatch

    def try_raw_int_arg(self, a: Value) -> MirValue | None:
        """Extract a raw s59 `int64_t` MIR value for `a` without emitting any instructions, or `None`."""

        mir = self._mir
        if a.rep is Rep.INT:
            return mir.val(a)

        if isinstance(a, Const) and is_s59_int(a.obj):
            return MirConst(a.obj)

        if isinstance(a, BoxInt):
            return mir.val(a.args[0])

        if isinstance(a, MaterializeLocal) and len(a.args) == 1 and a.args[0].rep is Rep.INT:
            return mir.val(a.args[0])

        fl = self._callouts.frameless
        if isinstance(a, LoadLocal) and fl is not None and fl.is_unboxed_load(a):
            return fl.arg_params[a.index]

        return None

    def has_raw_float_arg(self, a: Value) -> bool:
        """Whether a raw IEEE-754 `double` MIR value is available for `a` without unboxing."""

        if a.rep is Rep.FLOAT:
            return True
        if isinstance(a, Const) and type(a.obj) is float:
            return True
        if isinstance(a, BoxFloat):
            return True
        if isinstance(a, MaterializeLocal) and len(a.args) == 1 and a.args[0].rep is Rep.FLOAT:
            return True
        fl = self._callouts.frameless
        return isinstance(a, LoadLocal) and fl is not None and fl.is_unboxed_float_load(a)

    def raw_float_arg(self, a: Value) -> MirValue:
        """Extract a raw IEEE-754 `double` MIR value for `a` (caller verified `has_raw_float_arg(a)`)."""

        mir = self._mir
        if a.rep is Rep.FLOAT:
            return mir.val(a)
        if isinstance(a, Const) and type(a.obj) is float:
            return mir.b.load(id(a.obj) + _FLOAT['fval_offset'], ty=Ty.D)
        if isinstance(a, BoxFloat):
            return mir.val(a.args[0])
        if isinstance(a, MaterializeLocal) and len(a.args) == 1 and a.args[0].rep is Rep.FLOAT:
            return mir.val(a.args[0])
        fl = self._callouts.frameless
        if isinstance(a, LoadLocal) and fl is not None and fl.is_unboxed_float_load(a):
            return fl.arg_params[a.index]
        raise TypeError(f'not a raw float arg: {a!r}')

    def pick_unboxed_obj_sig(
            self,
            state_addr: int,
            is_self: bool,
            call_args: list,
    ) -> int:
        """
        When calling a `Rep.REF`-returning callee whose `fast_unboxed_target` has `ret_kind == UNBOXED_RET_OBJ` and
        non-zero `arg_int_mask`/`arg_float_mask`, return its `sig` if every masked arg already has a raw scalar value
        available, else `0`.
        """

        fl = self._callouts.frameless
        cand_sig = (
            fl.unboxed_sig
            if (is_self and fl is not None) else
            self._assets.state_unboxed_sig(state_addr)
        )
        if cand_sig <= 0:
            return 0
        if self._mir.relocating and cand_sig > 0xFFFF:
            return 0

        info = unpack_unboxed_sig_full(cand_sig)
        if (
            info.ret_kind != UNBOXED_RET_OBJ or
            (info.arg_int_mask == 0 and info.arg_float_mask == 0) or
            info.nparams != len(call_args)
        ):
            return 0

        for i, a in enumerate(call_args):
            if ((info.arg_int_mask >> i) & 1) and self.try_raw_int_arg(a) is None:
                return 0
            if ((info.arg_float_mask >> i) & 1) and not self.has_raw_float_arg(a):
                return 0

        return cand_sig

    def prepare_frameless_call_args(
            self,
            func_val: MirValue,
            call_args: list,
            arg_int_mask: int,
            arg_float_mask: int = 0,
            out_buf: MirValue | None = None,
    ) -> tuple[list[tuple[Ty, MirValue]], list[MirValue]]:
        mir = self._mir
        mat = self._mat
        b = mir.b
        cargs: list[tuple[Ty, MirValue]] = [(Ty.L, mir.tstate), (Ty.L, func_val), (Ty.L, mir.tid)]
        boxed_temps: list[MirValue] = []
        for arg_i, a in enumerate(call_args):
            if (arg_int_mask >> arg_i) & 1:
                cargs.append((Ty.L, check.not_none(self.try_raw_int_arg(a))))

            elif (arg_float_mask >> arg_i) & 1:
                cargs.append((Ty.D, self.raw_float_arg(a)))

            elif is_virtual_static_value(a):
                sr_tmp = mat.materialize_virtual(a)
                boxed_temps.append(sr_tmp)
                cargs.append((Ty.L, b.sr_as_obj_borrow(sr_tmp)))

            elif a.rep is Rep.INT:
                raw_v = mir.val(a)
                if isinstance(raw_v, MirConst) and -_OBJ.small_int_neg_count <= raw_v.value < _OBJ.small_int_pos_count:
                    cargs.append((Ty.L, MirConst(_OBJ.small_int_addr(raw_v.value))))
                else:
                    sr_tmp = b.sr_steal(mat.box(raw_v, Rep.INT))
                    boxed_temps.append(sr_tmp)
                    cargs.append((Ty.L, b.sr_as_obj_borrow(sr_tmp)))

            elif a.rep is Rep.FLOAT:
                sr_tmp = b.sr_steal(mat.box(mir.val(a), Rep.FLOAT))
                boxed_temps.append(sr_tmp)
                cargs.append((Ty.L, b.sr_as_obj_borrow(sr_tmp)))

            elif a.rep is Rep.BOOL:
                cargs.append((Ty.L, b.sr_as_obj_borrow(mir.bool_ref(mir.val(a)))))

            else:
                cargs.append((Ty.L, mir.obj(a)))

        if out_buf is not None:
            cargs.append((Ty.L, out_buf))

        return cargs, boxed_temps

    def emit_cold_unbox_s59_after_finish(
            self,
            op: Call,
            state: FrameState,
            n_in: int,
            res2: MirValue,
            made: ta.Sequence[MirValue],
            *,
            steals_inputs: bool,
            done: str,
    ) -> None:
        mir = self._mir
        b = mir.b
        if state.callee is not None:
            self._frames.emit_leave_after_call(op.instr, state, n_in, res2)
            return

        # Inline-unbox compact s59 `int` so a cold deopt/resume inside an unboxed-int callee does not
        # eject a large framed caller back to the interpreter.
        ub_chk, ub_compact, ub_wide, ub_two, ub_ok, ub_fail = (mir.cont(cold=True) for _ in range(6))
        tp2 = b.load(b.add(res2, _OBJ.ob_type_offset), ty=Ty.L)
        b.jnz(b.cmp('ceql', tp2, _LONG['int_type_addr'], ty=Ty.W), ub_chk, ub_fail)
        b.block(ub_chk, cold=True)
        tag2 = b.load(b.add(res2, _LONG['tag_offset']), ty=Ty.L)
        b.jnz(b.cmp('cultl', tag2, _LONG['both_compact_limit'], ty=Ty.W), ub_compact, ub_wide)
        b.block(ub_compact, cold=True)
        d0 = b.load_u32(b.add(res2, _LONG['digit_offset']))
        s1 = b.sub(1, b.and_(tag2, _LONG['sign_mask']))
        v1 = b.mul(s1, d0)
        b.jmp(ub_ok)

        b.block(ub_wide, cold=True)
        three_digit_limit = (_LONG['both_compact_limit'] >> 1) * 3
        b.jnz(b.cmp('cultl', tag2, three_digit_limit, ty=Ty.W), ub_two, ub_fail)
        b.block(ub_two, cold=True)
        d0_2 = b.load_u32(b.add(res2, _LONG['digit_offset']))
        d1_2 = b.load_u32(b.add(res2, _LONG['digit_offset'] + 4))
        mag2 = b.or_(b.shl(d1_2, 30, ty=Ty.L), d0_2)
        s2 = b.sub(1, b.and_(tag2, _LONG['sign_mask']))
        v2 = b.mul(s2, mag2)
        b.jnz(b.cmp('ceql', b.sar(b.shl(v2, 4, ty=Ty.L), 4, ty=Ty.L), v2, ty=Ty.W), ub_ok, ub_fail)

        b.block(ub_ok, cold=True)
        raw_res = b.tmp()
        b.emit(MirPhi(raw_res, Ty.L, ((ub_compact, v1), (ub_two, v2))))
        b.sr_close(b.sr_steal(res2))
        if steals_inputs:
            self.close_active_inputs(state, n_in)
        self._callouts.end_call_out_side(op, None, made)
        b.store(raw_res, mir.meet, ty=Ty.L)
        b.jmp(done)

        b.block(ub_fail, cold=True)
        self._frames.emit_leave_after_call(op.instr, state, n_in, res2)

    def emit_cold_unbox_float_after_finish(
            self,
            op: Call,
            state: FrameState,
            n_in: int,
            res2: MirValue,
            made: ta.Sequence[MirValue],
            *,
            steals_inputs: bool,
            done: str,
            out_buf: MirValue,
    ) -> None:
        mir = self._mir
        b = mir.b
        if state.callee is not None:
            self._frames.emit_leave_after_call(op.instr, state, n_in, res2)
            return

        ub_ok, ub_fail = mir.cont(cold=True), mir.cont(cold=True)
        tp2 = b.load(b.add(res2, _OBJ.ob_type_offset), ty=Ty.L)
        b.jnz(b.cmp('ceql', tp2, _FLOAT['float_type_addr'], ty=Ty.W), ub_ok, ub_fail)

        b.block(ub_ok, cold=True)
        fval = b.load(b.add(res2, _FLOAT['fval_offset']), ty=Ty.D)
        b.store(fval, out_buf, ty=Ty.D)
        b.sr_close(b.sr_steal(res2))
        if steals_inputs:
            self.close_active_inputs(state, n_in)
        self._callouts.end_call_out_side(op, None, made)
        b.jmp(done)

        b.block(ub_fail, cold=True)
        self._frames.emit_leave_after_call(op.instr, state, n_in, res2)

    def post_process_getter(
            self,
            op: CallGetter,
            raw_res: MirValue,
            *,
            on_error: str,
            cold: bool = False,
    ) -> tuple[MirValue | None, MirValue | None, Ty | None]:
        """
        Convert raw owned `PyObject*` returned by a `CallGetter` callee according to `op.result_kind`:
        returns `(mir_out, meet_val, meet_ty)`. Jumps to `on_error` on conversion/validation failure.
        """

        mir = self._mir
        b = mir.b
        rk = op.result_kind
        if rk == 'discard':
            b.sr_close(b.sr_steal(raw_res))
            return None, None, None

        if rk in ('bool', 'bool_not'):
            brc = check.not_none(b.call(
                self._assets.helper('ll_result_to_bool'),
                [(Ty.L, raw_res), (Ty.W, MirConst(1 if rk == 'bool_not' else 0)), (Ty.L, mir.tid)],
                ty=Ty.W,
            ))
            ok = mir.cont(cold=cold)
            b.jnz(b.cmp('csgew', brc, 0, ty=Ty.W), ok, on_error)
            b.block(ok, cold=cold)
            return brc, brc, Ty.W

        if rk == 'len':
            lref = check.not_none(b.call(
                self._assets.helper('ll_validate_len_ref'),
                [(Ty.L, raw_res), (Ty.L, mir.tid)],
                ty=Ty.L,
            ))
            ok = mir.cont(cold=cold)
            b.jnz_nonnull(lref, ok, on_error)
            b.block(ok, cold=cold)
            return b.sr_steal(lref), lref, Ty.L

        return b.sr_steal(raw_res), raw_res, Ty.L

    def emit_frameless_resume_path(
            self,
            op: Call | CallGetter,
            state: FrameState,
            n_in: int,
            res: MirValue,
            *,
            fallback: str,
            done: str,
            steals_inputs: bool,
            unboxed_ret_int: bool = False,
            unboxed_ret_kind: int = UNBOXED_RET_OBJ,
            out_buf: MirValue | None = None,
            ctor_inst: MirValue | None = None,
            post_done: str | None = None,
    ) -> None:
        mir = self._mir
        assets = self._assets
        callouts = self._callouts
        b = mir.b
        eff_ret_kind = UNBOXED_RET_INT if unboxed_ret_int else unboxed_ret_kind
        fl_resume = mir.cont(cold=True)
        deopt_val: MirValue = (
            ScalarConst(UNBOXED_INT_DEOPT)
            if eff_ret_kind == UNBOXED_RET_INT else
            MirConst(FRAMELESS_DEOPT)
        )
        b.jnz(b.cmp('ceql', res, deopt_val, ty=Ty.W), fallback, fl_resume)
        b.block(fl_resume, cold=True)

        if callouts.frameless is not None:
            fl_next = (
                state.callee.next_offset
                if state.callee is not None else
                callouts.frameless.next_offset_of(op.instr.offset)
            )
            pdrop: MirValue | None = ctor_inst
            resume_pop = n_in
            if ctor_inst is not None and fl_next >= 0:
                fl_next |= FRAMELESS_CTOR_RESULT
            elif isinstance(op, CallGetter) and fl_next >= 0:
                rk = op.result_kind
                if rk == 'push_null':
                    fl_next |= FRAMELESS_PUSH_NULL
                elif rk == 'discard':
                    fl_next |= FRAMELESS_DISCARD_RESULT
                elif rk == 'bool':
                    fl_next |= FRAMELESS_BOOL_RESULT
                elif rk == 'bool_not':
                    fl_next |= FRAMELESS_BOOL_NOT_RESULT
                elif rk == 'len':
                    fl_next |= FRAMELESS_LEN_RESULT
                if op.getattr_hook:
                    fl_next |= FRAMELESS_GETATTR_HOOK
                    pdrop = b.sr_new(b.copy(op.getattr_addr))
                if state.callee is None and (rk in ('discard', 'bool', 'bool_not', 'len') or op.getattr_hook):
                    fl_next |= n_in << FRAMELESS_POST_POP_SHIFT
                    resume_pop = 0
            callouts.frameless.emit_resume_exit(
                state,
                offset=op.instr.offset,
                next_offset=fl_next,
                pending_drop=pdrop,
                pop_stack=resume_pop,
                is_leaf=False,
                close_popped=state.callee is None,
            )
            return

        made = callouts.call_out_side(op.instr, state, pop=n_in)
        res2 = check.not_none(b.call(
            assets.helper('hir_frameless_finish'),
            [(Ty.L, mir.tstate), (Ty.L, mir.frame)],
            ty=Ty.L,
        ))
        res2_ok, res2_err = mir.cont(cold=True), mir.cont(cold=True)
        if isinstance(op, CallGetter) and op.getattr_hook:
            res2_ok_pre, res2_hook, res2_ga_ok = mir.cont(cold=True), mir.cont(cold=True), mir.cont(cold=True)
            b.jnz_nonnull(res2, res2_ok_pre, res2_hook)
            b.block(res2_hook, cold=True)
            res_ga = check.not_none(b.call(
                assets.helper('ll_getattr_hook_fallback'),
                [
                    (Ty.L, mir.obj(op.args[0])),
                    (Ty.L, mir.obj(op.args[1])),
                    (Ty.L, b.copy(op.getattr_addr)),
                    (Ty.L, mir.tid),
                ],
                ty=Ty.L,
            ))
            b.jnz_nonnull(res_ga, res2_ga_ok, res2_err)
            b.block(res2_ok_pre, cold=True)
            b.jmp(res2_ok)
            b.block(res2_ga_ok, cold=True)
            b.jmp(res2_ok)
        else:
            b.jnz_nonnull(res2, res2_ok, res2_err)
            res2_ok_pre = ''
            res2_ga_ok = ''
            res_ga = res2

        b.block(res2_err, cold=True)
        if ctor_inst is not None:
            b.sr_close(ctor_inst)
        if state.callee is None:
            self.close_active_inputs(state, n_in)
        exc_after_close = self._exc.raised(op.instr, state, taken=n_in)
        b.jmp(exc_after_close)

        b.block(res2_ok, cold=True)
        if isinstance(op, CallGetter) and op.getattr_hook:
            res2_merged = b.tmp()
            b.emit(MirPhi(res2_merged, Ty.L, ((res2_ok_pre, res2), (res2_ga_ok, res_ga))))
            res2 = res2_merged
        if ctor_inst is not None:
            r2_none, r2_bad = mir.cont(cold=True), mir.cont(cold=True)
            b.jnz(b.cmp('ceql', res2, id(None), ty=Ty.W), r2_none, r2_bad)
            b.block(r2_bad, cold=True)
            b.call(assets.helper('ll_init_non_none_error'), [(Ty.L, res2)], ty=None)
            b.jmp(res2_err)
            b.block(r2_none, cold=True)
            self.check_pending_frame_obj(op, state, n_in, b.sr_as_obj_borrow(ctor_inst), taken=False, cold=True)
            callouts.end_call_out_side(op, ctor_inst, made)
            b.jmp(done)
            return

        if eff_ret_kind == UNBOXED_RET_MULTI:
            self._frames.emit_leave_after_call(op.instr, state, n_in, res2)
            return

        if isinstance(op, CallGetter):
            post_out, meet_v, meet_ty = self.post_process_getter(op, res2, on_error=res2_err, cold=True)
            if steals_inputs:
                self.close_active_inputs(state, n_in)
            callouts.end_call_out_side(op, post_out, made)
            if meet_v is not None and meet_ty is not None:
                b.store(meet_v, mir.meet_w if meet_ty is Ty.W else mir.meet, ty=meet_ty)
            b.jmp(post_done if post_done is not None else done)
            return

        self.check_pending_frame_obj(op, state, n_in, res2, taken=False, cold=True)
        if eff_ret_kind == UNBOXED_RET_INT:
            self.emit_cold_unbox_s59_after_finish(op, state, n_in, res2, made, steals_inputs=steals_inputs, done=done)
        elif eff_ret_kind == UNBOXED_RET_FLOAT:
            self.emit_cold_unbox_float_after_finish(
                op,
                state,
                n_in,
                res2,
                made,
                steals_inputs=steals_inputs,
                done=done,
                out_buf=check.not_none(out_buf),
            )
        else:
            if steals_inputs:
                self.close_active_inputs(state, n_in)
            callouts.end_call_out_side(op, b.sr_steal(res2), made)
            b.store(res2, mir.meet, ty=Ty.L)
            b.jmp(done)

    def _emit_frameless_target_guards(
            self,
            func_val: MirValue,
            *,
            state_addr: int,
            code_addr: int | None,
            is_function: bool,
            unboxed_sig: int,
            fallback: str,
    ) -> tuple[MirValue, int, int]:
        mir = self._mir
        b = mir.b
        lay = entry_layout()
        arg_int_mask = 0
        arg_float_mask = 0
        if unboxed_sig:
            info = unpack_unboxed_sig_full(unboxed_sig)
            arg_int_mask = info.arg_int_mask
            arg_float_mask = info.arg_float_mask
            ub_tgt = b.load(b.add(b.copy(state_addr), lay.code_state_fast_unboxed_offset), ty=Ty.L, op='ldarl')
            has_ub = mir.cont()
            b.jnz_nonnull(ub_tgt, has_ub, fallback)
            b.block(has_ub)
            sig_val = b.load(b.add(ub_tgt, lay.unboxed_target_sig_offset), ty=Ty.L)
            sig_ok = mir.cont()
            b.jnz(b.cmp('ceql', sig_val, ScalarConst(unboxed_sig), ty=Ty.W), sig_ok, fallback)
            b.block(sig_ok)
            fast_fn = b.load(b.add(ub_tgt, lay.unboxed_target_entry_offset), ty=Ty.L)
        else:
            fast_fn = b.load(b.add(b.copy(state_addr), lay.code_state_fast_frameless_offset), ty=Ty.L, op='ldarl')
            has_fast = mir.cont()
            b.jnz_nonnull(fast_fn, has_fast, fallback)
            b.block(has_fast)

        brk = b.load(b.add(mir.tstate, _OBJ.tstate_eval_breaker_offset), ty=Ty.L, atomic='relaxed')
        brk_ok = mir.cont()
        b.jnz(b.cmp('ceql', brk, mir.entry_breaker, ty=Ty.W), brk_ok, fallback)
        b.block(brk_ok)

        if code_addr is not None:
            if not is_function:
                is_fn = mir.cont()
                b.jnz(b.cmp('ceql', self.load_ob_type(func_val), _OBJ.function_type_addr, ty=Ty.W), is_fn, fallback)
                b.block(is_fn)

            code = b.load(b.add(func_val, _OBJ.function_code_offset), ty=Ty.L)
            code_ok = mir.cont()
            b.jnz(b.cmp('ceql', code, code_addr, ty=Ty.W), code_ok, fallback)
            b.block(code_ok)

        vc = b.load(b.add(func_val, lay.function_vectorcall_offset), ty=Ty.L, atomic='relaxed')
        vc_ok, vc_rt = mir.cont(), mir.cont(cold=True)
        b.jnz(b.cmp('ceql', vc, lay.function_default_vectorcall_addr, ty=Ty.W), vc_ok, vc_rt)
        b.block(vc_rt, cold=True)
        b.jnz(b.cmp('ceql', vc, lay.function_rt_vectorcall_addr, ty=Ty.W), vc_ok, fallback)
        b.block(vc_ok)

        return fast_fn, arg_int_mask, arg_float_mask

    def emit_frameless_prefix(
            self,
            op: Call | CallGetter,
            state: FrameState,
            n_in: int,
            func_val: MirValue,
            call_args: list,
            *,
            state_addr: int,
            code_addr: int | None,
            is_function: bool,
            steals_inputs: bool,
            done: str,
            await_coro: bool = False,
            unboxed_sig: int = 0,
            unboxed_ret_int: bool = False,
            unboxed_ret_kind: int = UNBOXED_RET_OBJ,
            out_buf: MirValue | None = None,
            ctor_inst: MirValue | None = None,
            post_done: str | None = None,
    ) -> str:
        """
        Emit the fast register-passing frameless (or typed unboxed frameless) call path before `call_out`.
        On normal return (`res > FRAMELESS_RESUME`, `res >s UNBOXED_INT_OK_MIN`, or `res == 0` for out-buf returns),
        stores `res` into `mir.meet` (when non-out-buf) and jumps to `done` with zero caller stack flush, zero
        `hir_push_callee`, and zero `_PyInterpreterFrame`.
        Returns the cold `fallback` label for callers to emit the normal framed call path (or frameless deopt).
        """

        mir = self._mir
        assets = self._assets
        callouts = self._callouts
        b = mir.b
        lay = entry_layout()
        eff_ret_kind = UNBOXED_RET_INT if unboxed_ret_int else unboxed_ret_kind
        fallback = mir.cont(cold=True)

        fast_fn, arg_int_mask, arg_float_mask = self._emit_frameless_target_guards(
            func_val,
            state_addr=state_addr,
            code_addr=code_addr,
            is_function=is_function,
            unboxed_sig=unboxed_sig,
            fallback=fallback,
        )

        spliced_depth = len(state.callee.chain()) if state.callee is not None else 0
        depth_at: MirValue | None = None
        cur_rem: MirValue | None = None
        if spliced_depth > 0:
            depth_at = b.add(mir.tstate, lay.tstate_py_recursion_remaining_offset)
            cur_rem = b.load(depth_at, ty=Ty.W)
            rem_ok = mir.cont()
            b.jnz(b.cmp('csgtw', cur_rem, spliced_depth, ty=Ty.W), rem_ok, fallback)
            b.block(rem_ok)

        cargs, boxed_temps = self.prepare_frameless_call_args(
            func_val,
            call_args,
            arg_int_mask,
            arg_float_mask,
            out_buf=out_buf,
        )

        if spliced_depth > 0:
            b.store(b.sub(check.not_none(cur_rem), spliced_depth, ty=Ty.W), check.not_none(depth_at), ty=Ty.W)

        # Design A framed->frameless tracking: ONLY at the outermost framed->frameless boundary (`frameless is None`).
        # Frameless->frameless calls emit zero tracking instructions because `fl_depth >= 1` is already held by frame.
        fl_tcs: MirValue | None = None
        fl_prev_s: MirValue | None = None
        if callouts.frameless is None:
            fl_tcs = mir.thread_code_state
            fl_state_at = b.add(fl_tcs, lay.tcs_fl_state_offset)
            fl_prev_s = b.load(fl_state_at, ty=Ty.L, atomic='relaxed')
            b.store(b.add(fl_prev_s, 1), fl_state_at, ty=Ty.L, op='stlrl')

        res = check.not_none(b.call(fast_fn, cargs, ty=Ty.L))

        if fl_tcs is not None and fl_prev_s is not None:
            fl_is_zero = b.cmp('ceql', b.and_(fl_prev_s, ScalarConst(lay.tcs_fl_depth_mask)), 0, ty=Ty.L)
            fl_next_s = b.add(fl_prev_s, b.shl(fl_is_zero, lay.tcs_fl_epoch_shift))
            b.store(fl_next_s, b.add(fl_tcs, lay.tcs_fl_state_offset), ty=Ty.L, op='stlrl')

        if spliced_depth > 0:
            depth_at2 = b.add(mir.tstate, lay.tstate_py_recursion_remaining_offset)
            b.store(b.add(b.load(depth_at2, ty=Ty.W), spliced_depth, ty=Ty.W), depth_at2, ty=Ty.W)

        for t in boxed_temps:
            b.sr_close(t)

        fl_ok, fl_slow = mir.cont(), mir.cont(cold=True)
        if eff_ret_kind == UNBOXED_RET_INT:
            b.jnz(b.cmp('csgtl', res, ScalarConst(UNBOXED_INT_OK_MIN), ty=Ty.W), fl_ok, fl_slow)
        elif eff_ret_kind in (UNBOXED_RET_FLOAT, UNBOXED_RET_MULTI):
            b.jnz(b.cmp('ceql', res, 0, ty=Ty.W), fl_ok, fl_slow)
        else:
            b.jnz(b.cmp('cugtl', res, FRAMELESS_RESUME, ty=Ty.W), fl_ok, fallback if await_coro else fl_slow)

        b.block(fl_ok)
        if ctor_inst is not None:
            ctor_bad = mir.cont(cold=True)
            b.jnz(b.cmp('ceql', res, id(None), ty=Ty.W), done, ctor_bad)
            b.block(ctor_bad, cold=True)
            if callouts.frameless is not None:
                b.call(assets.helper('ll_init_non_none_error'), [(Ty.L, res)], ty=None)
                callouts.frameless.emit_resume_exit(
                    state,
                    offset=op.instr.offset,
                    next_offset=FRAMELESS_THROW_LEAF,
                    pending_drop=ctor_inst,
                    is_leaf=True,
                )
            elif state.callee is not None:
                b.sr_close(ctor_inst)
                b.call(assets.helper('ll_init_non_none_error'), [(Ty.L, res)], ty=None)
                callouts.emit_pure_callee_raised(op.instr, state)
            else:
                callouts.call_out_side(op.instr, state, pop=n_in)
                b.call(assets.helper('ll_init_non_none_error'), [(Ty.L, res)], ty=None)
                b.sr_close(ctor_inst)
                self.close_active_inputs(state, n_in)
                b.jmp(self._exc.raised(op.instr, state, taken=n_in))
        else:
            if steals_inputs and not (isinstance(op, CallGetter) and post_done is not None and post_done != done):
                self.close_active_inputs(state, n_in)
            if eff_ret_kind not in (UNBOXED_RET_FLOAT, UNBOXED_RET_MULTI):
                b.store(res, mir.meet, ty=Ty.L)
            b.jmp(done)

        if not await_coro:
            b.block(fl_slow, cold=True)
            self.emit_frameless_resume_path(
                op,
                state,
                n_in,
                res,
                fallback=fallback,
                done=done,
                steals_inputs=steals_inputs,
                unboxed_ret_kind=eff_ret_kind,
                out_buf=out_buf,
                ctor_inst=ctor_inst,
                post_done=post_done,
            )

        return fallback
