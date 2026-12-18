"""Composable container and sequence peephole fusion driver."""
from .....utils.cached import locked_cached_nullary
from ....ir.graphs import Block
from ....ir.graphs import Graph
from ....matching import FusionRuleSet
from ....matching import run_fusions
from .lists import EmptyListExtendFusion
from .lists import ListReversePrefixFusion
from .lists import MapCtorFusion
from .sets import default_set_fusions
from .tuplesplices import TupleRebuildFusion
from .tuplesplices import default_tuple_splice_fusions


##


@locked_cached_nullary
def default_container_fusions() -> FusionRuleSet:
    return FusionRuleSet.of(
        EmptyListExtendFusion(),
        TupleRebuildFusion(),
        MapCtorFusion(),
        ListReversePrefixFusion(),
        default_set_fusions(),
        name='container_fusions',
    )


def run_container_fusions(
        graph: Graph,
        order: list[Block],
        *,
        container_fusions: FusionRuleSet | None = None,
        tuple_splice_fusions: FusionRuleSet | None = None,
) -> bool:
    """Run all container, sequence, and tuple-splice peephole fusions."""

    changed = False
    cf = default_container_fusions() if container_fusions is None else container_fusions
    if run_fusions(graph, order, cf, apply_repl_at_end=False):
        changed = True
    tsf = default_tuple_splice_fusions() if tuple_splice_fusions is None else tuple_splice_fusions
    if run_fusions(graph, order, tsf, apply_repl_at_end=False):
        changed = True
    return changed
