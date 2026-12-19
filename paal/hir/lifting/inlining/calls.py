"""Call specialization, compile-time argument binding, constructor splicing, and local-closure splicing."""
import types
import typing as ta

from .... import _rt
from ....bytecode.codeattrs import code_freevars
from ....bytecode.decoding import DecodedInstr
from ....bytecode.decoding import UnsupportedError
from ....bytecode.decoding import decode
from ....utils import check
from ....utils import dataclasses as dc
from ...ir import ops as _ops
from ...ir.graphs import Block
from ...ir.ops import AllocInstance
from ...ir.ops import BoxBool
from ...ir.ops import BuildDict
from ...ir.ops import CallBound
from ...ir.ops import CallEx
from ...ir.ops import CheckBreaker
from ...ir.ops import Close
from ...ir.ops import Const
from ...ir.ops import GuardClassVersion
from ...ir.ops import GuardFunction
from ...ir.ops import GuardGlobal
from ...ir.ops import GuardIs
from ...ir.ops import IsSame
from ...ir.ops import LoadField
from ...ir.ops import LoadLocal
from ...ir.ops import Null
from ...ir.ops import UnboxInt
from ...ir.ops import VirtualBoundMethod
from ...ir.ops import VirtualDict
from ...ir.ops import VirtualEmptyDict
from ...ir.ops import VirtualTuple
from ...ir.optraits import VIRTUAL_STATIC_VALUE_OPS
from ...ir.reps import Rep
from ...ir.states import FrameState
from ...ir.values import Phi
from ...ir.values import Value
from ...profiling.kinds.callees import Callees
from ..errors import HirUnsupportedError
from ..plans import NO_CALL_PLANS
from ..tracking import NUMBERS
from ..tracking import UNBOUND
from ..tracking import Entry
from ..tracking import Inline
from ..tracking import NotInlinedError
from ..tracking import State
from ..tracking import TypeFact
from ..tracking import fixed_type
from ..tracking import may_be_null
from .common import CO_GENERATOR_FLAGS
from .common import CO_OPTIMIZED
from .common import CO_VARARGS
from .common import CO_VARKEYWORDS
from .common import METHOD_FUNC
from .common import METHOD_SELF
from .common import NO_BOUND_SELF
from .common import BoundParams
from .common import Exit
from .common import LiftInstrFn
from .common import SpliceBudget
from .common import bind_call_params
from .common import called_as_type
from .common import install_callee_env
from .common import is_plain_code
from .common import is_plain_coro
from .common import merge_deferred_phis
from .common import restore_lifter_outer
from .common import rollback_lifter
from .common import save_lifter_state
from .splicecfg import body_of
from .splicecfg import splice_cfg


if ta.TYPE_CHECKING:
    from ..calls import CallRules
    from ..lifter.context import LiftContext
    from ..lifter.joins import JoinAndLoopLifter
    from .core import Splicer


##


def _call_poly_profiled(
        lf: LiftContext,
        splicer: Splicer,
        calls: CallRules,
        instr: DecodedInstr,
        callee: Value,
        recv: Value,
        nargs: int,
        window: int,
        entries: tuple[tuple[str, ta.Any], ...],
        *,
        lift_instr: LiftInstrFn,
) -> bool:
    """
    2..4-way polymorphic inline cache for a dynamic `CALL` whose `Callees` profile recorded 2..4 distinct
    `PyFunctionObject` targets: checks identity (`IsSame(callee, Const(fn_i))`), splices or emits `CallKnown`
    (unlocking `fast_frameless_entry`) per arm, and keeps a non-deopting generic fallback arm for any other
    callable.
    """

    if not lf.speculates or instr.offset in lf.graph.despecialized:
        return False
    if not 2 <= len(entries) <= 4 or not all(tag == 'function' for tag, _ in entries):
        return False
    fns = [ta.cast(types.FunctionType, f) for _, f in entries]
    if any(any(c is fn.__code__ for c in lf.code.co_consts) for fn in fns):
        return False
    st = lf.state
    if not isinstance(recv, Null) and may_be_null(recv, st):
        return False

    if not any(
        is_plain_code(fn.__code__) or (
            (fn.__code__.co_flags & 0x0D) == 0x01 and fn.__code__.co_kwonlyargcount == 0
        )
        for fn in fns
    ):
        return False

    nparams = nargs if isinstance(recv, Null) else nargs + 1

    arms: list[tuple[ta.Callable[[], Value] | None, ta.Callable[[], bool], str]] = []
    for i, fn in enumerate(fns):
        def make_cond(target: types.FunctionType = fn) -> Value:
            lf.pin(target)
            const = lf.emit_at(lf.arena.alloc(Const, obj=target, type=types.FunctionType))
            return lf.emit_at(lf.arena.alloc(IsSame, args=[callee, const]))

        def run_arm(target: types.FunctionType = fn) -> bool:
            lf.pin(target)
            if is_plain_code(target.__code__) and splicer.splice_function(
                instr,
                target,
                nparams,
                window,
                lift_instr=lift_instr,
            ):
                return True
            return calls.call(instr, lift_instr, known_fn=target)

        arms.append((make_cond, run_arm, f'callee pic {i + 1}'))

    def run_fallback() -> bool:
        return calls.call(instr, lift_instr)

    arms.append((None, run_fallback, 'callee pic fallback'))
    return splicer.split_polymorphic(arms, join_note='callee pic join')


