"""Function-level splicing driver: argument binding, guards, exit emission, and join merging (docs/79)."""
import types
import typing as ta

from .... import _rt
from ....bytecode.decoding import Block as DecodedBlock
from ....bytecode.decoding import DecodedCode
from ....bytecode.decoding import DecodedInstr
from ....bytecode.decoding import UnsupportedError
from ....bytecode.decoding import decode
from ....utils import check
from ....utils import dataclasses as dc
from ...ir.graphs import Block
from ...ir.graphs import Branch
from ...ir.graphs import Jump
from ...ir.graphs import SplicedSiteRecord
from ...ir.ops import BoolNot
from ...ir.ops import BoolOf
from ...ir.ops import BuildDict
from ...ir.ops import CheckBreaker
from ...ir.ops import Close
from ...ir.ops import Const
from ...ir.ops import ConstBool
from ...ir.ops import GuardFunction
from ...ir.ops import GuardGlobal
from ...ir.ops import GuardIs
from ...ir.ops import IsTrue
from ...ir.ops import ListToTuple
from ...ir.ops import LoadField
from ...ir.ops import Null
from ...ir.ops import Resumed
from ...ir.ops import VirtualEmptyDict
from ...ir.ops import VirtualFunc
from ...ir.ops import VirtualTuple
from ...ir.optraits import NON_CLOBBERING_IR_OPS
from ...ir.reps import Rep
from ...ir.states import FrameState
from ...ir.values import Value
from ..capabilities.branchpolicy import LandingBranchPolicy
from ..capabilities.cfgstate import CfgState
from ..capabilities.coercer import ValueCoercer
from ..capabilities.effects import FrameEffects
from ..capabilities.framemodel import FrameStateModel
from ..capabilities.graphemit import GraphEmitter
from ..capabilities.graphemit import GraphMark
from ..capabilities.inliningstate import InliningState
from ..capabilities.policy import CompilePolicy
from ..capabilities.scopes import LiftScopeStack
from ..errors import HirUnsupportedError
from ..plans import NO_CALL_PLANS
from ..tracking import IMMUTABLE_TYPES
from ..tracking import NUMBERS
from ..tracking import UNBOUND
from ..tracking import Entry
from ..tracking import Inline
from ..tracking import Local
from ..tracking import NotInlinedError
from ..tracking import State
from ..tracking import TypeFact
from ..tracking import fixed_type
from ..tracking import type_in
from .common import CO_VARARGS
from .common import CO_VARKEYWORDS
from .common import NO_BOUND_SELF
from .common import BoundParams
from .common import Exit
from .common import LiftInstrFn
from .common import bind_call_params
from .common import is_plain_code
from .common import is_plain_coro
from .common import is_virtual_arg
from .common import merge_deferred_phis
from .common import returns_only_none
from .splicecfg import body_of
from .splicecfg import get_callee_plans
from .splicecfg import only_raises
from .splicecfg import resumes_at
from .splicecfg import splice_cfg
from .spliceprofit import check_forbid_not_implemented
from .spliceprofit import check_splice_budget
from .spliceprofit import check_unprofiled_callee
from .spliceprofit import enforce_nonneg_int_exits
from .spliceprofit import try_drop_pure_leaf_resumed


if ta.TYPE_CHECKING:
    from ..lifter.joins import JoinAndLoopLifter


##


@dc.dataclass(frozen=True, kw_only=True, slots=True)
class SpliceRequest:
    """Bundled call-site parameters for a single function splice attempt."""

    instr: DecodedInstr = dc.field() | dc.field_options(repr_fn='short')
    func: types.FunctionType
    nparams: int
    window: int
    kwnames: tuple[object, ...] = dc.field(default=()) | dc.field_options(repr_fn='short')
    explicit_args: tuple[Value, ...] | None = dc.field(default=None) | dc.field_options(repr_fn='short')
    bound_self: object = dc.field(default=NO_BOUND_SELF) | dc.field_options(repr_fn='short')
    bound_self_val: Value | None = dc.field(default=None) | dc.field_options(repr_fn='short')
    ctor_inst: Value | None = dc.field(default=None) | dc.field_options(repr_fn='short')
    extra_drop: Value | None = dc.field(default=None) | dc.field_options(repr_fn='short')
    swap_pair: bool = False
    rotate_setitem: bool = False
    discard_result: bool = False
    guard_self: tuple[Value, type, int] | None = dc.field(default=None) | dc.field_options(repr_fn='short')
    guard_other: tuple[type, int] | None = dc.field(default=None) | dc.field_options(repr_fn='or_none')
    guard_prop: tuple[object, int, int, int, object] | None = (
        dc.field(default=None) | dc.field_options(repr_fn='short')
    )
    guard_is: tuple[Value, object] | None = dc.field(default=None) | dc.field_options(repr_fn='short')
    forbid_not_implemented: bool = False
    require_nonneg_int: bool = False
    varargs_tuple: Value | None = dc.field(default=None) | dc.field_options(repr_fn='short')


