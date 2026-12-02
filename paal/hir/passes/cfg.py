"""
CFG simplification: empty Jump trampoline threading and single-predecessor block merging.

Runs after constant folding / guard elimination / load forwarding so pruned branches and spliced chains collapse into
straight-line blocks before lowering to MIR/QBE, preserving all protected targets (`entry`, `Dispatch` targets,
`CalleeFrame.resumed`, `Landing.entry`), loop membership (`block.loop`), and the HIR no-critical-edge-into-phi rule.
"""
import typing as ta

from ..ir.graphs import Block
from ..ir.graphs import Dispatch
from ..ir.graphs import ForIter
from ..ir.graphs import Graph
from ..ir.graphs import Jump
from ..ir.graphs import Leave
from ..ir.ops import DeleteField
from ..ir.ops import DictItem
from ..ir.ops import LoadField
from .base import Pass


##


def _protected_blocks(graph: Graph, order: ta.Sequence[Block]) -> set[Block]:
    kept: set[Block] = {graph.entry}
    for b in order:
        for op in b.ops:
            if op.state is not None and op.state.callee is not None:
                for cf in op.state.callee.chain():
                    kept.add(cf.resumed)

            if isinstance(op, (LoadField, DeleteField, DictItem)) and op.landing is not None:
                kept.add(op.landing.entry)

        term = b.term
        if isinstance(term, Dispatch):
            kept.update(term.successors())

        elif isinstance(term, (Leave, ForIter)) and term.state is not None and term.state.callee is not None:
            for cf in term.state.callee.chain():
                kept.add(cf.resumed)

    return kept


def _prune_preds(order: ta.Sequence[Block]) -> bool:
    in_graph = set(order)
    changed = False
    for b in order:
        keep = [i for i, p in enumerate(b.preds) if p in in_graph and b in p.successors()]
        if len(keep) != len(b.preds):
            b.preds = [b.preds[i] for i in keep]
            for phi in b.phis:
                phi.incoming = [phi.incoming[i] for i in keep]
            changed = True

    return changed


class SimplifyCfg(Pass):
    @property
    def name(self) -> str:
        return 'simplify-cfg'

    def run(self, graph: Graph) -> bool:
        changed = False
        while True:
            step = self._step(graph)
            if not step:
                break
            changed = True

        return changed

    @staticmethod
    def _step(graph: Graph) -> bool:
        order = graph.reachable()
        changed = _prune_preds(order)
        protected = _protected_blocks(graph, order)

        # 1. Thread edges through empty Jump-only trampoline blocks when destination has no phis
        for b in order:
            term = b.term
            if term is None or isinstance(term, Dispatch):
                continue

            for succ in list(term.successors()):
                if (
                        succ in protected or
                        succ.phis or
                        succ.ops or
                        not isinstance(succ.term, Jump) or
                        succ.term.target is succ
                ):
                    continue

                dest = succ.term.target
                if dest.phis or b in dest.preds:
                    continue
                term.retarget(succ, dest)
                if b not in dest.preds:
                    dest.preds.append(b)
                changed = True

        if changed:
            order = graph.reachable()
            _prune_preds(order)
            protected = _protected_blocks(graph, order)

        # 2. Merge A -> B when A ends in Jump(B), B has single predecessor A, no phis, same loop flag
        merged: set[Block] = set()
        for a in order:
            if a in merged or not isinstance(a.term, Jump):
                continue
            b = a.term.target
            if (
                    b is a or
                    b in merged or
                    b in protected or
                    b.phis or
                    a.loop != b.loop or
                    len(b.preds) != 1 or
                    b.preds[0] is not a or
                    b.term is None
            ):
                continue

            succs = b.term.successors()
            if any(a in s.preds for s in succs):
                continue
            a.ops.extend(b.ops)
            a.term = b.term
            if not a.note and b.note:
                a.note = b.note

            for s in succs:
                for i, p in enumerate(s.preds):
                    if p is b:
                        s.preds[i] = a

            merged.add(b)
            changed = True

        if changed:
            _prune_preds(graph.reachable())
        return changed