def _splice_profiled_call(
        lf: LiftContext,
        splicer: Splicer,
        calls: CallRules,
        instr: DecodedInstr,
        callee: Value,
        recv: Value,
        nargs: int,
        window: int,
        *,
        lift_instr: LiftInstrFn,
        kwnames: tuple[object, ...] = (),
) -> bool:
    """
    Speculatively splice a dynamic callable (e.g. a callback or cached bound method loaded via `LoadField`)
    when `Callees` recorded a single `PyFunctionObject` (directly or as `im_func` of a `PyMethodObject`).
    Rolls back every emitted guard cleanly if the callee is not profitable to splice.
    """

    if (
        isinstance(callee, (Const, Null, VirtualTuple, VirtualEmptyDict, VirtualBoundMethod)) or
        callee.rep is not Rep.REF
    ):
        return False

    cal = lf.profile.read(Callees, instr.offset)
    if cal is None:
        return False
    if cal.kind == 'poly' and lf.inline is None and not kwnames and not isinstance(callee, Phi):
        return _call_poly_profiled(
            lf,
            splicer,
            calls,
            instr,
            callee,
            recv,
            nargs,
            window,
            cal.funcs,
            lift_instr=lift_instr,
        )
    if cal.func is None:
        return False
    fn = ta.cast(types.FunctionType, cal.func)
    await_ok = (
        lf.inline is None and
        lf.await_end is not None and
        instr.opinfo.name in ('CALL', 'CALL_KW') and
        is_plain_coro(fn.__code__)
    )
    if any(c is fn.__code__ for c in lf.code.co_consts) or (not is_plain_code(fn.__code__) and not await_ok):
        return False

    st = lf.state
    start = lf.cur
    ops_mark = len(start.ops)
    pins_mark = len(lf.graph.pins)
    blocks_mark = len(lf.graph.blocks)
    saved_types = dict(st.types)
    if cal.kind == 'function':
        if not isinstance(recv, Null) and may_be_null(recv, st):
            return False
        nparams = nargs if isinstance(recv, Null) else nargs + 1
        lf.emit_at(lf.arena.alloc(GuardIs, args=[callee], obj=fn, state=lf.frame_state(instr)))
        lf.pin(fn)
        if splicer.splice_function(instr, fn, nparams, window, lift_instr=lift_instr, kwnames=kwnames):
            return True
    elif cal.kind == 'bound' and isinstance(recv, Null):
        m_ver = _rt.type_version(types.MethodType)
        if m_ver:
            gstate = lf.frame_state(instr)
            lf.guard_type(callee, types.MethodType, m_ver, gstate)
            im_func = lf.emit_at(lf.arena.alloc(
                LoadField,
                args=[callee],
                offset=METHOD_FUNC,
                valid_offset=0,
                state=gstate,
            ))
            lf.emit_at(lf.arena.alloc(
                GuardIs,
                args=[im_func],
                obj=fn,
                state=dc.replace(gstate, drops=(*gstate.drops, im_func)),
            ))
            lf.pin(fn)
            lf.emit_at(lf.arena.alloc(Close, args=[im_func]))
            im_self = lf.emit_at(lf.arena.alloc(
                LoadField,
                args=[callee],
                offset=METHOD_SELF,
                valid_offset=0,
                state=gstate,
            ))
            if splicer.splice_function(
                instr,
                fn,
                nargs + 1,
                window,
                lift_instr=lift_instr,
                kwnames=kwnames,
                bound_self_val=im_self,
                extra_drop=im_self,
            ):
                return True

    del start.ops[ops_mark:]
    del lf.graph.pins[pins_mark:]
    lf.graph.truncate_blocks(blocks_mark)
    st.types = saved_types
    return False


##


def _emit_local_exits(
        lf: LiftContext,
        instr: DecodedInstr,
        caller: State,
        exits: list[Exit],
        window: int,
        outer_inline: Inline | None,
) -> tuple[list[tuple[Block, State]], list[list[Value]]]:
    ends: list[tuple[Block, State]] = []
    added_deferred: list[list[Value]] = []
    for way in exits:
        after = caller.copy()
        after.ints.update(way.state.ints)
        after.floats.update(way.state.floats)
        after.types.update(way.state.types)
        after.poly_types.update(way.state.poly_types)
        lf.cur, lf.state = way.block, after
        operands = after.stack[len(after.stack) - window:]
        del after.stack[len(after.stack) - window:]
        after.stack.append(way.result)

        leftovers = [
            *way.held.deferred,
            *(ta.cast(Value, way.state.locals[i]) for i in sorted(way.held.owned_locals)),
        ]
        owned_ops = [*(e.value for e in operands if e.owned and e.value.rep is Rep.REF), *leftovers]
        if outer_inline is not None:
            mark_def = len(outer_inline.deferred)
            lf.release_at(instr, owned_ops)
            added_deferred.append(outer_inline.deferred[mark_def:])
            del outer_inline.deferred[mark_def:]
        else:
            lf.release_at(instr, owned_ops)

        ends.append((lf.cur, lf.state))

    return ends, added_deferred


