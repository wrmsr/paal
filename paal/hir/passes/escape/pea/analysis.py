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
from .cfgindex import PeaCfgIndex
from .effectlog import PeaEffectLog
from .effects import PeaPlan
from .finalize import finalize_plan
from .loopanalysis import _LoopAnalyzer
from .merging import _StateMerger
from .stepping import _Stepper
from .tracker import PeaEscapeTracker
from .vtable import DEFAULT_PEA_CONFIG
from .vtable import PeaConfig
from .vtable import VirtualObjectTable


##


class _Analyzer:
    """
    Forward RPO abstract interpreter producing a pure `PeaPlan`.

    Composes layered collaborators (`PeaCfgIndex`, `VirtualObjectTable`, `PeaEscapeTracker`, `PeaEffectLog`,
    `_Stepper`, `_StateMerger`, `_LoopAnalyzer`) strictly downward, so there are zero reference cycles and no manual
    cycle-breaking is needed.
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

        self.cfg = PeaCfgIndex(graph)
        self.vtable = VirtualObjectTable(
            self.cfg,
            skip_allocs=skip_allocs,
            no_half_virtual=no_half_virtual,
            config=config,
        )
        self.tracker = PeaEscapeTracker()
        self.effects = PeaEffectLog(self.cfg, self.vtable, self.tracker)
        self.step = _Stepper(self.cfg, self.vtable, self.tracker, self.effects)
        self.merger = _StateMerger(self.cfg, self.vtable, self.tracker, self.effects, self.step)
        self.loop_analyzer = _LoopAnalyzer(
            self.cfg,
            self.vtable,
            self.tracker,
            self.effects,
            self.step,
            self.merger,
        )

    def run(self) -> PeaPlan:
        plan = PeaPlan()
        if not self.cfg.has_candidates:
            return plan

        idx = 0
        order = self.cfg.order
        n = len(order)
        visited_in_loop: set[Block] = set()
        while idx < n:
            blk = order[idx]
            idx += 1
            if blk in visited_in_loop or blk in self.tracker.skipped_cold_blocks:
                continue

            if blk in self.vtable.loop_meta:
                lm = self.vtable.loop_meta[blk]
                self.loop_analyzer.analyze_loop(lm)
                visited_in_loop.update(lm.body)

            else:
                self.effects.reset_block(blk)
                in_st = self.merger.build_block_entry_state(blk)
                if in_st is not None:
                    self.step.analyze_block(blk, in_st)

        return finalize_plan(self.cfg, self.vtable, self.tracker, self.effects)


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

        vtable = ana.vtable
        new_no_hv = vtable.rejected_half_virtual - no_half_virtual
        cascaded = plan.aborted_vids - plan.root_aborted_vids
        new_skips = (
            {
                vtable.descs[v].alloc_op
                for v in plan.root_aborted_vids
                if v in vtable.descs and vtable.descs[v].alloc_op not in skip_allocs
            }
            if (cascaded and plan.root_aborted_vids) else set()
        )
        if not new_no_hv and not new_skips:
            return best_plan

        no_half_virtual.update(new_no_hv)
        skip_allocs.update(new_skips)

    return check.not_none(best_plan)
