"""
Generator-expression fusion for `sum`, `any`, `all`, `min`, `max`, `tuple`, `list`, `set`, and 1-arg / 2-arg `next`
over `range`, `list`, `tuple`, `VirtualTuple`, small `BuildTuple`, `VirtualEmptyDict`, `dict`/`frozendict` (direct,
`.keys()`, `.values()`), and multi-stage `itertools.chain(...)` sources.
"""
import types
import typing as ta

from .....bytecode.codeattrs import (
    code_freevars,
)

from .....bytecode.decoding import (
    DecodedInstr,
)

from ....ir.ops import (
    Const,
    Null,
)

from ....ir.reps import (
    Rep,
)

from ....ir.values import (
    Value,
)

from ...capabilities.cfgstate import (
    CfgState,
)

from ...capabilities.coercer import (
    ValueCoercer,
)

from ...capabilities.effects import (
    FrameEffects,
)

from ...capabilities.framemodel import (
    FrameStateModel,
)

from ...capabilities.graphemit import (
    GraphEmitter,
)

from ...capabilities.inliningstate import (
    InliningState,
)

from ...capabilities.policy import (
    CompilePolicy,
)

from ...capabilities.scopes import (
    LiftScopeStack,
)

from ..common import (
    LiftInstrFn,
)

from .fuser import (
    GenexprFuser,
)

from .planning import (
    FUSED_REDUCER_IDS,
    RetryFloatError,
    extract_prefix_sources,
    validate_genexpr_shape,
)


if ta.TYPE_CHECKING:
    from ...lifter.joins import (
        JoinAndLoopLifter,
    )


##


def _fuse_genexpr_core(
        graph: GraphEmitter,
        scopes: LiftScopeStack,
        policy: CompilePolicy,
        frames: FrameStateModel,
        coercer: ValueCoercer,
        effects: FrameEffects,
        cfg: CfgState,
        joins: JoinAndLoopLifter,
        first_ins: DecodedInstr,
        release_ins: DecodedInstr,
        reducer: object,
        gen_code: types.CodeType,
        cells: tuple[Value, ...] | None,
        raw_sources: ta.Sequence[tuple[Value, tuple[type, int] | None, type | None]],
        *,
        source_mode: str,
        lift_instr: LiftInstrFn,
        window: int,
        branch_targets: tuple[str, str] | None,
        container_ex_lbl: str | None = None,
        default_instrs: tuple[DecodedInstr, ...] = (),
) -> bool:
    plan = validate_genexpr_shape(policy, frames, gen_code, raw_sources, source_mode=source_mode)
    if plan is None:
        return False

    fuser = GenexprFuser(
        graph,
        scopes,
        policy,
        frames,
        coercer,
        effects,
        cfg,
        joins,
        plan,
        first_ins,
        release_ins,
        reducer,
        gen_code,
        cells,
        lift_instr=lift_instr,
        window=window,
        branch_targets=branch_targets,
        container_ex_lbl=container_ex_lbl,
        default_instrs=default_instrs,
    )
    try:
        return fuser.try_emit(Rep.INT)
    except RetryFloatError:
        return fuser.try_emit(Rep.FLOAT)


##


def try_fuse_any_all_genexpr(
        graph: GraphEmitter,
        scopes: LiftScopeStack,
        policy: CompilePolicy,
        frames: FrameStateModel,
        coercer: ValueCoercer,
        effects: FrameEffects,
        cfg: CfgState,
        inlining_state: InliningState,
        joins: JoinAndLoopLifter,
        first_ins: DecodedInstr,
        call0_ins: DecodedInstr,
        reducer: object,
        ex_lbl: str,
        short_lbl: str,
        *,
        prefix_instrs: ta.Sequence[DecodedInstr] = (),
        lift_instr: LiftInstrFn,
) -> bool:
    """
    Fuse CPython 3.15's bytecode-inlined `any(<genexpr>)` / `all(<genexpr>)` (`[prefix CALLs ->] CALL 0 ->
    PUSH_NULL -> FOR_ITER -> TO_BOOL -> POP_JUMP_IF_{TRUE|FALSE}`) directly into an unboxed loop over supported
    sources, branching to `short_lbl` on short-circuit or `ex_lbl` on exhaustion.
    """

    extracted = extract_prefix_sources(scopes, frames, prefix_instrs)
    if extracted is None:
        return False
    src_win, source_mode, raw_sources = extracted
    fn_val = frames.settle(src_win)
    ginfo = inlining_state.local_genexpr(fn_val)
    if ginfo is None or not graph.is_local_func_unescaped(fn_val, observed=policy.observed):
        return False
    gen_code, cells = ginfo
    if len(code_freevars(gen_code)) != (len(cells) if cells is not None else 0):
        return False
    return _fuse_genexpr_core(
        graph,
        scopes,
        policy,
        frames,
        coercer,
        effects,
        cfg,
        joins,
        first_ins,
        call0_ins,
        reducer,
        gen_code,
        cells,
        raw_sources,
        source_mode=source_mode,
        lift_instr=lift_instr,
        window=src_win,
        branch_targets=(ex_lbl, short_lbl),
    )