@dc.dataclass(slots=True)
class _SplicePlan:
    code: types.CodeType
    depth: int
    version: int
    loop_depth: int
    cond_depth: int
    await_end: DecodedInstr | None = dc.field() | dc.field_options(repr_fn='short')
    is_await_coro: bool
    virtual_arg_roots: set[Value] = dc.field() | dc.field_options(repr_fn='short')
    has_varargs: bool
    has_varkw: bool
    bound: BoundParams = dc.field() | dc.field_options(repr_fn='short')
    decoded: DecodedCode = dc.field() | dc.field_options(repr_fn='short')
    order: list[DecodedBlock] = dc.field() | dc.field_options(repr_fn='short')
    live_instrs: int


##


def _collect_virtual_arg_roots(st: State, req: SpliceRequest) -> set[Value]:
    """Detect PEA-virtualizable arguments before sizing/depth gating."""

    roots: set[Value] = set()
    if req.ctor_inst is not None:
        roots.add(req.ctor_inst)
    if req.bound_self_val is not None and is_virtual_arg(req.bound_self_val):
        roots.add(req.bound_self_val)
    if req.varargs_tuple is not None and is_virtual_arg(req.varargs_tuple):
        roots.add(req.varargs_tuple)

    if req.explicit_args is not None:
        for ea in req.explicit_args:
            if is_virtual_arg(ea):
                roots.add(ea)
    else:
        has_bound_pre = req.bound_self_val is not None or req.bound_self is not NO_BOUND_SELF
        args_end_pre = len(st.stack) - (1 if req.kwnames else 0)
        n_stack_args_pre = req.nparams - (1 if has_bound_pre else 0)
        for at in range(max(0, args_end_pre - n_stack_args_pre), args_end_pre):
            sv = st.stack[at].value
            if is_virtual_arg(sv):
                roots.add(sv)

    return roots


def _decode_and_trim_coro(
        code: types.CodeType,
        is_await_coro: bool,
        *,
        refuse_instrumented: bool = True,
        cache: dict[tuple[types.CodeType, bool], DecodedCode | None] | None = None,
) -> DecodedCode | None:
    cache_key = (code, is_await_coro)
    if cache is not None and cache_key in cache:
        return cache[cache_key]

    try:
        decoded: DecodedCode | None = decode(code, refuse_instrumented=refuse_instrumented)
    except UnsupportedError:
        decoded = None

    if decoded is None or not is_await_coro:
        if cache is not None:
            cache[cache_key] = decoded
        return decoded

    if any(i.opinfo.name == 'YIELD_VALUE' for i in decoded.instrs):
        if cache is not None:
            cache[cache_key] = None
        return None

    by_lbl_c = {b.label: b for b in decoded.blocks}
    entry_c = by_lbl_c[decoded.entry_label]
    if (
        len(entry_c.instrs) != 1 or
        entry_c.instrs[0].opinfo.name != 'RETURN_GENERATOR' or
        len(entry_c.successors) != 1
    ):
        if cache is not None:
            cache[cache_key] = None
        return None

    body_lbl = entry_c.successors[0]
    body_blk = by_lbl_c[body_lbl]
    if not body_blk.instrs or body_blk.instrs[0].opinfo.name != 'POP_TOP' or len(body_blk.instrs) < 2:
        if cache is not None:
            cache[cache_key] = None
        return None

    # Skip `RETURN_GENERATOR` and the initial `POP_TOP` (which only pops `send(None)`'s None).
    trimmed = dc.replace(body_blk, instrs=body_blk.instrs[1:], entry_depth=0)
    out = dc.replace(
        decoded,
        entry_label=body_lbl,
        blocks=tuple(trimmed if b.label == body_lbl else b for b in decoded.blocks if b.label != entry_c.label),
    )
    if cache is not None:
        cache[cache_key] = out
    return out