def _splice_local_code(
        lf: LiftContext,
        joins: JoinAndLoopLifter,
        budget: SpliceBudget,
        instr: DecodedInstr,
        callee: Value,
        code: types.CodeType,
        cells: tuple[Value, ...] | None,
        nparams: int,
        window: int,
        *,
        lift_instr: LiftInstrFn,
) -> bool:
    """
    Splice a pure, unescaped local `lambda` / `def` created by `MAKE_FUNCTION` (+ optional closure tuple)
    directly inline without a `GuardFunction` (which would miss on every enclosing-function invocation).
    """

    if not lf.is_local_func_unescaped(callee):
        return False
    cfg = lf.inlining
    depth = lf.inline.depth + 1 if lf.inline is not None else 1
    if depth > cfg.max_inline_depth or not is_plain_code(code):
        return False

    if (
        code.co_argcount != nparams or
        code.co_kwonlyargcount != 0 or
        (code.co_flags & (CO_VARARGS | CO_VARKEYWORDS)) != 0 or
        len(code_freevars(code)) != (len(cells) if cells is not None else 0)
    ):
        return False

    try:
        decoded = decode(code, refuse_instrumented=not lf.allow_instrumented)
    except UnsupportedError:
        return False

    order = body_of(decoded, handlers=False, max_instrs=cfg.max_inline_instrs)
    if order is None:
        return False

    raw_instrs = sum(len(b.instrs) for b in order)
    snap = save_lifter_state(lf)
    outer_inline = snap.inline
    start = snap.start
    caller = lf.state.copy()
    lf.state = caller
    exits: list[Exit] = []
    try:
        arg_vals: list[Value] = []
        for at in range(len(caller.stack) - nparams, len(caller.stack)):
            entry = caller.stack[at]
            if entry.local is not None and entry.value.rep not in NUMBERS:
                caller.stack[at] = entry = lf.boxed(entry)
            arg_vals.append(entry.value)

        call_state = lf.frame_state(instr)
        ctx = Inline(
            call_state,
            nparams,
            depth,
            func=None,
            local_cells=cells,
            in_loop=outer_inline.in_loop if outer_inline is not None else start.loop,
            resumed=None,
            window=window,
        )
        inner = State(
            [],
            [*arg_vals, *([UNBOUND] * (code.co_nlocals - nparams))],
            dict(caller.ints),
            dict(caller.floats),
            dict(caller.types),
        )
        profile = lf.profiles(code) if lf.profiles is not None else None
        install_callee_env(lf, inner, code, ctx, decoded, profile, NO_CALL_PLANS)
        splice_cfg(lf, joins, order, exits, lift_instr=lift_instr, outer_in_loop=ctx.in_loop)

        if not exits or any(w.held.ran_python or w.held.done or w.held.callouts > 0 for w in exits):
            raise NotInlinedError('local closure body not pure')

        lifted_ops = sum(len(b.ops) for b in lf.graph.blocks[snap.blocks_mark:])
        if raw_instrs > cfg.max_inline_soft_instrs and lifted_ops > cfg.max_inline_lifted_ops:
            raise NotInlinedError('local closure body too large')
    except (NotInlinedError, HirUnsupportedError):
        rollback_lifter(lf, snap)
        return False

    if outer_inline is None:
        budget.ops += lifted_ops

    restore_lifter_outer(lf, snap)
    lf.graph.pins.append(code)
    ends, added_deferred = _emit_local_exits(lf, instr, caller, exits, window, outer_inline)

    if len(ends) == 1:
        lf.cur, lf.state = ends[0]
        if outer_inline is not None:
            outer_inline.deferred.extend(added_deferred[0])
    else:
        lf.cur = lf.graph.new_block('after local call')
        lf.cur.loop = start.loop
        if outer_inline is not None:
            merge_deferred_phis(lf, lf.cur, ends, added_deferred, outer_inline)
        lf.state = joins.meet(lf.cur, ends)

    return True


##


def _emit_bound_guards(
        lf: LiftContext,
        instr: DecodedInstr,
        func: types.FunctionType,
        code: types.CodeType,
        version: int,
        func_defaults: tuple[object, ...] | None,
        func_kwdefaults: dict[str, object] | None,
        kw_defaults: list[tuple[int, str, object]],
        ctor_cls: type | None,
        ctor_ver: int,
        ctor_meta_ver: int,
        ctor_callee: Value | None,
        ctor_arena: Value | None,
) -> bool:
    """Emit all guards BEFORE call_out or AllocInstance so any miss leaves cleanly at `instr`."""

    guard_state = lf.frame_state(instr)
    if ctor_cls is not None:
        callee_v = check.not_none(ctor_callee)
        if ctor_arena is not None and lf.known_type(ctor_arena) is not _rt.Arena:
            arena_ver = _rt.type_version(_rt.Arena)
            if not arena_ver:
                return False
            lf.guard_type(ctor_arena, _rt.Arena, arena_ver, guard_state)
        lf.emit_at(lf.arena.alloc(GuardClassVersion, args=[callee_v], version=ctor_ver, state=guard_state))
        if ctor_meta_ver:
            lf.guard_type(callee_v, type(ctor_cls), ctor_meta_ver, guard_state)
        lf.pin(ctor_cls)

    lf.emit_at(lf.arena.alloc(
        GuardFunction,
        func=func,
        version=version,
        code=code,
        defaults=func_defaults,
        kwdefaults=func_kwdefaults,
        state=guard_state,
        own=_rt.entry_mode() == 'vectorcall',
    ))
    lf.pin(func)
    lf.pin(code)
    if func_defaults is not None:
        lf.pin(func_defaults)
    if func_kwdefaults is not None:
        lf.pin(func_kwdefaults)

    if kw_defaults:
        kw_dict = check.not_none(func_kwdefaults)
        for _, pname, kw_val in kw_defaults:
            lf.emit_at(lf.arena.alloc(
                GuardGlobal,
                global_name=pname,
                obj=kw_val,
                globals=kw_dict,
                builtins=kw_dict,
                own=False,
                state=guard_state,
            ))

    return True


def _assemble_bound_args(
        lf: LiftContext,
        st: State,
        bound: BoundParams,
        nparams: int,
        kwnames: tuple[object, ...],
        explicit_args: tuple[Value, ...] | None,
        bound_self: object,
        inst: Value | None,
) -> list[Value]:
    arg_vals: list[Value] = []
    has_prefix = inst is not None or bound_self is not NO_BOUND_SELF
    if inst is not None:
        arg_vals.append(inst)
    elif bound_self is not NO_BOUND_SELF:
        lf.pin(bound_self)
        arg_vals.append(lf.emit_at(lf.arena.alloc(Const, obj=bound_self, type=fixed_type(bound_self))))

    if explicit_args is not None:
        for a in explicit_args:
            arg_vals.append(lf.emit_at(lf.arena.alloc(BoxBool, args=[a])) if a.rep is Rep.BOOL else a)
    else:
        args_end = len(st.stack) - (1 if kwnames else 0)
        n_stack_args = nparams - (1 if has_prefix else 0)
        for at in range(args_end - n_stack_args, args_end):
            arg_vals.append(st.stack[at].value)

    total_params = bound.argcount + bound.kwonly
    bound_vals: list[Value | None] = [None] * total_params
    for i in range(bound.npos):
        bound_vals[i] = arg_vals[i]
    for slot, j_kw in bound.kw_slots:
        bound_vals[slot] = arg_vals[bound.npos + j_kw]

    for i, default in bound.pos_defaults:
        lf.pin(default)
        bound_vals[i] = lf.emit_at(lf.arena.alloc(Const, obj=default, type=fixed_type(default)))

    for i, _, kw_val in bound.kw_defaults:
        lf.pin(kw_val)
        bound_vals[i] = lf.emit_at(lf.arena.alloc(Const, obj=kw_val, type=fixed_type(kw_val)))

    return [check.not_none(v) for v in bound_vals]


