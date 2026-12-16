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
from ..ir.ops import CallRecord
from ..ir.ops import CheckBreaker
from ..ir.ops import Close
from ..ir.ops import Const
from ..ir.ops import ConstBool
from ..ir.ops import ConstFloat
from ..ir.ops import ConstInt
from ..ir.ops import DeleteField
from ..ir.ops import DictItem
from ..ir.ops import Dup
from ..ir.ops import FloatBinary
from ..ir.ops import Generic
from ..ir.ops import IntToFloat
from ..ir.ops import IsSame
from ..ir.ops import LoadField
from ..ir.ops import LoadLocal
from ..ir.ops import Null
from ..ir.ops import Op
from ..ir.ops import Release
from ..ir.ops import StrConcat
from ..ir.ops import UnboxFloat
from ..ir.ops import UnboxInt
from ..ir.ops import UnboxNumber
from ..ir.optraits import BOX_UNBOX_BARRIER_OPS
from ..ir.optraits import DEAD_PURE_OPS
from ..ir.reps import Rep
from ..ir.states import CalleeFrame
from ..ir.states import FrameState
from ..ir.states import StackEntry
from ..ir.values import Phi
from ..ir.values import Value
from ..lifting.tracking import IMMUTABLE_TYPES
from ..matching import CompiledMatcher
from ..matching import FusionRuleSet
from ..matching import RuleSet
from ..matching import compile_matcher
from ..matching import run_fusions
from .base import Pass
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


def _strip_dup(v: Value) -> Value:
    while isinstance(v, Dup):
        v = v.args[0]
    return v


def _state_has_ctor_inst(st: FrameState, v: Value) -> bool:
    cf: CalleeFrame | None = st.callee
    while cf is not None:
        if cf.ctor_inst is v:
            return True
        cf = cf.parent

    return False


def _replace_callee_val(cf: CalleeFrame, old: Value, new: Value) -> CalleeFrame:
    return CalleeFrame(
        cf.func,
        cf.instr,
        tuple(new if v is old else v for v in cf.locals),
        tuple(
            StackEntry(new, False, None, False) if e.value is old else e
            for e in cf.stack
        ),
        cf.resumed,
        cf.done,
        cf.window,
        cf.quiet,
        _replace_callee_val(cf.parent, old, new) if cf.parent is not None else None,
        cf.next_offset,
        cf.push_null,
        cf.ctor_inst,
        cf.discard_result,
    )