def _prepare_splice_plan(
        graph: GraphEmitter,
        scopes: LiftScopeStack,
        policy: CompilePolicy,
        frames: FrameStateModel,
        cfg_state: CfgState,
        inlining_state: InliningState,
        req: SpliceRequest,
) -> _SplicePlan | None:
    st = frames.state
    code = req.func.__code__
    depth = scopes.inline.depth + 1 if scopes.inline is not None else 1
    version = _rt.code_version(code)
    if scopes.inline is None and req.instr.offset in policy.no_splice:
        return None

    await_end: DecodedInstr | None = (
        cfg_state.await_end
        if scopes.inline is None and req.instr.opinfo.name in ('CALL', 'CALL_KW') else
        None
    )

    cfg = policy.inlining
    is_await_coro = False
    if depth > cfg.max_inline_depth_virtual or not version:
        return None

    virtual_arg_roots = _collect_virtual_arg_roots(st, req)
    has_virtual_arg = bool(virtual_arg_roots)
    if depth > cfg.max_inline_depth and not has_virtual_arg:
        return None

    if not is_plain_code(code):
        if await_end is not None and is_plain_coro(code) and req.ctor_inst is None and not req.discard_result:
            is_await_coro = True
        else:
            return None

    has_varargs = bool(code.co_flags & CO_VARARGS)
    has_varkw = bool(code.co_flags & CO_VARKEYWORDS)
    bound = bind_call_params(
        code,
        req.func.__defaults__,
        req.func.__kwdefaults__,
        req.nparams,
        req.kwnames,
        allow_varargs=has_varargs,
        allow_varkw=has_varkw,
    )
    if bound is None:
        return None

    if req.varargs_tuple is not None:
        if not has_varargs or has_varkw or req.kwnames or bound.npos != bound.argcount:
            return None
        vt_known = frames.known_type(req.varargs_tuple)
        if (
            (vt_known is not tuple and vt_known is not list and vt_known is not None) or
            (vt_known is list and scopes.inline is not None) or
            (vt_known is None and not _rt.type_version(tuple))
        ):
            return None

    if bound.varkw_pairs and is_await_coro:
        return None

    decoded = _decode_and_trim_coro(
        code,
        is_await_coro,
        refuse_instrumented=not policy.allow_instrumented,
        cache=inlining_state.decoded_callees,
    )
    if decoded is None:
        return None
    if req.ctor_inst is not None and not returns_only_none(decoded, code):
        return None

    loop_depth = (
        inlining_state.loop_depth_at(req.instr.offset, in_loop_fallback=graph.cur.loop)
        if scopes.inline is None else
        0
    )
    cond_depth = inlining_state.cond_depth_at(req.instr.offset) if scopes.inline is None else 0
    compact_caller = inlining_state.caller_instrs <= cfg.nested_loop_caller_max_instrs

    if bound.kwonly or has_varargs or has_varkw:
        max_instrs = cfg.max_inline_instrs_wrapper
    elif has_virtual_arg:
        max_instrs = cfg.max_inline_instrs_virtual
    elif scopes.inline is None and cfg.enable_value_ranking and loop_depth >= 2 and compact_caller:
        max_instrs = cfg.max_inline_instrs_nested_loop
    elif scopes.inline is None and cfg.enable_value_ranking and loop_depth >= 1:
        max_instrs = cfg.max_inline_instrs_loop
    else:
        max_instrs = cfg.max_inline_instrs

    order = body_of(decoded, handlers=True, max_instrs=max_instrs)
    if order is None:
        return None

    if (
        scopes.inline is None and
        not graph.cur.loop and
        any(b.instrs[-1].opinfo.control == 'for_iter' for b in order) and
        any(
            i.opinfo.name == 'BINARY_SLICE' or
            (i.opinfo.name == 'LOAD_CONST' and isinstance(code.co_consts[i.oparg], slice))
            for b in order for i in b.instrs
        )
    ):
        return None

    by_lbl_ord = {b.label: b for b in decoded.blocks}
    live_instrs = sum(len(b.instrs) for b in order if not only_raises(by_lbl_ord, b))
    if depth > cfg.max_inline_depth and live_instrs > cfg.virtual_arg_extra_depth_instrs:
        return None

    return _SplicePlan(
        code=code,
        depth=depth,
        version=version,
        loop_depth=loop_depth,
        cond_depth=cond_depth,
        await_end=await_end,
        is_await_coro=is_await_coro,
        virtual_arg_roots=virtual_arg_roots,
        has_varargs=has_varargs,
        has_varkw=has_varkw,
        bound=bound,
        decoded=decoded,
        order=order,
        live_instrs=live_instrs,
    )


##


def _collect_splice_arg_vals(
        graph: GraphEmitter,
        frames: FrameStateModel,
        caller: State,
        req: SpliceRequest,
) -> list[Value]:
    arg_vals: list[Value] = []
    has_bound = req.bound_self_val is not None or req.bound_self is not NO_BOUND_SELF
    if req.bound_self_val is not None:
        arg_vals.append(req.bound_self_val)
    elif req.bound_self is not NO_BOUND_SELF:
        graph.pin(req.bound_self)
        arg_vals.append(graph.emit_at(Const(obj=req.bound_self, type=fixed_type(req.bound_self))))

    if req.explicit_args is not None:
        arg_vals.extend(req.explicit_args)
    else:
        args_end = len(caller.stack) - (1 if req.kwnames else 0)
        n_stack_args = req.nparams - (1 if has_bound else 0)
        for at in range(args_end - n_stack_args, args_end):
            entry = caller.stack[at]
            if (entry.local is not None and entry.value.rep not in NUMBERS) or isinstance(entry.value, VirtualFunc):
                caller.stack[at] = entry = frames.boxed(entry)
            arg_vals.append(entry.value)

        if req.swap_pair and len(arg_vals) == 2:
            arg_vals[0], arg_vals[1] = arg_vals[1], arg_vals[0]
        elif req.rotate_setitem and len(arg_vals) == 3:
            arg_vals[0], arg_vals[1], arg_vals[2] = arg_vals[1], arg_vals[2], arg_vals[0]

    return arg_vals