def try_fuse_container_genexpr(
        graph: GraphEmitter,
        scopes: LiftScopeStack,
        policy: CompilePolicy,
        frames: FrameStateModel,
        coercer: ValueCoercer,
        effects: FrameEffects,
        cfg: CfgState,
        inlining_state: InliningState,
        joins: JoinAndLoopLifter,
        first_ins: DecodedInstr,
        call0_ins: DecodedInstr,
        reducer: object,
        ex_lbl: str,
        *,
        prefix_instrs: ta.Sequence[DecodedInstr] = (),
        lift_instr: LiftInstrFn,
) -> bool:
    """
    Fuse CPython 3.15's bytecode-inlined `list`/`tuple`/`set` `<genexpr>` (`BUILD_{LIST|SET} 0 -> ... ->
    [prefix CALLs ->] CALL 0 -> PUSH_NULL -> FOR_ITER -> {LIST_APPEND|SET_ADD} 3 -> JUMP_BACKWARD`) directly into
    an unboxed loop over supported sources.
    """

    extracted = extract_prefix_sources(scopes, frames, prefix_instrs)
    if extracted is None:
        return False
    src_win, source_mode, raw_sources = extracted
    st = frames.state
    if len(st.stack) < src_win + 1:
        return False
    if reducer is set and first_ins.offset in scopes.despecialized:
        return False
    cont_e = st.stack[-(src_win + 1)]
    if not (cont_e.owned and frames.known_type(cont_e.value) is reducer):
        return False
    fn_val = frames.settle(src_win)
    ginfo = inlining_state.local_genexpr(fn_val)
    if ginfo is None or not graph.is_local_func_unescaped(fn_val, observed=policy.observed):
        return False
    gen_code, cells = ginfo
    if len(code_freevars(gen_code)) != (len(cells) if cells is not None else 0):
        return False
    return _fuse_genexpr_core(
        graph,
        scopes,
        policy,
        frames,
        coercer,
        effects,
        cfg,
        joins,
        first_ins,
        call0_ins,
        reducer,
        gen_code,
        cells,
        raw_sources,
        source_mode=source_mode,
        lift_instr=lift_instr,
        window=src_win + 1,
        branch_targets=None,
        container_ex_lbl=ex_lbl,
    )


def try_fuse_genexpr(
        graph: GraphEmitter,
        scopes: LiftScopeStack,
        policy: CompilePolicy,
        frames: FrameStateModel,
        coercer: ValueCoercer,
        effects: FrameEffects,
        cfg: CfgState,
        inlining_state: InliningState,
        joins: JoinAndLoopLifter,
        first_ins: DecodedInstr,
        release_ins: DecodedInstr,
        *,
        prefix_instrs: ta.Sequence[DecodedInstr] = (),
        default_instrs: tuple[DecodedInstr, ...] = (),
        lift_instr: LiftInstrFn,
) -> bool:
    """
    Fuse `sum`, `any`, `all`, `tuple`, `set`, `min`, `max`, `next(gen)`, and `next(gen, default)` over a pure,
    single-loop generator expression (`MAKE_FUNCTION <genexpr> -> [prefix CALLs] -> CALL 0 -> [default] -> CALL 1|2`)
    into a direct unboxed loop with zero `PyGenObject` allocation and zero generator resumptions.
    """

    if scopes.inline is not None or policy.observed:
        return False
    extracted = extract_prefix_sources(scopes, frames, prefix_instrs)
    if extracted is None:
        return False
    src_win, source_mode, raw_sources = extracted
    st = frames.state
    if len(st.stack) < src_win + 2:
        return False
    reducer_v = st.stack[-(src_win + 2)].value
    if default_instrs:
        if not (isinstance(reducer_v, Const) and reducer_v.obj is next):
            return False
    elif not (isinstance(reducer_v, Const) and id(reducer_v.obj) in FUSED_REDUCER_IDS):
        return False
    if reducer_v.obj is set and first_ins.offset in scopes.despecialized:
        return False
    if not isinstance(st.stack[-(src_win + 1)].value, Null):
        return False
    fn_val = frames.settle(src_win)
    ginfo = inlining_state.local_genexpr(fn_val)
    if ginfo is None or not graph.is_local_func_unescaped(fn_val, observed=policy.observed):
        return False
    gen_code, cells = ginfo
    if len(code_freevars(gen_code)) != (len(cells) if cells is not None else 0):
        return False
    return _fuse_genexpr_core(
        graph,
        scopes,
        policy,
        frames,
        coercer,
        effects,
        cfg,
        joins,
        first_ins,
        release_ins,
        reducer_v.obj,
        gen_code,
        cells,
        raw_sources,
        source_mode=source_mode,
        lift_instr=lift_instr,
        window=src_win + 2,
        branch_targets=None,
        default_instrs=default_instrs,
    )
