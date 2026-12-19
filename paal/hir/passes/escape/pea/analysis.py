"""
Forward RPO abstract interpreter for CFG-wide Partial Escape Analysis (`pea`).

Produces a pure `PeaPlan` (zero graph mutations during analysis) covering:
- `AllocInstance` (slotted classes, `no_gc` structs, `PyMemberDef`, `SoaView`)
- `CallRecord` (frozen & mutable dataclasses)
- `BuildTuple` (including 2-tuple specialized consumers, cross-type nesting, and loop-carried tuples)
- Tagged nullable merges (`Virtual | Const(None)`) without block duplication
- Cold `Resumed` spliced-call/ctor joins (clean cut-to-Leave or tuple-unpack sinking)
- Partial escape (deferred materialization only on escaping branches; `half_virtual` read-only survival past merges)
- Bounded speculative loop-header fixpoint (loop-carried mutable objects & loop-rebound locals)
"""
from .....utils import check
from ....ir.graphs import Block
from ....ir.graphs import Graph
from ....ir.ops import Op
from .context import DEFAULT_PEA_CONFIG
from .context import PeaConfig
from .context import PeaContext
from .effects import PeaPlan
from .finalize import finalize_plan
from .loopanalysis import analyze_loop
from .merging import build_block_entry_state
from .stepping import _Stepper


##


class _Analyzer:
    """
    Forward RPO abstract interpreter producing a pure `PeaPlan`.

    Composes `PeaContext` (state + CFG index) and `_Stepper(ctx)` strictly downward, so there are zero
    collaborator reference cycles and no manual cycle-breaking is needed.
    """

    def __init__(
            self,
            graph: Graph,
            *,
            skip_allocs: frozenset[Op] = frozenset(),
            no_half_virtual: frozenset[tuple[Op, Block]] = frozenset(),
            config: PeaConfig = DEFAULT_PEA_CONFIG,
    ) -> None:
        super().__init__()

        self.ctx = PeaContext(
            graph,
            skip_allocs=skip_allocs,
            no_half_virtual=no_half_virtual,
            config=config,
        )
        self.step = _Stepper(self.ctx)

    def run(self) -> PeaPlan:
        ctx = self.ctx
        plan = PeaPlan()
        if not ctx.has_candidates:
            return plan

        idx = 0
        n = len(ctx.order)
        visited_in_loop: set[Block] = set()
        while idx < n:
            blk = ctx.order[idx]
            idx += 1
            if blk in visited_in_loop or blk in ctx.skipped_cold_blocks:
                continue

            if blk in ctx.loop_meta:
                lm = ctx.loop_meta[blk]
                analyze_loop(ctx, self.step, lm)
                visited_in_loop.update(lm.body)

            else:
                ctx.reset_block(blk)
                in_st = build_block_entry_state(ctx, self.step, blk)
                if in_st is not None:
                    self.step.analyze_block(blk, in_st)

        return finalize_plan(ctx)


def analyze_graph(
        graph: Graph,
        *,
        config: PeaConfig = DEFAULT_PEA_CONFIG,
) -> PeaPlan:
    skip_allocs: set[Op] = set()
    no_half_virtual: set[tuple[Op, Block]] = set()
    best_plan: PeaPlan | None = None

    for _round in range(config.max_rounds):
        ana = _Analyzer(
            graph,
            skip_allocs=frozenset(skip_allocs),
            no_half_virtual=frozenset(no_half_virtual),
            config=config,
        )
        plan = ana.run()
        if best_plan is None or len(plan.active_vids) > len(best_plan.active_vids):
            best_plan = plan

        ctx = ana.ctx
        new_no_hv = ctx.rejected_half_virtual - no_half_virtual
        cascaded = plan.aborted_vids - plan.root_aborted_vids
        new_skips = (
            {
                ctx.descs[v].alloc_op
                for v in plan.root_aborted_vids
                if v in ctx.descs and ctx.descs[v].alloc_op not in skip_allocs
            }
            if (cascaded and plan.root_aborted_vids) else set()
        )
        if not new_no_hv and not new_skips:
            return best_plan

        no_half_virtual.update(new_no_hv)
        skip_allocs.update(new_skips)

    return check.not_none(best_plan)
