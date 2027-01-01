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
from ...ir.graphs import SplicedSiteRecord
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
from ...ir.ops import UnboxedRetShape
from ...ir.ops import UnboxFloat
from ...ir.ops import UnboxInt
from ...ir.ops import VirtualBoundMethod
from ...ir.ops import VirtualDict
from ...ir.ops import VirtualEmptyDict
from ...ir.ops import VirtualFunc
from ...ir.ops import VirtualTuple
from ...ir.optraits import VIRTUAL_STATIC_VALUE_OPS
from ...ir.reps import Rep
from ...ir.states import FrameState
from ...ir.values import Phi
from ...ir.values import Value
from ...profiling.kinds.callees import Callees
from ..capabilities.branchpolicy import LandingBranchPolicy
from ..capabilities.cfgstate import CfgState
from ..capabilities.effects import FrameEffects
from ..capabilities.framemodel import FrameStateModel
from ..capabilities.graphemit import GraphEmitter
from ..capabilities.inliningstate import InliningState
from ..capabilities.policy import CompilePolicy
from ..capabilities.scopes import LiftScopeStack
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
from .common import bind_call_params
from .common import called_as_type
from .common import is_plain_code
from .common import is_plain_coro
from .common import merge_deferred_phis
from .splicecfg import body_of
from .splicecfg import splice_cfg


if ta.TYPE_CHECKING:
    from ..calls import CallRules
    from ..lifter.joins import JoinAndLoopLifter
    from .core import Splicer


##


