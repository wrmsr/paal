"""
Acyclic `Splicer` (Layer 4) and `Inliner` (Layer 6) facades coordinating CFG splitting, genexpr fusion, function
splicing, and call specialization.
"""
import types
import typing as ta

from ....bytecode.decoding import DecodedInstr
from ...ir.values import Value
from ..capabilities.branchpolicy import LandingBranchPolicy
from ..capabilities.cfgstate import CfgState
from ..capabilities.coercer import ValueCoercer
from ..capabilities.effects import FrameEffects
from ..capabilities.framemodel import FrameStateModel
from ..capabilities.graphemit import GraphEmitter
from ..capabilities.inliningstate import InliningState
from ..capabilities.policy import CompilePolicy
from ..capabilities.scopes import LiftScopeStack
from .calls import call as _call
from .calls import call_ex as _call_ex
from .calls import call_kw as _call_kw
from .common import NO_BOUND_SELF
from .common import LiftInstrFn
from .common import is_plain_code
from .genexpr import try_fuse_any_all_genexpr as _try_fuse_any_all_genexpr
from .genexpr import try_fuse_container_genexpr as _try_fuse_container_genexpr
from .genexpr import try_fuse_genexpr as _try_fuse_genexpr
from .polymorphic import call_polymorphic as _call_polymorphic
from .polymorphic import split_conjunction as _split_conjunction
from .polymorphic import split_polymorphic as _split_polymorphic
from .splicing import splice_function as _splice_function


if ta.TYPE_CHECKING:
    from ..calls import CallRules
    from ..lifter.joins import JoinAndLoopLifter


##


