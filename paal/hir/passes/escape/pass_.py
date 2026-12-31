"""
Unified Escape Analysis pass (`escape`):
1. CFG-wide Partial Escape Analysis (`pea`) for `AllocInstance`, `CallRecord`, and `BuildTuple`.
2. Dead boxed scalar local elision & tuple peephole fusions (`fusions`).
3. Iterator virtualization (`iters`) followed by a second PEA pass for newly unlocked loop-local objects.
4. Container & sequence peephole fusions (`fusions`).
"""
from ...ir.graphs import Graph
from ...ir.ops import AllocInstance
from ...ir.ops import BuildList
from ...ir.values import Value
from ..base import Pass
from ..refcounts import demote_and_elide_immortal
from ..refcounts import mark_quiet_releases
from .fusions import elide_dead_box_locals
from .fusions import fuse_tuple_compare_pairs
from .fusions import rewrite_tuple2_dict_lookups
from .fusions import run_container_fusions
from .fusions import unbox_local_int_lists
from .iters import run_iterator_virtualization
from .pea import run_partial_escape_analysis


##


class EscapeAnalysis(Pass):
    @property
    def name(self) -> str:
        return 'escape-analysis'

    def run(self, graph: Graph) -> bool:
        if graph.observed:
            return False

        order = graph.reachable()
        changed = False

        # 1. Run iterator virtualization first (matching legacy order so `VirtualRangeIter`/`VirtualSeqIter`
        #    unlocks loop-local PEA and never collides with PEA-emitted edge ops).
        iter_changed, order = run_iterator_virtualization(graph, order)
        if iter_changed:
            changed = True

        # Pre-mark quiet releases on graphs with AllocInstance so PEA sees exact quiet flags.
        if any(isinstance(op, AllocInstance) and not op.args for b in order for op in b.ops):
            scalar_nf: set[Value] = set()
            if demote_and_elide_immortal(graph, order, scalar_nf):
                changed = True
            if mark_quiet_releases(graph, order, scalar_nf):
                changed = True

        # 2. Run bounded PEA rounds (up to 3 rounds so chained temporary objects and unlocked constructs converge).
        pea_changed = False
        for _ in range(3):
            if run_partial_escape_analysis(graph):
                changed = True
                pea_changed = True
                order = graph.reachable()
            else:
                break

        if elide_dead_box_locals(graph, order):
            changed = True
            order = graph.reachable()

        if fuse_tuple_compare_pairs(graph, order):
            changed = True

        if rewrite_tuple2_dict_lookups(graph, order):
            changed = True

        # 3. Second iterator virtualization pass if PEA unlocked new iterators (e.g. `range(len(virtual))`)
        if pea_changed:
            iter2_changed, order = run_iterator_virtualization(graph, order)
            if iter2_changed:
                changed = True
                if any(isinstance(op, AllocInstance) and not op.args for b in order for op in b.ops):
                    scalar_nf2: set[Value] = set()
                    if demote_and_elide_immortal(graph, order, scalar_nf2):
                        changed = True
                    if mark_quiet_releases(graph, order, scalar_nf2):
                        changed = True
                for _ in range(2):
                    if run_partial_escape_analysis(graph):
                        changed = True
                        order = graph.reachable()
                    else:
                        break

        if run_container_fusions(graph, order):
            changed = True

        if unbox_local_int_lists(graph, order):
            changed = True
            if elide_dead_box_locals(graph, order):
                order = graph.reachable()

        # Clear temporary BuildList rewind states on any non-fused BuildList before the second OptimizeRefcounts.
        for b in order:
            for op in b.ops:
                if isinstance(op, BuildList) and op.state is not None:
                    op.state = None

        return changed
