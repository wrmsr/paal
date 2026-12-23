"""
Python call dispatch lowering rules (`Call`, `CallGetter`, `CallKnown`, `CallBound`, `CallEx`, `ResolveMethod`,
`CheckBreaker`).

Companion modules:
- `typechecks.py`: `TypeOf`, `IsInstance*`, `IsSubclass*`, `WeakrefGet`, `WeakrefNew`
- `callframeless.py`: shared call-window helpers & frameless/unboxed direct-call prefix dispatch
- `callc.py`: `CallC`, `CallLruCache`, `CallBuiltin`, `CallRecord`, `CallMapCtor`
"""
from ... import _rt
from ...cpy.layout import object_layout
from ...mir.nodes import Const as MirConst
from ...mir.nodes import Ty
from ...mir.nodes import Value as MirValue
from ...utils import check
from ..ir.ops import Call
from ..ir.ops import CallBound
from ..ir.ops import CallEx
from ..ir.ops import CallGetter
from ..ir.ops import CallKnown
from ..ir.ops import CheckBreaker
from ..ir.ops import ResolveMethod
from ..ir.reps import Rep
from ..ir.states import FrameState
from .callframeless import call_result
from .callframeless import call_taking
from .callframeless import call_window
from .callframeless import check_pending_frame_obj
from .callframeless import close_active_inputs
from .callframeless import close_popped_inputs
from .callframeless import emit_frameless_prefix
from .callframeless import emit_frameless_resume_path
from .callframeless import ensure_partial_setup as _ensure_partial_setup  # noqa: F401
from .callframeless import load_ob_type
from .callframeless import pick_unboxed_obj_sig
from .callframeless import prepare_frameless_call_args
from .entries import CALL_BOUND
from .entries import CALL_FOUND
from .entries import CALL_KNOWN
from .entries import CALL_VEC
from .framelessplan import FRAMELESS_MAX_ARGS
from .framelessplan import FRAMELESS_RESUME
from .framelessplan import FRAMELESS_SOFT_DEOPT
from .rules import Emitter
from .rules import lowers


##


_OBJ = object_layout()


##
# General & getter Python calls


@lowers(CallGetter)
def _call_getter(e: Emitter, op: CallGetter) -> MirValue | None:
    b = e.b
    state = check.not_none(op.state)
    e.call_out(op.instr, state, take=1)
    res = check.not_none(b.call(
        e.helper('ll_call_getter'),
        [
            (Ty.L, e.tstate),
            (Ty.L, e.frame),
            (Ty.L, e.stack_slot(state.active_depth() - 1)),
            (Ty.L, b.copy(op.func_addr)),
            (Ty.L, b.copy(op.state_addr)),
        ],
        ty=Ty.L,
    ))
    ok = e.cont()
    b.jnz_nonnull(res, ok, e.raised(op.instr, state, taken=1))
    b.block(ok)
    ref = b.sr_steal(res)
    e.consumed(state, 1)
    if op.observed:
        e.left(state.active_depth() - 1, op, ref)
    return ref