def _try_unboxed_bound_args(
        lf: LiftContext,
        state_addr: int,
        bound_args: list[Value],
        total_params: int,
        call_state: FrameState,
        ctor_cls: type | None,
        then: DecodedInstr | None,
) -> tuple[list[Value], int]:
    if not (
        ctor_cls is None and
        lf.inline is None and
        lf.speculates and
        lf.direct_entries and
        not lf.observed and
        then is not None and
        0 <= total_params <= 7
    ):
        return bound_args, 0

    cand_ub = lf.state_unboxed_sig(state_addr)
    if cand_ub <= 0:
        return bound_args, 0

    ub_mask, ub_ret, ub_nparams = _ops.unpack_unboxed_sig(cand_ub)
    if ub_ret != _ops.UNBOXED_RET_INT or ub_nparams != total_params:
        return bound_args, 0

    for arg_i, a in enumerate(bound_args):
        if not ((ub_mask >> arg_i) & 1):
            continue
        if not (
            a.rep is Rep.INT or
            isinstance(a, _ops.BoxInt) or
            (isinstance(a, Const) and _ops.is_s59_int(a.obj)) or
            (
                isinstance(a, _ops.MaterializeLocal) and
                len(a.args) == 1 and
                a.args[0].rep is Rep.INT
            ) or
            (
                a.rep is Rep.REF and
                not isinstance(a, Null) and
                type(a) not in VIRTUAL_STATIC_VALUE_OPS
            )
        ):
            return bound_args, 0

    new_bargs: list[Value] = []
    for arg_i, a in enumerate(bound_args):
        if (ub_mask >> arg_i) & 1:
            if a.rep is Rep.INT or (isinstance(a, Const) and _ops.is_s59_int(a.obj)):
                new_bargs.append(a)
            elif (
                isinstance(a, _ops.BoxInt) or
                (
                    isinstance(a, _ops.MaterializeLocal) and
                    len(a.args) == 1 and
                    a.args[0].rep is Rep.INT
                )
            ):
                new_bargs.append(a.args[0])
            else:
                new_bargs.append(lf.emit_at(lf.arena.alloc(UnboxInt, args=[a], state=call_state)))
        else:
            new_bargs.append(a)
    return new_bargs, cand_ub


def call_bound(
        lf: LiftContext,
        instr: DecodedInstr,
        func: types.FunctionType,
        nparams: int,
        window: int,
        *,
        kwnames: tuple[object, ...] = (),
        explicit_args: tuple[Value, ...] | None = None,
        bound_self: object = NO_BOUND_SELF,
        ctor_cls: type | None = None,
        ctor_ver: int = 0,
        ctor_meta_ver: int = 0,
        ctor_callee: Value | None = None,
        ctor_arena: Value | None = None,
) -> bool:
    """
    Compile-time argument binding for an un-spliced plain function (or heap-class `__init__`): guard function
    version/defaults/kwdefaults (and class version if `ctor_cls`), allocate instance if constructor, then emit
    `CallBound` to enter `CALL_BOUND` direct entry with zero runtime keyword/default binding.
    """

    if not lf.can_call_out(instr):
        return False
    if ctor_cls is not None and lf.observed:
        return False
    code = func.__code__
    if (code.co_flags & (CO_VARARGS | CO_VARKEYWORDS | CO_OPTIMIZED)) != CO_OPTIMIZED:
        return False
    if code.co_flags & CO_GENERATOR_FLAGS:
        return False
    total_params = code.co_argcount + code.co_kwonlyargcount
    if total_params > lf.inlining.max_bound_params:
        return False
    version = _rt.code_version(code)
    state_addr = _rt.code_state_addr(code)
    if not version or not state_addr:
        return False

    bound = bind_call_params(
        code,
        func.__defaults__,
        func.__kwdefaults__,
        nparams,
        kwnames,
        allow_varargs=False,
        allow_varkw=False,
    )
    if bound is None:
        return False

    if not _emit_bound_guards(
        lf,
        instr,
        func,
        code,
        version,
        func.__defaults__,
        func.__kwdefaults__,
        bound.kw_defaults,
        ctor_cls,
        ctor_ver,
        ctor_meta_ver,
        ctor_callee,
        ctor_arena,
    ):
        return False

    st = lf.state
    then = lf.after(instr)
    fl_keep_locals = (
        ctor_cls is None and
        not lf.observed and
        lf.inline is None and
        lf.speculates and
        lf.direct_entries and
        then is not None and
        0 <= total_params <= 7 and
        _rt.state_frameless_status(state_addr) != -1
    )
    lf.call_out(skip_top=window if explicit_args is not None else 0, keep_locals=fl_keep_locals)
    inst: Value | None = None
    if ctor_cls is not None:
        inst = lf.emit_at(lf.arena.alloc(
            AllocInstance,
            cls=ctor_cls,
            version=ctor_ver,
            instr=instr,
            args=[ctor_arena] if ctor_arena is not None else [],
            state=lf.frame_state(instr),
        ))

    bound_args = _assemble_bound_args(lf, st, bound, nparams, kwnames, explicit_args, bound_self, inst)
    func_const = lf.emit_at(lf.arena.alloc(Const, obj=func, type=fixed_type(func)))
    win_entries = st.stack[len(st.stack) - window:]
    call_state = lf.frame_state(instr, next_instr=then)
    bound_args, ub_sig = _try_unboxed_bound_args(lf, state_addr, bound_args, total_params, call_state, ctor_cls, then)

    result = lf.emit_at(lf.arena.alloc(
        CallBound,
        args=[func_const, *bound_args],
        instr=instr,
        state=call_state,
        observed=lf.observed,
        window_size=window,
        state_addr=state_addr,
        ctor=ctor_cls is not None,
        unboxed_sig=ub_sig,
        rep=Rep.INT if ub_sig else Rep.REF,
        type=int if ub_sig else None,
    ))
    del st.stack[len(st.stack) - window:]
    st.stack.append(Entry(result, owned=not ub_sig))
    lf.release_at(instr, [
        e.value
        for e in win_entries
        if (
            e.owned and
            e.value.rep is Rep.REF and
            not isinstance(e.value, (VirtualTuple, VirtualEmptyDict))
        )
    ])
    if lf.inline is None:
        lf.emit_at(lf.arena.alloc(CheckBreaker, instr=instr, state=lf.frame_state(then)))
    lf.ran_python(then, defer_frame_guard=fl_keep_locals)
    return True


