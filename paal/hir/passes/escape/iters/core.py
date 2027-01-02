"""Iterator virtualization driver (`range`, sequences, slices, `enumerate`, `reversed`, `dict`, `set`, `tuple`)."""
from ....ir.graphs import Block
from ....ir.graphs import Graph
from .common import simplify_dup_loop_phis
from .enums import virtualize_enum_iters
from .mappings import virtualize_dict_iters
from .mappings import virtualize_set_iters
from .ranges import virtualize_range_iters
from .revs import virtualize_reversed_iters
from .seqs import virtualize_seq_iters
from .slices import virtualize_list_slice_iters
from .tuples import virtualize_tuple_iters
from .zips import virtualize_zip_iters
from .zips import virtualize_zip_tuples


##


def run_iterator_virtualization(graph: Graph, order: list[Block]) -> tuple[bool, list[Block]]:
    """Run all iterator virtualization rewrites; returns `(changed, refreshed_order)`."""

    changed = False
    if virtualize_seq_iters(graph, order):
        changed = True
    if virtualize_list_slice_iters(graph, order):
        changed = True
        order = graph.reachable()
    if simplify_dup_loop_phis(graph, order):
        changed = True
    if virtualize_enum_iters(graph, order):
        changed = True
    if virtualize_zip_iters(graph, order):
        changed = True
    if virtualize_zip_tuples(graph, order):
        changed = True
    if virtualize_dict_iters(graph, order):
        changed = True
    if virtualize_set_iters(graph, order):
        changed = True
    if virtualize_range_iters(graph, order):
        changed = True
    if virtualize_reversed_iters(graph, order):
        changed = True
    if virtualize_tuple_iters(graph, order):
        changed = True
    return changed, order