def _emit_splice_guards(
        graph: GraphEmitter,
        frames: FrameStateModel,
        req: SpliceRequest,
        plan: _SplicePlan,
        arg_vals: list[Value],
) -> FrameState:
    call_state = frames.frame_state(req.instr)
    if req.ctor_inst is not None:
        call_state = dc.replace(call_state, drops=(*call_state.drops, req.ctor_inst))
    if req.extra_drop is not None:
        call_state = dc.replace(call_state, drops=(*call_state.drops, req.extra_drop))
    if req.guard_self is not None:
        frames.guard_type(req.guard_self[0], req.guard_self[1], req.guard_self[2], call_state)
    if req.guard_is is not None:
        graph.emit_at(GuardIs(args=[req.guard_is[0]], obj=req.guard_is[1], state=call_state))
        graph.pin(req.guard_is[1])
    if req.guard_other is not None and len(arg_vals) >= 2 and arg_vals[1].rep is Rep.REF:
        frames.guard_type(arg_vals[1], req.guard_other[0], req.guard_other[1], call_state)
    if req.varargs_tuple is not None and frames.known_type(req.varargs_tuple) is None:
        frames.guard_type(req.varargs_tuple, tuple, _rt.type_version(tuple), call_state)

    if req.guard_prop is not None:
        p_obj, p_ver, fget_off, fget_valid, p_getter = req.guard_prop
        held = graph.emit_at(Const(obj=p_obj))
        frames.guard_type(held, type(p_obj), p_ver, call_state)
        fget_val = graph.emit_at(LoadField(
            args=[held],
            offset=fget_off,
            valid_offset=fget_valid,
            state=call_state,
        ))
        graph.emit_at(GuardIs(
            args=[fget_val],
            obj=p_getter,
            state=dc.replace(call_state, drops=(*call_state.drops, fget_val)),
        ))
        graph.emit_at(Close(args=[fget_val]))
        graph.pin(p_obj)

    func_defaults = req.func.__defaults__
    func_kwdefaults = req.func.__kwdefaults__
    graph.emit_at(GuardFunction(
        func=req.func,
        version=plan.version,
        code=plan.code,
        defaults=func_defaults,
        kwdefaults=func_kwdefaults,
        state=call_state,
        own=_rt.entry_mode() == 'vectorcall' or _rt.has_vectorcall_entry(req.func),
    ))
    if func_defaults is not None:
        graph.pin(func_defaults)
    if func_kwdefaults is not None:
        graph.pin(func_kwdefaults)

    return call_state


def _build_splice_params_and_ctx(
        graph: GraphEmitter,
        scopes: LiftScopeStack,
        policy: CompilePolicy,
        frames: FrameStateModel,
        inlining_state: InliningState,
        req: SpliceRequest,
        plan: _SplicePlan,
        outer_inline: Inline | None,
        start: Block,
        call_state: FrameState,
        arg_vals: list[Value],
) -> tuple[list[Local], Inline, int, int]:
    bound = plan.bound
    func_kwdefaults = req.func.__kwdefaults__
    params: list[Local] = [UNBOUND] * (bound.argcount + bound.kwonly)
    for i in range(min(bound.npos, bound.argcount)):
        params[i] = arg_vals[i]
    for slot, j_kw in bound.kw_slots:
        params[slot] = arg_vals[bound.npos + j_kw]

    for i, default in bound.pos_defaults:
        params[i] = graph.emit_at(Const(obj=default, type=fixed_type(default)))
        graph.pin(default)

    if bound.kw_defaults:
        kw_dict = check.not_none(func_kwdefaults)
        for i, pname, kw_val in bound.kw_defaults:
            graph.emit_at(GuardGlobal(
                global_name=pname,
                obj=kw_val,
                globals=kw_dict,
                builtins=kw_dict,
                own=False,
                state=call_state,
            ))
            params[i] = graph.emit_at(Const(obj=kw_val, type=fixed_type(kw_val)))
            graph.pin(kw_val)

    va_from_list = req.varargs_tuple is not None and frames.known_type(req.varargs_tuple) is list
    va_slot = -1
    if plan.has_varargs:
        if req.varargs_tuple is not None:
            va_slot = len(params)
            params.append(req.varargs_tuple)
        else:
            extra = arg_vals[bound.argcount:bound.npos]
            clean_extra = [
                frames.boxed(Entry(v, owned=False)).value
                if isinstance(v, (VirtualTuple, VirtualEmptyDict)) else v
                for v in extra
            ]
            params.append(graph.emit_at(VirtualTuple(args=clean_extra)))

    varkw_slot = -1
    if plan.has_varkw:
        varkw_slot = len(params)
        if not bound.varkw_pairs:
            params.append(graph.emit_at(VirtualEmptyDict()))
        else:
            params.append(UNBOUND)

    total_params = len(params)
    if outer_inline is None:
        ctx = Inline(
            call_state,
            total_params,
            plan.depth,
            req.func,
            window=req.window,
            ctor_inst=req.ctor_inst,
        )
        ctx.quiet = req.instr.offset in policy.spliced.quiet
        ctx.counting = policy.is_counted_splice(req.instr.offset)
        if plan.is_await_coro:
            ctx.resumed = None
        else:
            resumed = graph.graph.new_block('resumed')
            first = graph.graph.new_block('spliced')
            for made in (resumed, first):
                made.preds = [start]
                made.loop = start.loop

            start.term = Branch(
                cond=graph.emit_at(ConstBool(value=True)),
                then=first,
                orelse=resumed,
            )
            graph.cur = first
            ctx.resumed = resumed
            if va_from_list and req.varargs_tuple is not None:
                va_tup = graph.emit_at(ListToTuple(
                    args=[req.varargs_tuple],
                    state=call_state,
                ))
                params[va_slot] = va_tup
                ctx.owned_locals.add(va_slot)
    elif outer_inline.resumed is None:
        ctx = Inline(
            call_state,
            total_params,
            plan.depth,
            req.func,
            in_loop=outer_inline.in_loop,
            resumed=None,
            done=False,
            window=req.window,
            quiet=outer_inline.quiet,
            counting=outer_inline.counting,
            parent_frame=None,
            ctor_inst=req.ctor_inst,
        )
    else:
        parent_cal = check.not_none(call_state.callee)
        parent_frame = dc.replace(
            parent_cal,
            stack=parent_cal.stack[:len(parent_cal.stack) - req.window],
            next_offset=scopes.after(req.instr).resume_offset,
            push_null=req.instr.opinfo.name == 'LOAD_ATTR' and bool(req.instr.oparg & 1),
            discard_result=req.discard_result,
        )
        ctx = Inline(
            dc.replace(call_state, callee=None),
            total_params,
            plan.depth,
            req.func,
            in_loop=outer_inline.in_loop,
            resumed=outer_inline.resumed,
            done=parent_frame.done,
            window=req.window,
            quiet=outer_inline.quiet,
            counting=outer_inline.counting,
            parent_frame=parent_frame,
            ctor_inst=req.ctor_inst,
        )

    if bound.varkw_pairs and varkw_slot >= 0:
        vk_args: list[Value] = []
        vk_owned: list[bool] = []
        for k_name, j_kw in bound.varkw_pairs:
            k_const = graph.emit_at(Const(obj=k_name, type=str))
            v_entry = frames.boxed(Entry(arg_vals[bound.npos + j_kw], owned=False))
            vk_args.append(k_const)
            vk_args.append(v_entry.value)
            vk_owned.append(False)
            vk_owned.append(v_entry.owned)
        bd_kw = graph.emit_at(BuildDict(args=vk_args, owned=tuple(vk_owned)))
        params[varkw_slot] = bd_kw
        ctx.owned_locals.add(varkw_slot)
        inlining_state.fresh_varkw_dicts.add(bd_kw)

    return params, ctx, va_slot, varkw_slot