##


def _emit_ctor_guards_and_alloc(
        lf: LiftContext,
        instr: DecodedInstr,
        callee: Value,
        cls: type,
        ver: int,
        meta_ver: int,
        arena: Value | None,
        arena_ver: int,
) -> Value:
    state = lf.frame_state(instr)
    if arena is not None and arena_ver:
        lf.guard_type(arena, _rt.Arena, arena_ver, state)
    lf.emit_at(lf.arena.alloc(GuardClassVersion, args=[callee], version=ver, state=state))
    if meta_ver:
        lf.guard_type(callee, type(cls), meta_ver, state)
    lf.pin(cls)
    return lf.emit_at(lf.arena.alloc(
        AllocInstance,
        cls=cls,
        version=ver,
        instr=instr,
        args=[arena] if arena is not None else [],
        state=state,
    ))


def _call_ctor_zero_arg(
        lf: LiftContext,
        instr: DecodedInstr,
        callee: Value,
        cls: type,
        ver: int,
        meta_ver: int,
        arena: Value | None,
        arena_ver: int,
        window: int,
        *,
        release_operands: bool,
) -> bool:
    st = lf.state
    inst = _emit_ctor_guards_and_alloc(lf, instr, callee, cls, ver, meta_ver, arena, arena_ver)
    operands = st.stack[len(st.stack) - window:]
    del st.stack[len(st.stack) - window:]
    st.stack.append(Entry(inst, owned=True))
    st.types[inst] = TypeFact(cls, ver)
    if release_operands:
        held = [e.value for e in operands if e.owned and e.value.rep is Rep.REF]
        if held:
            lf.release_at(instr, held)
    return True


def call_ctor(
        lf: LiftContext,
        splicer: Splicer,
        instr: DecodedInstr,
        callee: Value,
        cls: type,
        nargs: int,
        window: int,
        *,
        lift_instr: LiftInstrFn,
        kwnames: tuple[object, ...] = (),
        explicit_args: tuple[Value, ...] | None = None,
        arena: Value | None = None,
) -> bool:
    """
    Heap-class constructor splicing (or direct `CallBound` fallback when `__init__` is too large to splice):
    guard class (+ metaclass) version, allocate with `AllocInstance` (from `arena` when provided), and either
    return directly (0-arg `object.__init__`), splice `cls.__init__`, or call `cls.__init__` through `CALL_BOUND`.
    """

    if lf.observed:
        return False
    if arena is not None:
        if not _rt.is_arena_struct_type(cls) or not _rt.plan_ctor_alloc(cls):
            return False
        list_sub = False
    else:
        list_sub = not _rt.plan_ctor_alloc(cls)
        if list_sub:
            if kwnames or nargs != 0 or not _rt.plan_list_subclass_alloc(cls):
                return False

    ver = _rt.type_version(cls)
    if not ver:
        return False
    arena_ver = 0
    if arena is not None and lf.known_type(arena) is not _rt.Arena:
        arena_ver = _rt.type_version(_rt.Arena)
        if not arena_ver:
            return False
    meta_ver = 0
    if type(cls) is not type:
        if not called_as_type(cls):
            return False
        meta_ver = _rt.type_version(type(cls))
        if not meta_ver:
            return False

    if list_sub:
        return _call_ctor_zero_arg(lf, instr, callee, cls, ver, meta_ver, None, 0, window, release_operands=False)

    init: object = None
    for k in cls.__mro__:
        if '__init__' in k.__dict__:
            init = k.__dict__['__init__']
            break

    if init is object.__init__ and not kwnames and nargs == 0:
        return _call_ctor_zero_arg(
            lf,
            instr,
            callee,
            cls,
            ver,
            meta_ver,
            arena,
            arena_ver,
            window,
            release_operands=True,
        )

    if (lf.inline is not None and lf.inline.resumed is None) or type(init) is not types.FunctionType:
        return False

    st = lf.state
    if is_plain_code(init.__code__):
        start = lf.cur
        ops_mark = len(start.ops)
        pins_mark = len(lf.graph.pins)
        blocks_mark = len(lf.graph.blocks)
        saved_types = dict(st.types)
        inst = _emit_ctor_guards_and_alloc(lf, instr, callee, cls, ver, meta_ver, arena, arena_ver)
        st.types[inst] = TypeFact(cls, ver)
        if splicer.splice_function(
            instr,
            init,
            nargs + 1,
            window,
            lift_instr=lift_instr,
            kwnames=kwnames,
            explicit_args=explicit_args,
            bound_self_val=inst,
            ctor_inst=inst,
        ):
            return True

        del start.ops[ops_mark:]
        del lf.graph.pins[pins_mark:]
        lf.graph.truncate_blocks(blocks_mark)
        st.types = saved_types

    if explicit_args is not None and any(a.rep in NUMBERS for a in explicit_args):
        return False
    return call_bound(
        lf,
        instr,
        init,
        nargs + 1,
        window,
        kwnames=kwnames,
        explicit_args=explicit_args,
        ctor_cls=cls,
        ctor_ver=ver,
        ctor_meta_ver=meta_ver,
        ctor_callee=callee,
        ctor_arena=arena,
    )


##


