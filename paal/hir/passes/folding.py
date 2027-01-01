"""
Pure constant/identity folding, trivial phi elimination, dead-branch pruning, and pure DCE.

Runs after lifting (and after inlining) so constant arguments and spliced bodies fold away redundant identity/bool
checks, invariant loop phis (such as `for_iter` iterator phis `v = phi init v`), and statically dead branches
without disturbing the synthetic `Branch(ConstBool(True), spliced, resumed)` edges that keep resumed blocks
reachable for the lowering.
"""
import sys
import typing as ta

from ..ir.graphs import Block
from ..ir.graphs import Branch
from ..ir.graphs import Dispatch
from ..ir.graphs import ForIter
from ..ir.graphs import Graph
from ..ir.graphs import Jump
from ..ir.graphs import Leave
from ..ir.graphs import dominators
from ..ir.ops import ArrayBuf
from ..ir.ops import BoxFloat
from ..ir.ops import BoxInt
from ..ir.ops import BytesConcat
from ..ir.ops import BytesSlice
from ..ir.ops import Close
from ..ir.ops import Const
from ..ir.ops import ConstBool
from ..ir.ops import ConstFloat
from ..ir.ops import ConstInt
from ..ir.ops import Dup
from ..ir.ops import IntToFloat
from ..ir.ops import Null
from ..ir.ops import Op
from ..ir.ops import StrConcat
from ..ir.ops import op_landing
from ..ir.optraits import BOX_UNBOX_BARRIER_OPS
from ..ir.optraits import DEAD_PURE_OPS
from ..ir.reps import Rep
from ..ir.values import Phi
from ..ir.values import Value
from ..lifting.tracking import IMMUTABLE_TYPES
from ..lifting.tracking import type_in
from ..matching import CompiledMatcher
from ..matching import FusionRuleSet
from ..matching import RuleSet
from ..matching import compile_matcher
from ..matching import run_fusions
from .base import Pass
from .foldphis import thread_const_is_same_phis
from .foldphis import unbox_number_phis
from .foldrules import DROP_OP
from .foldrules import MUTATED_OP
from .foldrules import FoldCtx
from .foldrules import FoldResult
from .foldrules import default_fold_fusions
from .foldrules import default_fold_matcher
from .guards import is_non_clobbering


##


_COMPACT_LIMIT = 1 << 59
_is_immortal: ta.Callable[[ta.Any], bool] = getattr(sys, '_is_immortal', lambda obj: False)


def _resumed_blocks(order: ta.Sequence[Block]) -> set[Block]:
    kept: set[Block] = set()
    for b in order:
        for op in b.ops:
            if op.state is not None and op.state.callee is not None:
                for cf in op.state.callee.chain():
                    kept.add(cf.resumed)

        term = b.term
        if isinstance(term, (Leave, ForIter)) and term.state is not None and term.state.callee is not None:
            for cf in term.state.callee.chain():
                kept.add(cf.resumed)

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


def _strip_dup(v: Value) -> Value:
    while isinstance(v, Dup):
        v = v.args[0]
    return v


