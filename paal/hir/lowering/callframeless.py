"""
Shared call-window utilities and frameless / typed unboxed-int direct-call dispatch helpers.

Leaf module shared by `calls.py` (Python calls) and `callc.py` (C/builtin/record/lru calls) with zero cycles.
"""
import functools
import typing as ta

from ... import _rt
from ...cpy.layout import object_layout
from ...mir.nodes import Const as MirConst
from ...mir.nodes import Phi as MirPhi
from ...mir.nodes import Temp
from ...mir.nodes import Ty
from ...mir.nodes import Value as MirValue
from ...utils import check
from ..ir.ops import BoxInt
from ..ir.ops import Call
from ..ir.ops import CallBuiltin
from ..ir.ops import CallC
from ..ir.ops import Const
from ..ir.ops import LoadLocal
from ..ir.ops import MaterializeLocal
from ..ir.ops import VirtualBoundMethod
from ..ir.ops import VirtualRecord
from ..ir.ops import unpack_unboxed_sig
from ..ir.optraits import NO_RELEASE_STATIC_OPS
from ..ir.optraits import is_virtual_static_value
from ..ir.reps import Rep
from ..ir.states import FrameState
from ..ir.values import Value
from .entries import layout as entry_layout
from .framelessplan import FRAMELESS_CTOR_RESULT
from .framelessplan import FRAMELESS_DEOPT
from .framelessplan import FRAMELESS_RESUME
from .framelessplan import FRAMELESS_THROW_LEAF
from .framelessplan import UNBOXED_INT_DEOPT
from .framelessplan import UNBOXED_INT_OK_MIN
from .framelessplan import UNBOXED_RET_OBJ
from .framelessplan import is_s59_int
from .rules import Emitter


##


_OBJ = object_layout()
_LONG = _rt.get_long_layout()
_TYPE = _rt.get_type_layout()

_partial_inited = False


def ensure_partial_setup() -> None:
    global _partial_inited
    if not _partial_inited:
        _rt.partial_setup(functools.partial)
        _partial_inited = True


##
# Shared call-window & input-cleanup helpers


def call_window(e: Emitter, op: Call, *, taking: bool = False) -> tuple[FrameState, int, Temp]:
    """Bring the active frame in order for `op` and return its state, window size, and window slot address."""

    state = check.not_none(op.state)
    n_in = op.window
    e.call_out(op.instr, state, take=n_in if taking else 0)
    return state, n_in, e.stack_slot(state.active_depth() - n_in)


def load_ob_type(e: Emitter, obj: MirValue) -> MirValue:
    return e.b.load(e.b.add(obj, _TYPE['ob_type_offset']), ty=Ty.L)


def call_taking(e: Emitter, op: Call, helper: str, window: Temp, *more: tuple[Ty, MirValue]) -> MirValue:
    """
    One of the runtime's calls that take the window over (`rt_call_py`'s contract): the arguments moved into the
    callee's frame or given up, the frame's stack pointer below them, on an error too.
    """

    return check.not_none(e.b.call(
        e.helper(helper),
        [(Ty.L, e.tstate), (Ty.L, e.frame), (Ty.L, window), (Ty.W, MirConst(op.instr.oparg)), *more],
        ty=Ty.L,
    ))


def call_lending(e: Emitter, op: Call, window: Temp) -> MirValue:
    """The callable's vectorcall, the window lent to it (`ll_call`): the caller's still, whatever comes back."""

    return check.not_none(e.b.call(
        e.helper('ll_call'),
        [(Ty.L, e.tstate), (Ty.L, window), (Ty.W, MirConst(op.instr.oparg))],
        ty=Ty.L,
    ))


def call_result(e: Emitter, op: Call, state: FrameState, n_in: int, ref: MirValue, *, lent: bool) -> MirValue:
    e.consumed(state, n_in, popped=lent and not op.observed)
    if op.observed:
        e.left(state.active_depth() - n_in, op, ref)
    return ref