def call(
        lf: LiftContext,
        joins: JoinAndLoopLifter,
        splicer: Splicer,
        calls: CallRules,
        budget: SpliceBudget,
        instr: DecodedInstr,
        *,
        lift_instr: LiftInstrFn,
) -> bool:
    """CALL of a known function, bound method, or heap class with positional arguments: splice or bind."""

    if not lf.can_call_out(instr):
        return False
    st = lf.state
    nargs = instr.oparg
    if len(st.stack) < nargs + 2:
        return False
    recv = lf.settle(nargs + 1)
    callee = lf.settle(nargs + 2)
    if isinstance(callee, VirtualBoundMethod) and isinstance(recv, Null):
        n_in = nargs + 2
        st.stack[-n_in] = Entry(callee.args[0], owned=True)
        st.stack[-n_in + 1] = Entry(callee.args[1], owned=callee.obj_owned)
        return False  # (falls through to CallRules.call -> CALL_FOUND with [func, self, args...])

    if not isinstance(callee, Const):
        if (
            isinstance(recv, Null) and
            (local_info := lf.local_func(callee)) is not None and
            _splice_local_code(
                lf,
                joins,
                budget,
                instr,
                callee,
                local_info[0],
                local_info[1],
                nargs,
                nargs + 2,
                lift_instr=lift_instr,
            )
        ):
            return True
        return _splice_profiled_call(lf, splicer, calls, instr, callee, recv, nargs, nargs + 2, lift_instr=lift_instr)

    obj = callee.obj
    if type(obj) is types.FunctionType:
        if not isinstance(recv, Null) and may_be_null(recv, st):
            return False
        nparams = nargs if isinstance(recv, Null) else nargs + 1
        if splicer.splice_function(instr, obj, nparams, nargs + 2, lift_instr=lift_instr):
            return True
        code = obj.__code__
        if nparams < code.co_argcount or code.co_kwonlyargcount > 0:
            return call_bound(lf, instr, obj, nparams, nargs + 2)
        return False

    if type(obj) is types.MethodType and type(obj.__func__) is types.FunctionType and isinstance(recv, Null):
        fn = obj.__func__
        if splicer.splice_function(
            instr,
            fn,
            nargs + 1,
            nargs + 2,
            lift_instr=lift_instr,
            bound_self=obj.__self__,
        ):
            return True
        code = fn.__code__
        if nargs + 1 < code.co_argcount or code.co_kwonlyargcount > 0:
            return call_bound(lf, instr, fn, nargs + 1, nargs + 2, bound_self=obj.__self__)
        return False

    if isinstance(obj, type) and isinstance(recv, Null) and not calls.has_record(instr.offset):
        return call_ctor(lf, splicer, instr, callee, obj, nargs, nargs + 2, lift_instr=lift_instr)

    if obj is _rt.Arena.alloc and nargs >= 1 and not isinstance(recv, Null) and not may_be_null(recv, st):
        cls_v = lf.settle(nargs)
        if isinstance(cls_v, Const) and isinstance(cls_v.obj, type) and _rt.is_arena_struct_type(cls_v.obj):
            return call_ctor(
                lf,
                splicer,
                instr,
                cls_v,
                cls_v.obj,
                nargs - 1,
                nargs + 2,
                lift_instr=lift_instr,
                arena=recv,
            )

    return False


def call_kw(
        lf: LiftContext,
        splicer: Splicer,
        calls: CallRules,
        instr: DecodedInstr,
        *,
        lift_instr: LiftInstrFn,
) -> bool:
    """CALL_KW of a known function, bound method, or heap class with constant keyword names: splice or bind."""

    if not lf.can_call_out(instr):
        return False
    st = lf.state
    nargs = instr.oparg
    if len(st.stack) < nargs + 3:
        return False
    kwnames_v = lf.settle(1)
    if not isinstance(kwnames_v, Const) or type(kwnames_v.obj) is not tuple:
        return False
    recv = lf.settle(nargs + 2)
    callee = lf.settle(nargs + 3)
    if not isinstance(callee, Const):
        return _splice_profiled_call(
            lf,
            splicer,
            calls,
            instr,
            callee,
            recv,
            nargs,
            nargs + 3,
            lift_instr=lift_instr,
            kwnames=kwnames_v.obj,
        )

    obj = callee.obj
    if type(obj) is types.FunctionType:
        if not isinstance(recv, Null) and may_be_null(recv, st):
            return False
        nparams = nargs if isinstance(recv, Null) else nargs + 1
        return (
            splicer.splice_function(
                instr,
                obj,
                nparams,
                nargs + 3,
                lift_instr=lift_instr,
                kwnames=kwnames_v.obj,
            ) or
            call_bound(lf, instr, obj, nparams, nargs + 3, kwnames=kwnames_v.obj)
        )

    if type(obj) is types.MethodType and type(obj.__func__) is types.FunctionType and isinstance(recv, Null):
        fn = obj.__func__
        return (
            splicer.splice_function(
                instr,
                fn,
                nargs + 1,
                nargs + 3,
                lift_instr=lift_instr,
                kwnames=kwnames_v.obj,
                bound_self=obj.__self__,
            ) or
            call_bound(lf, instr, fn, nargs + 1, nargs + 3, kwnames=kwnames_v.obj, bound_self=obj.__self__)
        )

    if isinstance(obj, type) and isinstance(recv, Null):
        return call_ctor(
            lf,
            splicer,
            instr,
            callee,
            obj,
            nargs,
            nargs + 3,
            lift_instr=lift_instr,
            kwnames=kwnames_v.obj,
        )

    if (
        obj is _rt.Arena.alloc and
        nargs - len(kwnames_v.obj) >= 1 and
        not isinstance(recv, Null) and
        not may_be_null(recv, st)
    ):
        cls_v = lf.settle(nargs + 1)
        if isinstance(cls_v, Const) and isinstance(cls_v.obj, type) and _rt.is_arena_struct_type(cls_v.obj):
            return call_ctor(
                lf,
                splicer,
                instr,
                cls_v,
                cls_v.obj,
                nargs - 1,
                nargs + 3,
                lift_instr=lift_instr,
                kwnames=kwnames_v.obj,
                arena=recv,
            )

    return False