def _replace_state_val(st: FrameState, old: Value, new: Value) -> FrameState:
    if not any(v is old for v in st.values()):
        return st

    return FrameState(
        st.instr,
        tuple(
            StackEntry(new, False, None, False) if e.value is old else e
            for e in st.stack
        ),
        st.pending,
        st.live,
        tuple(v for v in st.drops if v is not old),
        _replace_callee_val(st.callee, old, new) if st.callee is not None else None,
    )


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
                        if vt not in IMMUTABLE_TYPES:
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
                b.term = graph.arena.alloc(Jump, target=live)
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
                    b.term = graph.arena.alloc(Jump, target=live)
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
                if isinstance(op, (LoadField, DeleteField, DictItem)) and op.landing is not None:
                    protected.add(op.landing.entry)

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
                        pred.term = graph.arena.alloc(Jump, target=tgt)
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
        """
        Thread `Jump -> phi(Const, ...) -> Branch(IsSame(phi, Const))` dispatch ladders (e.g. polymorphic
        `LOAD_ATTR` method lookup followed by `CALL` PIC) directly from each producer arm to its matching target,
        exposing exact receiver types to `EliminateGuards` and eliminating redundant `IsSame` checks.
        """

        protected: set[Block] = set(resumed)
        protected.add(graph.entry)
        for b in order:
            if isinstance(b.term, Dispatch):
                protected.add(b.term.start)
                protected.update(r.block for r in b.term.resumes)
                protected.update(r.block for r in b.term.handlers)

            for op in b.ops:
                if isinstance(op, (LoadField, DeleteField, DictItem)) and op.landing is not None:
                    protected.add(op.landing.entry)

        def _match_is_same(blk: Block, phi: Phi) -> tuple[IsSame, Const, Block, Block] | None:
            term = blk.term
            if not isinstance(term, Branch):
                return None

            cond = term.cond
            if not isinstance(cond, IsSame) or cond not in blk.ops:
                return None

            if term.then is blk or term.orelse is blk or term.then is term.orelse:
                return None

            if term.then in resumed or term.orelse in resumed:
                return None

            a0, a1 = cond.args
            if a0 is phi and isinstance(a1, Const):
                c_op = a1

            elif a1 is phi and isinstance(a0, Const):
                c_op = a0

            else:
                return None

            for op in blk.ops:
                if op is not cond and not isinstance(op, (Const, Null, LoadLocal)):
                    return None

            return cond, c_op, term.then, term.orelse

        def _clone_pure(op: Op) -> Op:
            if isinstance(op, Const):
                return ta.cast(Op, graph.add(graph.arena.alloc(Const, obj=op.obj, type=op.type)))

            if isinstance(op, Null):
                return ta.cast(Op, graph.add(graph.arena.alloc(Null)))

            return ta.cast(Op, graph.add(graph.arena.alloc(LoadLocal, index=ta.cast(LoadLocal, op).index)))

        idom_cache: dict[Block, Block | None] | None = None

        def _doms(a: Block, x: Block) -> bool:
            nonlocal idom_cache
            if idom_cache is None:
                idom_cache = dominators(order)

            at: Block | None = x
            while at is not None:
                if at is a:
                    return True
                at = idom_cache.get(at)

            return False

        threaded = False
        dead_ladders: set[Block] = set()
        for b in order:
            if b in protected or b in dead_ladders or len(b.phis) != 1:
                continue

            phi = b.phis[0]
            if len(b.preds) != len(phi.incoming) or not b.preds:
                continue

            if not all(
                    isinstance(p.term, Jump) and p.term.target is b and isinstance(inc, Const)
                    for p, inc in zip(b.preds, phi.incoming)
            ):
                continue

            first = _match_is_same(b, phi)
            if first is None:
                continue

            # Walk a 1..N-way `IsSame(phi, Const)` dispatch ladder along `orelse` edges.
            steps: list[tuple[Block, IsSame, object, Block, Block]] = []
            ladder_blks: set[Block] = set()
            ladder_cmps: set[Op] = set()
            cur: Block | None = b
            default_blk = first[3]
            while cur is not None:
                m = _match_is_same(cur, phi)
                if m is None:
                    break

                cmp_op, c_op, t_blk, f_blk = m
                steps.append((cur, cmp_op, c_op.obj, t_blk, f_blk))
                ladder_blks.add(cur)
                ladder_cmps.add(cmp_op)
                default_blk = f_blk

                if (
                        f_blk not in protected and
                        f_blk not in dead_ladders and
                        f_blk not in ladder_blks and
                        not f_blk.phis and
                        len(f_blk.preds) == 1 and
                        f_blk.preds[0] is cur and
                        _match_is_same(f_blk, phi) is not None
                ):
                    cur = f_blk
                else:
                    cur = None

            exit_pairs: list[tuple[Block, Block]] = [(s[0], s[3]) for s in steps]
            exit_pairs.append((steps[-1][0], default_blk))
            exit_blks = [ex for _, ex in exit_pairs]
            if any(ex in ladder_blks or ex in resumed for ex in exit_blks):
                continue

            # Ensure `phi` is used solely by the ladder's `IsSame` ops.
            phi_outside = False
            for ub in order:
                for up in ub.phis:
                    if any(v is phi for v in up.incoming):
                        phi_outside = True
                        break

                if phi_outside:
                    break

                for uop in ub.ops:
                    if uop not in ladder_cmps and any(v is phi for v in uop.operands()):
                        phi_outside = True
                        break

                if phi_outside:
                    break

                if ub.term is not None and any(v is phi for v in ub.term.operands()):
                    phi_outside = True
                    break

            if phi_outside:
                continue

            # Check if any pure op (`Const`, `Null`, `LoadLocal`) defined in the ladder is used outside it; if so,
            # verify every external use is dominated by a single-pred exit block where we can clone the op cleanly.
            ladder_pure = [
                op for lb in ladder_blks for op in lb.ops
                if op not in ladder_cmps
            ]
            pure_uses: dict[Op, set[Block]] = {}
            for op in ladder_pure:
                pure_uses[op] = set()

            if pure_uses:
                for ub in order:
                    if ub in ladder_blks:
                        continue

                    for up in ub.phis:
                        for v in up.incoming:
                            if isinstance(v, Op) and v in pure_uses:
                                pure_uses[v].add(ub)

                    for uop in ub.ops:
                        for v in uop.operands():
                            if isinstance(v, Op) and v in pure_uses:
                                pure_uses[v].add(ub)

                    if ub.term is not None:
                        for v in ub.term.operands():
                            if isinstance(v, Op) and v in pure_uses:
                                pure_uses[v].add(ub)

            ext_pure = {op: ubs for op, ubs in pure_uses.items() if ubs}
            clone_plan: dict[Block, list[Op]] = {}
            pure_ok = True
            for op, ubs in ext_pure.items():
                for ub in ubs:
                    owners = [
                        ex for src_lb, ex in exit_pairs
                        if len(ex.preds) == 1 and ex.preds[0] is src_lb and _doms(ex, ub)
                    ]
                    if len(owners) != 1:
                        pure_ok = False
                        break

                    ex_owner = owners[0]
                    lst = clone_plan.setdefault(ex_owner, [])
                    if op not in lst:
                        lst.append(op)

                if not pure_ok:
                    break

            if not pure_ok:
                continue

            # Check predecessor redirections for duplicate edges before mutating.
            pred_targets: list[tuple[Block, Block, Block]] = []
            redir_ok = True
            seen_edges: set[tuple[Block, Block]] = set()
            for pred, inc in zip(b.preds, phi.incoming):
                c_val = ta.cast(Const, inc).obj
                src_lb, tgt = steps[-1][0], default_blk
                for s_blk, _, s_obj, t_blk, _ in steps:
                    if c_val is s_obj:
                        src_lb, tgt = s_blk, t_blk
                        break

                if pred in tgt.preds or src_lb not in tgt.preds or (pred, tgt) in seen_edges:
                    redir_ok = False
                    break

                seen_edges.add((pred, tgt))
                pred_targets.append((pred, src_lb, tgt))

            if not redir_ok:
                continue

            # Commit: clone externally-used pure ops into their owning exit blocks and replace in dominated regions.
            for ex_owner, ops_to_clone in clone_plan.items():
                ex_repl: dict[Value, Value] = {}
                clones: list[Op] = []
                for op in ops_to_clone:
                    cl = _clone_pure(op)
                    clones.append(cl)
                    ex_repl[op] = cl

                ex_owner.ops = [*clones, *ex_owner.ops]
                for ub in order:
                    if ub in ladder_blks or not _doms(ex_owner, ub):
                        continue

                    for up in ub.phis:
                        up.replace_operands(ex_repl)
                    for uop in ub.ops:
                        uop.replace_operands(ex_repl)
                    if ub.term is not None:
                        ub.term.replace_operands(ex_repl)

            # Redirect every predecessor straight to its matched exit arm.
            for pred, src_lb, tgt in pred_targets:
                bi = tgt.preds.index(src_lb)
                pred.term = graph.arena.alloc(Jump, target=tgt)
                tgt.preds.append(pred)
                for tphi in tgt.phis:
                    tphi.incoming.append(tphi.incoming[bi])

            b.preds = []
            phi.incoming = []
            for s_blk, _, _, t_blk, f_blk in steps:
                _remove_pred(t_blk, s_blk)
                _remove_pred(f_blk, s_blk)

            dead_ladders.update(ladder_blks)
            idom_cache = None
            threaded = True

        if threaded:
            _prune_dead_preds(graph)
        return threaded

    @staticmethod
    def _unbox_number_phis(graph: Graph, order: list[Block]) -> bool:
        """
        Replace `phi(BoxFloat | BoxInt | Const(float|int))` whose only runtime consumers are `UnboxFloat`/`UnboxInt`/
        `UnboxNumber` and `Close`/`Release` with an unboxed `Rep.FLOAT`/`Rep.INT` Phi, eliminating heap boxing on
        polymorphic numeric joins (e.g. `int`/`float` `BINARY_OP` diamonds).
        """

        # Count uses of every value once so we can verify incoming BoxFloat/BoxInt ops have `phi` as their sole use.
        use_counts: dict[Value, int] = {}
        for ub in order:
            for up in ub.phis:
                for v in up.incoming:
                    use_counts[v] = use_counts.get(v, 0) + 1

            for uop in ub.ops:
                for v in uop.operands():
                    use_counts[v] = use_counts.get(v, 0) + 1

            if ub.term is not None:
                for v in ub.term.operands():
                    use_counts[v] = use_counts.get(v, 0) + 1

        changed = False
        for b in order:
            for phi in list(b.phis):
                if phi.rep is not Rep.REF or len(b.preds) != len(phi.incoming) or len(phi.incoming) < 2:
                    continue

                if any(v is phi for v in phi.incoming):
                    continue

                kinds: list[tuple[str, ta.Any]] = []
                inc_ok = True
                for pred, inc in zip(b.preds, phi.incoming):
                    if not (isinstance(pred.term, Jump) and pred.term.target is b):
                        inc_ok = False
                        break

                    if isinstance(inc, BoxFloat) and use_counts.get(inc, 0) == 1:
                        kinds.append(('float', inc.args[0]))

                    elif isinstance(inc, BoxInt) and use_counts.get(inc, 0) == 1:
                        kinds.append(('int', inc.args[0]))

                    elif isinstance(inc, Const) and type(inc.obj) is float and _is_immortal(inc.obj):
                        kinds.append(('cfloat', inc.obj))

                    elif (
                            isinstance(inc, Const) and type(inc.obj) is int and
                            _is_immortal(inc.obj) and -_COMPACT_LIMIT < inc.obj < _COMPACT_LIMIT
                    ):
                        kinds.append(('cint', inc.obj))

                    else:
                        inc_ok = False
                        break

                if not inc_ok:
                    continue

                all_float = all(k in ('float', 'cfloat') for k, _ in kinds)
                all_int = all(k in ('int', 'cint') for k, _ in kinds)
                mixed = not all_float and not all_int

                unbox_ops: list[Op] = []
                kill_ops: set[Op] = set()
                state_ops: list[Op] = []
                state_leaves: list[Leave] = []
                uses_ok = True

                for ub in order:
                    for up in ub.phis:
                        if any(v is phi for v in up.incoming):
                            uses_ok = False
                            break

                    if not uses_ok:
                        break

                    for uop in ub.ops:
                        if any(a is phi for a in uop.args):
                            if (
                                    all_float and
                                    isinstance(uop, (UnboxFloat, UnboxNumber)) and
                                    not getattr(uop, 'maybe_null', False)
                            ):
                                unbox_ops.append(uop)

                            elif (
                                    all_int and
                                    isinstance(uop, UnboxInt) and
                                    not getattr(uop, 'maybe_null', False)
                            ):
                                unbox_ops.append(uop)

                            elif mixed and isinstance(uop, UnboxNumber):
                                unbox_ops.append(uop)

                            elif isinstance(uop, Close) and uop.args[0] is phi:
                                kill_ops.add(uop)

                            elif (
                                    isinstance(uop, Release) and
                                    not uop.observed and
                                    len(uop.args) == 1 and
                                    uop.args[0] is phi and
                                    (uop.state is None or not any(sv is phi for sv in uop.state.values()))
                            ):
                                kill_ops.add(uop)

                            else:
                                uses_ok = False
                                break

                        elif uop.state is not None and any(v is phi for v in uop.state.values()):
                            never_leaves = (
                                isinstance(uop, FloatBinary) and
                                uop.op in ('add', 'sub', 'mul', 'min', 'max')
                            )
                            if (
                                    (mixed and not never_leaves) or
                                    isinstance(uop, Generic) or
                                    (isinstance(uop, Release) and uop.observed) or
                                    not (
                                        is_non_clobbering(uop) or
                                        isinstance(uop, (CheckBreaker, Release)) or
                                        (isinstance(uop, CallRecord) and uop.pure)
                                    ) or
                                    _state_has_ctor_inst(uop.state, phi) or
                                    any(pv is phi for _, pv in uop.state.pending) or
                                    any(lv is phi for _, lv in uop.state.live)
                            ):
                                uses_ok = False
                                break

                            state_ops.append(uop)

                    if not uses_ok:
                        break

                    if ub.term is not None and any(v is phi for v in ub.term.operands()):
                        if (
                                not mixed and
                                isinstance(ub.term, Leave) and
                                ub.term.state is not None and
                                not _state_has_ctor_inst(ub.term.state, phi) and
                                not any(pv is phi for _, pv in ub.term.state.pending) and
                                not any(lv is phi for _, lv in ub.term.state.live)
                        ):
                            state_leaves.append(ub.term)
                        else:
                            uses_ok = False
                            break

                if not uses_ok or not unbox_ops:
                    continue

                if mixed and any(k == 'int' for k, _ in kinds):
                    # A dynamic 59-bit int converted via non-exact `IntToFloat` can round if `|x| > 2**53`; only
                    # allow lossy widening when every consumer of `unbox_ops` already converts `int -> double`
                    # (`FloatBinary` add/sub/mul, never `div`, `FloatCompare`, `FloatToInt`, etc.).
                    unbox_set = set(unbox_ops)
                    lossy_ok = True
                    for ub in order:
                        for up in ub.phis:
                            if any(v in unbox_set for v in up.incoming):
                                lossy_ok = False
                                break
                        if not lossy_ok:
                            break
                        for uop in ub.ops:
                            if (
                                any(a in unbox_set for a in uop.args) and
                                not (
                                    isinstance(uop, FloatBinary) and
                                    uop.op in ('add', 'sub', 'mul')
                                )
                            ):
                                lossy_ok = False
                                break
                        if not lossy_ok:
                            break
                        if ub.term is not None and any(v in unbox_set for v in ub.term.operands()):
                            lossy_ok = False
                            break
                    if not lossy_ok:
                        continue

                # Commit: build unboxed incoming values in predecessors, rewrite phi to Rep.FLOAT or Rep.INT.
                target_rep = Rep.INT if all_int else Rep.FLOAT
                new_inc: list[Value] = []
                dead_box_ops: set[Op] = set()
                for pred, inc, (k, payload) in zip(b.preds, phi.incoming, kinds):
                    if isinstance(inc, (BoxFloat, BoxInt)):
                        dead_box_ops.add(inc)

                    if target_rep is Rep.INT:
                        if k == 'int':
                            new_inc.append(payload)
                        else:
                            ci = ta.cast(Op, graph.add(graph.arena.alloc(ConstInt, value=int(payload))))
                            pred.ops.append(ci)
                            new_inc.append(ci)

                    else:
                        if k == 'float':
                            new_inc.append(payload)

                        elif k == 'int':
                            itf = ta.cast(Op, graph.add(graph.arena.alloc(IntToFloat, args=[payload])))
                            pred.ops.append(itf)
                            new_inc.append(itf)

                        else:
                            fobj = float(payload)
                            graph.pins.append(fobj)
                            cf = ta.cast(Op, graph.add(graph.arena.alloc(ConstFloat, obj=fobj)))
                            pred.ops.append(cf)
                            new_inc.append(cf)

                phi.rep = target_rep
                phi.type = None
                phi.incoming = new_inc

                for sop in state_ops:
                    if sop.state is not None:
                        sop.state = _replace_state_val(sop.state, phi, phi)

                for lv in state_leaves:
                    if lv.state is not None:
                        lv.state = _replace_state_val(lv.state, phi, phi)

                del_ops: set[Op] = set(unbox_ops) | kill_ops | dead_box_ops
                repl: dict[Value, Value] = {u: phi for u in unbox_ops}
                for ub in order:
                    ub.ops = [op for op in ub.ops if op not in del_ops]

                graph.replace(repl)
                changed = True

        return changed

    @staticmethod
    def _dce(graph: Graph) -> bool:
        changed = False
        while True:
            order = graph.reachable()
            used: set[Value] = set()
            non_close_used: set[Value] = set()
            for b in order:
                for phi in b.phis:
                    for v in phi.incoming:
                        if v is not phi:
                            used.add(v)
                            non_close_used.add(v)

                for op in b.ops:
                    used.update(op.operands())
                    if not isinstance(op, Close):
                        non_close_used.update(op.operands())

                if b.term is not None:
                    used.update(b.term.operands())
                    non_close_used.update(b.term.operands())

            dead_boxes: set[Value] = {
                op
                for b in order
                for op in b.ops
                if isinstance(op, (BoxInt, BoxFloat, BytesSlice, BytesConcat, StrConcat))
                and op not in non_close_used
            }
            step = False
            for b in order:
                if b.phis:
                    kept_phis = [phi for phi in b.phis if phi in used]
                    if len(kept_phis) != len(b.phis):
                        for phi in b.phis:
                            if phi not in used:
                                phi.incoming.clear()

                        b.phis = kept_phis
                        step = True

                kept = [
                    op
                    for op in b.ops
                    if not (
                        (
                            (type(op) in DEAD_PURE_OPS and not (isinstance(op, ArrayBuf) and op.lock_slot >= 0)) or
                            (isinstance(op, IntToFloat) and not op.exact)
                        ) and
                        op not in used
                    )
                    and op not in dead_boxes
                    and not (isinstance(op, Close) and op.args[0] in dead_boxes)
                ]
                if len(kept) != len(b.ops):
                    b.ops = kept
                    step = True

            if not step:
                break
            changed = True

        return changed