class Splicer:
    """Layer-5 collaborator owning CFG splitting, genexpr fusion, and function-body splicing."""

    def __init__(
            self,
            graph: GraphEmitter,
            scopes: LiftScopeStack,
            policy: CompilePolicy,
            frames: FrameStateModel,
            coercer: ValueCoercer,
            effects: FrameEffects,
            branches: LandingBranchPolicy,
            cfg: CfgState,
            inlining_state: InliningState,
            joins: JoinAndLoopLifter,
    ) -> None:
        super().__init__()

        self._graph = graph
        self._scopes = scopes
        self._policy = policy
        self._frames = frames
        self._coercer = coercer
        self._effects = effects
        self._branches = branches
        self._cfg = cfg
        self._inlining_state = inlining_state
        self._joins = joins

    @staticmethod
    def plain(code: types.CodeType) -> bool:
        """A function's code is of the kind whose call can be spliced at all (no generator/coroutine, no cellvars)."""

        return is_plain_code(code)

    def try_fuse_any_all_genexpr(
            self,
            first_ins: DecodedInstr,
            call0_ins: DecodedInstr,
            reducer: object,
            ex_lbl: str,
            short_lbl: str,
            *,
            prefix_instrs: ta.Sequence[DecodedInstr] = (),
            lift_instr: LiftInstrFn,
    ) -> bool:
        return _try_fuse_any_all_genexpr(
            self._graph,
            self._scopes,
            self._policy,
            self._frames,
            self._coercer,
            self._effects,
            self._cfg,
            self._inlining_state,
            self._joins,
            first_ins,
            call0_ins,
            reducer,
            ex_lbl,
            short_lbl,
            prefix_instrs=prefix_instrs,
            lift_instr=lift_instr,
        )

    def try_fuse_container_genexpr(
            self,
            first_ins: DecodedInstr,
            call0_ins: DecodedInstr,
            reducer: object,
            ex_lbl: str,
            *,
            prefix_instrs: ta.Sequence[DecodedInstr] = (),
            lift_instr: LiftInstrFn,
    ) -> bool:
        return _try_fuse_container_genexpr(
            self._graph,
            self._scopes,
            self._policy,
            self._frames,
            self._coercer,
            self._effects,
            self._cfg,
            self._inlining_state,
            self._joins,
            first_ins,
            call0_ins,
            reducer,
            ex_lbl,
            prefix_instrs=prefix_instrs,
            lift_instr=lift_instr,
        )

    def try_fuse_genexpr(
            self,
            first_ins: DecodedInstr,
            release_ins: DecodedInstr,
            *,
            prefix_instrs: ta.Sequence[DecodedInstr] = (),
            default_instrs: tuple[DecodedInstr, ...] = (),
            lift_instr: LiftInstrFn,
    ) -> bool:
        return _try_fuse_genexpr(
            self._graph,
            self._scopes,
            self._policy,
            self._frames,
            self._coercer,
            self._effects,
            self._cfg,
            self._inlining_state,
            self._joins,
            first_ins,
            release_ins,
            prefix_instrs=prefix_instrs,
            default_instrs=default_instrs,
            lift_instr=lift_instr,
        )

    def split_polymorphic(
            self,
            arms: ta.Sequence[tuple[ta.Callable[[], Value] | None, ta.Callable[[], bool], str]],
            *,
            join_note: str = 'poly join',
    ) -> bool:
        return _split_polymorphic(
            self._graph,
            self._scopes,
            self._frames,
            self._joins,
            arms,
            join_note=join_note,
        )

    def split_conjunction(
            self,
            make_conds: ta.Sequence[ta.Callable[[], Value]],
            arm_all_true: ta.Callable[[], bool],
            arm_otherwise: ta.Callable[[], bool],
            *,
            then_note: str = 'and then',
            else_note: str = 'and else',
            join_note: str = 'and join',
    ) -> bool:
        return _split_conjunction(
            self._graph,
            self._scopes,
            self._frames,
            self._joins,
            make_conds,
            arm_all_true,
            arm_otherwise,
            then_note=then_note,
            else_note=else_note,
            join_note=join_note,
        )

    def splice(
            self,
            instr: DecodedInstr,
            func: types.FunctionType,
            nparams: int,
            window: int,
            *,
            lift_instr: LiftInstrFn,
            swap_pair: bool = False,
            rotate_setitem: bool = False,
            discard_result: bool = False,
            guard_self: tuple[Value, type, int] | None = None,
            guard_other: tuple[type, int] | None = None,
            guard_prop: tuple[object, int, int, int, object] | None = None,
            guard_is: tuple[Value, object] | None = None,
            forbid_not_implemented: bool = False,
            require_nonneg_int: bool = False,
    ) -> bool:
        return self.splice_function(
            instr,
            func,
            nparams,
            window,
            lift_instr=lift_instr,
            swap_pair=swap_pair,
            rotate_setitem=rotate_setitem,
            discard_result=discard_result,
            guard_self=guard_self,
            guard_other=guard_other,
            guard_prop=guard_prop,
            guard_is=guard_is,
            forbid_not_implemented=forbid_not_implemented,
            require_nonneg_int=require_nonneg_int,
        )

    def splice_function(
            self,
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
        return _splice_function(
            self._graph,
            self._scopes,
            self._policy,
            self._frames,
            self._coercer,
            self._effects,
            self._branches,
            self._cfg,
            self._inlining_state,
            self._joins,
            instr,
            func,
            nparams,
            window,
            lift_instr=lift_instr,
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


class Inliner:
    """Layer-7 collaborator coordinating call specialization, polymorphic call dispatch, and constructor splicing."""

    def __init__(
            self,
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
    ) -> None:
        super().__init__()

        self._graph = graph
        self._scopes = scopes
        self._policy = policy
        self._frames = frames
        self._effects = effects
        self._branches = branches
        self._cfg = cfg
        self._inlining_state = inlining_state
        self._joins = joins
        self._splicer = splicer
        self._calls = calls

    @staticmethod
    def plain(code: types.CodeType) -> bool:
        """A function's code is of the kind whose call can be spliced at all (no generator/coroutine, no cellvars)."""

        return is_plain_code(code)

    def call(self, instr: DecodedInstr, lift_instr: LiftInstrFn) -> bool:
        return _call(
            self._graph,
            self._scopes,
            self._policy,
            self._frames,
            self._effects,
            self._branches,
            self._cfg,
            self._inlining_state,
            self._joins,
            self._splicer,
            self._calls,
            instr,
            lift_instr=lift_instr,
        )

    def call_kw(self, instr: DecodedInstr, lift_instr: LiftInstrFn) -> bool:
        return _call_kw(
            self._graph,
            self._scopes,
            self._policy,
            self._frames,
            self._effects,
            self._cfg,
            self._splicer,
            self._calls,
            instr,
            lift_instr=lift_instr,
        )

    def call_ex(self, instr: DecodedInstr, lift_instr: LiftInstrFn) -> bool:
        return _call_ex(
            self._graph,
            self._scopes,
            self._policy,
            self._frames,
            self._effects,
            self._splicer,
            instr,
            lift_instr=lift_instr,
        )

    def call_polymorphic(self, instr: DecodedInstr, lift_instr: LiftInstrFn, *, kw: bool = False) -> bool:
        return _call_polymorphic(
            self._graph,
            self._scopes,
            self._policy,
            self._frames,
            self._joins,
            self._calls,
            instr,
            call_fn=self.call,
            call_kw_fn=self.call_kw,
            lift_instr=lift_instr,
            kw=kw,
        )