def _emit_call_dynamic_frameless(e: Emitter, op: Call) -> MirValue:
    b = e.b
    fl = check.not_none(e.frameless)
    state = check.not_none(op.state)
    n_in = op.window
    call_args = list(op.args[2:])
    nargs = len(call_args)

    fast_fn = check.not_none(b.call(
        e.helper('ll_resolve_frameless_call'),
        [
            (Ty.L, e.tstate),
            (Ty.L, e.entry_breaker),
            (Ty.L, e.obj(op.args[0])),
            (Ty.W, MirConst(nargs)),
            (Ty.L, e.scratch),
            (Ty.L, b.add(e.scratch, 8)),
        ],
        ty=Ty.L,
    ))
    has_fn, hard_fb, soft_fb, done = e.cont(), e.cont(cold=True), e.cont(cold=True), e.cont()
    check_soft = e.cont(cold=True)
    b.jnz(b.cmp('cugtl', fast_fn, 1, ty=Ty.W), has_fn, check_soft)

    b.block(check_soft, cold=True)
    b.jnz(b.cmp('ceql', fast_fn, 1, ty=Ty.W), soft_fb, hard_fb)

    b.block(soft_fb, cold=True)
    fl.emit_resume_exit(state, offset=op.instr.offset, next_offset=FRAMELESS_SOFT_DEOPT, is_leaf=True)

    b.block(hard_fb, cold=True)
    fl.emit_resume_exit(state, offset=op.instr.offset, is_leaf=True)

    b.block(has_fn)
    func_val = b.load(e.scratch, ty=Ty.L)
    self_val = b.load(b.add(e.scratch, 8), ty=Ty.L)
    cargs_plain, boxed_temps = prepare_frameless_call_args(e, func_val, call_args, 0)
    if nargs < FRAMELESS_MAX_ARGS:
        plain_lbl, meth_lbl, after_call = e.cont(), e.cont(), e.cont()
        b.jnz_nonnull(self_val, meth_lbl, plain_lbl)
        b.block(plain_lbl)
        b.store(check.not_none(b.call(fast_fn, cargs_plain, ty=Ty.L)), e.meet, ty=Ty.L)
        b.jmp(after_call)
        b.block(meth_lbl)
        cargs_meth = [cargs_plain[0], cargs_plain[1], cargs_plain[2], (Ty.L, self_val), *cargs_plain[3:]]
        b.store(check.not_none(b.call(fast_fn, cargs_meth, ty=Ty.L)), e.meet, ty=Ty.L)
        b.jmp(after_call)
        b.block(after_call)
        res = b.load(e.meet, ty=Ty.L)
    else:
        res = check.not_none(b.call(fast_fn, cargs_plain, ty=Ty.L))

    for t in boxed_temps:
        b.sr_close(t)

    fl_ok, fl_slow = e.cont(), e.cont(cold=True)
    b.jnz(b.cmp('cugtl', res, FRAMELESS_RESUME, ty=Ty.W), fl_ok, fl_slow)

    b.block(fl_ok)
    close_active_inputs(e, state, n_in)
    b.store(res, e.meet, ty=Ty.L)
    b.jmp(done)

    b.block(fl_slow, cold=True)
    emit_frameless_resume_path(
        e,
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
    return call_result(e, op, state, n_in, b.sr_steal(b.load(e.meet, ty=Ty.L)), lent=False)


@lowers(Call)
def _call(e: Emitter, op: Call) -> MirValue | None:
    if e.frameless is not None:
        return _emit_call_dynamic_frameless(e, op)

    b = e.b
    state, n_in, window = call_window(e, op, taking=True)
    if op.vectorcall:
        res = call_taking(e, op, 'll_call_vectorcall', window, (Ty.L, b.copy(op.vectorcall)))

    elif not op.kw and e.has_helper(CALL_FOUND):
        res = call_taking(e, op, CALL_FOUND, window, (Ty.L, e.tid))

    else:
        res = call_taking(e, op, 'rt_call_kw_py' if op.kw else 'rt_call_py', window)

    ok = e.cont()
    b.jnz_nonnull(res, ok, e.raised(op.instr, state, taken=n_in))
    b.block(ok)
    check_pending_frame_obj(e, op, state, n_in, res, taken=True, cold=False)
    return call_result(e, op, state, n_in, b.sr_steal(res), lent=False)


##
# Known Python function calls


def _emit_call_known_unboxed_or_coro(
        e: Emitter,
        op: CallKnown,
        state: FrameState,
        n_in: int,
        callee: MirValue,
) -> MirValue:
    b = e.b
    is_ub_int = not op.await_coro
    call_args = [op.args[1], *op.args[2:]] if op.has_self else list(op.args[2:])
    if is_ub_int and e.frameless is None and e.has_held_from(len(state.stack) - n_in):
        depth = len(state.stack) - n_in
        e.set_sp(depth)
        e.forget_from(depth)

    done = e.cont()
    fallback = emit_frameless_prefix(
        e,
        op,
        state,
        n_in,
        callee,
        call_args,
        state_addr=op.state_addr,
        code_addr=None if e.is_watched(op) else op.code_addr,
        is_function=op.is_function,
        steals_inputs=True,
        done=done,
        await_coro=op.await_coro,
        unboxed_sig=op.unboxed_sig if is_ub_int else 0,
        unboxed_ret_int=is_ub_int,
    )
    b.block(fallback, cold=True)
    if e.frameless is not None:
        e.frameless.emit_resume_exit(state, offset=op.instr.offset, is_leaf=True)
    else:
        b.jmp(e.leave(state))

    b.block(done)
    raw_out = b.load(e.meet, ty=Ty.L)
    return raw_out if is_ub_int else b.sr_steal(raw_out)


def _emit_call_known_frameless(
        e: Emitter,
        op: CallKnown,
        state: FrameState,
        n_in: int,
        callee: MirValue,
) -> MirValue | None:
    b = e.b
    call_args = [op.args[1], *op.args[2:]] if op.has_self else list(op.args[2:])
    ub_sig = pick_unboxed_obj_sig(e, op.state_addr, op.code_addr == id(e.code), call_args)
    done = e.cont()
    fallback = emit_frameless_prefix(
        e,
        op,
        state,
        n_in,
        callee,
        call_args,
        state_addr=op.state_addr,
        code_addr=None if e.is_watched(op) else op.code_addr,
        is_function=op.is_function,
        steals_inputs=state.callee is None,
        done=done,
        unboxed_sig=ub_sig,
    )
    b.block(fallback, cold=True)

    if e.frameless is not None:
        e.frameless.emit_resume_exit(state, offset=op.instr.offset, is_leaf=True)
    else:
        made = e.call_out_side(op.instr, state, take=n_in)
        window = e.stack_slot(state.active_depth() - n_in)

        if e.is_watched(op):
            helper = CALL_KNOWN if e.has_helper(CALL_KNOWN) else 'll_call_known'
            more_w: list[tuple[Ty, MirValue]] = [(Ty.L, b.copy(op.state_addr))]
            if helper == CALL_KNOWN:
                more_w.append((Ty.L, e.tid))
            res = call_taking(e, op, helper, window, *more_w)
            ok = e.cont(cold=True)
            b.jnz_nonnull(res, ok, e.raised(op.instr, state, taken=n_in))
            b.block(ok, cold=True)
            check_pending_frame_obj(e, op, state, n_in, res, taken=True, cold=True)
            e.end_call_out_side(op, b.sr_steal(res), made)
            b.store(res, e.meet, ty=Ty.L)
            b.jmp(done)
        else:
            general = e.cont(cold=True)
            fb_done = e.cont(cold=True)
            if not op.is_function:
                is_fn = e.cont(cold=True)
                b.jnz(b.cmp('ceql', load_ob_type(e, callee), _OBJ.function_type_addr, ty=Ty.W), is_fn, general)
                b.block(is_fn, cold=True)

            code = b.load(b.add(callee, _OBJ.function_code_offset), ty=Ty.L)
            known = e.cont(cold=True)
            b.jnz(b.cmp('ceql', code, op.code_addr, ty=Ty.W), known, general)
            for lbl, hname, pinned in (
                (known, CALL_KNOWN if e.has_helper(CALL_KNOWN) else 'll_call_known', True),
                (general, 'rt_call_py', False),
            ):
                b.block(lbl, cold=True)
                more_f: list[tuple[Ty, MirValue]] = [(Ty.L, b.copy(op.state_addr))] if pinned else []
                if hname == CALL_KNOWN:
                    more_f.append((Ty.L, e.tid))
                res = call_taking(e, op, hname, window, *more_f)
                ok = e.cont(cold=True)
                b.jnz_nonnull(res, ok, e.raised(op.instr, state, taken=n_in))
                b.block(ok, cold=True)
                b.store(res, e.meet, ty=Ty.L)
                b.jmp(fb_done)

            b.block(fb_done, cold=True)
            res_fb = b.load(e.meet, ty=Ty.L)
            check_pending_frame_obj(e, op, state, n_in, res_fb, taken=True, cold=True)
            e.end_call_out_side(op, b.sr_steal(res_fb), made)
            b.jmp(done)

    b.block(done)
    return call_result(e, op, state, n_in, b.sr_steal(b.load(e.meet, ty=Ty.L)), lent=False)


@lowers(CallKnown)
def _call_known(e: Emitter, op: CallKnown) -> MirValue | None:
    b = e.b
    callee = e.obj(op.args[0])
    state = check.not_none(op.state)
    n_in = op.window
    total_args = op.instr.oparg + (1 if op.has_self else 0)

    if op.await_coro or (op.unboxed_sig and op.rep is Rep.INT):
        return _emit_call_known_unboxed_or_coro(e, op, state, n_in, callee)

    can_try_fl = (
        e.direct_entries and
        op.exact and
        not op.is_generator and
        op.self_known and
        not op.observed and
        0 <= total_args <= FRAMELESS_MAX_ARGS and
        (e.frameless is not None or state.callee is not None or not e.has_held_from(len(state.stack) - n_in)) and
        (e.frameless is not None or op.code_addr == id(e.code) or _rt.state_frameless_status(op.state_addr) != -1)
    )
    if can_try_fl:
        return _emit_call_known_frameless(e, op, state, n_in, callee)

    state, n_in, window = call_window(e, op, taking=True)
    if e.is_watched(op) and (not op.exact or op.self_known):
        if op.exact:
            if not op.is_generator and e.has_helper(CALL_KNOWN):
                res = call_taking(e, op, CALL_KNOWN, window, (Ty.L, b.copy(op.state_addr)), (Ty.L, e.tid))
            else:
                res = call_taking(e, op, 'll_call_known', window, (Ty.L, b.copy(op.state_addr)))
        else:
            res = call_taking(e, op, 'll_call_known_defaults', window, (Ty.L, b.copy(op.state_addr)))

        ok = e.cont()
        b.jnz_nonnull(res, ok, e.raised(op.instr, state, taken=n_in))
        b.block(ok)
        check_pending_frame_obj(e, op, state, n_in, res, taken=True, cold=False)
        return call_result(e, op, state, n_in, b.sr_steal(res), lent=False)

    general = e.cont(cold=True)
    done = e.cont()
    if e.is_watched(op):
        known = e.cont()
        binds = e.cont(cold=True)
        no_self = b.cmp('ceql', e.val(op.args[1]), b.sr_null(), ty=Ty.W)
        b.jnz(b.cmp('ceqw', no_self, 0 if op.has_self else 1, ty=Ty.W), known, binds)
        arms: list[tuple[str, bool, str, bool]] = [
            (known, False, 'll_call_known', True),
            (binds, True, 'll_call_known_defaults', True),
        ]
    else:
        if not op.is_function:
            is_function = e.cont()
            b.jnz(b.cmp('ceql', load_ob_type(e, callee), _OBJ.function_type_addr, ty=Ty.W), is_function, general)
            b.block(is_function)

        code = b.load(b.add(callee, _OBJ.function_code_offset), ty=Ty.L)
        right_code = b.cmp('ceql', code, op.code_addr, ty=Ty.W)
        arms = []

        if op.exact:
            known = e.cont()
            if op.self_known:
                b.jnz(right_code, known, general)
            else:
                is_code = e.cont()
                binds = e.cont(cold=True)
                b.jnz(right_code, is_code, general)
                b.block(is_code)
                no_self = b.cmp('ceql', e.val(op.args[1]), b.sr_null(), ty=Ty.W)
                b.jnz(b.cmp('ceqw', no_self, 0 if op.has_self else 1, ty=Ty.W), known, binds)
                arms.append((binds, True, 'll_call_known_defaults', True))

            arms.insert(0, (known, False, 'll_call_known', True))
        else:
            binds = e.cont()
            b.jnz(right_code, binds, general)
            arms.append((binds, False, 'll_call_known_defaults', True))

        arms.append((general, True, 'rt_call_py', False))

    for label, cold, helper, pinned in arms:
        b.block(label, cold=cold)
        more: list[tuple[Ty, MirValue]] = [(Ty.L, b.copy(op.state_addr))] if pinned else []
        if helper == 'll_call_known' and not op.is_generator and e.has_helper(CALL_KNOWN):
            helper = CALL_KNOWN
            more.append((Ty.L, e.tid))

        res = call_taking(e, op, helper, window, *more)
        ok = e.cont(cold=cold)
        b.jnz_nonnull(res, ok, e.raised(op.instr, state, taken=n_in))
        b.block(ok, cold=cold)
        b.store(res, e.meet, ty=Ty.L)
        b.jmp(done)

    b.block(done)
    res_done = b.load(e.meet, ty=Ty.L)
    check_pending_frame_obj(e, op, state, n_in, res_done, taken=True, cold=False)
    return call_result(e, op, state, n_in, b.sr_steal(res_done), lent=False)


##
# Method resolution, bound calls, CallEx, and eval-breaker check


@lowers(ResolveMethod)
def _resolve_method(e: Emitter, op: ResolveMethod) -> MirValue | None:
    b = e.b
    state = check.not_none(op.state)
    res = check.not_none(b.call(
        e.helper('ll_resolve_method'),
        [(Ty.L, e.obj(op.args[0])), (Ty.L, e.obj(op.args[1])), (Ty.L, e.tid)],
        ty=Ty.L,
    ))
    e.must(b.cmp('cnel', res, 0, ty=Ty.W), state)
    return b.sr_steal(res)


def _emit_call_bound_helper(e: Emitter, op: CallBound, nparams: int) -> MirValue:
    b = e.b
    for k, a in enumerate(op.args):
        b.store(e.val(a), b.add(e.scratch, 8 * k), ty=Ty.L)

    if e.has_helper(CALL_BOUND):
        return check.not_none(b.call(
            e.helper(CALL_BOUND),
            [
                (Ty.L, e.tstate),
                (Ty.L, e.frame),
                (Ty.L, e.scratch),
                (Ty.W, MirConst(nparams)),
                (Ty.L, b.copy(op.state_addr)),
                (Ty.L, e.tid),
            ],
            ty=Ty.L,
        ))

    return check.not_none(b.call(
        e.helper('ll_call_bound'),
        [
            (Ty.L, e.tstate),
            (Ty.L, e.frame),
            (Ty.L, e.scratch),
            (Ty.W, MirConst(nparams)),
            (Ty.L, b.copy(op.state_addr)),
        ],
        ty=Ty.L,
    ))


def _emit_call_bound_frameless(
        e: Emitter,
        op: CallBound,
        state: FrameState,
        n_in: int,
        base: int,
        nparams: int,
) -> MirValue:
    b = e.b
    call_args = list(op.args[1:])
    ctor_inst = e.val(op.args[1]) if op.ctor else None
    ub_sig = (
        0
        if op.ctor else
        pick_unboxed_obj_sig(e, op.state_addr, op.state_addr == _rt.code_state_addr(e.code), call_args)
    )
    done = e.cont()
    fallback = emit_frameless_prefix(
        e,
        op,
        state,
        n_in,
        e.obj(op.args[0]),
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

    if e.frameless is not None:
        e.frameless.emit_resume_exit(
            state,
            offset=op.instr.offset,
            pending_drop=ctor_inst,
            is_leaf=True,
        )
    else:
        made = e.call_out_side(op.instr, state, pop=n_in)
        res = _emit_call_bound_helper(e, op, nparams)
        ok, err = e.cont(cold=True), e.cont(cold=True)
        b.jnz_nonnull(res, ok, err)
        b.block(err, cold=True)
        if ctor_inst is not None:
            b.sr_close(ctor_inst)
        if state.callee is None:
            close_popped_inputs(e, state, base)
        b.jmp(e.raised(op.instr, state, taken=n_in))

        b.block(ok, cold=True)
        if ctor_inst is not None:
            fb_none, fb_bad = e.cont(cold=True), e.cont(cold=True)
            b.jnz(b.cmp('ceql', res, id(None), ty=Ty.W), fb_none, fb_bad)
            b.block(fb_bad, cold=True)
            b.call(e.helper('ll_init_non_none_error'), [(Ty.L, res)], ty=None)
            b.jmp(err)
            b.block(fb_none, cold=True)
            check_pending_frame_obj(e, op, state, n_in, b.sr_as_obj_borrow(ctor_inst), taken=False, cold=True)
            e.end_call_out_side(op, ctor_inst, made)
            b.jmp(done)
        else:
            check_pending_frame_obj(e, op, state, n_in, res, taken=False, cold=True)
            e.end_call_out_side(op, b.sr_steal(res), made)
            b.store(res, e.meet, ty=Ty.L)
            b.jmp(done)

    b.block(done)
    out = ctor_inst if ctor_inst is not None else b.sr_steal(b.load(e.meet, ty=Ty.L))
    return call_result(e, op, state, n_in, out, lent=False)


@lowers(CallBound)
def _call_bound(e: Emitter, op: CallBound) -> MirValue | None:
    b = e.b
    state = check.not_none(op.state)
    n_in = op.window
    base = state.active_depth() - n_in
    nparams = len(op.args) - 1

    if op.unboxed_sig and op.rep is Rep.INT:
        call_args = list(op.args[1:])
        if e.frameless is None and e.has_held_from(len(state.stack) - n_in):
            depth = len(state.stack) - n_in
            e.set_sp(depth)
            e.forget_from(depth)

        done = e.cont()
        fallback = emit_frameless_prefix(
            e,
            op,
            state,
            n_in,
            e.obj(op.args[0]),
            call_args,
            state_addr=op.state_addr,
            code_addr=None,
            is_function=True,
            steals_inputs=False,
            done=done,
            unboxed_sig=op.unboxed_sig,
            unboxed_ret_int=True,
        )
        b.block(fallback, cold=True)
        if e.frameless is not None:
            e.frameless.emit_resume_exit(state, offset=op.instr.offset, is_leaf=True)
        else:
            b.jmp(e.leave(state))
        b.block(done)
        return b.load(e.meet, ty=Ty.L)

    can_try_fl = (
        e.direct_entries and
        not op.observed and
        0 <= nparams <= FRAMELESS_MAX_ARGS and
        (e.frameless is not None or state.callee is not None or not e.has_held_from(len(state.stack) - n_in)) and
        (
            e.frameless is not None or
            op.state_addr == _rt.code_state_addr(e.code) or
            _rt.state_frameless_status(op.state_addr) != -1
        )
    )
    if can_try_fl:
        return _emit_call_bound_frameless(e, op, state, n_in, base, nparams)

    e.call_out(op.instr, state, pop=n_in)
    res = _emit_call_bound_helper(e, op, nparams)
    ok = e.cont()
    err = e.cont(cold=True)
    b.jnz_nonnull(res, ok, err)
    b.block(err, cold=True)
    if op.ctor:
        b.sr_close(e.val(op.args[1]))
    if state.callee is None:
        close_popped_inputs(e, state, base)
    b.jmp(e.raised(op.instr, state, taken=n_in))
    b.block(ok)

    if op.ctor:
        is_none = e.cont()
        bad_ret = e.cont(cold=True)
        b.jnz(b.cmp('ceql', res, id(None), ty=Ty.W), is_none, bad_ret)
        b.block(bad_ret, cold=True)
        b.call(e.helper('ll_init_non_none_error'), [(Ty.L, res)], ty=None)
        b.jmp(err)
        b.block(is_none)
        out = e.val(op.args[1])
    else:
        check_pending_frame_obj(e, op, state, n_in, res, taken=False, cold=False)
        out = b.sr_steal(res)

    return call_result(e, op, state, n_in, out, lent=False)


@lowers(CallEx)
def _call_ex(e: Emitter, op: CallEx) -> MirValue | None:
    b = e.b
    state = check.not_none(op.state)
    n_in = op.window
    base = state.active_depth() - n_in

    if op.virtual:
        e.call_out(op.instr, state, pop=n_in)
        for k, a in enumerate(op.args):
            b.store(e.val(a), b.add(e.scratch, 8 * k), ty=Ty.L)

        if e.has_helper(CALL_VEC):
            res = check.not_none(b.call(
                e.helper(CALL_VEC),
                [
                    (Ty.L, e.tstate),
                    (Ty.L, e.frame),
                    (Ty.L, e.scratch),
                    (Ty.W, MirConst(len(op.args) - 1)),
                    (Ty.L, e.tid),
                ],
                ty=Ty.L,
            ))
        else:
            res = check.not_none(b.call(
                e.helper('rt_call_vec'),
                [
                    (Ty.L, e.tstate),
                    (Ty.L, e.frame),
                    (Ty.L, e.scratch),
                    (Ty.W, MirConst(len(op.args) - 1)),
                ],
                ty=Ty.L,
            ))

        ok, err = e.cont(), e.cont(cold=True)
        b.jnz_nonnull(res, ok, err)
        b.block(err, cold=True)
        if state.callee is None:
            close_popped_inputs(e, state, base)
        b.jmp(e.raised(op.instr, state, taken=n_in))
        b.block(ok)
        return call_result(e, op, state, n_in, b.sr_steal(res), lent=False)

    if op.bound:
        e.call_out(op.instr, state, pop=n_in)
        for k, a in enumerate(op.args):
            b.store(e.val(a), b.add(e.scratch, 8 * k), ty=Ty.L)
        res = check.not_none(b.call(
            e.helper('rt_call_ex'),
            [(Ty.L, e.tstate), (Ty.L, e.frame), (Ty.L, e.scratch)],
            ty=Ty.L,
        ))
        ok, err = e.cont(), e.cont(cold=True)
        b.jnz_nonnull(res, ok, err)
        b.block(err, cold=True)
        if state.callee is None:
            close_popped_inputs(e, state, base)
        b.jmp(e.raised(op.instr, state, taken=n_in))
        b.block(ok)
        return call_result(e, op, state, n_in, b.sr_steal(res), lent=False)

    e.call_out(op.instr, state, take=0)
    window = e.stack_slot(base)
    res = check.not_none(b.call(
        e.helper('rt_call_ex'),
        [(Ty.L, e.tstate), (Ty.L, e.frame), (Ty.L, window)],
        ty=Ty.L,
    ))
    ok = e.cont()
    b.jnz_nonnull(res, ok, e.raised(op.instr, state, taken=0))
    b.block(ok)
    return call_result(e, op, state, n_in, b.sr_steal(res), lent=True)


@lowers(CheckBreaker)
def _check_breaker(e: Emitter, op: CheckBreaker) -> MirValue | None:
    b = e.b
    state = check.not_none(op.state)
    breaker = b.load(b.add(e.tstate, _OBJ.tstate_eval_breaker_offset), ty=Ty.L, atomic='relaxed')
    cont = e.cont()
    leave = e.leave(state)
    if e.frameless is not None or (state.callee is None and state.pending):
        b.jnz(b.cmp('cnel', breaker, e.entry_breaker, ty=Ty.W), leave, cont)
        b.block(cont)
        return None

    moved, pending, checked = e.cont(cold=True), e.cont(cold=True), e.cont(cold=True)
    b.jnz(b.cmp('cnel', breaker, e.entry_breaker, ty=Ty.W), moved, cont)
    b.block(moved, cold=True)
    version = b.and_(breaker, ~_OBJ.eval_events_mask)
    b.jnz(b.cmp('cnel', version, e.entry_breaker, ty=Ty.W), leave, pending)
    b.block(pending, cold=True)
    made = e.call_out_aside(op.instr, state)
    went = check.not_none(b.call(e.helper('ll_check_pending'), [(Ty.L, e.tstate)], ty=Ty.L))
    b.jnz_nonnull(went, checked, e.raised(op.instr, state))
    b.block(checked, cold=True)
    for form in made:
        b.sr_close(form)
    b.jnz(b.cmp('ceql', went, 2, ty=Ty.W), leave, cont)
    b.block(cont)
    return None