##


def _emit_splice_exits(
        graph: GraphEmitter,
        frames: FrameStateModel,
        effects: FrameEffects,
        req: SpliceRequest,
        plan: _SplicePlan,
        caller: State,
        exits: list[Exit],
        outer_inline: Inline | None,
) -> tuple[list[tuple[Block, State]], list[list[Value]]]:
    """Each way out of the body, back in the caller: the call's operands gone, its result in their place."""

    ends: list[tuple[Block, State]] = []
    added_deferred: list[list[Value]] = []
    for way in exits:
        after = caller.copy()
        after.ints.update(way.state.ints)
        after.floats.update(way.state.floats)
        if way.held.ran_python:
            after.clear_types()
            after.types.update(way.state.types)
        else:
            after.types.update(way.state.types)
            after.poly_types.update(way.state.poly_types)

        graph.cur, frames.state = way.block, after
        operands = after.stack[len(after.stack) - req.window:]
        del after.stack[len(after.stack) - req.window:]

        if req.discard_result:
            extra_ret = [way.result.value] if way.result.owned and way.result.value.rep is Rep.REF else []
        elif req.ctor_inst is not None:
            after.stack.append(Entry(req.ctor_inst, owned=True))
            extra_ret = [way.result.value] if way.result.owned and way.result.value.rep is Rep.REF else []
        elif plan.is_await_coro:
            after.stack.append(Entry(graph.emit_at(Const(obj=None, type=type(None))), owned=False))
            after.stack.append(Entry(graph.emit_at(Null()), owned=False))
            after.stack.append(way.result)
            extra_ret = []
        elif req.instr.opinfo.name == 'CONTAINS_OP':
            flag_v = way.result.value
            if isinstance(flag_v, Const) and type(flag_v.obj) is bool:
                flag_v = graph.emit_at(ConstBool(value=bool(flag_v.obj) ^ bool(req.instr.oparg & 1)))
            else:
                if flag_v.rep is not Rep.BOOL:
                    flag_v = graph.emit_at(IsTrue(args=[flag_v]))
                if req.instr.oparg & 1:
                    flag_v = graph.emit_at(BoolNot(args=[flag_v]))
            after.stack.append(Entry(flag_v, owned=False))
            extra_ret = [way.result.value] if way.result.owned and way.result.value.rep is Rep.REF else []
        else:
            after.stack.append(way.result)
            extra_ret = []

        leftovers = [
            *way.held.deferred,
            *(ta.cast(Value, way.state.locals[i]) for i in sorted(way.held.owned_locals)),
            *extra_ret,
            *([req.extra_drop] if req.extra_drop is not None else []),
        ]
        owned_ops = [*(e.value for e in operands if e.owned and e.value.rep is Rep.REF), *leftovers]
        if outer_inline is not None:
            mark_def = len(outer_inline.deferred)
            effects.release(req.instr, owned_ops)
            added_deferred.append(outer_inline.deferred[mark_def:])
            del outer_inline.deferred[mark_def:]
        else:
            effects.release(req.instr, owned_ops, then=plan.await_end if plan.is_await_coro else None)

        ends.append((graph.cur, frames.state))

    return ends, added_deferred


