from ....ir.graphs import (
    Graph,
)

from .analysis import (
    analyze_graph,
)

from .commit import (
    commit_plan,
)


##


def run_partial_escape_analysis(graph: Graph) -> bool:
    """
    Run CFG-wide Partial Escape Analysis and scalar replacement on `graph`.

    Returns True if the graph was modified.
    """

    if graph.observed:
        return False

    plan = analyze_graph(graph)
    if not plan.active_vids:
        return False

    return commit_plan(graph, plan)