class FoldConstants(Pass):
    def __init__(
            self,
            *,
            rules: RuleSet[FoldCtx, FoldResult] | None = None,
            matcher: CompiledMatcher[FoldCtx, FoldResult] | None = None,
            fusions: FusionRuleSet | None = None,
    ) -> None:
        super().__init__()

        if matcher is not None:
            self._matcher = matcher
        elif rules is not None:
            self._matcher = compile_matcher(rules)
        else:
            self._matcher = default_fold_matcher()
        self._fusions = fusions if fusions is not None else default_fold_fusions()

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

        if not graph.observed and run_fusions(graph, graph.reachable(), self._fusions):
            changed = True
        if self._dedup_consts(graph):
            changed = True
        if self._dce(graph):
            changed = True
        return changed

    @staticmethod
    def _dedup_consts(graph: Graph) -> bool:
        """Deduplicate identical `Const`, `ConstInt`, `ConstBool`, `ConstFloat`, `Null` in dominator preorder."""

        order = graph.reachable()
        idom = dominators(order)
        children: dict[Block, list[Block]] = {b: [] for b in order}
        for b in order[1:]:
            parent = idom.get(b)
            if parent is not None:
                children[parent].append(b)

        seen: dict[tuple[ta.Any, ...], Op] = {}
        repl: dict[Value, Value] = {}
        changed = False

        stack: list[tuple[Block, list[tuple[ta.Any, ...]] | None]] = [(order[0], None)]
        while stack:
            b, undo = stack.pop()
            if undo is not None:
                for uk in undo:
                    del seen[uk]
                continue

            added: list[tuple[ta.Any, ...]] = []
            kept: list[Op] = []
            for op in b.ops:
                k: tuple[ta.Any, ...] | None
                if isinstance(op, Const):
                    k = (Const, id(op.obj), op.type)

                elif isinstance(op, ConstInt):
                    k = (ConstInt, op.value)

                elif isinstance(op, ConstBool):
                    k = (ConstBool, op.value)

                elif isinstance(op, ConstFloat):
                    k = (ConstFloat, id(op.obj))

                elif isinstance(op, Null):
                    k = (Null,)

                else:
                    k = None

                if k is not None:
                    prev = seen.get(k)
                    if prev is not None:
                        repl[op] = prev
                        changed = True
                        continue

                    seen[k] = op
                    added.append(k)

                kept.append(op)

            b.ops = kept
            if added:
                stack.append((b, added))
            for child in reversed(children[b]):
                stack.append((child, None))

        if repl:
            graph.replace(repl)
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
                    phi.incoming.clear()
                    changed = True
                else:
                    kept_phis.append(phi)

            b.phis = kept_phis

        if repl:
            graph.replace(repl)
            repl.clear()

        # 1b. Infer immutable exact types on REF phis whose incoming values all agree (unlocks `TypeOf` /
        # `IsTypeVersion` / `GuardType` folding and subsequent Phi unboxing in loops like `phicls`).
        phi_types: dict[Phi, type] = {}
        while True:
            t_changed = False
            for b in order:
                for phi in b.phis:
                    if phi.rep is not Rep.REF or phi.type is not None or phi in phi_types or not phi.incoming:
                        continue
                    inferred: type | None = None
                    ok = True
                    for v in phi.incoming:
                        if v is phi:
                            continue
                        sv = _strip_dup(v)
                        vt: type | None
                        if sv.type is not None:
                            vt = sv.type
                        elif isinstance(sv, Const):
                            vt = type(sv.obj)
                        elif isinstance(sv, Phi):
                            vt = phi_types.get(sv)
                        else:
                            vt = None
                        if not type_in(vt, IMMUTABLE_TYPES):
                            ok = False
                            break
                        if inferred is None:
                            inferred = vt
                        elif inferred is not vt:
                            ok = False
                            break
                    if ok and inferred is not None:
                        phi_types[phi] = inferred
                        t_changed = True
            if not t_changed:
                break
        if phi_types:
            for phi, pt in phi_types.items():
                phi.type = pt
            changed = True

        # 2. Fold pure constant/identity ops in place via the compiled decision-tree matcher.
        dispatch = self._matcher.table
        for b in order:
            new_ops: list[Op] = []
            # UnboxInt/UnboxFloat values whose source object is still guaranteed alive in this block span
            live_unboxes: dict[Op, Value] = {}
            ctx = FoldCtx(graph, new_ops, live_unboxes)
            for op in b.ops:
                fn = dispatch.get(type(op))
                res = fn(ctx, op) if fn is not None else None
                if res is None:
                    new_ops.append(op)
                    if type(op) in BOX_UNBOX_BARRIER_OPS or not is_non_clobbering(op):
                        live_unboxes.clear()
                elif res is DROP_OP:
                    changed = True
                elif res is MUTATED_OP:
                    new_ops.append(op)
                    if type(op) in BOX_UNBOX_BARRIER_OPS or not is_non_clobbering(op):
                        live_unboxes.clear()
                    changed = True
                else:
                    repl[op] = ta.cast(Value, res)
                    changed = True

            b.ops = new_ops

        if repl:
            graph.replace(repl)
            repl.clear()

        # 3. Prune constant branches and jump-thread empty `phi(ConstBool) -> Branch` joins
        #    (preserving synthetic `resumed` keep-alive edges and Dispatch/Landing entry blocks).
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
            order = graph.reachable()

        if self._fold_dominated_branches(graph, order, resumed):
            changed = True
            order = graph.reachable()

        if self._thread_bool_phis(graph, order, resumed):
            changed = True
            order = graph.reachable()

        if self._thread_const_is_same_phis(graph, order, resumed):
            changed = True
            order = graph.reachable()

        if not graph.observed and self._unbox_number_phis(graph, order):
            changed = True

        return changed

    @staticmethod
    def _fold_dominated_branches(graph: Graph, order: list[Block], resumed: set[Block]) -> bool:
        """
        Propagate `Branch(cond)` truthiness down exclusively-dominated `then`/`orelse` subtrees so repeated
        branches on the same SSA `Rep.BOOL` condition (e.g. hoisted checks across unrolled/inlined calls) fold to
        unconditional `Jump`s.
        """

        idom = dominators(order)
        children: dict[Block, list[Block]] = {b: [] for b in order}
        for b in order[1:]:
            parent = idom.get(b)
            if parent is not None:
                children[parent].append(b)

        known: dict[Value, bool] = {}
        changed = False
        stack: list[tuple[Block, tuple[Value, bool] | None, Value | None]] = [(order[0], None, None)]
        while stack:
            b, enter_kv, undo_v = stack.pop()
            if undo_v is not None:
                known.pop(undo_v, None)
                continue

            if enter_kv is not None:
                ek, ev = enter_kv
                known[ek] = ev
                stack.append((b, None, ek))

            term = b.term
            if isinstance(term, Branch) and term.cond in known:
                val = known[term.cond]
                live = term.then if val else term.orelse
                dead = term.orelse if val else term.then
                if dead not in resumed:
                    b.term = Jump(target=live)
                    if dead is not live:
                        _remove_pred(dead, b)
                    changed = True
                    term = b.term

            branch_cond: Value | None = None
            then_blk: Block | None = None
            orelse_blk: Block | None = None
            if (
                    isinstance(term, Branch) and
                    term.then is not term.orelse and
                    not isinstance(term.cond, ConstBool) and
                    term.cond not in known
            ):
                branch_cond = term.cond
                then_blk = term.then
                orelse_blk = term.orelse

            for child in reversed(children[b]):
                edge_kv: tuple[Value, bool] | None = None
                if branch_cond is not None and child.preds == [b]:
                    if child is then_blk:
                        edge_kv = (branch_cond, True)

                    elif child is orelse_blk:
                        edge_kv = (branch_cond, False)

                stack.append((child, edge_kv, None))

        if changed:
            _prune_dead_preds(graph)
        return changed

    @staticmethod
    def _thread_bool_phis(graph: Graph, order: list[Block], resumed: set[Block]) -> bool:
        """
        Thread `Jump -> empty block with single phi(ConstBool, ...) -> Branch(phi)` directly to `then`/`orelse`
        (e.g. polymorphic `TO_BOOL` joins before `if obj:`), exposing dominated `LoadField` / `GuardType` reuse.
        """

        protected: set[Block] = set(resumed)
        protected.add(graph.entry)
        for b in order:
            if isinstance(b.term, Dispatch):
                protected.add(b.term.start)
                protected.update(r.block for r in b.term.resumes)
                protected.update(r.block for r in b.term.handlers)

            for op in b.ops:
                if (land := op_landing(op)) is not None:
                    protected.add(land.entry)

        # Count uses of every phi across the reachable graph.
        phi_uses: dict[Value, int] = {}
        for b in order:
            for p in b.phis:
                for v in p.incoming:
                    phi_uses[v] = phi_uses.get(v, 0) + 1

            for op in b.ops:
                for v in op.operands():
                    phi_uses[v] = phi_uses.get(v, 0) + 1

            if b.term is not None:
                for v in b.term.operands():
                    phi_uses[v] = phi_uses.get(v, 0) + 1

        threaded = False
        for b in order:
            if b in protected or b.ops or len(b.phis) != 1:
                continue
            term = b.term
            if not isinstance(term, Branch):
                continue
            phi = b.phis[0]
            if term.cond is not phi or phi_uses.get(phi, 0) != 1:
                continue
            if term.then is b or term.orelse is b or term.then is term.orelse:
                continue
            if term.then in resumed or term.orelse in resumed:
                continue
            if len(b.preds) != len(phi.incoming):
                continue
            keep_preds: list[Block] = []
            keep_inc: list[Value] = []
            moved_any = False
            for pred, inc in zip(b.preds, phi.incoming):
                if isinstance(pred.term, Jump) and pred.term.target is b and isinstance(inc, ConstBool):
                    tgt = term.then if inc.value else term.orelse
                    if pred not in tgt.preds and b in tgt.preds:
                        bi = tgt.preds.index(b)
                        pred.term = Jump(target=tgt)
                        tgt.preds.append(pred)
                        for tphi in tgt.phis:
                            tphi.incoming.append(tphi.incoming[bi])
                        moved_any = True
                        continue

                keep_preds.append(pred)
                keep_inc.append(inc)

            if not moved_any:
                continue
            b.preds = keep_preds
            phi.incoming = keep_inc
            if not b.preds:
                _remove_pred(term.then, b)
                _remove_pred(term.orelse, b)

            threaded = True

        if threaded:
            _prune_dead_preds(graph)
        return threaded

    @staticmethod
    def _thread_const_is_same_phis(graph: Graph, order: list[Block], resumed: set[Block]) -> bool:
        return thread_const_is_same_phis(graph, order, resumed)

    @staticmethod
    def _unbox_number_phis(graph: Graph, order: list[Block]) -> bool:
        return unbox_number_phis(graph, order)

    @staticmethod
    def _dce(graph: Graph) -> bool:
        changed = False
        while True:
            order = graph.reachable()
            live_phis: set[Phi] = set()
            used: set[Value] = set()
            non_close_used: set[Value] = set()
            for b in order:
                for op in b.ops:
                    is_close = isinstance(op, Close)
                    for v in op.operands():
                        used.add(v)
                        if not is_close:
                            non_close_used.add(v)
                        if isinstance(v, Phi):
                            live_phis.add(v)

                if b.term is not None:
                    for v in b.term.operands():
                        used.add(v)
                        non_close_used.add(v)
                        if isinstance(v, Phi):
                            live_phis.add(v)

            # Mark-and-sweep live phis so multi-node dead phi cycles (e.g. outer/inner loop dead locals)
            # are reclaimed rather than keeping each other alive and blocking loop box elision.
            phi_work: list[Phi] = list(live_phis)
            while phi_work:
                p = phi_work.pop()
                for v in p.incoming:
                    if v is p:
                        continue
                    used.add(v)
                    non_close_used.add(v)
                    if isinstance(v, Phi) and v not in live_phis:
                        live_phis.add(v)
                        phi_work.append(v)

            dead_boxes: set[Value] = {
                op
                for b in order
                for op in b.ops
                if (
                    isinstance(op, (BoxInt, BoxFloat, BytesSlice, BytesConcat, StrConcat)) and
                    op not in non_close_used
                )
            }
            step = False
            for b in order:
                if b.phis:
                    kept_phis = [phi for phi in b.phis if phi in live_phis]
                    if len(kept_phis) != len(b.phis):
                        for phi in b.phis:
                            if phi not in live_phis:
                                phi.incoming.clear()

                        b.phis = kept_phis
                        step = True

                kept = [
                    op
                    for op in b.ops
                    if (
                        not (
                            (
                                (type(op) in DEAD_PURE_OPS and not (isinstance(op, ArrayBuf) and op.lock_slot >= 0)) or
                                (isinstance(op, IntToFloat) and not op.exact)
                            ) and
                            op not in used
                        ) and
                        op not in dead_boxes and
                        not (isinstance(op, Close) and op.args[0] in dead_boxes)
                    )
                ]
                if len(kept) != len(b.ops):
                    b.ops = kept
                    step = True

            if not step:
                break
            changed = True

        return changed