def _emit_resumed_exit(
        graph: GraphEmitter,
        scopes: LiftScopeStack,
        policy: CompilePolicy,
        frames: FrameStateModel,
        coercer: ValueCoercer,
        effects: FrameEffects,
        req: SpliceRequest,
        plan: _SplicePlan,
        caller: State,
        resumed_at: Block,
        exits: list[Exit],
        ends: list[tuple[Block, State]],
) -> None:
    """Emit the interpreter-resumed exit path and align its result representation with the body exits."""

    after = caller.copy()
    graph.cur, frames.state = resumed_at, after
    operands = after.stack[len(after.stack) - req.window:]
    del after.stack[len(after.stack) - req.window:]
    after.clear_types()

    res_obs = policy.observed and not req.discard_result
    result = graph.emit_at(Resumed(depth=len(after.stack), observed=res_obs))
    if plan.is_await_coro:
        after.stack.append(Entry(graph.emit_at(Const(obj=None, type=type(None))), owned=False))
        after.stack.append(Entry(graph.emit_at(Null()), owned=False))
        after.stack.append(Entry(result, owned=True))
    elif not req.discard_result:
        after.stack.append(Entry(result, owned=True))

    res_drops = [result] if req.discard_result else []
    then = check.not_none(plan.await_end) if plan.is_await_coro else scopes.after(req.instr)
    effects.release(
        req.instr,
        [*res_drops, *(e.value for e in operands if e.owned and e.value.rep is Rep.REF)],
        then=then,
    )
    if req.instr.opinfo.name in ('CALL', 'CALL_KW', 'CALL_FUNCTION_EX', 'BINARY_OP'):
        graph.emit_at(CheckBreaker(instr=req.instr, state=frames.frame_state(then)))
    effects.ran_python_at(then)

    if not req.discard_result:
        reps = (
            {Rep.REF} if req.ctor_inst is not None else
            {Rep.BOOL} if req.instr.opinfo.name == 'CONTAINS_OP' else
            {way.result.value.rep for way in exits}
        )
        rep = next(iter(reps)) if len(reps) == 1 else Rep.REF
        if rep is not Rep.REF:
            st = frames.state
            top = st.stack[-1]
            state = frames.frame_state(then)
            number: Value
            if rep is Rep.INT:
                number = coercer.int_of(top, state)
            elif rep is Rep.FLOAT:
                number = coercer.float_of(top, float, state)
            else:
                number = graph.emit_at(BoolOf(args=[top.value], state=state))

            st.stack[-1] = Entry(number)
            coercer.release_number(top)

        elif ends and not plan.is_await_coro and policy.speculates and not policy.observed:
            exit_tfs: list[TypeFact | None] = []
            for _, end_st in ends:
                ev = end_st.stack[-1].value
                tf = end_st.types.get(ev)
                if (
                    tf is None and
                    ev.type is not None and
                    type_in(ev.type, IMMUTABLE_TYPES) and
                    ev.type is not type(None)
                ):
                    iv = _rt.type_version(ev.type)
                    if iv:
                        tf = TypeFact(ev.type, iv)
                exit_tfs.append(tf)

            head_tf = exit_tfs[0]
            if (
                head_tf is not None and
                head_tf.version and
                head_tf.cls is not type(None) and
                all(t == head_tf for t in exit_tfs)
            ):
                frames.guard_type(result, head_tf.cls, head_tf.version, frames.frame_state(then))

    ends.append((graph.cur, frames.state))


def _join_splice_ends(
        graph: GraphEmitter,
        frames: FrameStateModel,
        joins: JoinAndLoopLifter,
        start: Block,
        outer_inline: Inline | None,
        exits: list[Exit],
        ends: list[tuple[Block, State]],
        added_deferred: list[list[Value]],
        cfg_loop_callouts: int,
        cfg_mono: bool,
) -> None:
    if len(ends) == 1:
        graph.cur, frames.state = ends[0]
        if outer_inline is not None:
            outer_inline.deferred.extend(added_deferred[0])
            outer_inline.done = outer_inline.done or exits[0].held.done
            outer_inline.ran_python = outer_inline.ran_python or exits[0].held.ran_python
            outer_inline.callouts += exits[0].held.callouts
            outer_inline.loop_callouts += max(
                cfg_loop_callouts,
                exits[0].held.callouts if outer_inline.in_loop else 0,
            )
            outer_inline.monomorphized = outer_inline.monomorphized or cfg_mono or exits[0].held.monomorphized
        return

    graph.cur = graph.graph.new_block('after call')
    graph.cur.loop = start.loop
    if outer_inline is not None:
        merge_deferred_phis(graph, graph.cur, ends, added_deferred, outer_inline)
        outer_inline.done = outer_inline.done or any(w.held.done for w in exits)
        outer_inline.ran_python = outer_inline.ran_python or any(w.held.ran_python for w in exits)
        max_exit_co = max(w.held.callouts for w in exits)
        outer_inline.callouts += max_exit_co
        outer_inline.loop_callouts += max(
            cfg_loop_callouts,
            max_exit_co if outer_inline.in_loop else 0,
        )
        outer_inline.monomorphized = (
            outer_inline.monomorphized or cfg_mono or any(w.held.monomorphized for w in exits)
        )

    frames.state = joins.meet(graph.cur, ends)


##