def emit_stop_iter_landing(
        e: Emitter,
        op: CallC | CallBuiltin,
        state: FrameState,
        out_slot: MirValue,
        rc: MirValue,
        error: str,
) -> MirValue:
    """
    Dispatch status `rc` from `ll_gen_send_val` / `ll_builtin_next1_val`:
      - `0`: yielded / next item in `*out_slot` (returns stolen stackref)
      - `1`: `StopIteration` return value in `*out_slot` -> verifies `frame_obj == NULL`, `breaker == entry_breaker`,
             watched deps, and (if `exc_needs_int`) exact `int` type before jumping directly to `op.landing`
             without allocating `StopIteration` or `PyTracebackObject`; falls back to `ll_set_stop_iteration` + `error`
      - `-1`: real exception raised -> jumps to `error`
    """

    b = e.b
    landing = check.not_none(op.landing)
    ok = e.cont()
    not_ok = e.cont(cold=True)
    stopped = e.cont()
    slow_stop = e.cont(cold=True)
    b.jnz(b.cmp('ceqw', rc, 0, ty=Ty.W), ok, not_ok)

    b.block(not_ok, cold=True)
    b.jnz(b.cmp('ceqw', rc, 1, ty=Ty.W), stopped, error)

    b.block(stopped)
    stop_val = b.load(out_slot, ty=Ty.L)
    chk_brk = e.cont()
    frame_obj = b.load(b.add(e.frame, _OBJ.frame_frame_obj_offset), ty=Ty.L)
    b.jnz_nonnull(frame_obj, slow_stop, chk_brk)
    b.block(chk_brk)
    breaker = b.load(b.add(e.tstate, _OBJ.tstate_eval_breaker_offset), ty=Ty.L, atomic='relaxed')
    chk_deps = e.cont()
    b.jnz(b.cmp('cnel', breaker, e.entry_breaker, ty=Ty.W), slow_stop, chk_deps)
    b.block(chk_deps)
    e.emit_deps_cold_check(slow_stop)
    if landing.exc_needs_int:
        is_int_ok = e.cont()
        b.jnz(b.cmp('ceql', load_ob_type(e, stop_val), MirConst(id(int)), ty=Ty.W), is_int_ok, slow_stop)
        b.block(is_int_ok)

    if landing.exc_value:
        e.land(landing, state, after_call_out=True, exc_val=b.sr_steal(stop_val))
    else:
        b.sr_close(b.sr_steal(stop_val))
        e.land(landing, state, after_call_out=True)

    b.block(slow_stop, cold=True)
    b.call(e.helper('ll_set_stop_iteration'), [(Ty.L, e.tstate), (Ty.L, stop_val)], ty=None)
    b.jmp(error)

    b.block(ok)
    return b.sr_steal(b.load(out_slot, ty=Ty.L))


def close_active_inputs(e: Emitter, state: FrameState, n_in: int) -> None:
    b = e.b
    stk = state.callee.stack if state.callee is not None else state.stack
    base = len(stk) - n_in
    drop_ids = {id(d) for d in state.drops}
    for entry in stk[base:]:
        v = entry.value

        if isinstance(v, VirtualBoundMethod):
            if id(v.args[0]) not in drop_ids:
                b.sr_xclose(e.val(v.args[0]))
            if v.obj_owned and id(v.args[1]) not in drop_ids:
                b.sr_xclose(e.val(v.args[1]))

        elif isinstance(v, VirtualRecord) and entry.owned and not entry.dup and v.owned_mask:
            for k, a in enumerate(v.args[1:]):
                if v.owned_mask & (1 << k):
                    b.sr_xclose(e.val(a))

        elif (
            entry.owned and
            not entry.dup and
            v.rep is Rep.REF and
            type(v) not in NO_RELEASE_STATIC_OPS
        ):
            b.sr_xclose(e.val(v))


def close_popped_inputs(e: Emitter, state: FrameState, base: int) -> None:
    b = e.b
    drop_ids = {id(d) for d in state.drops}
    for entry in state.stack[base:]:
        v = entry.value
        if isinstance(v, VirtualBoundMethod):
            if id(v.args[0]) not in drop_ids:
                b.sr_xclose(e.val(v.args[0]))
            if v.obj_owned and id(v.args[1]) not in drop_ids:
                b.sr_xclose(e.val(v.args[1]))

        elif isinstance(v, VirtualRecord) and entry.owned and not entry.dup and v.owned_mask:
            for k, a in enumerate(v.args[1:]):
                if v.owned_mask & (1 << k):
                    b.sr_xclose(e.val(a))

        elif (
            entry.owned and
            not entry.dup and
            v.rep is Rep.REF and
            type(v) not in NO_RELEASE_STATIC_OPS
        ):
            b.sr_xclose(e.val(v))


