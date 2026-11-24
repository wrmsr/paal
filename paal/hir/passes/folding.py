"""
Pure constant/identity folding, trivial phi elimination, dead-branch pruning, and pure DCE.

Runs after lifting (and after inlining) so constant arguments and spliced bodies fold away redundant identity/bool
checks, invariant loop phis (such as `for_iter` iterator phis `v = phi init v`), and statically dead branches
without disturbing the synthetic `Branch(ConstBool(True), spliced, resumed)` edges that keep resumed blocks
reachable for the lowering.
"""
import typing as ta

from ..ir.graphs import Block
from ..ir.graphs import Branch
from ..ir.graphs import ForIter
from ..ir.graphs import Graph
from ..ir.graphs import Jump
from ..ir.graphs import Leave
from ..ir.ops import BoolNot
from ..ir.ops import BoolOf
from ..ir.ops import BoxBool
from ..ir.ops import BoxFloat
from ..ir.ops import BoxInt
from ..ir.ops import Const
from ..ir.ops import ConstBool
from ..ir.ops import ConstFloat
from ..ir.ops import ConstInt
from ..ir.ops import FloatCompare
from ..ir.ops import GuardIs
from ..ir.ops import IntCompare
from ..ir.ops import IntToFloat
from ..ir.ops import IsNone
from ..ir.ops import IsSame
from ..ir.ops import IsTrue
from ..ir.ops import IsTypeVersion
from ..ir.ops import Null
from ..ir.ops import Op
from ..ir.ops import Truth
from ..ir.ops import UnboxFloat
from ..ir.ops import UnboxInt
from ..ir.ops import VirtualBoundMethod
from ..ir.ops import VirtualEmptyDict
from ..ir.ops import VirtualTuple
from ..ir.values import Value
from .base import Pass


##


_COMPACT_LIMIT = 1 << 30

_INT_OPS: ta.Mapping[str, ta.Callable[[int, int], bool]] = {
    'lt': lambda a, b: a < b,
    'le': lambda a, b: a <= b,
    'eq': lambda a, b: a == b,
    'ne': lambda a, b: a != b,
    'gt': lambda a, b: a > b,
    'ge': lambda a, b: a >= b,
}

# Pure, side-effect-free, non-owning ops that can be removed when they have zero uses.
_DEAD_PURE = (
    Const,
    ConstInt,
    ConstFloat,
    ConstBool,
    Null,
    IsSame,
    IsNone,
    IsTrue,
    IsTypeVersion,
    BoolNot,
    IntCompare,
    FloatCompare,
    IntToFloat,
    VirtualTuple,
    VirtualEmptyDict,
    VirtualBoundMethod,
)


def _resumed_blocks(order: ta.Sequence[Block]) -> set[Block]:
    kept: set[Block] = set()
    for b in order:
        for op in b.ops:
            if op.state is not None and op.state.callee is not None:
                kept.add(op.state.callee.resumed)
        term = b.term
        if isinstance(term, (Leave, ForIter)) and term.state is not None and term.state.callee is not None:
            kept.add(term.state.callee.resumed)
    return kept


def _remove_pred(target: Block, pred: Block) -> None:
    if pred not in target.preds:
        return
    idx = target.preds.index(pred)
    del target.preds[idx]
    for phi in target.phis:
        if idx < len(phi.incoming):
            del phi.incoming[idx]


def _prune_dead_preds(graph: Graph) -> bool:
    reachable = set(graph.reachable())
    changed = False
    for b in reachable:
        keep_indices = [i for i, p in enumerate(b.preds) if p in reachable and b in p.successors()]
        if len(keep_indices) != len(b.preds):
            b.preds = [b.preds[i] for i in keep_indices]
            for phi in b.phis:
                phi.incoming = [phi.incoming[i] for i in keep_indices]
            changed = True
    return changed