def _materialize_below_virtual_funcs(
        frames: FrameStateModel,
        inlining_state: InliningState,
        limit: int,
) -> None:
    """Materialize any `VirtualFunc` below `limit` so `PyFunction_New` captures `__builtins__` before side effects."""

    st = frames.state
    for at in range(limit):
        entry = st.stack[at]
        if not isinstance(entry.value, VirtualFunc):
            continue
        old_vf = entry.value
        boxed = frames.boxed(entry)
        st.stack[at] = boxed
        if old_vf in inlining_state.local_funcs:
            inlining_state.local_funcs[boxed.value] = inlining_state.local_funcs.pop(old_vf)
        if old_vf in inlining_state.local_genexprs:
            inlining_state.local_genexprs[boxed.value] = inlining_state.local_genexprs.pop(old_vf)


def _splice_may_clobber_builtins(
        graph: GraphEmitter,
        mark: GraphMark,
        resumed_at: Block | None,
) -> bool:
    if resumed_at is not None:
        return True
    for op in mark.start.ops[mark.ops_mark:]:
        if type(op) not in NON_CLOBBERING_IR_OPS:
            return True
    for blk in graph.graph.blocks[mark.blocks_mark:]:
        for op in blk.ops:
            if type(op) not in NON_CLOBBERING_IR_OPS:
                return True
    return False