def _call_poly_profiled(
        graph: GraphEmitter,
        scopes: LiftScopeStack,
        policy: CompilePolicy,
        frames: FrameStateModel,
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

    if not policy.speculates or instr.offset in graph.graph.despecialized:
        return False
    if not 2 <= len(entries) <= 4 or not all(tag == 'function' for tag, _ in entries):
        return False
    fns = [ta.cast(types.FunctionType, f) for _, f in entries]
    if any(any(c is fn.__code__ for c in scopes.code.co_consts) for fn in fns):
        return False
    st = frames.state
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
            graph.pin(target)
            const = graph.emit_at(Const(obj=target, type=types.FunctionType))
            return graph.emit_at(IsSame(args=[callee, const]))

        def run_arm(target: types.FunctionType = fn) -> bool:
            graph.pin(target)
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
        graph: GraphEmitter,
        scopes: LiftScopeStack,
        policy: CompilePolicy,
        frames: FrameStateModel,
        cfg: CfgState,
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
        isinstance(callee, (Const, Null, VirtualTuple, VirtualEmptyDict, VirtualBoundMethod, VirtualFunc)) or
        callee.rep is not Rep.REF
    ):
        return False

    cal = scopes.profile.read(Callees, instr.offset)
    if cal is None:
        return False
    if cal.kind == 'poly' and scopes.inline is None and not kwnames and not isinstance(callee, Phi):
        return _call_poly_profiled(
            graph,
            scopes,
            policy,
            frames,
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
        scopes.inline is None and
        cfg.await_end is not None and
        instr.opinfo.name in ('CALL', 'CALL_KW') and
        is_plain_coro(fn.__code__)
    )
    if any(c is fn.__code__ for c in scopes.code.co_consts) or (not is_plain_code(fn.__code__) and not await_ok):
        return False

    st = frames.state
    mark = graph.mark()
    saved_types = dict(st.types)
    if cal.kind == 'function':
        if not isinstance(recv, Null) and may_be_null(recv, st):
            return False
        nparams = nargs if isinstance(recv, Null) else nargs + 1
        graph.emit_at(GuardIs(args=[callee], obj=fn, state=frames.frame_state(instr)))
        graph.pin(fn)
        if splicer.splice_function(instr, fn, nparams, window, lift_instr=lift_instr, kwnames=kwnames):
            return True
    elif cal.kind == 'bound' and isinstance(recv, Null):
        m_ver = _rt.type_version(types.MethodType)
        if m_ver:
            gstate = frames.frame_state(instr)
            frames.guard_type(callee, types.MethodType, m_ver, gstate)
            im_func = graph.emit_at(LoadField(
                args=[callee],
                offset=METHOD_FUNC,
                valid_offset=0,
                state=gstate,
            ))
            graph.emit_at(GuardIs(
                args=[im_func],
                obj=fn,
                state=dc.replace(gstate, drops=(*gstate.drops, im_func)),
            ))
            graph.pin(fn)
            graph.emit_at(Close(args=[im_func]))
            im_self = graph.emit_at(LoadField(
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

    graph.rollback(mark)
    st.types = saved_types
    return False


##


def _emit_local_exits(
        graph: GraphEmitter,
        frames: FrameStateModel,
        effects: FrameEffects,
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
        graph.cur, frames.state = way.block, after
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
            effects.release(instr, owned_ops)
            added_deferred.append(outer_inline.deferred[mark_def:])
            del outer_inline.deferred[mark_def:]
        else:
            effects.release(instr, owned_ops)

        ends.append((graph.cur, frames.state))

    return ends, added_deferred


def _splice_local_code(
        graph: GraphEmitter,
        scopes: LiftScopeStack,
        policy: CompilePolicy,
        frames: FrameStateModel,
        effects: FrameEffects,
        branches: LandingBranchPolicy,
        cfg_state: CfgState,
        inlining_state: InliningState,
        joins: JoinAndLoopLifter,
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

    if not graph.is_local_func_unescaped(callee, observed=policy.observed):
        return False
    if scopes.inline is None and instr.offset in policy.no_splice:
        return False
    cfg = policy.inlining
    depth = scopes.inline.depth + 1 if scopes.inline is not None else 1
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
        decoded = decode(code, refuse_instrumented=not policy.allow_instrumented)
    except UnsupportedError:
        return False

    order = body_of(decoded, handlers=False, max_instrs=cfg.max_inline_instrs)
    if order is None:
        return False

    raw_instrs = sum(len(b.instrs) for b in order)
    mark = graph.mark()
    start = mark.start
    saved_state = frames.state
    outer_inline = scopes.inline
    saved_taken = set(scopes.taken)
    caller = saved_state.copy()
    frames.state = caller
    exits: list[Exit] = []
    try:
        arg_vals: list[Value] = []
        for at in range(len(caller.stack) - nparams, len(caller.stack)):
            entry = caller.stack[at]
            if (entry.local is not None and entry.value.rep not in NUMBERS) or isinstance(entry.value, VirtualFunc):
                caller.stack[at] = entry = frames.boxed(entry)
            arg_vals.append(entry.value)

        call_state = frames.frame_state(instr)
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
        profile = policy.profiles(code) if policy.profiles is not None else None
        with scopes.enter_callee(
            code=code,
            decoded=decoded,
            inline=ctx,
            profile=profile,
            call_plans=NO_CALL_PLANS,
        ):
            frames.state = inner
            splice_cfg(
                graph,
                scopes,
                frames,
                effects,
                branches,
                cfg_state,
                joins,
                order,
                exits,
                lift_instr=lift_instr,
                outer_in_loop=ctx.in_loop,
            )

            if not exits or any(w.held.ran_python or w.held.done or w.held.callouts > 0 for w in exits):
                raise NotInlinedError('local closure body not pure')

            lifted_ops = sum(len(b.ops) for b in graph.graph.blocks[mark.blocks_mark:])
            if raw_instrs > cfg.max_inline_soft_instrs and lifted_ops > cfg.max_inline_lifted_ops:
                raise NotInlinedError('local closure body too large')
    except (NotInlinedError, HirUnsupportedError):
        graph.rollback(mark)
        scopes.null_done = None
        scopes.taken = saved_taken
        frames.state = saved_state
        return False

    if outer_inline is None:
        inlining_state.mark_site_visited(instr.offset)
        inlining_state.budget.ops += lifted_ops
        inlining_state.spliced_records.append(SplicedSiteRecord(
            offset=instr.offset,
            loop_depth=inlining_state.loop_depth_at(instr.offset, in_loop_fallback=start.loop),
            cond_depth=inlining_state.cond_depth_at(instr.offset),
            has_virtual_arg=False,
            pea_saved_ops=0,
            lifted_ops=lifted_ops,
            lifted_blocks=max(1, len(graph.graph.blocks) - mark.blocks_mark),
        ))

    graph.pin(code)
    ends, added_deferred = _emit_local_exits(graph, frames, effects, instr, caller, exits, window, outer_inline)

    if len(ends) == 1:
        graph.cur, frames.state = ends[0]
        if outer_inline is not None:
            outer_inline.deferred.extend(added_deferred[0])
    else:
        graph.cur = graph.graph.new_block('after local call')
        graph.cur.loop = start.loop
        if outer_inline is not None:
            merge_deferred_phis(graph, graph.cur, ends, added_deferred, outer_inline)
        frames.state = joins.meet(graph.cur, ends)

    return True


##


def _emit_bound_guards(
        graph: GraphEmitter,
        frames: FrameStateModel,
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
) -> bool:
    """Emit all guards BEFORE call_out or AllocInstance so any miss leaves cleanly at `instr`."""

    guard_state = frames.frame_state(instr)
    if ctor_cls is not None:
        callee_v = check.not_none(ctor_callee)
        graph.emit_at(GuardClassVersion(args=[callee_v], version=ctor_ver, state=guard_state))
        if ctor_meta_ver:
            frames.guard_type(callee_v, type(ctor_cls), ctor_meta_ver, guard_state)
        graph.pin(ctor_cls)

    graph.emit_at(GuardFunction(
        func=func,
        version=version,
        code=code,
        defaults=func_defaults,
        kwdefaults=func_kwdefaults,
        state=guard_state,
        own=_rt.entry_mode() == 'vectorcall' or _rt.has_vectorcall_entry(func),
    ))
    graph.pin(func)
    graph.pin(code)
    if func_defaults is not None:
        graph.pin(func_defaults)
    if func_kwdefaults is not None:
        graph.pin(func_kwdefaults)

    if kw_defaults:
        kw_dict = check.not_none(func_kwdefaults)
        for _, pname, kw_val in kw_defaults:
            graph.emit_at(GuardGlobal(
                global_name=pname,
                obj=kw_val,
                globals=kw_dict,
                builtins=kw_dict,
                own=False,
                state=guard_state,
            ))

    return True


def _assemble_bound_args(
        graph: GraphEmitter,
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
        graph.pin(bound_self)
        arg_vals.append(graph.emit_at(Const(obj=bound_self, type=fixed_type(bound_self))))

    if explicit_args is not None:
        for a in explicit_args:
            arg_vals.append(graph.emit_at(BoxBool(args=[a])) if a.rep is Rep.BOOL else a)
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
        graph.pin(default)
        bound_vals[i] = graph.emit_at(Const(obj=default, type=fixed_type(default)))

    for i, _, kw_val in bound.kw_defaults:
        graph.pin(kw_val)
        bound_vals[i] = graph.emit_at(Const(obj=kw_val, type=fixed_type(kw_val)))

    return [check.not_none(v) for v in bound_vals]


def _try_unboxed_bound_args(
        graph: GraphEmitter,
        scopes: LiftScopeStack,
        policy: CompilePolicy,
        state_addr: int,
        bound_args: list[Value],
        total_params: int,
        call_state: FrameState,
        ctor_cls: type | None,
        then: DecodedInstr | None,
) -> tuple[list[Value], int, Rep, type | None, int, UnboxedRetShape | None]:
    if not (
        ctor_cls is None and
        scopes.inline is None and
        policy.speculates and
        policy.direct_entries and
        not policy.observed and
        then is not None and
        0 <= total_params <= 7
    ):
        return bound_args, 0, Rep.REF, None, 0, None

    cand_ub = policy.state_unboxed_sig(state_addr)
    if cand_ub <= 0:
        return bound_args, 0, Rep.REF, None, 0, None

    info = _ops.unpack_unboxed_sig_full(cand_ub)
    if info.nparams != total_params:
        return bound_args, 0, Rep.REF, None, 0, None
    if info.ret_kind not in (_ops.UNBOXED_RET_INT, _ops.UNBOXED_RET_FLOAT, _ops.UNBOXED_RET_MULTI):
        return bound_args, 0, Rep.REF, None, 0, None

    for arg_i, a in enumerate(bound_args):
        if (info.arg_int_mask >> arg_i) & 1:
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
                return bound_args, 0, Rep.REF, None, 0, None
        elif (info.arg_float_mask >> arg_i) & 1:
            if not (
                a.rep is Rep.FLOAT or
                isinstance(a, _ops.BoxFloat) or
                (isinstance(a, Const) and type(a.obj) is float) or
                (
                    isinstance(a, _ops.MaterializeLocal) and
                    len(a.args) == 1 and
                    a.args[0].rep is Rep.FLOAT
                ) or
                (
                    a.rep is Rep.REF and
                    not isinstance(a, Null) and
                    type(a) not in VIRTUAL_STATIC_VALUE_OPS
                )
            ):
                return bound_args, 0, Rep.REF, None, 0, None

    if info.ret_kind == _ops.UNBOXED_RET_MULTI:
        shape: UnboxedRetShape | None
        if info.multi_kind == _ops.UNBOXED_MULTI_TUPLE:
            shape = UnboxedRetShape(kind='tuple', out_rep_codes=info.out_rep_codes)
        elif info.multi_kind == _ops.UNBOXED_MULTI_RECORD:
            shape = policy.lookup_unboxed_ret_shape(state_addr, cand_ub)
            if (
                shape is None or
                shape.kind != 'record' or
                shape.shape_hash != info.shape_hash or
                shape.cls is None
            ):
                return bound_args, 0, Rep.REF, None, 0, None
        else:
            return bound_args, 0, Rep.REF, None, 0, None
        return bound_args, 0, Rep.REF, None, cand_ub, shape

    new_bargs: list[Value] = []
    for arg_i, a in enumerate(bound_args):
        if (info.arg_int_mask >> arg_i) & 1:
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
                new_bargs.append(graph.emit_at(UnboxInt(args=[a], state=call_state)))
        elif (info.arg_float_mask >> arg_i) & 1:
            if a.rep is Rep.FLOAT or (isinstance(a, Const) and type(a.obj) is float):
                new_bargs.append(a)
            elif (
                isinstance(a, _ops.BoxFloat) or
                (
                    isinstance(a, _ops.MaterializeLocal) and
                    len(a.args) == 1 and
                    a.args[0].rep is Rep.FLOAT
                )
            ):
                new_bargs.append(a.args[0])
            else:
                new_bargs.append(graph.emit_at(UnboxFloat(args=[a], state=call_state)))
        else:
            new_bargs.append(a)

    if info.ret_kind == _ops.UNBOXED_RET_INT:
        return new_bargs, cand_ub, Rep.INT, int, 0, None
    return new_bargs, cand_ub, Rep.FLOAT, float, 0, None


def call_bound(
        graph: GraphEmitter,
        scopes: LiftScopeStack,
        policy: CompilePolicy,
        frames: FrameStateModel,
        effects: FrameEffects,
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
) -> bool:
    """
    Compile-time argument binding for an un-spliced plain function (or heap-class `__init__`): guard function
    version/defaults/kwdefaults (and class version if `ctor_cls`), allocate instance if constructor, then emit
    `CallBound` to enter `CALL_BOUND` direct entry with zero runtime keyword/default binding.
    """

    if not policy.can_call_out(instr):
        return False
    if ctor_cls is not None and policy.observed:
        return False
    code = func.__code__
    if (code.co_flags & (CO_VARARGS | CO_VARKEYWORDS | CO_OPTIMIZED)) != CO_OPTIMIZED:
        return False
    is_gen = bool(code.co_flags & CO_GENERATOR_FLAGS)
    if is_gen and ctor_cls is not None:
        return False
    total_params = code.co_argcount + code.co_kwonlyargcount
    if total_params > policy.inlining.max_bound_params:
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
        graph,
        frames,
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
    ):
        return False

    st = frames.state
    then = scopes.after(instr)
    fl_keep_locals = (
        ctor_cls is None and
        not is_gen and
        not policy.observed and
        scopes.inline is None and
        policy.speculates and
        policy.direct_entries and
        then is not None and
        0 <= total_params <= 7 and
        _rt.state_frameless_status(state_addr) != -1
    )
    effects.call_out(skip_top=window if explicit_args is not None else 0, keep_locals=fl_keep_locals)
    inst: Value | None = None
    if ctor_cls is not None:
        inst = graph.emit_at(AllocInstance(
            cls=ctor_cls,
            version=ctor_ver,
            instr=instr,
            state=frames.frame_state(instr),
        ))

    bound_args = _assemble_bound_args(graph, st, bound, nparams, kwnames, explicit_args, bound_self, inst)
    func_const = graph.emit_at(Const(obj=func, type=fixed_type(func)))
    win_entries = st.stack[len(st.stack) - window:]
    call_state = frames.frame_state(instr, next_instr=then)
    if is_gen:
        ub_sig, ub_rep, ub_type, ret_ub_sig, ret_shape = 0, Rep.REF, None, 0, None
    else:
        bound_args, ub_sig, ub_rep, ub_type, ret_ub_sig, ret_shape = _try_unboxed_bound_args(
            graph,
            scopes,
            policy,
            state_addr,
            bound_args,
            total_params,
            call_state,
            ctor_cls,
            then,
        )

    result = graph.emit_at(CallBound(
        args=[func_const, *bound_args],
        instr=instr,
        state=call_state,
        observed=policy.observed,
        window_size=window,
        state_addr=state_addr,
        ctor=ctor_cls is not None,
        is_generator=is_gen,
        unboxed_sig=ub_sig,
        ret_ub_sig=ret_ub_sig,
        ret_shape=ret_shape,
        rep=ub_rep,
        type=ub_type,
    ))
    del st.stack[len(st.stack) - window:]
    st.stack.append(Entry(result, owned=not ub_sig))
    effects.release(instr, [
        e.value
        for e in win_entries
        if (
            e.owned and
            e.value.rep is Rep.REF and
            not isinstance(e.value, (VirtualTuple, VirtualEmptyDict, VirtualFunc))
        )
    ])
    if scopes.inline is None:
        graph.emit_at(CheckBreaker(instr=instr, state=frames.frame_state(then)))
    effects.ran_python(then, defer_frame_guard=fl_keep_locals)
    return True


##


def _emit_ctor_guards_and_alloc(
        graph: GraphEmitter,
        frames: FrameStateModel,
        instr: DecodedInstr,
        callee: Value,
        cls: type,
        ver: int,
        meta_ver: int,
) -> Value:
    state = frames.frame_state(instr)
    graph.emit_at(GuardClassVersion(args=[callee], version=ver, state=state))
    if meta_ver:
        frames.guard_type(callee, type(cls), meta_ver, state)
    graph.pin(cls)
    return graph.emit_at(AllocInstance(
        cls=cls,
        version=ver,
        instr=instr,
        state=state,
    ))


def _call_ctor_zero_arg(
        graph: GraphEmitter,
        frames: FrameStateModel,
        effects: FrameEffects,
        instr: DecodedInstr,
        callee: Value,
        cls: type,
        ver: int,
        meta_ver: int,
        window: int,
        *,
        release_operands: bool,
) -> bool:
    st = frames.state
    inst = _emit_ctor_guards_and_alloc(graph, frames, instr, callee, cls, ver, meta_ver)
    operands = st.stack[len(st.stack) - window:]
    del st.stack[len(st.stack) - window:]
    st.stack.append(Entry(inst, owned=True))
    st.types[inst] = TypeFact(cls, ver)
    if release_operands:
        held = [e.value for e in operands if e.owned and e.value.rep is Rep.REF]
        if held:
            effects.release(instr, held)
    return True


def call_ctor(
        graph: GraphEmitter,
        scopes: LiftScopeStack,
        policy: CompilePolicy,
        frames: FrameStateModel,
        effects: FrameEffects,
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
) -> bool:
    """
    Heap-class constructor splicing (or direct `CallBound` fallback when `__init__` is too large to splice):
    guard class (+ metaclass) version, allocate with `AllocInstance`, and either return directly (0-arg
    `object.__init__`), splice `cls.__init__`, or call `cls.__init__` through `CALL_BOUND`.
    """

    if policy.observed:
        return False
    list_sub = not _rt.plan_ctor_alloc(cls)
    if list_sub:
        if kwnames or nargs != 0 or not _rt.plan_list_subclass_alloc(cls):
            return False

    ver = _rt.type_version(cls)
    if not ver:
        return False
    meta_ver = 0
    if type(cls) is not type:
        if not called_as_type(cls):
            return False
        meta_ver = _rt.type_version(type(cls))
        if not meta_ver:
            return False

    if list_sub:
        return _call_ctor_zero_arg(
            graph,
            frames,
            effects,
            instr,
            callee,
            cls,
            ver,
            meta_ver,
            window,
            release_operands=False,
        )

    init: object = None
    for k in cls.__mro__:
        if '__init__' in k.__dict__:
            init = k.__dict__['__init__']
            break

    if init is object.__init__ and not kwnames and nargs == 0:
        if _call_ctor_zero_arg(
            graph,
            frames,
            effects,
            instr,
            callee,
            cls,
            ver,
            meta_ver,
            window,
            release_operands=True,
        ):
            graph.record_class_assumption('ctor_init', cls, '__init__', object.__init__)
            return True
        return False

    if (scopes.inline is not None and scopes.inline.resumed is None) or type(init) is not types.FunctionType:
        return False

    st = frames.state
    if is_plain_code(init.__code__):
        mark = graph.mark()
        saved_types = dict(st.types)
        inst = _emit_ctor_guards_and_alloc(graph, frames, instr, callee, cls, ver, meta_ver)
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
            graph.record_class_assumption('ctor_init', cls, '__init__', init)
            return True

        graph.rollback(mark)
        st.types = saved_types

    if explicit_args is not None and any(a.rep in NUMBERS for a in explicit_args):
        return False
    if call_bound(
        graph,
        scopes,
        policy,
        frames,
        effects,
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
    ):
        graph.record_class_assumption('ctor_init', cls, '__init__', init)
        return True
    return False


##


def call(
        graph: GraphEmitter,
        scopes: LiftScopeStack,
        policy: CompilePolicy,
        frames: FrameStateModel,
        effects: FrameEffects,
        branches: LandingBranchPolicy,
        cfg: CfgState,
        inlining_state: InliningState,
        joins: JoinAndLoopLifter,
        splicer: Splicer,
        calls: CallRules,
        instr: DecodedInstr,
        *,
        lift_instr: LiftInstrFn,
) -> bool:
    """CALL of a known function, bound method, or heap class with positional arguments: splice or bind."""

    can_call_out = policy.can_call_out(instr)
    pure_inline_only = (
        not can_call_out and
        scopes.inline is not None and
        scopes.inline.resumed is None and
        not policy.observed
    )
    if not can_call_out and not pure_inline_only:
        return False
    st = frames.state
    nargs = instr.oparg
    if len(st.stack) < nargs + 2:
        return False
    recv = frames.settle(nargs + 1)
    callee = frames.settle(nargs + 2)
    if isinstance(callee, VirtualBoundMethod) and isinstance(recv, Null):
        if not can_call_out:
            return False
        n_in = nargs + 2
        st.stack[-n_in] = Entry(callee.args[0], owned=True)
        st.stack[-n_in + 1] = Entry(callee.args[1], owned=callee.obj_owned)
        return False  # (falls through to CallRules.call -> CALL_FOUND with [func, self, args...])

    if not isinstance(callee, Const):
        if (
            isinstance(recv, Null) and
            (local_info := inlining_state.local_func(callee)) is not None and
            _splice_local_code(
                graph,
                scopes,
                policy,
                frames,
                effects,
                branches,
                cfg,
                inlining_state,
                joins,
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
        if not can_call_out:
            return False
        return _splice_profiled_call(
            graph,
            scopes,
            policy,
            frames,
            cfg,
            splicer,
            calls,
            instr,
            callee,
            recv,
            nargs,
            nargs + 2,
            lift_instr=lift_instr,
        )

    obj = callee.obj
    if type(obj) is types.FunctionType:
        if not isinstance(recv, Null) and may_be_null(recv, st):
            return False
        nparams = nargs if isinstance(recv, Null) else nargs + 1
        if splicer.splice_function(instr, obj, nparams, nargs + 2, lift_instr=lift_instr):
            return True
        if not can_call_out:
            return False
        code = obj.__code__
        if nparams < code.co_argcount or code.co_kwonlyargcount > 0:
            return call_bound(graph, scopes, policy, frames, effects, instr, obj, nparams, nargs + 2)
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
        if not can_call_out:
            return False
        code = fn.__code__
        if nargs + 1 < code.co_argcount or code.co_kwonlyargcount > 0:
            return call_bound(
                graph,
                scopes,
                policy,
                frames,
                effects,
                instr,
                fn,
                nargs + 1,
                nargs + 2,
                bound_self=obj.__self__,
            )
        return False

    if can_call_out and isinstance(obj, type) and isinstance(recv, Null) and not calls.has_record(instr.offset):
        return call_ctor(
            graph,
            scopes,
            policy,
            frames,
            effects,
            splicer,
            instr,
            callee,
            obj,
            nargs,
            nargs + 2,
            lift_instr=lift_instr,
        )

    return False


def call_kw(
        graph: GraphEmitter,
        scopes: LiftScopeStack,
        policy: CompilePolicy,
        frames: FrameStateModel,
        effects: FrameEffects,
        cfg: CfgState,
        splicer: Splicer,
        calls: CallRules,
        instr: DecodedInstr,
        *,
        lift_instr: LiftInstrFn,
) -> bool:
    """CALL_KW of a known function, bound method, or heap class with constant keyword names: splice or bind."""

    can_call_out = policy.can_call_out(instr)
    pure_inline_only = (
        not can_call_out and
        scopes.inline is not None and
        scopes.inline.resumed is None and
        not policy.observed
    )
    if not can_call_out and not pure_inline_only:
        return False
    st = frames.state
    nargs = instr.oparg
    if len(st.stack) < nargs + 3:
        return False
    kwnames_v = frames.settle(1)
    if not isinstance(kwnames_v, Const) or type(kwnames_v.obj) is not tuple:
        return False
    recv = frames.settle(nargs + 2)
    callee = frames.settle(nargs + 3)
    if not isinstance(callee, Const):
        if not can_call_out:
            return False
        return _splice_profiled_call(
            graph,
            scopes,
            policy,
            frames,
            cfg,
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
        if splicer.splice_function(
            instr,
            obj,
            nparams,
            nargs + 3,
            lift_instr=lift_instr,
            kwnames=kwnames_v.obj,
        ):
            return True
        if not can_call_out:
            return False
        return call_bound(graph, scopes, policy, frames, effects, instr, obj, nparams, nargs + 3, kwnames=kwnames_v.obj)

    if type(obj) is types.MethodType and type(obj.__func__) is types.FunctionType and isinstance(recv, Null):
        fn = obj.__func__
        if splicer.splice_function(
            instr,
            fn,
            nargs + 1,
            nargs + 3,
            lift_instr=lift_instr,
            kwnames=kwnames_v.obj,
            bound_self=obj.__self__,
        ):
            return True
        if not can_call_out:
            return False
        return call_bound(
            graph,
            scopes,
            policy,
            frames,
            effects,
            instr,
            fn,
            nargs + 1,
            nargs + 3,
            kwnames=kwnames_v.obj,
            bound_self=obj.__self__,
        )

    if can_call_out and isinstance(obj, type) and isinstance(recv, Null):
        return call_ctor(
            graph,
            scopes,
            policy,
            frames,
            effects,
            splicer,
            instr,
            callee,
            obj,
            nargs,
            nargs + 3,
            lift_instr=lift_instr,
            kwnames=kwnames_v.obj,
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
        graph: GraphEmitter,
        scopes: LiftScopeStack,
        policy: CompilePolicy,
        frames: FrameStateModel,
        effects: FrameEffects,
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
                call_bound(graph, scopes, policy, frames, effects, instr, obj, len(explicit), 4, explicit_args=explicit)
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
                call_bound(
                    graph,
                    scopes,
                    policy,
                    frames,
                    effects,
                    instr,
                    fn,
                    len(explicit) + 1,
                    4,
                    explicit_args=explicit,
                    bound_self=obj.__self__,
                )
            ):
                return True
            return False

        if isinstance(obj, type):
            return call_ctor(
                graph,
                scopes,
                policy,
                frames,
                effects,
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
        not isinstance(func_v, (VirtualTuple, VirtualEmptyDict, VirtualDict, VirtualBoundMethod, VirtualFunc))
    ):
        cal_ex = scopes.profile.read(Callees, instr.offset)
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
        graph: GraphEmitter,
        scopes: LiftScopeStack,
        policy: CompilePolicy,
        frames: FrameStateModel,
        effects: FrameEffects,
        instr: DecodedInstr,
        func_v: Value,
        explicit: tuple[Value, ...],
) -> bool:
    st = frames.state
    if len(explicit) > 8 or not all(a.rep not in NUMBERS for a in explicit):
        return False

    is_vbm = isinstance(func_v, VirtualBoundMethod)
    if not is_vbm and (
        isinstance(func_v, (VirtualTuple, VirtualEmptyDict, VirtualDict, VirtualFunc)) or
        func_v.rep is not Rep.REF or
        st.stack[-4].local is not None
    ):
        return False

    effects.call_out(skip_top=4)
    arg_refs = [
        graph.emit_at(BoxBool(args=[a])) if a.rep is Rep.BOOL else a
        for a in explicit
    ]
    window = st.stack[len(st.stack) - 4:]
    then = scopes.after(instr)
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

    result = graph.emit_at(CallEx(
        args=call_args,
        instr=instr,
        state=frames.frame_state(instr, next_instr=then),
        observed=policy.observed,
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
            not isinstance(e.value, (VirtualTuple, VirtualEmptyDict, VirtualDict, VirtualBoundMethod, VirtualFunc))
        )
    )
    effects.release(instr, to_release)
    if scopes.inline is None:
        graph.emit_at(CheckBreaker(instr=instr, state=frames.frame_state(then)))
    effects.ran_python(then)
    return True


def _call_ex_varargs_forward(
        scopes: LiftScopeStack,
        frames: FrameStateModel,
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
    caller_code = scopes.code
    caller_va_idx = (
        caller_code.co_argcount + caller_code.co_kwonlyargcount
        if (caller_code.co_flags & CO_VARARGS) else -1
    )
    args_kt = frames.known_type(args_v)
    arg_is_tuple_or_list = (
        args_kt is tuple or
        args_kt is list or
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
        graph: GraphEmitter,
        scopes: LiftScopeStack,
        frames: FrameStateModel,
        effects: FrameEffects,
        instr: DecodedInstr,
        func_v: Value,
        recv_v: Value,
        args_v: Value,
        kw_v: Value,
) -> bool:
    st = frames.state
    if isinstance(func_v, VirtualBoundMethod):
        if (
            not isinstance(recv_v, Null) or
            isinstance(args_v, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod, VirtualFunc)) or
            isinstance(kw_v, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod, VirtualFunc))
        ):
            return False

        effects.call_out(skip_top=4)
        window = st.stack[len(st.stack) - 4:]
        then = scopes.after(instr)
        result = graph.emit_at(CallEx(
            args=[func_v.args[0], func_v.args[1], window[2].value, window[3].value],
            instr=instr,
            state=frames.frame_state(instr, next_instr=then),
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
        effects.release(instr, to_release)
        if scopes.inline is None:
            graph.emit_at(CheckBreaker(instr=instr, state=frames.frame_state(then)))
        effects.ran_python(then)
        return True

    effects.call_out()
    window = st.stack[len(st.stack) - 4:]
    then = scopes.after(instr)
    result = graph.emit_at(CallEx(
        args=[e.value for e in window],
        instr=instr,
        state=frames.frame_state(instr, next_instr=then),
        observed=False,
        virtual=False,
    ))
    del st.stack[len(st.stack) - 4:]
    st.stack.append(Entry(result, owned=True))
    effects.release(instr, [e.value for e in window if e.owned and e.value.rep is Rep.REF])
    if scopes.inline is None:
        graph.emit_at(CheckBreaker(instr=instr, state=frames.frame_state(then)))
    effects.ran_python(then)
    return True


def call_ex(
        graph: GraphEmitter,
        scopes: LiftScopeStack,
        policy: CompilePolicy,
        frames: FrameStateModel,
        effects: FrameEffects,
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

    if not policy.can_call_out(instr):
        return False
    st = frames.state
    if len(st.stack) < 4:
        return False
    kw_v = frames.settle(1)
    args_v = frames.settle(2)
    recv_v = frames.settle(3)
    func_v = frames.settle(4)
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
        if _call_ex_virtual_known(
            graph,
            scopes,
            policy,
            frames,
            effects,
            splicer,
            instr,
            func_v,
            explicit,
            kwnames_ex,
            lift_instr=lift_instr,
        ):
            return True
        if not kwnames_ex and _call_ex_virtual_vec(
            graph,
            scopes,
            policy,
            frames,
            effects,
            instr,
            func_v,
            explicit,
        ):
            return True

    # If `kw_v` was a `VirtualDict` and we couldn't splice, materialize an exact fresh copy before falling through!
    if isinstance(kw_v, VirtualDict):
        st.stack[-1] = frames.boxed(st.stack[-1])
        kw_v = st.stack[-1].value

    if policy.observed:
        return False

    if (
        isinstance(kw_v, (Null, VirtualEmptyDict)) and
        not isinstance(args_v, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod, VirtualFunc)) and
        args_v.rep is Rep.REF and
        isinstance(recv_v, Null) and
        _call_ex_varargs_forward(scopes, frames, splicer, instr, func_v, args_v, lift_instr=lift_instr)
    ):
        return True

    return _call_ex_bound_or_generic(graph, scopes, frames, effects, instr, func_v, recv_v, args_v, kw_v)
