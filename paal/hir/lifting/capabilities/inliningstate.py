"""
Layer-0 inlining configuration and mutable per-lift inlining/call tracking state.

Shared across `GraphEmitter`, `CompilePolicy`, `FrameStateModel`, `FrameEffects`, `ContainerAndOpLifter`, `Calls`,
and `Inlining` without introducing any package cycle back to `inlining` or `lifter`.
"""
import types
import typing as ta

from ....bytecode.decoding import DecodedCode
from ....utils import dataclasses as dc
from ...ir.graphs import SplicedSiteRecord
from ...ir.values import Value
from ..plans import CallPlans


##


@dc.dataclass(frozen=True, kw_only=True, slots=True)
class InliningConfig:
    """Localized tuning knobs for CFG-level function splicing and call-out profitability."""

    max_bound_params: int = 24
    max_inline_depth: int = 4
    max_inline_depth_virtual: int = 5
    virtual_arg_extra_depth_instrs: int = 40
    max_inline_instrs: int = 84
    max_inline_instrs_loop: int = 96
    max_inline_instrs_nested_loop: int = 120
    nested_loop_caller_max_instrs: int = 256
    max_inline_instrs_virtual: int = 120
    max_inline_instrs_wrapper: int = 130
    max_inline_soft_instrs: int = 48
    max_inline_lifted_ops: int = 85
    max_inline_lifted_ops_loop: int = 105
    max_inline_lifted_ops_nested_loop: int = 135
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
    enable_value_ranking: bool = True
    retract_overshoot_factor_num: int = 3
    retract_overshoot_factor_den: int = 2


DEFAULT_INLINING_CONFIG = InliningConfig()


@dc.dataclass(frozen=True, slots=True)
class SpliceSitePlan:
    """Pre-lift priority rank and budget reservation for one candidate outer call site."""

    offset: int
    loop_depth: int
    cond_depth: int
    is_virtual_or_ctor: bool
    est_ops: int
    rank: int
    reserved_ops: int


@dc.dataclass(slots=True)
class SpliceBudget:
    """Mutable per-lifter spliced-op budget counter."""

    ops: int = 0


@dc.dataclass(slots=True, weakref_slot=True)
class InliningState:
    """
    Per-lift mutable tracking for local functions/genexprs, fresh `**kwargs` dicts, range args, cached callee plans,
    value-ranked splice reservations, and splice op budgets. Holds zero collaborator references.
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
    decoded_callees: dict[tuple[types.CodeType, bool], DecodedCode | None] = (
        dc.field(default_factory=dict) | dc.field_options(repr_fn='short')
    )
    budget: SpliceBudget = dc.field(default_factory=SpliceBudget)
    caller_instrs: int = 0
    caller_has_loop: bool = False
    site_loop_depth: dict[int, int] = dc.field(default_factory=dict) | dc.field_options(repr_fn='short')
    site_cond_depth: dict[int, int] = dc.field(default_factory=dict) | dc.field_options(repr_fn='short')
    site_plans: dict[int, SpliceSitePlan] = dc.field(default_factory=dict) | dc.field_options(repr_fn='short')
    # `offset -> (priority_key, reserved_ops)` for planned sites not yet visited during the forward lift pass.
    unvisited_reserved: dict[int, tuple[tuple[int, int, int, int], int]] = (
        dc.field(default_factory=dict) | dc.field_options(repr_fn='short')
    )
    spliced_records: list[SplicedSiteRecord] = dc.field(default_factory=list) | dc.field_options(repr_fn='short')

    def local_func(self, val: Value) -> tuple[types.CodeType, tuple[Value, ...] | None] | None:
        return self.local_funcs.get(val)

    def local_genexpr(self, val: Value) -> tuple[types.CodeType, tuple[Value, ...] | None] | None:
        return self.local_genexprs.get(val)

    def get_range_args(self, val: Value) -> tuple[Value, Value, Value] | None:
        return self.range_args.get(val)

    def note_range_args(self, range_val: Value, args: tuple[Value, Value, Value]) -> None:
        self.range_args[range_val] = args

    def loop_depth_at(self, offset: int, *, in_loop_fallback: bool) -> int:
        depth = self.site_loop_depth.get(offset)
        if depth is not None:
            return depth
        return 1 if in_loop_fallback else 0

    def cond_depth_at(self, offset: int) -> int:
        return self.site_cond_depth.get(offset, 0)

    def reserved_for_higher(
            self,
            offset: int,
            loop_depth: int,
            cond_depth: int,
            has_virtual_arg: bool,
            lifted_ops: int,
    ) -> int:
        """Total ops reserved by unvisited planned sites that strictly outrank this site."""

        if not self.unvisited_reserved:
            return 0

        plan = self.site_plans.get(offset)
        if plan is not None:
            my_key = (plan.loop_depth, -plan.cond_depth, 1 if plan.is_virtual_or_ctor else 0, -plan.est_ops)
        else:
            my_key = (loop_depth, -cond_depth, 1 if has_virtual_arg else 0, -lifted_ops)

        total = 0
        for other_off, (other_key, reserved) in self.unvisited_reserved.items():
            if other_off == offset:
                continue
            if other_key > my_key:
                total += reserved
        return total

    def mark_site_visited(self, offset: int) -> None:
        self.unvisited_reserved.pop(offset, None)