def splice_function(
        graph: GraphEmitter,
        scopes: LiftScopeStack,
        policy: CompilePolicy,
        frames: FrameStateModel,
        coercer: ValueCoercer,
        effects: FrameEffects,
        branches: LandingBranchPolicy,
        cfg_state: CfgState,
        inlining_state: InliningState,
        joins: JoinAndLoopLifter,
        instr: DecodedInstr,
        func: types.FunctionType,
        nparams: int,
        window: int,
        *,
        lift_instr: LiftInstrFn,
        kwnames: tuple[object, ...] = (),
        explicit_args: tuple[Value, ...] | None = None,
        bound_self: object = NO_BOUND_SELF,
        bound_self_val: Value | None = None,
        ctor_inst: Value | None = None,
        extra_drop: Value | None = None,
        swap_pair: bool = False,
        rotate_setitem: bool = False,
        discard_result: bool = False,
        guard_self: tuple[Value, type, int] | None = None,
        guard_other: tuple[type, int] | None = None,
        guard_prop: tuple[object, int, int, int, object] | None = None,
        guard_is: tuple[Value, object] | None = None,
        forbid_not_implemented: bool = False,
        require_nonneg_int: bool = False,
        varargs_tuple: Value | None = None,
) -> bool:
    """
    The body of `func` in place of `instr`, which takes the top `window` entries of the stack - the last
    `nparams` of them (before `kwnames` for `CALL_KW`, or `explicit_args` for `CALL_FUNCTION_EX`) the function's
    arguments - and leaves the function's result. Supports positional, keyword, default, kwonly, `*args`, and
    empty `**kwargs` binding with virtual `*args`/`**kwargs` elision.
    """

    req = SpliceRequest(
        instr=instr,
        func=func,
        nparams=nparams,
        window=window,
        kwnames=kwnames,
        explicit_args=explicit_args,
        bound_self=bound_self,
        bound_self_val=bound_self_val,
        ctor_inst=ctor_inst,
        extra_drop=extra_drop,
        swap_pair=swap_pair,
        rotate_setitem=rotate_setitem,
        discard_result=discard_result,
        guard_self=guard_self,
        guard_other=guard_other,
        guard_prop=guard_prop,
        guard_is=guard_is,
        forbid_not_implemented=forbid_not_implemented,
        require_nonneg_int=require_nonneg_int,
        varargs_tuple=varargs_tuple,
    )
    plan = _prepare_splice_plan(graph, scopes, policy, frames, cfg_state, inlining_state, req)
    if plan is None:
        if scopes.inline is None:
            inlining_state.mark_site_visited(req.instr.offset)
        return False

    code = plan.code
    outer_inline = scopes.inline
    below_limit = len(frames.state.stack) - req.window
    has_below_vf = (
        outer_inline is None and
        below_limit > 0 and
        any(isinstance(frames.state.stack[i].value, VirtualFunc) for i in range(below_limit))
    )

    while True:
        mark = graph.mark()
        start = mark.start
        saved_state = frames.state
        saved_taken = set(scopes.taken)
        caller = saved_state.copy()
        frames.state = caller
        exits: list[Exit] = []
        callee_kept: ta.Sequence[object] = ()
        cfg_loop_callouts = 0
        cfg_mono = False
        unprofiled_callee = False

        try:
            arg_vals = _collect_splice_arg_vals(graph, frames, caller, req)
            call_state = _emit_splice_guards(graph, frames, req, plan, arg_vals)
            params, ctx, va_slot, varkw_slot = _build_splice_params_and_ctx(
                graph,
                scopes,
                policy,
                frames,
                inlining_state,
                req,
                plan,
                outer_inline,
                start,
                call_state,
                arg_vals,
            )

            inner = State(
                [],
                params + [UNBOUND] * (code.co_nlocals - len(params)),
                dict(caller.ints),
                dict(caller.floats),
                dict(caller.types),
            )
            if (
                plan.bound.varkw_pairs and
                varkw_slot >= 0 and
                isinstance(vk_v := params[varkw_slot], Value) and
                (dver := _rt.type_version(dict))
            ):
                inner.types[vk_v] = TypeFact(dict, dver)
            if va_slot >= 0 and isinstance(va_v := params[va_slot], Value) and (tver := _rt.type_version(tuple)):
                inner.types[va_v] = TypeFact(tuple, tver)

            profile = policy.profiles(code) if policy.profiles is not None else None
            unprofiled_callee = profile is None and policy.profiles is not None
            if profile is None:
                callee_calls = NO_CALL_PLANS
            else:
                callee_calls, callee_kept = get_callee_plans(policy, inlining_state, code, profile, plan.decoded)

            with scopes.enter_callee(
                code=code,
                decoded=plan.decoded,
                inline=ctx,
                profile=profile,
                call_plans=callee_calls,
            ):
                frames.state = inner
                body_cur = graph.cur
                body_ops_mark = len(body_cur.ops)
                body_blocks_mark = len(graph.graph.blocks)
                only_raises_blks: set[Block] = set()
                cfg_loop_callouts, cfg_mono = splice_cfg(
                    graph,
                    scopes,
                    frames,
                    effects,
                    branches,
                    cfg_state,
                    joins,
                    plan.order,
                    exits,
                    lift_instr=lift_instr,
                    outer_in_loop=ctx.in_loop,
                    only_raises_blks=only_raises_blks,
                )
                if not exits:
                    raise NotInlinedError('no way through it returns')

                if (
                    outer_inline is not None and
                    outer_inline.resumed is None and
                    any(w.held.ran_python or w.held.done or w.held.callouts > 0 for w in exits)
                ):
                    raise NotInlinedError('nested pure splice not pure')

                if req.forbid_not_implemented:
                    check_forbid_not_implemented(graph, req.instr, exits, mark.blocks_mark)
                if req.require_nonneg_int:
                    enforce_nonneg_int_exits(graph, exits, mark.blocks_mark, call_state)
                if unprofiled_callee:
                    check_unprofiled_callee(graph, body_cur, body_ops_mark, body_blocks_mark)

                lifted_ops, eff_ops, pea_eff_ops = check_splice_budget(
                    graph,
                    policy,
                    inlining_state,
                    outer_inline,
                    exits,
                    mark.blocks_mark,
                    instr_offset=req.instr.offset,
                    loop_depth=plan.loop_depth,
                    cond_depth=plan.cond_depth,
                    live_instrs=plan.live_instrs,
                    virtual_arg_roots=plan.virtual_arg_roots,
                    has_varargs=plan.has_varargs,
                    has_varkw=plan.has_varkw,
                    is_await_coro=plan.is_await_coro,
                    cfg_loop_callouts=cfg_loop_callouts,
                    cfg_mono=cfg_mono,
                )
        except (NotInlinedError, HirUnsupportedError):
            if unprofiled_callee:
                graph.graph.held_back += 1  # (the callee has not run compiled yet: a later compile may splice it)
            graph.rollback(mark)
            scopes.null_done = None
            scopes.taken = saved_taken
            frames.state = saved_state
            if outer_inline is None:
                inlining_state.mark_site_visited(req.instr.offset)
            return False

        resumed_at: Block | None = ctx.resumed if outer_inline is None else None
        if resumed_at is not None:
            try_drop_pure_leaf_resumed(
                graph,
                resumed_at,
                plan.live_instrs,
                eff_ops,
                plan.decoded,
                exits,
                ctx,
                req.ctor_inst,
                only_raises_blks,
            )

        if resumed_at is not None and not resumes_at(graph, resumed_at):
            start.term = Jump(target=check.not_none(start.term).successors()[0])
            resumed_at = None

        if has_below_vf and _splice_may_clobber_builtins(graph, mark, resumed_at):
            graph.rollback(mark)
            scopes.null_done = None
            scopes.taken = saved_taken
            frames.state = saved_state
            _materialize_below_virtual_funcs(frames, inlining_state, below_limit)
            has_below_vf = False
            continue
        break

    if outer_inline is None:
        inlining_state.mark_site_visited(req.instr.offset)
        inlining_state.budget.ops += lifted_ops
        lifted_blocks = max(1, len(graph.graph.blocks) - mark.blocks_mark)
        inlining_state.spliced_records.append(SplicedSiteRecord(
            offset=req.instr.offset,
            loop_depth=plan.loop_depth,
            cond_depth=plan.cond_depth,
            has_virtual_arg=bool(plan.virtual_arg_roots),
            pea_saved_ops=max(0, eff_ops - pea_eff_ops),
            lifted_ops=lifted_ops,
            lifted_blocks=lifted_blocks,
        ))
    graph.graph.pins += [func, code, *callee_kept]

    if resumed_at is not None:
        graph.graph.spliced.add(req.instr.offset)

    ends, added_deferred = _emit_splice_exits(
        graph,
        frames,
        effects,
        req,
        plan,
        caller,
        exits,
        outer_inline,
    )
    if resumed_at is not None:
        _emit_resumed_exit(
            graph,
            scopes,
            policy,
            frames,
            coercer,
            effects,
            req,
            plan,
            caller,
            resumed_at,
            exits,
            ends,
        )

    _join_splice_ends(
        graph,
        frames,
        joins,
        start,
        outer_inline,
        exits,
        ends,
        added_deferred,
        cfg_loop_callouts,
        cfg_mono,
    )
    if plan.is_await_coro:
        cfg_state.await_done = True
    return True