def check_pending_frame_obj(
        e: Emitter,
        op: Call,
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

    if e.frameless is None and state.callee is None and state.pending:
        b = e.b
        fo_ok, fo_leave = e.cont(cold=cold), e.cont(cold=True)
        frame_obj = b.load(b.add(e.frame, _OBJ.frame_frame_obj_offset), ty=Ty.L)
        b.jnz_nonnull(frame_obj, fo_leave, fo_ok)
        b.block(fo_leave, cold=True)
        e.emit_leave_after_call(op.instr, state, n_in, res_obj, taken=taken)
        b.block(fo_ok, cold=cold)


##
# Frameless & typed unboxed-int direct-call dispatch


def try_raw_int_arg(e: Emitter, a: Value) -> MirValue | None:
    """Extract a raw s59 `int64_t` MIR value for `a` without emitting any instructions, or `None`."""

    if a.rep is Rep.INT:
        return e.val(a)

    if isinstance(a, Const) and is_s59_int(a.obj):
        return MirConst(a.obj)

    if isinstance(a, BoxInt):
        return e.val(a.args[0])

    if isinstance(a, MaterializeLocal) and len(a.args) == 1 and a.args[0].rep is Rep.INT:
        return e.val(a.args[0])

    if isinstance(a, LoadLocal) and e.frameless is not None and e.frameless.is_unboxed_load(a):
        return e.frameless.arg_params[a.index]

    return None


def pick_unboxed_obj_sig(
        e: Emitter,
        state_addr: int,
        is_self: bool,
        call_args: list,
) -> int:
    """
    When calling a `Rep.REF`-returning callee whose `fast_unboxed_target` has `ret_kind == UNBOXED_RET_OBJ` and
    `arg_int_mask != 0`, return its `sig` if every masked arg already has a raw s59 `int64_t` available, else `0`.
    """

    cand_sig = (
        e.frameless.unboxed_sig
        if (is_self and e.frameless is not None) else
        e.state_unboxed_sig(state_addr)
    )
    if cand_sig <= 0:
        return 0

    arg_int_mask, ret_kind, nparams = unpack_unboxed_sig(cand_sig)
    if ret_kind != UNBOXED_RET_OBJ or arg_int_mask == 0 or nparams != len(call_args):
        return 0

    for i, a in enumerate(call_args):
        if ((arg_int_mask >> i) & 1) and try_raw_int_arg(e, a) is None:
            return 0

    return cand_sig


def prepare_frameless_call_args(
        e: Emitter,
        func_val: MirValue,
        call_args: list,
        arg_int_mask: int,
) -> tuple[list[tuple[Ty, MirValue]], list[MirValue]]:
    b = e.b
    cargs: list[tuple[Ty, MirValue]] = [(Ty.L, e.tstate), (Ty.L, func_val), (Ty.L, e.tid)]
    boxed_temps: list[MirValue] = []
    for arg_i, a in enumerate(call_args):
        if (arg_int_mask >> arg_i) & 1:
            cargs.append((Ty.L, check.not_none(try_raw_int_arg(e, a))))

        elif is_virtual_static_value(a):
            sr_tmp = e.materialize_virtual(a)
            boxed_temps.append(sr_tmp)
            cargs.append((Ty.L, b.sr_as_obj_borrow(sr_tmp)))

        elif a.rep is Rep.INT:
            raw_v = e.val(a)
            if isinstance(raw_v, MirConst) and -_OBJ.small_int_neg_count <= raw_v.value < _OBJ.small_int_pos_count:
                cargs.append((Ty.L, MirConst(_OBJ.small_int_addr(raw_v.value))))
            else:
                sr_tmp = b.sr_steal(e.box(raw_v, Rep.INT))
                boxed_temps.append(sr_tmp)
                cargs.append((Ty.L, b.sr_as_obj_borrow(sr_tmp)))

        elif a.rep is Rep.FLOAT:
            sr_tmp = b.sr_steal(e.box(e.val(a), Rep.FLOAT))
            boxed_temps.append(sr_tmp)
            cargs.append((Ty.L, b.sr_as_obj_borrow(sr_tmp)))

        elif a.rep is Rep.BOOL:
            cargs.append((Ty.L, b.sr_as_obj_borrow(e.bool_ref(e.val(a)))))

        else:
            cargs.append((Ty.L, e.obj(a)))

    return cargs, boxed_temps


def emit_cold_unbox_s59_after_finish(
        e: Emitter,
        op: Call,
        state: FrameState,
        n_in: int,
        res2: MirValue,
        made: ta.Sequence[MirValue],
        *,
        steals_inputs: bool,
        done: str,
) -> None:
    b = e.b
    if state.callee is not None:
        e.emit_leave_after_call(op.instr, state, n_in, res2)
        return

    # Inline-unbox compact s59 `int` so a cold deopt/resume inside an unboxed-int callee does not
    # eject a large framed caller back to the interpreter.
    ub_chk, ub_compact, ub_wide, ub_two, ub_ok, ub_fail = (e.cont(cold=True) for _ in range(6))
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
        close_active_inputs(e, state, n_in)
    e.end_call_out_side(op, None, made)
    b.store(raw_res, e.meet, ty=Ty.L)
    b.jmp(done)

    b.block(ub_fail, cold=True)
    e.emit_leave_after_call(op.instr, state, n_in, res2)


def emit_frameless_resume_path(
        e: Emitter,
        op: Call,
        state: FrameState,
        n_in: int,
        res: MirValue,
        *,
        fallback: str,
        done: str,
        steals_inputs: bool,
        unboxed_ret_int: bool,
        ctor_inst: MirValue | None = None,
) -> None:
    b = e.b
    fl_resume = e.cont(cold=True)
    deopt_val: MirValue = MirConst(UNBOXED_INT_DEOPT) if unboxed_ret_int else MirConst(FRAMELESS_DEOPT)
    b.jnz(b.cmp('ceql', res, deopt_val, ty=Ty.W), fallback, fl_resume)
    b.block(fl_resume, cold=True)

    if e.frameless is not None:
        fl_next = (
            state.callee.next_offset
            if state.callee is not None else
            e.frameless.next_offset_of(op.instr.offset)
        )
        if ctor_inst is not None and fl_next >= 0:
            fl_next |= FRAMELESS_CTOR_RESULT
        e.frameless.emit_resume_exit(
            state,
            offset=op.instr.offset,
            next_offset=fl_next,
            pending_drop=ctor_inst,
            pop_stack=n_in,
            is_leaf=False,
            close_popped=state.callee is None,
        )
        return

    made = e.call_out_side(op.instr, state, pop=n_in)
    res2 = check.not_none(b.call(
        e.helper('hir_frameless_finish'),
        [(Ty.L, e.tstate), (Ty.L, e.frame)],
        ty=Ty.L,
    ))
    res2_ok, res2_err = e.cont(cold=True), e.cont(cold=True)
    b.jnz_nonnull(res2, res2_ok, res2_err)
    b.block(res2_err, cold=True)
    if ctor_inst is not None:
        b.sr_close(ctor_inst)
    if state.callee is None:
        close_active_inputs(e, state, n_in)
    b.jmp(e.raised(op.instr, state, taken=n_in))

    b.block(res2_ok, cold=True)
    if ctor_inst is not None:
        r2_none, r2_bad = e.cont(cold=True), e.cont(cold=True)
        b.jnz(b.cmp('ceql', res2, id(None), ty=Ty.W), r2_none, r2_bad)
        b.block(r2_bad, cold=True)
        b.call(e.helper('ll_init_non_none_error'), [(Ty.L, res2)], ty=None)
        b.jmp(res2_err)
        b.block(r2_none, cold=True)
        check_pending_frame_obj(e, op, state, n_in, b.sr_as_obj_borrow(ctor_inst), taken=False, cold=True)
        e.end_call_out_side(op, ctor_inst, made)
        b.jmp(done)
        return

    check_pending_frame_obj(e, op, state, n_in, res2, taken=False, cold=True)
    if unboxed_ret_int:
        emit_cold_unbox_s59_after_finish(e, op, state, n_in, res2, made, steals_inputs=steals_inputs, done=done)
    else:
        if steals_inputs:
            close_active_inputs(e, state, n_in)
        e.end_call_out_side(op, b.sr_steal(res2), made)
        b.store(res2, e.meet, ty=Ty.L)
        b.jmp(done)


def _emit_frameless_target_guards(
        e: Emitter,
        func_val: MirValue,
        *,
        state_addr: int,
        code_addr: int | None,
        is_function: bool,
        unboxed_sig: int,
        fallback: str,
) -> tuple[MirValue, int]:
    b = e.b
    lay = entry_layout()
    arg_int_mask = 0
    if unboxed_sig:
        arg_int_mask, _, _ = unpack_unboxed_sig(unboxed_sig)
        ub_tgt = b.load(b.add(b.copy(state_addr), lay.code_state_fast_unboxed_offset), ty=Ty.L, op='ldarl')
        has_ub = e.cont()
        b.jnz_nonnull(ub_tgt, has_ub, fallback)
        b.block(has_ub)
        sig_val = b.load(b.add(ub_tgt, lay.unboxed_target_sig_offset), ty=Ty.L)
        sig_ok = e.cont()
        b.jnz(b.cmp('ceql', sig_val, unboxed_sig, ty=Ty.W), sig_ok, fallback)
        b.block(sig_ok)
        fast_fn = b.load(b.add(ub_tgt, lay.unboxed_target_entry_offset), ty=Ty.L)
    else:
        fast_fn = b.load(b.add(b.copy(state_addr), lay.code_state_fast_frameless_offset), ty=Ty.L, op='ldarl')
        has_fast = e.cont()
        b.jnz_nonnull(fast_fn, has_fast, fallback)
        b.block(has_fast)

    brk = b.load(b.add(e.tstate, _OBJ.tstate_eval_breaker_offset), ty=Ty.L, atomic='relaxed')
    brk_ok = e.cont()
    b.jnz(b.cmp('ceql', brk, e.entry_breaker, ty=Ty.W), brk_ok, fallback)
    b.block(brk_ok)

    if code_addr is not None:
        if not is_function:
            is_fn = e.cont()
            b.jnz(b.cmp('ceql', load_ob_type(e, func_val), _OBJ.function_type_addr, ty=Ty.W), is_fn, fallback)
            b.block(is_fn)

        code = b.load(b.add(func_val, _OBJ.function_code_offset), ty=Ty.L)
        code_ok = e.cont()
        b.jnz(b.cmp('ceql', code, code_addr, ty=Ty.W), code_ok, fallback)
        b.block(code_ok)

    vc = b.load(b.add(func_val, lay.function_vectorcall_offset), ty=Ty.L, atomic='relaxed')
    vc_ok, vc_rt = e.cont(), e.cont(cold=True)
    b.jnz(b.cmp('ceql', vc, lay.function_default_vectorcall_addr, ty=Ty.W), vc_ok, vc_rt)
    b.block(vc_rt, cold=True)
    b.jnz(b.cmp('ceql', vc, lay.function_rt_vectorcall_addr, ty=Ty.W), vc_ok, fallback)
    b.block(vc_ok)

    return fast_fn, arg_int_mask


def emit_frameless_prefix(
        e: Emitter,
        op: Call,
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
        ctor_inst: MirValue | None = None,
) -> str:
    """
    Emit the fast register-passing frameless (or typed unboxed-int frameless) call path before `e.call_out`.
    On normal return (`res > FRAMELESS_RESUME`, or `res >s UNBOXED_INT_OK_MIN` when `unboxed_ret_int`), stores `res`
    into `e.meet` and jumps to `done` with zero caller stack flush, zero `hir_push_callee`, and zero
    `_PyInterpreterFrame`.
    Returns the cold `fallback` label for callers to emit the normal framed call path (or frameless deopt).
    """

    b = e.b
    lay = entry_layout()
    fallback = e.cont(cold=True)

    fast_fn, arg_int_mask = _emit_frameless_target_guards(
        e,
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
        depth_at = b.add(e.tstate, lay.tstate_py_recursion_remaining_offset)
        cur_rem = b.load(depth_at, ty=Ty.W)
        rem_ok = e.cont()
        b.jnz(b.cmp('csgtw', cur_rem, spliced_depth, ty=Ty.W), rem_ok, fallback)
        b.block(rem_ok)

    cargs, boxed_temps = prepare_frameless_call_args(e, func_val, call_args, arg_int_mask)

    if spliced_depth > 0:
        b.store(b.sub(check.not_none(cur_rem), spliced_depth, ty=Ty.W), check.not_none(depth_at), ty=Ty.W)

    # Design A framed->frameless tracking: ONLY at the outermost framed->frameless boundary (`e.frameless is None`).
    # Frameless->frameless calls emit zero tracking instructions because `fl_depth >= 1` is already held by the frame.
    fl_tcs: MirValue | None = None
    fl_prev_s: MirValue | None = None
    if e.frameless is None:
        fl_tcs = e.thread_code_state
        fl_state_at = b.add(fl_tcs, lay.tcs_fl_state_offset)
        fl_prev_s = b.load(fl_state_at, ty=Ty.L, atomic='relaxed')
        b.store(b.add(fl_prev_s, 1), fl_state_at, ty=Ty.L, op='stlrl')

    res = check.not_none(b.call(fast_fn, cargs, ty=Ty.L))

    if fl_tcs is not None and fl_prev_s is not None:
        fl_is_zero = b.cmp('ceql', b.and_(fl_prev_s, lay.tcs_fl_depth_mask), 0, ty=Ty.L)
        fl_next_s = b.add(fl_prev_s, b.shl(fl_is_zero, lay.tcs_fl_epoch_shift))
        b.store(fl_next_s, b.add(fl_tcs, lay.tcs_fl_state_offset), ty=Ty.L, op='stlrl')

    if spliced_depth > 0:
        depth_at2 = b.add(e.tstate, lay.tstate_py_recursion_remaining_offset)
        b.store(b.add(b.load(depth_at2, ty=Ty.W), spliced_depth, ty=Ty.W), depth_at2, ty=Ty.W)

    for t in boxed_temps:
        b.sr_close(t)

    fl_ok, fl_slow = e.cont(), e.cont(cold=True)
    if unboxed_ret_int:
        b.jnz(b.cmp('csgtl', res, MirConst(UNBOXED_INT_OK_MIN), ty=Ty.W), fl_ok, fl_slow)
    else:
        b.jnz(b.cmp('cugtl', res, FRAMELESS_RESUME, ty=Ty.W), fl_ok, fallback if await_coro else fl_slow)

    b.block(fl_ok)
    if ctor_inst is not None:
        ctor_bad = e.cont(cold=True)
        b.jnz(b.cmp('ceql', res, id(None), ty=Ty.W), done, ctor_bad)
        b.block(ctor_bad, cold=True)
        if e.frameless is not None:
            b.call(e.helper('ll_init_non_none_error'), [(Ty.L, res)], ty=None)
            e.frameless.emit_resume_exit(
                state,
                offset=op.instr.offset,
                next_offset=FRAMELESS_THROW_LEAF,
                pending_drop=ctor_inst,
                is_leaf=True,
            )
        elif state.callee is not None:
            b.sr_close(ctor_inst)
            b.call(e.helper('ll_init_non_none_error'), [(Ty.L, res)], ty=None)
            e.emit_pure_callee_raised(op.instr, state)
        else:
            e.call_out_side(op.instr, state, pop=n_in)
            b.call(e.helper('ll_init_non_none_error'), [(Ty.L, res)], ty=None)
            b.sr_close(ctor_inst)
            close_active_inputs(e, state, n_in)
            b.jmp(e.raised(op.instr, state, taken=n_in))
    else:
        if steals_inputs:
            close_active_inputs(e, state, n_in)
        b.store(res, e.meet, ty=Ty.L)
        b.jmp(done)

    if not await_coro:
        b.block(fl_slow, cold=True)
        emit_frameless_resume_path(
            e,
            op,
            state,
            n_in,
            res,
            fallback=fallback,
            done=done,
            steals_inputs=steals_inputs,
            unboxed_ret_int=unboxed_ret_int,
            ctor_inst=ctor_inst,
        )

    return fallback