##


def _extract_known_kw(st: State, kw_v: Value) -> tuple[tuple[str, ...], tuple[Value, ...]] | None:
    """Extract compile-time known `(kwnames, kwvals)` when `kw_v` is `VirtualDict` or owned unique-str `BuildDict`."""

    if not (
        (
            (isinstance(kw_v, VirtualDict) and not kw_v.nullable) or
            (isinstance(kw_v, BuildDict) and st.stack[-1].owned)
        ) and
        len(kw_v.args) % 2 == 0
    ):
        return None

    n_kd = len(kw_v.args) // 2
    k_list: list[str] = []
    for i in range(n_kd):
        ka = kw_v.args[2 * i]
        if isinstance(ka, Const) and type(ka.obj) is str:
            k_list.append(ka.obj)
        else:
            return None
    if len(set(k_list)) != n_kd:
        return None
    return tuple(k_list), tuple(kw_v.args[2 * i + 1] for i in range(n_kd))


def _call_ex_virtual_known(
        lf: LiftContext,
        splicer: Splicer,
        instr: DecodedInstr,
        func_v: Value,
        explicit: tuple[Value, ...],
        kwnames_ex: tuple[str, ...],
        *,
        lift_instr: LiftInstrFn,
) -> bool:
    if isinstance(func_v, Const):
        obj = func_v.obj
        if type(obj) is types.FunctionType:
            if splicer.splice_function(
                instr,
                obj,
                len(explicit),
                4,
                lift_instr=lift_instr,
                kwnames=kwnames_ex,
                explicit_args=explicit,
            ):
                return True
            if (
                not kwnames_ex and
                all(a.rep not in NUMBERS for a in explicit) and
                call_bound(lf, instr, obj, len(explicit), 4, explicit_args=explicit)
            ):
                return True
            return False

        if type(obj) is types.MethodType and type(obj.__func__) is types.FunctionType:
            fn = obj.__func__
            if splicer.splice_function(
                instr,
                fn,
                len(explicit) + 1,
                4,
                lift_instr=lift_instr,
                kwnames=kwnames_ex,
                explicit_args=explicit,
                bound_self=obj.__self__,
            ):
                return True
            if (
                not kwnames_ex and
                all(a.rep not in NUMBERS for a in explicit) and
                call_bound(lf, instr, fn, len(explicit) + 1, 4, explicit_args=explicit, bound_self=obj.__self__)
            ):
                return True
            return False

        if isinstance(obj, type):
            return call_ctor(
                lf,
                splicer,
                instr,
                func_v,
                obj,
                len(explicit),
                4,
                lift_instr=lift_instr,
                kwnames=kwnames_ex,
                explicit_args=explicit,
            )
        return False

    if (
        func_v.rep is Rep.REF and
        not isinstance(func_v, (VirtualTuple, VirtualEmptyDict, VirtualDict, VirtualBoundMethod))
    ):
        cal_ex = lf.profile.read(Callees, instr.offset)
        if cal_ex is not None and cal_ex.kind == 'function' and type(cal_ex.func) is types.FunctionType:
            fn_ex = cal_ex.func
            return splicer.splice_function(
                instr,
                fn_ex,
                len(explicit),
                4,
                lift_instr=lift_instr,
                kwnames=kwnames_ex,
                explicit_args=explicit,
                guard_is=(func_v, fn_ex),
            )
    return False


def _call_ex_virtual_vec(
        lf: LiftContext,
        instr: DecodedInstr,
        func_v: Value,
        explicit: tuple[Value, ...],
) -> bool:
    st = lf.state
    if len(explicit) > 8 or not all(a.rep not in NUMBERS for a in explicit):
        return False

    is_vbm = isinstance(func_v, VirtualBoundMethod)
    if not is_vbm and (
        isinstance(func_v, (VirtualTuple, VirtualEmptyDict, VirtualDict)) or
        func_v.rep is not Rep.REF or
        st.stack[-4].local is not None
    ):
        return False

    lf.call_out(skip_top=4)
    arg_refs = [
        lf.emit_at(lf.arena.alloc(BoxBool, args=[a])) if a.rep is Rep.BOOL else a
        for a in explicit
    ]
    window = st.stack[len(st.stack) - 4:]
    then = lf.after(instr)
    if is_vbm:
        vbm = ta.cast(VirtualBoundMethod, func_v)
        call_args = [vbm.args[0], vbm.args[1], *arg_refs]
        to_release: list[Value] = [vbm.args[0]]
        if vbm.obj_owned:
            to_release.append(vbm.args[1])
        rel_window = window[1:]
    else:
        call_args = [window[0].value, *arg_refs]
        to_release = []
        rel_window = window

    result = lf.emit_at(lf.arena.alloc(
        CallEx,
        args=call_args,
        instr=instr,
        state=lf.frame_state(instr, next_instr=then),
        observed=lf.observed,
        virtual=True,
    ))
    del st.stack[len(st.stack) - 4:]
    st.stack.append(Entry(result, owned=True))
    to_release.extend(
        e.value
        for e in rel_window
        if (
            e.owned and
            e.value.rep is Rep.REF and
            not isinstance(e.value, (VirtualTuple, VirtualEmptyDict, VirtualDict, VirtualBoundMethod))
        )
    )
    lf.release_at(instr, to_release)
    if lf.inline is None:
        lf.emit_at(lf.arena.alloc(CheckBreaker, instr=instr, state=lf.frame_state(then)))
    lf.ran_python(then)
    return True