class FoldConstants(Pass):
    @property
    def name(self) -> str:
        return 'fold-constants'

    def run(self, graph: Graph) -> bool:
        changed = False
        while True:
            step = self._step(graph)
            if not step:
                break
            changed = True
        if self._dce(graph):
            changed = True
        return changed

    def _step(self, graph: Graph) -> bool:
        order = graph.reachable()
        resumed = _resumed_blocks(order)
        repl: dict[Value, Value] = {}
        changed = False

        # 1. Simplify trivial phis: phi(v, v, ..., phi) -> v
        for b in order:
            if not b.phis:
                continue
            kept_phis = []
            for phi in b.phis:
                others = {v for v in phi.incoming if v is not phi}
                if len(others) == 1:
                    repl[phi] = next(iter(others))
                    changed = True
                else:
                    kept_phis.append(phi)
            b.phis = kept_phis
        if repl:
            graph.replace(repl)
            repl.clear()

        # 2. Fold pure constant/identity ops in place
        for b in order:
            new_ops: list[Op] = []
            for op in b.ops:
                folded: Value | None = None
                drop_only = False
                if isinstance(op, IsSame):
                    a, c = op.args
                    if a is c:
                        folded = graph.add(ConstBool(value=True))
                        new_ops.append(ta.cast(Op, folded))
                    elif isinstance(a, Const) and isinstance(c, Const):
                        folded = graph.add(ConstBool(value=a.obj is c.obj))
                        new_ops.append(ta.cast(Op, folded))
                elif isinstance(op, IsNone):
                    a = op.args[0]
                    if isinstance(a, Const):
                        folded = graph.add(ConstBool(value=a.obj is None))
                        new_ops.append(ta.cast(Op, folded))
                    elif isinstance(a, (BoxInt, BoxFloat, BoxBool)):
                        folded = graph.add(ConstBool(value=False))
                        new_ops.append(ta.cast(Op, folded))
                elif isinstance(op, IsTrue):
                    a = op.args[0]
                    if isinstance(a, BoxBool):
                        folded = a.args[0]
                    elif isinstance(a, Const):
                        folded = graph.add(ConstBool(value=a.obj is True))
                        new_ops.append(ta.cast(Op, folded))
                elif isinstance(op, BoolOf):
                    a = op.args[0]
                    if isinstance(a, BoxBool):
                        folded = a.args[0]
                    elif isinstance(a, Const) and type(a.obj) is bool:
                        folded = graph.add(ConstBool(value=a.obj))
                        new_ops.append(ta.cast(Op, folded))
                elif isinstance(op, BoolNot):
                    a = op.args[0]
                    if isinstance(a, ConstBool):
                        folded = graph.add(ConstBool(value=not a.value))
                        new_ops.append(ta.cast(Op, folded))
                    elif isinstance(a, BoolNot):
                        folded = a.args[0]
                elif isinstance(op, IntCompare):
                    a, c = op.args
                    if isinstance(a, ConstInt) and isinstance(c, ConstInt):
                        folded = graph.add(ConstBool(value=_INT_OPS[op.cond](a.value, c.value)))
                        new_ops.append(ta.cast(Op, folded))
                elif isinstance(op, UnboxInt) and not op.maybe_null:
                    a = op.args[0]
                    if isinstance(a, BoxInt):
                        folded = a.args[0]
                    elif isinstance(a, Const) and type(a.obj) is int and -_COMPACT_LIMIT < a.obj < _COMPACT_LIMIT:
                        folded = graph.add(ConstInt(value=a.obj))
                        new_ops.append(ta.cast(Op, folded))
                elif isinstance(op, UnboxFloat) and not op.maybe_null:
                    a = op.args[0]
                    if isinstance(a, BoxFloat):
                        folded = a.args[0]
                elif isinstance(op, GuardIs):
                    a = op.args[0]
                    if isinstance(a, Const) and a.obj is op.obj:
                        drop_only = True
                elif isinstance(op, Truth):
                    a = op.args[0]
                    if isinstance(a, Const) and type(a.obj) in (int, bool, str, bytes, tuple, frozenset, type(None)):
                        folded = graph.add(ConstBool(value=bool(a.obj)))
                        new_ops.append(ta.cast(Op, folded))

                if folded is not None:
                    repl[op] = folded
                    changed = True
                elif drop_only:
                    changed = True
                else:
                    new_ops.append(op)
            b.ops = new_ops
        if repl:
            graph.replace(repl)
            repl.clear()

        # 3. Prune constant branches (preserving synthetic `resumed` keep-alive edges)
        pruned_cfg = False
        for b in order:
            term = b.term
            if isinstance(term, Branch) and isinstance(term.cond, ConstBool):
                live = term.then if term.cond.value else term.orelse
                dead = term.orelse if term.cond.value else term.then
                if dead in resumed:
                    continue
                b.term = Jump(target=live)
                if dead is not live:
                    _remove_pred(dead, b)
                pruned_cfg = True
                changed = True
        if pruned_cfg:
            _prune_dead_preds(graph)

        return changed

    @staticmethod
    def _dce(graph: Graph) -> bool:
        changed = False
        while True:
            order = graph.reachable()
            used: set[Value] = set()
            for b in order:
                for phi in b.phis:
                    used.update(phi.incoming)
                for op in b.ops:
                    used.update(op.operands())
                if b.term is not None:
                    used.update(b.term.operands())
            step = False
            for b in order:
                kept = [op for op in b.ops if not (isinstance(op, _DEAD_PURE) and op not in used)]
                if len(kept) != len(b.ops):
                    b.ops = kept
                    step = True
            if not step:
                break
            changed = True
        return changed
