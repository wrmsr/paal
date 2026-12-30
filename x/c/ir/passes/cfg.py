"""Control-flow simplification pass: unreachable block pruning and trivial jump cleanup."""
import collections

from paal.utils import dataclasses as dc

from ..module import IrBlock
from ..module import IrFunction
from ..module import IrModule
from ..ops import Branch
from ..ops import IrInst
from ..ops import Jump
from ..ops import Phi
from ..ops import Switch
from .base import IrPass


##


class SimplifyCfgPass(IrPass):
    """Prunes unreachable blocks, folds same-target branches, and trims dead phi predecessors."""

    @property
    def name(self) -> str:
        return 'simplify-cfg'

    def run(self, mod: IrModule) -> IrModule:
        return dc.replace(
            mod,
            functions=tuple(self._run_fn(fn) for fn in mod.functions),
        )

    def _run_fn(self, fn: IrFunction) -> IrFunction:
        if not fn.blocks:
            return fn

        # 1. Simplify degenerate branches/switches first.
        simplified: list[IrBlock] = []
        for blk in fn.blocks:
            term = blk.term
            if isinstance(term, Branch) and term.if_true == term.if_false:
                term = Jump(term.if_true)
            elif isinstance(term, Switch) and all(lbl == term.default for _, lbl in term.cases):
                term = Jump(term.default)
            simplified.append(IrBlock(blk.label, blk.insts, term))

        # 2. Compute reachable blocks from entry.
        by_label = {b.label: b for b in simplified}
        reachable: set[str] = {simplified[0].label}
        q: collections.deque[str] = collections.deque([simplified[0].label])
        while q:
            cur = q.popleft()
            for succ in by_label[cur].term.successors():
                if succ in by_label and succ not in reachable:
                    reachable.add(succ)
                    q.append(succ)

        kept = [b for b in simplified if b.label in reachable]

        # 3. Compute actual predecessor sets and prune dead phi incoming edges.
        preds: dict[str, set[str]] = {b.label: set() for b in kept}
        for b in kept:
            for succ in b.term.successors():
                if succ in preds:
                    preds[succ].add(b.label)

        cleaned: list[IrBlock] = []
        for b in kept:
            valid_preds = preds[b.label]
            new_insts: list[IrInst] = []
            for inst in b.insts:
                if isinstance(inst, Phi):
                    inc = tuple((p, v) for p, v in inst.incoming if p in valid_preds)
                    new_insts.append(dc.replace(inst, incoming=inc))
                else:
                    new_insts.append(inst)
            cleaned.append(IrBlock(b.label, tuple(new_insts), b.term))

        return dc.replace(fn, blocks=tuple(cleaned))
