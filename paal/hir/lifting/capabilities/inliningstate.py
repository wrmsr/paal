"""
Layer-0 inlining configuration and mutable per-lift inlining/call tracking state.

Shared across `GraphEmitter`, `CompilePolicy`, `FrameStateModel`, `FrameEffects`, `ContainerAndOpLifter`, `Calls`,
and `Inlining` without introducing any package cycle back to `inlining` or `lifter`.
"""
import types
import typing as ta

from ....utils import dataclasses as dc
from ...ir.values import Value
from ..plans import CallPlans


##


@dc.dataclass(frozen=True, kw_only=True, slots=True)
class InliningConfig:
    """Localized tuning knobs for CFG-level function splicing and call-out profitability."""

    max_bound_params: int = 16
    max_inline_depth: int = 4
    max_inline_depth_virtual: int = 5
    virtual_arg_extra_depth_instrs: int = 40
    max_inline_instrs: int = 84
    max_inline_instrs_virtual: int = 120
    max_inline_instrs_wrapper: int = 130
    max_inline_soft_instrs: int = 48
    max_inline_lifted_ops: int = 85
    max_inline_lifted_ops_virtual: int = 135
    tiny_inline_instrs: int = 18
    tiny_inline_lifted_ops: int = 20
    tiny_inline_eff_ops: int = 14
    max_total_spliced_ops_straight: int = 400
    max_total_spliced_ops_loop: int = 1600
    virtual_arg_budget_max_eff_ops: int = 55
    virtual_arg_budget_bonus_straight: int = 400
    virtual_arg_budget_bonus_loop: int = 800
    virtual_arg_callout_max_eff_ops: int = 40
    max_unconditional_callouts: int = 0
    max_mono_callouts: int = 1
    max_conditional_callouts: int = 2
    max_loop_callouts: int = 0
    max_varargs_wrapper_ops: int = 55


DEFAULT_INLINING_CONFIG = InliningConfig()


@dc.dataclass(slots=True)
class SpliceBudget:
    """Mutable per-lifter spliced-op budget counter."""

    ops: int = 0


@dc.dataclass(slots=True, weakref_slot=True)
class InliningState:
    """
    Per-lift mutable tracking for local functions/genexprs, fresh `**kwargs` dicts, range args, cached callee plans,
    and splice op budgets. Holds zero collaborator references.
    """

    fresh_varkw_dicts: set[Value] = dc.field(default_factory=set) | dc.field_options(repr_fn='short')
    local_funcs: dict[Value, tuple[types.CodeType, tuple[Value, ...] | None]] = (
        dc.field(default_factory=dict) | dc.field_options(repr_fn='short')
    )
    local_genexprs: dict[Value, tuple[types.CodeType, tuple[Value, ...] | None]] = (
        dc.field(default_factory=dict) | dc.field_options(repr_fn='short')
    )
    range_args: dict[Value, tuple[Value, Value, Value]] = (
        dc.field(default_factory=dict) | dc.field_options(repr_fn='short')
    )
    callee_plans: dict[types.CodeType, tuple[CallPlans, ta.Sequence[object]]] = (
        dc.field(default_factory=dict) | dc.field_options(repr_fn='short')
    )
    budget: SpliceBudget = dc.field(default_factory=SpliceBudget)

    def local_func(self, val: Value) -> tuple[types.CodeType, tuple[Value, ...] | None] | None:
        return self.local_funcs.get(val)

    def local_genexpr(self, val: Value) -> tuple[types.CodeType, tuple[Value, ...] | None] | None:
        return self.local_genexprs.get(val)

    def get_range_args(self, val: Value) -> tuple[Value, Value, Value] | None:
        return self.range_args.get(val)

    def note_range_args(self, range_val: Value, args: tuple[Value, Value, Value]) -> None:
        self.range_args[range_val] = args