def _call_ex_varargs_forward(
        lf: LiftContext,
        splicer: Splicer,
        instr: DecodedInstr,
        func_v: Value,
        args_v: Value,
        *,
        lift_instr: LiftInstrFn,
) -> bool:
    """Runtime `*args` tuple/list forwarding into a `CO_VARARGS`-only `Const` function/method."""

    if not isinstance(func_v, Const):
        return False
    obj = func_v.obj
    va_fn: types.FunctionType | None = None
    va_self: object = NO_BOUND_SELF
    if type(obj) is types.FunctionType:
        va_fn = obj
    elif type(obj) is types.MethodType and type(obj.__func__) is types.FunctionType:
        va_fn = obj.__func__
        va_self = obj.__self__

    if va_fn is None:
        return False
    va_code = va_fn.__code__
    need_pos = 1 if va_self is not NO_BOUND_SELF else 0
    caller_code = lf.code
    caller_va_idx = (
        caller_code.co_argcount + caller_code.co_kwonlyargcount
        if (caller_code.co_flags & CO_VARARGS) else -1
    )
    arg_is_tuple_or_list = (
        lf.known_type(args_v) in (tuple, list) or
        (isinstance(args_v, LoadLocal) and args_v.index == caller_va_idx)
    )
    if (
        arg_is_tuple_or_list and
        (va_code.co_flags & (CO_VARARGS | CO_VARKEYWORDS | CO_OPTIMIZED)) == (CO_VARARGS | CO_OPTIMIZED) and
        va_code.co_kwonlyargcount == 0 and
        va_code.co_argcount == need_pos
    ):
        return splicer.splice_function(
            instr,
            va_fn,
            need_pos,
            4,
            lift_instr=lift_instr,
            explicit_args=(),
            bound_self=va_self,
            varargs_tuple=args_v,
        )
    return False


def _call_ex_bound_or_generic(
        lf: LiftContext,
        instr: DecodedInstr,
        func_v: Value,
        recv_v: Value,
        args_v: Value,
        kw_v: Value,
) -> bool:
    st = lf.state
    if isinstance(func_v, VirtualBoundMethod):
        if (
            not isinstance(recv_v, Null) or
            isinstance(args_v, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod)) or
            isinstance(kw_v, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod))
        ):
            return False

        lf.call_out(skip_top=4)
        window = st.stack[len(st.stack) - 4:]
        then = lf.after(instr)
        result = lf.emit_at(lf.arena.alloc(
            CallEx,
            args=[func_v.args[0], func_v.args[1], window[2].value, window[3].value],
            instr=instr,
            state=lf.frame_state(instr, next_instr=then),
            observed=False,
            virtual=False,
            bound=True,
        ))
        del st.stack[len(st.stack) - 4:]
        st.stack.append(Entry(result, owned=True))
        to_release = [func_v.args[0]]
        if func_v.obj_owned:
            to_release.append(func_v.args[1])
        to_release.extend(e.value for e in window[2:] if e.owned and e.value.rep is Rep.REF)
        lf.release_at(instr, to_release)
        if lf.inline is None:
            lf.emit_at(lf.arena.alloc(CheckBreaker, instr=instr, state=lf.frame_state(then)))
        lf.ran_python(then)
        return True

    lf.call_out()
    window = st.stack[len(st.stack) - 4:]
    then = lf.after(instr)
    result = lf.emit_at(lf.arena.alloc(
        CallEx,
        args=[e.value for e in window],
        instr=instr,
        state=lf.frame_state(instr, next_instr=then),
        observed=False,
        virtual=False,
    ))
    del st.stack[len(st.stack) - 4:]
    st.stack.append(Entry(result, owned=True))
    lf.release_at(instr, [e.value for e in window if e.owned and e.value.rep is Rep.REF])
    if lf.inline is None:
        lf.emit_at(lf.arena.alloc(CheckBreaker, instr=instr, state=lf.frame_state(then)))
    lf.ran_python(then)
    return True


def call_ex(
        lf: LiftContext,
        splicer: Splicer,
        instr: DecodedInstr,
        *,
        lift_instr: LiftInstrFn,
) -> bool:
    """
    CALL_FUNCTION_EX:
    - With VirtualTuple `*args` and empty `**kwargs` (Null or VirtualEmptyDict): splice, compile-time bind,
      or unpack directly into `CallEx(virtual=True)` (zero tuple/dict allocation via `rt_call_vec`).
    - Otherwise: lower to `CallEx(virtual=False)` (`rt_call_ex` fast direct-entry path).
    """

    if not lf.can_call_out(instr):
        return False
    st = lf.state
    if len(st.stack) < 4:
        return False
    kw_v = lf.settle(1)
    args_v = lf.settle(2)
    recv_v = lf.settle(3)
    func_v = lf.settle(4)
    kw_known = _extract_known_kw(st, kw_v)

    args_empty_const = isinstance(args_v, Const) and type(args_v.obj) is tuple and not args_v.obj
    if (
        (isinstance(kw_v, (Null, VirtualEmptyDict)) or kw_known is not None) and
        (isinstance(args_v, VirtualTuple) or args_empty_const) and
        isinstance(recv_v, Null)
    ):
        explicit_pos = tuple(args_v.args) if isinstance(args_v, VirtualTuple) else ()
        kwnames_ex = kw_known[0] if kw_known is not None else ()
        explicit = (*explicit_pos, *(kw_known[1] if kw_known is not None else ()))
        if _call_ex_virtual_known(lf, splicer, instr, func_v, explicit, kwnames_ex, lift_instr=lift_instr):
            return True
        if not kwnames_ex and _call_ex_virtual_vec(lf, instr, func_v, explicit):
            return True

    # If `kw_v` was a `VirtualDict` and we couldn't splice, materialize an exact fresh copy before falling through!
    if isinstance(kw_v, VirtualDict):
        st.stack[-1] = lf.boxed(st.stack[-1])
        kw_v = st.stack[-1].value

    if lf.observed:
        return False

    if (
        isinstance(kw_v, (Null, VirtualEmptyDict)) and
        not isinstance(args_v, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod)) and
        args_v.rep is Rep.REF and
        isinstance(recv_v, Null) and
        _call_ex_varargs_forward(lf, splicer, instr, func_v, args_v, lift_instr=lift_instr)
    ):
        return True

    return _call_ex_bound_or_generic(lf, instr, func_v, recv_v, args_v, kw_v)
