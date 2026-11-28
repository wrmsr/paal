"""
Escape analysis and scalar replacement pass (skipped for `graph.observed`):

1. Non-escaping `BuildTuple` -> `VirtualTuple` (intra-block non-clobbering spans):
   - Folds `GuardType(tuple)`, `GuardTupleLen(k)`, `Length`, `Truth`, `IsNone`, and constant-index element reads
     (`TupleItem`, `LoadTupleItem`, `Item`).
   - Moves uniquely extracted owned elements directly (zero `Dup`, zero `Close`) when no leaving use follows;
     otherwise emits `Dup(a_i)` (cleaned up by the subsequent `OptimizeRefcounts` pass) and appends originally-stolen
     elements to `FrameState.drops` on cold leaving ops in the span.
   - Completely eliminates tuple allocation/deallocation for inlined multi-value returns (`x, y = f()`).

2. Non-escaping top-level `GetIter(tuple|list)` -> `VirtualSeqIter`:
   - Replaces `GetIter(seq)` + `ForIter` over exact `tuple` or `list` with a zero-allocation `VirtualSeqIter` whose
     index lives in a QBE-promotable register alloca (zero `PyTupleIterObject`/`PyListIterObject` alloc/GC-free, zero
     per-step frame sync or type/uniqueness checks).
   - Steals `seq` directly from an immediately-following `Close(seq)`/`Release(seq)` (or `Dup(seq)` if borrowed) and
     rewrites loop-exit `Release(it)`/`Close(it)` to release `seq`.
   - Rejects any iterator that escapes to Phis/returns/calls/callees/Yield/Send or stays live beneath an exception
     handler with `handler.level > iter_depth`.
"""
import sys
import typing as ta

from ..ir.graphs import Block
from ..ir.graphs import ForIter
from ..ir.graphs import Graph
from ..ir.graphs import Jump
from ..ir.graphs import Leave
from ..ir.graphs import Raise
from ..ir.graphs import Return
from ..ir.graphs import Send
from ..ir.graphs import Yield
from ..ir.ops import BoxInt
from ..ir.ops import BuildList
from ..ir.ops import BuildTuple
from ..ir.ops import Call
from ..ir.ops import CallMapCtor
from ..ir.ops import CheckBreaker
from ..ir.ops import Close
from ..ir.ops import Const
from ..ir.ops import ConstBool
from ..ir.ops import ConstInt
from ..ir.ops import DeleteField
from ..ir.ops import DictItem
from ..ir.ops import Dup
from ..ir.ops import EnumIdx
from ..ir.ops import Generic
from ..ir.ops import GetIter
from ..ir.ops import GuardListOrTuple
from ..ir.ops import GuardNoFrameObject
from ..ir.ops import GuardTupleLen
from ..ir.ops import GuardType
from ..ir.ops import IsNone
from ..ir.ops import Item
from ..ir.ops import Leaf
from ..ir.ops import Length
from ..ir.ops import ListExtend
from ..ir.ops import LoadField
from ..ir.ops import LoadStack
from ..ir.ops import LoadTupleItem
from ..ir.ops import Null
from ..ir.ops import Op
from ..ir.ops import RangeIdx
from ..ir.ops import Release
from ..ir.ops import Truth
from ..ir.ops import Tuple2Eq
from ..ir.ops import TupleEqual
from ..ir.ops import TupleItem
from ..ir.ops import UnboxInt
from ..ir.ops import VirtualBoundMethod
from ..ir.ops import VirtualEmptyDict
from ..ir.ops import VirtualEnumIter
from ..ir.ops import VirtualRangeIter
from ..ir.ops import VirtualSeqIter
from ..ir.ops import VirtualTuple
from ..ir.ops import VirtualTupleIter
from ..ir.reps import Rep
from ..ir.states import CalleeFrame
from ..ir.states import FrameState
from ..ir.values import Phi
from ..ir.values import Value
from .base import Pass
from .guards import is_non_clobbering
from .refcounts import classify_src
from .refcounts import op_kills_src


##


_is_immortal: ta.Callable[[ta.Any], bool] = getattr(sys, '_is_immortal', lambda obj: False)
_LIST_REV_ITER_TYPE: type = type(reversed([]))
_COMPACT_INT_LIMIT = 1 << 30

_DEEP_STACK_GENERICS = frozenset({'LIST_APPEND', 'LIST_EXTEND', 'SET_ADD', 'MAP_ADD', 'COPY', 'SWAP'})


def _state_has_ctor_inst(state: FrameState, v: Value) -> bool:
    cf: CalleeFrame | None = state.callee
    while cf is not None:
        if cf.ctor_inst is v:
            return True
        cf = cf.parent
    return False


def _replace_virtual_tuple_state(state: FrameState, bt: BuildTuple, vt: Value, stolen: list[Value]) -> FrameState:
    if not any(v is bt for v in state.values()):
        return state
    repl: dict[Value, Value] = {bt: vt}
    new_stack = tuple(
        e if e.value is not bt else type(e)(vt, e.owned, e.local, e.dup)
        for e in state.stack
    )
    new_drops = tuple(v for v in state.drops if v is not bt) + tuple(stolen)
    new_callee = state.callee.replaced(repl) if state.callee is not None else None
    return FrameState(
        state.instr,
        new_stack,
        state.pending,
        state.live,
        new_drops,
        new_callee,
    )


def _extract_index(op: Op, bt: BuildTuple) -> int | None:
    n = len(bt.args)
    if isinstance(op, (TupleItem, LoadTupleItem)) and op.args[0] is bt:
        return op.index if 0 <= op.index < n else None
    if isinstance(op, Item) and op.args[0] is bt and isinstance(op.args[1], ConstInt):
        k = op.args[1].value
        if -n <= k < n:
            return k + n if k < 0 else k
    return None


def _build_use_blocks(order: list[Block]) -> dict[Value, set[Block]]:
    use_blocks: dict[Value, set[Block]] = {}
    for b in order:
        for phi in b.phis:
            for v in phi.incoming:
                use_blocks.setdefault(v, set()).add(b)
        for op in b.ops:
            for v in op.operands():
                use_blocks.setdefault(v, set()).add(b)
        if b.term is not None:
            for v in b.term.operands():
                use_blocks.setdefault(v, set()).add(b)
    return use_blocks


def _is_single_kill(op: Op, v: Value) -> bool:
    if isinstance(op, Close):
        return op.args[0] is v
    if isinstance(op, Release) and not op.observed:
        return (
            len(op.args) == 1 and op.args[0] is v and
            (op.state is None or not any(sv is v for sv in op.state.values()))
        )
    return False


def _op_instrs(op: Op) -> tuple[ta.Any, ...]:
    out: list[ta.Any] = []
    if op.state is not None:
        out.append(op.state.instr)
    instr = getattr(op, 'instr', None)
    if instr is not None:
        out.append(instr)
    at = getattr(op, 'at', None)
    if at is not None:
        out.append(at)
    if isinstance(op, LoadField) and op.cold_instr is not None:
        out.append(op.cold_instr)
    return tuple(out)


def _has_deeper_handler(depth: int, instrs: ta.Iterable[ta.Any]) -> bool:
    for instr in instrs:
        h = instr.handler
        if h is not None and h.level > depth:
            return True
    return False


class EscapeAnalysis(Pass):
    @property
    def name(self) -> str:
        return 'escape-analysis'

    def run(self, graph: Graph) -> bool:
        if graph.observed:
            return False
        order = graph.reachable()
        changed = self._virtualize_tuples(graph, order)
        if self._virtualize_phi_tuples(graph, order):
            changed = True
        if self._virtualize_seq_iters(graph, order):
            changed = True
        if self._virtualize_enum_iters(graph, order):
            changed = True
        if self._virtualize_range_iters(graph, order):
            changed = True
        if self._virtualize_reversed_iters(graph, order):
            changed = True
        if self._virtualize_tuple_iters(graph, order):
            changed = True
        if self._elide_empty_list_extend(order):
            changed = True
        if self._elide_tuple_rebuild(graph, order):
            changed = True
        if self._fuse_map_ctor(graph, order):
            changed = True
        return changed

    @staticmethod
    def _virtualize_tuples(graph: Graph, order: list[Block]) -> bool:
        use_blocks = _build_use_blocks(order)
        changed = False
        for b in order:
            if not b.ops:
                continue
            i = 0
            while i < len(b.ops):
                op = b.ops[i]
                if isinstance(op, BuildTuple) and use_blocks.get(op) == {b}:
                    if EscapeAnalysis._try_virtualize_tuple(graph, b, i, op):
                        changed = True
                        use_blocks.pop(op, None)
                        continue
                i += 1
        return changed

    @staticmethod
    def _try_virtualize_tuple(graph: Graph, b: Block, i_def: int, bt: BuildTuple) -> bool:
        if any(v is bt for phi in b.phis for v in phi.incoming):
            return False
        if b.term is not None and any(v is bt for v in b.term.operands()):
            return False

        # Find the final use of `bt` in `b`; it must be a clean single Close/Release.
        i_kill = -1
        for j in range(i_def + 1, len(b.ops)):
            if any(v is bt for v in b.ops[j].operands()):
                i_kill = j
        if i_kill < 0 or not _is_single_kill(b.ops[i_kill], bt):
            return False

        n = len(bt.args)
        arg_kinds = [
            'ssa' if own else classify_src(b, i_def, a)
            for a, own in zip(bt.args, bt.owned)
        ]

        deleted_indices: set[int] = set()
        extracts: dict[int, list[int]] = {}
        last_leaving_idx = -1

        for j in range(i_def + 1, i_kill):
            mid = b.ops[j]
            if not is_non_clobbering(mid):
                return False
            if isinstance(mid, (LoadField, DeleteField, DictItem)) and mid.landing is not None:
                return False
            for a, kind in zip(bt.args, arg_kinds):
                if op_kills_src(mid, a, kind):
                    return False

            uses_bt_arg = any(a is bt for a in mid.args)
            if uses_bt_arg:
                if isinstance(mid, GuardType) and mid.cls is tuple and mid.args[0] is bt:
                    deleted_indices.add(j)
                    continue
                if isinstance(mid, GuardTupleLen) and mid.size == n and mid.args[0] is bt:
                    deleted_indices.add(j)
                    continue
                if isinstance(mid, (Length, Truth, IsNone)) and mid.args[0] is bt:
                    pass
                elif (
                        isinstance(mid, TupleEqual) and n == 2 and
                        ((mid.args[0] is bt and mid.args[1] is not bt) or
                         (mid.args[1] is bt and mid.args[0] is not bt))
                ):
                    pass
                elif (k := _extract_index(mid, bt)) is not None:
                    extracts.setdefault(k, []).append(j)
                else:
                    return False

            if mid.state is not None:
                if _state_has_ctor_inst(mid.state, bt):
                    return False
                if any(v is bt for v in mid.state.values()):
                    if isinstance(mid, LoadTupleItem) and mid.args[0] is bt:
                        # Replaced with non-leaving Dup/move below (its state disappears).
                        continue
                    if isinstance(mid, Item) and mid.args[0] is bt:
                        continue
                    if isinstance(mid, Length) and mid.args[0] is bt:
                        continue
                    last_leaving_idx = j
                elif any(bt.owned):
                    # Conservatively require any leaving op in the span to carry `bt` in its state.
                    return False

        # Determine which stolen elements can be moved directly into a single extraction with zero Dup/Close.
        elem_counts: dict[Value, int] = {}
        for a in bt.args:
            elem_counts[a] = elem_counts.get(a, 0) + 1

        movable: set[int] = set()
        for k, (a, own) in enumerate(zip(bt.args, bt.owned)):
            if not own or elem_counts[a] != 1:
                continue
            js = extracts.get(k)
            if not js or len(js) != 1 or js[0] <= last_leaving_idx:
                continue
            # Ensure `a` is not independently referenced anywhere else in `(i_def, i_kill)`.
            if any(v is a for m in range(i_def + 1, i_kill) for v in b.ops[m].operands()):
                continue
            movable.add(k)

        vt = ta.cast(Op, graph.add(VirtualTuple(args=list(bt.args))))
        stolen = [a for a, own in zip(bt.args, bt.owned) if own]
        unmoved_stolen = [a for k, (a, own) in enumerate(zip(bt.args, bt.owned)) if own and k not in movable]

        repl: dict[Value, Value] = {}
        new_span: list[Op] = [vt]
        for j in range(i_def + 1, i_kill):
            if j in deleted_indices:
                continue
            mid = b.ops[j]
            if isinstance(mid, Length) and mid.args[0] is bt:
                ci = ta.cast(Op, graph.add(ConstInt(value=n)))
                new_span.append(ci)
                repl[mid] = ci
                continue
            if isinstance(mid, Truth) and mid.args[0] is bt:
                cb = ta.cast(Op, graph.add(ConstBool(value=bool(n))))
                new_span.append(cb)
                repl[mid] = cb
                continue
            if isinstance(mid, IsNone) and mid.args[0] is bt:
                cb = ta.cast(Op, graph.add(ConstBool(value=False)))
                new_span.append(cb)
                repl[mid] = cb
                continue
            if isinstance(mid, TupleEqual) and n == 2 and (mid.args[0] is bt or mid.args[1] is bt):
                other = mid.args[1] if mid.args[0] is bt else mid.args[0]
                tstate = (
                    _replace_virtual_tuple_state(mid.state, bt, vt, stolen)
                    if mid.state is not None else None
                )
                t2 = ta.cast(Op, graph.add(Tuple2Eq(
                    args=[bt.args[0], bt.args[1], other],
                    negate=mid.negate,
                    state=tstate,
                )))
                new_span.append(t2)
                repl[mid] = t2
                continue
            if (k := _extract_index(mid, bt)) is not None:
                if k in movable:
                    repl[mid] = bt.args[k]
                else:
                    elem = bt.args[k]
                    dup = ta.cast(Op, graph.add(Dup(args=[elem], type=elem.type)))
                    new_span.append(dup)
                    repl[mid] = dup
                continue
            if mid.state is not None and any(v is bt for v in mid.state.values()):
                mid.state = _replace_virtual_tuple_state(mid.state, bt, vt, stolen)
            new_span.append(mid)

        kill = b.ops[i_kill]
        if unmoved_stolen:
            if isinstance(kill, Close):
                for a in unmoved_stolen:
                    new_span.append(ta.cast(Op, graph.add(Close(args=[a]))))
            elif isinstance(kill, Release):
                for m in range(len(unmoved_stolen)):
                    new_span.append(ta.cast(Op, graph.add(
                        Release(args=unmoved_stolen[m:], at=kill.at, state=kill.state),
                    )))

        b.ops[i_def:i_kill + 1] = new_span
        if repl:
            graph.replace(repl)
        return True

    @staticmethod
    def _virtualize_phi_tuples(graph: Graph, order: list[Block]) -> bool:
        """
        Scalar-replace `BuildTuple` flowing across an inlined-call join phi `phi(BuildTuple(...), Resumed)` whose
        join block immediately unpacks and closes the tuple (`GuardType tuple`, `GuardTupleLen k`, `TupleItem`,
        `Close`/`Release`): sinks the unpack onto the cold `resumed` arm and passes tuple elements through Phis on
        the hot `spliced` arm with zero tuple allocation.
        """

        use_blocks = _build_use_blocks(order)
        changed = False
        for b in order:
            if len(b.preds) != 2 or not b.phis:
                continue
            if not all(isinstance(p.term, Jump) and p.term.target is b for p in b.preds):
                continue
            for phi in list(b.phis):
                if EscapeAnalysis._try_virtualize_phi_tuple(graph, b, phi, use_blocks):
                    changed = True
        return changed

    @staticmethod
    def _try_virtualize_phi_tuple(
            graph: Graph,
            b: Block,
            phi: Phi,
            use_blocks: dict[Value, set[Block]],
    ) -> bool:
        if use_blocks.get(phi) != {b} or any(v is phi for p in b.phis for v in p.incoming):
            return False
        if b.term is not None and any(v is phi for v in b.term.operands()):
            return False

        # Identify which predecessor supplies a `BuildTuple` used solely in its own block + `phi`.
        hot_idx = -1
        for idx, (pred, inc) in enumerate(zip(b.preds, phi.incoming)):
            ub = use_blocks.get(inc)
            if isinstance(inc, BuildTuple) and inc in pred.ops and ub is not None and b in ub and ub <= {pred, b}:
                hot_idx = idx
                break
        if hot_idx < 0:
            return False
        cold_idx = 1 - hot_idx
        p_hot, p_cold = b.preds[hot_idx], b.preds[cold_idx]
        bt = ta.cast(BuildTuple, phi.incoming[hot_idx])
        v_other = phi.incoming[cold_idx]
        if v_other is bt or v_other is phi:
            return False

        n = len(bt.args)
        i_bt = p_hot.ops.index(bt)
        if any(v is bt for hp in p_hot.phis for v in hp.incoming):
            return False
        if p_hot.term is not None and any(v is bt for v in p_hot.term.operands()):
            return False

        # Validate ops in `p_hot` between `bt` and `jump b`: only non-observed Releases (e.g. closing the callee
        # function ref) or pure non-clobbering ops that do not touch `bt` in args or kill `bt`'s elements.
        arg_kinds = [
            'ssa' if own else classify_src(p_hot, i_bt, a)
            for a, own in zip(bt.args, bt.owned)
        ]
        hot_releases_with_bt: list[Release] = []
        for mid in p_hot.ops[i_bt + 1:]:
            if any(a is bt for a in mid.args):
                return False
            if isinstance(mid, Release) and not mid.observed:
                if any(k not in ('ssa', 'const') for k in arg_kinds):
                    return False
                for a, kind in zip(bt.args, arg_kinds):
                    if op_kills_src(mid, a, kind):
                        return False
                if mid.state is not None and any(v is bt for v in mid.state.values()):
                    if mid.state.callee is not None or any(v is bt for v in mid.state.drops):
                        return False
                    hot_releases_with_bt.append(mid)
            elif is_non_clobbering(mid):
                if mid.state is not None and any(v is bt for v in mid.state.values()):
                    return False
                for a, kind in zip(bt.args, arg_kinds):
                    if op_kills_src(mid, a, kind):
                        return False
            else:
                return False

        # Validate prefix of `b.ops` up to `i_kill`: `phi` is only guarded as exact tuple of length `n`, unpacked
        # via `TupleItem`, and closed via a single `Close(phi)` / non-observed `Release(phi)`.
        i_kill = -1
        for j, op in enumerate(b.ops):
            if any(v is phi for v in op.operands()):
                i_kill = j
        if i_kill < 0 or not _is_single_kill(b.ops[i_kill], phi):
            return False

        gt_op: GuardType | None = None
        gtl_op: GuardTupleLen | None = None
        ti_ops: list[TupleItem] = []
        sink_indices: set[int] = set()
        for j in range(i_kill):
            op = b.ops[j]
            if not is_non_clobbering(op):
                return False
            if not any(v is phi for v in op.operands()):
                continue
            if isinstance(op, GuardType) and op.cls is tuple and op.args[0] is phi and gt_op is None:
                gt_op = op
                sink_indices.add(j)
            elif isinstance(op, GuardTupleLen) and op.size == n and op.args[0] is phi and gtl_op is None:
                gtl_op = op
                sink_indices.add(j)
            elif isinstance(op, TupleItem) and op.args[0] is phi and 0 <= op.index < n:
                ti_ops.append(op)
                sink_indices.add(j)
            else:
                return False
        if gt_op is None or gtl_op is None or len({ti.index for ti in ti_ops}) != n:
            return False
        # Require `gt_op` and `gtl_op` states to only reference values defined in `p_cold` (dominated) or `phi`.
        # The standard post-call unpack state has `stack = [StackEntry(phi, owned=True)]` (plus any earlier slots
        # dominating `b`, hence dominating `p_cold`). Verify nothing defined inside `b` is in their states!
        b_defs = set(b.phis) | set(b.ops)
        gt_state, gtl_state = gt_op.state, gtl_op.state
        if gt_state is None or gtl_state is None:
            return False
        for st_check in (gt_state, gtl_state):
            if any(v in b_defs and v is not phi for v in st_check.values()):
                return False
        kill_op = b.ops[i_kill]
        if isinstance(kill_op, Release) and kill_op.state is not None:
            if any(v in b_defs and v is not phi for v in kill_op.state.values()):
                return False

        # Compute movable elements on `p_hot`.
        elem_counts: dict[Value, int] = {}
        for a in bt.args:
            elem_counts[a] = elem_counts.get(a, 0) + 1
        ti_by_index: dict[int, list[TupleItem]] = {}
        for ti in ti_ops:
            ti_by_index.setdefault(ti.index, []).append(ti)

        movable: set[int] = set()
        for k, (a, own) in enumerate(zip(bt.args, bt.owned)):
            if own and elem_counts[a] == 1 and len(ti_by_index.get(k, ())) == 1:
                if not any(v is a for m in p_hot.ops[i_bt + 1:] for v in m.operands()):
                    movable.add(k)

        # 1. Rewrite `p_hot`: delete or virtualize `bt`, materialize `h_vals` for each `TupleItem`, close unmoved.
        stolen = [a for a, own in zip(bt.args, bt.owned) if own]
        if any(own and k not in movable for k, own in enumerate(bt.owned)):
            return False
        if hot_releases_with_bt:
            vt = ta.cast(Op, graph.add(VirtualTuple(args=list(bt.args))))
            p_hot.ops[i_bt] = vt
            for rel in hot_releases_with_bt:
                if rel.state is not None:
                    rel.state = rel.state.replaced({bt: vt})
                if stolen:
                    rel.args = [*rel.args, *stolen]
        else:
            del p_hot.ops[i_bt]

        hot_vals: dict[TupleItem, Value] = {}
        for ti in ti_ops:
            k = ti.index
            a = bt.args[k]
            if k in movable:
                hot_vals[ti] = a
            else:
                dup = ta.cast(Op, graph.add(Dup(args=[a], type=a.type)))
                p_hot.ops.append(dup)
                hot_vals[ti] = dup

        # 2. Sink unpack onto `p_cold` before `jump b`.
        cold_repl: dict[Value, Value] = {phi: v_other}
        p_cold.ops.append(ta.cast(Op, graph.add(GuardType(
            args=[v_other], cls=tuple, version=gt_op.version, state=gt_state.replaced(cold_repl),
        ))))
        p_cold.ops.append(ta.cast(Op, graph.add(GuardTupleLen(
            args=[v_other], size=n, state=gtl_state.replaced(cold_repl),
        ))))
        cold_vals: dict[TupleItem, Value] = {}
        for ti in ti_ops:
            cti = ta.cast(Op, graph.add(TupleItem(args=[v_other], index=ti.index, type=ti.type)))
            p_cold.ops.append(cti)
            cold_vals[ti] = cti
        if isinstance(kill_op, Close):
            p_cold.ops.append(ta.cast(Op, graph.add(Close(args=[v_other]))))
        elif isinstance(kill_op, Release):
            p_cold.ops.append(ta.cast(Op, graph.add(Release(
                args=[v_other],
                at=kill_op.at,
                state=kill_op.state.replaced(cold_repl) if kill_op.state is not None else None,
            ))))

        # 3. Replace `phi` + sunk ops in `b` with per-element Phis.
        b.phis.remove(phi)
        repl: dict[Value, Value] = {}
        for ti in ti_ops:
            hv = hot_vals[ti]
            cv = cold_vals[ti]
            inc_pair = [hv, cv] if hot_idx == 0 else [cv, hv]
            new_phi = ta.cast(Phi, graph.add(Phi(incoming=inc_pair, rep=Rep.REF, type=ti.type or hv.type)))
            b.phis.append(new_phi)
            repl[ti] = new_phi

        sink_indices.add(i_kill)
        b.ops = [op for j, op in enumerate(b.ops) if j not in sink_indices]
        graph.replace(repl)
        use_blocks.pop(phi, None)
        use_blocks.pop(bt, None)
        return True

    @staticmethod
    def _virtualize_seq_iters(graph: Graph, order: list[Block]) -> bool:
        cands: list[tuple[Block, GetIter]] = [
            (b, op)
            for b in order
            for op in b.ops
            if isinstance(op, GetIter) and op.kind in (tuple, list)
        ]
        if not cands:
            return False

        changed = False
        for def_block, gi in cands:
            if EscapeAnalysis._try_virtualize_seq_iter(graph, order, def_block, gi):
                changed = True
        return changed

    @staticmethod
    def _try_virtualize_seq_iter(graph: Graph, order: list[Block], def_block: Block, gi: GetIter) -> bool:
        try:
            i_def = def_block.ops.index(gi)
        except ValueError:
            return False

        seq = gi.args[0]
        seq_immortal = isinstance(seq, Const) and _is_immortal(seq.obj)

        # Check if an immediately-following single-arg non-observed Close(seq)/Release(seq) lets us steal `seq`.
        steal_next: Op | None = None
        if i_def + 1 < len(def_block.ops):
            nxt = def_block.ops[i_def + 1]
            if _is_single_kill(nxt, seq):
                steal_next = nxt

        # Validate every single use of `gi` across the entire reachable graph.
        has_for_iter = False
        arg_kill_ops: list[Op] = []
        state_holders: list[Op | ForIter | Leave | Raise] = []

        for b in order:
            for phi in b.phis:
                if any(v is gi for v in phi.incoming):
                    return False

            for op in b.ops:
                if op is steal_next:
                    # Will be deleted when we steal `seq`; skip its `state.stack` check.
                    continue
                if any(a is gi for a in op.args):
                    if isinstance(op, Release) and not op.observed:
                        if op.state is not None and any(v is gi for v in op.state.values()):
                            return False
                        arg_kill_ops.append(op)
                    elif isinstance(op, Close) and seq_immortal:
                        arg_kill_ops.append(op)
                    else:
                        return False

                st = op.state
                if st is not None and any(v is gi for v in st.values()):
                    if any(v is gi for v in st.drops):
                        return False
                    if any(v is gi for _, v in st.pending) or any(v is gi for _, v in st.live):
                        return False
                    if st.callee is not None and any(v is gi for v in st.callee.values()):
                        return False
                    depths = [d for d, e in enumerate(st.stack) if e.value is gi]
                    if len(depths) != 1:
                        return False
                    d = depths[0]
                    ent = st.stack[d]
                    if not ent.owned or ent.local is not None or ent.dup:
                        return False
                    if st.callee is not None:
                        base = len(st.stack) - st.callee.chain()[0].window
                        if d >= base or _has_deeper_handler(d, [st.instr]):
                            return False
                    else:
                        if isinstance(op, Generic):
                            pops = op.instr.opinfo.pops(op.instr.oparg)
                            if d >= len(st.stack) - pops:
                                return False
                            if (
                                    op.instr.opinfo.name in _DEEP_STACK_GENERICS and
                                    d >= len(st.stack) - op.instr.oparg - 2
                            ):
                                return False
                        if isinstance(op, (LoadField, DeleteField, DictItem)) and op.landing is not None:
                            if op.landing.level > d:
                                return False
                        if _has_deeper_handler(d, _op_instrs(op)):
                            return False
                    state_holders.append(op)

            term = b.term
            if term is None:
                continue
            if not any(v is gi for v in term.operands()):
                continue
            if isinstance(term, (Return, Yield, Send)):
                return False
            if isinstance(term, (ForIter, Leave, Raise)):
                st = term.state
                if any(v is gi for v in st.drops):
                    return False
                if any(v is gi for _, v in st.pending) or any(v is gi for _, v in st.live):
                    return False
                if st.callee is not None and any(v is gi for v in st.callee.values()):
                    return False
                depths = [d for d, e in enumerate(st.stack) if e.value is gi]
                if len(depths) != 1:
                    return False
                d = depths[0]
                ent = st.stack[d]
                if not ent.owned or ent.local is not None or ent.dup:
                    return False
                if st.callee is not None:
                    base = len(st.stack) - st.callee.chain()[0].window
                    if d >= base or _has_deeper_handler(d, [st.instr]):
                        return False
                else:
                    instrs = [st.instr]
                    if isinstance(term, (ForIter, Raise)):
                        instrs.append(term.instr)
                    if _has_deeper_handler(d, instrs):
                        return False
                    if isinstance(term, ForIter) and d == len(st.stack) - 1:
                        has_for_iter = True
                state_holders.append(term)
            else:
                return False

        if not has_for_iter:
            return False

        # Commit rewrite:
        # 1. Obtain owned `seq_own` (stealing from `steal_next` if present, else emitting `Dup(seq)`).
        if steal_next is not None:
            seq_own = seq
            del def_block.ops[i_def + 1]
            vsi = ta.cast(Op, graph.add(VirtualSeqIter(kind=gi.kind, args=[seq_own])))
            def_block.ops[i_def] = vsi
        else:
            seq_own = ta.cast(Op, graph.add(Dup(args=[seq], type=gi.kind)))
            vsi = ta.cast(Op, graph.add(VirtualSeqIter(kind=gi.kind, args=[seq_own])))
            def_block.ops[i_def:i_def + 1] = [seq_own, vsi]

        # 2. Rewrite `Release(gi, ...)` / `Close(gi)` args -> `seq_own`.
        for kop in arg_kill_ops:
            kop.args = [seq_own if a is gi else a for a in kop.args]

        # 3. Rewrite `FrameState.stack` occurrences of `gi` -> `vsi`.
        repl_state: dict[Value, Value] = {gi: vsi}
        for holder in state_holders:
            if holder.state is not None:
                holder.state = holder.state.replaced(repl_state)

        return True

    @staticmethod
    def _virtualize_enum_iters(graph: Graph, order: list[Block]) -> bool:
        """
        Scalar-replace non-escaping top-level `for i, c in enumerate(seq):` (exact `list` or `tuple`, including
        polymorphic `list | tuple` via `GuardListOrTuple`) with `VirtualEnumIter` + `EnumIdx`, eliminating
        `PyEnumerateObject`, sequence iterator allocation, and per-iteration `(i, c)` 2-tuple allocation.
        """

        cands: list[tuple[Block, Call]] = [
            (b, op)
            for b in order
            for op in b.ops
            if (
                type(op) is Call and not op.kw and op.instr.oparg == 1 and len(op.args) == 3 and
                isinstance(op.args[0], Const) and op.args[0].obj is enumerate and
                isinstance(op.args[1], Null) and op.state is not None and op.state.callee is None
            )
        ]
        if not cands:
            return False

        changed = False
        for def_block, call_op in cands:
            if EscapeAnalysis._try_virtualize_enum_iter(graph, order, def_block, call_op):
                changed = True
        return changed

    @staticmethod
    def _try_virtualize_enum_iter(graph: Graph, order: list[Block], def_block: Block, call_op: Call) -> bool:
        try:
            i_def = def_block.ops.index(call_op)
        except ValueError:
            return False

        st_call = call_op.state
        if st_call is None or len(st_call.stack) < 3:
            return False
        fn_ent, null_ent, seq_ent = st_call.stack[-3], st_call.stack[-2], st_call.stack[-1]
        seq = call_op.args[2]
        if (
                fn_ent.owned or null_ent.owned or seq_ent.value is not seq or
                seq_ent.local is not None or seq_ent.dup or
                isinstance(seq, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod))
        ):
            return False
        if seq.rep is not Rep.REF:
            return False

        # Skip optional immediately-following CheckBreaker, GuardNoFrameObject, and GuardType(enumerate, call_op).
        skip_ops: set[Op] = set()
        k = i_def + 1
        if k < len(def_block.ops) and isinstance(def_block.ops[k], CheckBreaker):
            skip_ops.add(def_block.ops[k])
            k += 1
        if k < len(def_block.ops) and isinstance(def_block.ops[k], GuardNoFrameObject):
            skip_ops.add(def_block.ops[k])
            k += 1
        if k < len(def_block.ops):
            maybe_gt = def_block.ops[k]
            if isinstance(maybe_gt, GuardType) and maybe_gt.cls is enumerate and maybe_gt.args[0] is call_op:
                skip_ops.add(maybe_gt)

        seq_immortal = isinstance(seq, Const) and _is_immortal(seq.obj)
        for_iters: list[ForIter] = []
        arg_kill_ops: list[Op] = []
        state_holders: list[Op | ForIter | Leave | Raise] = []

        for b in order:
            for phi in b.phis:
                if any(v is call_op for v in phi.incoming):
                    return False

            for op in b.ops:
                if op is call_op or op in skip_ops:
                    continue
                if any(a is call_op for a in op.args):
                    if isinstance(op, Release) and not op.observed:
                        if op.state is not None and any(v is call_op for v in op.state.values()):
                            return False
                        arg_kill_ops.append(op)
                    elif isinstance(op, Close) and seq_immortal:
                        arg_kill_ops.append(op)
                    else:
                        return False

                st = op.state
                if st is not None and any(v is call_op for v in st.values()):
                    if any(v is call_op for v in st.drops):
                        return False
                    if any(v is call_op for _, v in st.pending) or any(v is call_op for _, v in st.live):
                        return False
                    if st.callee is not None and any(v is call_op for v in st.callee.values()):
                        return False
                    depths = [d for d, e in enumerate(st.stack) if e.value is call_op]
                    if len(depths) != 1:
                        return False
                    d = depths[0]
                    ent = st.stack[d]
                    if not ent.owned or ent.local is not None or ent.dup:
                        return False
                    if st.callee is not None:
                        base = len(st.stack) - st.callee.chain()[0].window
                        if d >= base or _has_deeper_handler(d, [st.instr]):
                            return False
                    else:
                        if isinstance(op, Generic):
                            pops = op.instr.opinfo.pops(op.instr.oparg)
                            if d >= len(st.stack) - pops:
                                return False
                            if (
                                    op.instr.opinfo.name in _DEEP_STACK_GENERICS and
                                    d >= len(st.stack) - op.instr.oparg - 2
                            ):
                                return False
                        if isinstance(op, (LoadField, DeleteField, DictItem)) and op.landing is not None:
                            if op.landing.level > d:
                                return False
                        if _has_deeper_handler(d, _op_instrs(op)):
                            return False
                    state_holders.append(op)

            term = b.term
            if term is None or not any(v is call_op for v in term.operands()):
                continue
            if isinstance(term, (Return, Yield, Send)):
                return False
            if isinstance(term, (ForIter, Leave, Raise)):
                st = term.state
                if any(v is call_op for v in st.drops):
                    return False
                if any(v is call_op for _, v in st.pending) or any(v is call_op for _, v in st.live):
                    return False
                if st.callee is not None and any(v is call_op for v in st.callee.values()):
                    return False
                depths = [d for d, e in enumerate(st.stack) if e.value is call_op]
                if len(depths) != 1:
                    return False
                d = depths[0]
                ent = st.stack[d]
                if not ent.owned or ent.local is not None or ent.dup:
                    return False
                if st.callee is not None:
                    base = len(st.stack) - st.callee.chain()[0].window
                    if d >= base or _has_deeper_handler(d, [st.instr]):
                        return False
                else:
                    instrs = [st.instr]
                    if isinstance(term, (ForIter, Raise)):
                        instrs.append(term.instr)
                    if _has_deeper_handler(d, instrs):
                        return False
                    if isinstance(term, ForIter) and d == len(st.stack) - 1:
                        for_iters.append(term)
                state_holders.append(term)
            else:
                return False

        if not for_iters:
            return False

        # Validate every `ForIter` body unpacks the yielded `(i, c)` 2-tuple immediately via `UNPACK_SEQUENCE 2`
        # and drops the pair cleanly (`LoadStack -> GuardType tuple -> GuardTupleLen 2 -> TupleItem [0|1] -> Close`).
        use_blocks = _build_use_blocks(order)
        body_plans: list[tuple[Block, LoadStack, set[Op], TupleItem, TupleItem]] = []
        for fi in for_iters:
            body = fi.body
            if len(body.preds) != 1 or body.phis or not body.ops:
                return False
            pair_op = body.ops[0]
            if not isinstance(pair_op, LoadStack) or pair_op.depth != len(fi.state.stack):
                return False
            if use_blocks.get(pair_op) != {body}:
                return False
            if body.term is not None and any(v is pair_op for v in body.term.operands()):
                return False

            i_close = -1
            for j in range(1, len(body.ops)):
                if any(v is pair_op for v in body.ops[j].operands()):
                    i_close = j
            if i_close < 0 or not _is_single_kill(body.ops[i_close], pair_op):
                return False

            gt_op: GuardType | None = None
            gtl_op: GuardTupleLen | None = None
            ti0: TupleItem | None = None
            ti1: TupleItem | None = None
            to_del: set[Op] = {body.ops[i_close]}
            for j in range(1, i_close):
                mid = body.ops[j]
                if not is_non_clobbering(mid):
                    return False
                if any(a is pair_op for a in mid.args):
                    if isinstance(mid, GuardType) and mid.cls is tuple and mid.args[0] is pair_op and gt_op is None:
                        gt_op = mid
                        to_del.add(mid)
                        continue
                    if isinstance(mid, GuardTupleLen) and mid.size == 2 and mid.args[0] is pair_op and gtl_op is None:
                        gtl_op = mid
                        to_del.add(mid)
                        continue
                    if isinstance(mid, TupleItem) and mid.args[0] is pair_op and mid.index == 0 and ti0 is None:
                        ti0 = mid
                        to_del.add(mid)
                        continue
                    if isinstance(mid, TupleItem) and mid.args[0] is pair_op and mid.index == 1 and ti1 is None:
                        ti1 = mid
                        to_del.add(mid)
                        continue
                    return False
                if mid.state is not None and any(v is pair_op for v in mid.state.values()):
                    return False

            if ti0 is None or ti1 is None:
                return False
            body_plans.append((body, pair_op, to_del, ti0, ti1))

        # Commit rewrite:
        cls = seq.type if seq.type in (list, tuple) else None
        insert_ops: list[Op] = []
        if cls is None:
            insert_ops.append(ta.cast(Op, graph.add(GuardListOrTuple(args=[seq], state=st_call))))
        if seq_ent.owned:
            seq_own: Value = seq
        else:
            dup_op = ta.cast(Op, graph.add(Dup(args=[seq], type=cls)))
            seq_own = dup_op
            insert_ops.append(dup_op)
        vei = ta.cast(Op, graph.add(VirtualEnumIter(kind=cls, args=[seq_own])))
        insert_ops.append(vei)

        end_del = i_def + 1 + len(skip_ops)
        def_block.ops[i_def:end_del] = insert_ops

        for kop in arg_kill_ops:
            kop.args = [seq_own if a is call_op else a for a in kop.args]

        repl_state: dict[Value, Value] = {call_op: vei}
        for holder in state_holders:
            if holder.state is not None:
                holder.state = holder.state.replaced(repl_state)

        repl_items: dict[Value, Value] = {}
        for body, pair_op, to_del, ti0, ti1 in body_plans:
            pair_op.type = None
            eidx = ta.cast(Op, graph.add(EnumIdx()))
            ebox = ta.cast(Op, graph.add(BoxInt(args=[eidx])))
            new_body_ops: list[Op] = [pair_op, eidx, ebox]
            for op in body.ops[1:]:
                if op not in to_del:
                    new_body_ops.append(op)
            body.ops = new_body_ops
            repl_items[ti0] = ebox
            repl_items[ti1] = pair_op
        graph.replace(repl_items)
        return True

    @staticmethod
    def _virtualize_range_iters(graph: Graph, order: list[Block]) -> bool:
        """
        Scalar-replace non-escaping top-level `for i in range(a[, b[, c]]):` with `VirtualRangeIter` + `RangeIdx`,
        eliminating `PyRangeObject`, `PyRangeIterObject`, `CheckBreaker`, `GuardType(range)`, `GetIter`, and
        per-iteration `_unique` / unboxing overhead.
        """

        cands: list[tuple[Block, Call]] = [
            (b, op)
            for b in order
            for op in b.ops
            if (
                type(op) is Call and not op.kw and op.instr.oparg in (1, 2, 3) and
                len(op.args) == op.instr.oparg + 2 and
                isinstance(op.args[0], Const) and op.args[0].obj is range and
                isinstance(op.args[1], Null) and op.state is not None and op.state.callee is None
            )
        ]
        if not cands:
            return False

        changed = False
        for def_block, call_op in cands:
            if EscapeAnalysis._try_virtualize_range_iter(graph, order, def_block, call_op):
                changed = True
        return changed

    @staticmethod
    def _try_virtualize_range_iter(graph: Graph, order: list[Block], def_block: Block, call_op: Call) -> bool:
        try:
            i_def = def_block.ops.index(call_op)
        except ValueError:
            return False

        nargs = call_op.instr.oparg
        st_call = call_op.state
        if st_call is None or len(st_call.stack) < nargs + 2:
            return False
        fn_ent = st_call.stack[-(nargs + 2)]
        null_ent = st_call.stack[-(nargs + 1)]
        arg_ents = st_call.stack[-nargs:]
        if fn_ent.owned or null_ent.owned:
            return False
        for ent, arg_v in zip(arg_ents, call_op.args[2:]):
            if (
                    ent.value is not arg_v or ent.local is not None or ent.dup or
                    arg_v.rep is not Rep.REF or
                    isinstance(arg_v, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod))
            ):
                return False

        # Match `Call(range, ...) -> [CheckBreaker] -> [GuardNoFrameObject] -> [GuardType(range)] -> GetIter(range)
        # -> Close/Release(call_op)` consecutively inside `def_block`.
        k = i_def + 1
        if k < len(def_block.ops) and isinstance(def_block.ops[k], CheckBreaker):
            k += 1
        if k < len(def_block.ops) and isinstance(def_block.ops[k], GuardNoFrameObject):
            k += 1
        if k < len(def_block.ops):
            maybe_gt = def_block.ops[k]
            if isinstance(maybe_gt, GuardType) and maybe_gt.cls is range and maybe_gt.args[0] is call_op:
                k += 1
        if k >= len(def_block.ops):
            return False
        gi = def_block.ops[k]
        if not (isinstance(gi, GetIter) and gi.kind is range and gi.args[0] is call_op):
            return False
        k += 1
        if k >= len(def_block.ops) or not _is_single_kill(def_block.ops[k], call_op):
            return False
        end_del = k + 1
        replaced_ops = set(def_block.ops[i_def:end_del])

        # Verify `call_op` (the range object) has ZERO uses outside `replaced_ops`, and validate every use of `gi`.
        for_iters: list[ForIter] = []
        kill_locs: list[tuple[Block, Op]] = []
        state_holders: list[Op | ForIter | Leave | Raise] = []

        for b in order:
            for phi in b.phis:
                if any(v is call_op or v is gi for v in phi.incoming):
                    return False

            for op in b.ops:
                if op in replaced_ops:
                    continue
                if any(v is call_op for v in op.operands()):
                    return False
                if any(a is gi for a in op.args):
                    if _is_single_kill(op, gi):
                        kill_locs.append((b, op))
                        continue
                    return False

                st = op.state
                if st is not None and any(v is gi for v in st.values()):
                    if any(v is gi for v in st.drops):
                        return False
                    if any(v is gi for _, v in st.pending) or any(v is gi for _, v in st.live):
                        return False
                    if st.callee is not None and any(v is gi for v in st.callee.values()):
                        return False
                    depths = [d for d, e in enumerate(st.stack) if e.value is gi]
                    if len(depths) != 1:
                        return False
                    d = depths[0]
                    ent = st.stack[d]
                    if not ent.owned or ent.local is not None or ent.dup:
                        return False
                    if st.callee is not None:
                        base = len(st.stack) - st.callee.chain()[0].window
                        if d >= base or _has_deeper_handler(d, [st.instr]):
                            return False
                    else:
                        if isinstance(op, Generic):
                            pops = op.instr.opinfo.pops(op.instr.oparg)
                            if d >= len(st.stack) - pops:
                                return False
                            if (
                                    op.instr.opinfo.name in _DEEP_STACK_GENERICS and
                                    d >= len(st.stack) - op.instr.oparg - 2
                            ):
                                return False
                        if isinstance(op, (LoadField, DeleteField, DictItem)) and op.landing is not None:
                            if op.landing.level > d:
                                return False
                        if _has_deeper_handler(d, _op_instrs(op)):
                            return False
                    state_holders.append(op)

            term = b.term
            if term is None:
                continue
            if any(v is call_op for v in term.operands()):
                return False
            if not any(v is gi for v in term.operands()):
                continue
            if isinstance(term, (Return, Yield, Send)):
                return False
            if isinstance(term, (ForIter, Leave, Raise)):
                st = term.state
                if any(v is gi for v in st.drops):
                    return False
                if any(v is gi for _, v in st.pending) or any(v is gi for _, v in st.live):
                    return False
                if st.callee is not None and any(v is gi for v in st.callee.values()):
                    return False
                depths = [d for d, e in enumerate(st.stack) if e.value is gi]
                if len(depths) != 1:
                    return False
                d = depths[0]
                ent = st.stack[d]
                if not ent.owned or ent.local is not None or ent.dup:
                    return False
                if st.callee is not None:
                    base = len(st.stack) - st.callee.chain()[0].window
                    if d >= base or _has_deeper_handler(d, [st.instr]):
                        return False
                else:
                    instrs = [st.instr]
                    if isinstance(term, (ForIter, Raise)):
                        instrs.append(term.instr)
                    if _has_deeper_handler(d, instrs):
                        return False
                    if isinstance(term, ForIter) and d == len(st.stack) - 1:
                        for_iters.append(term)
                state_holders.append(term)
            else:
                return False

        if not for_iters:
            return False

        # Validate every `ForIter` body begins with `LoadStack(depth)` for the yielded int.
        body_loads: list[tuple[Block, LoadStack]] = []
        for fi in for_iters:
            body = fi.body
            if len(body.preds) != 1 or body.phis or not body.ops:
                return False
            item_op = body.ops[0]
            if not isinstance(item_op, LoadStack) or item_op.depth != len(fi.state.stack):
                return False
            body_loads.append((body, item_op))

        # Commit rewrite: unbox range args, emit `VirtualRangeIter(start, stop, step)`, close owned args.
        insert_ops: list[Op] = []

        def _unbox_arg(v: Value) -> Value:
            if isinstance(v, Const) and type(v.obj) is int and -_COMPACT_INT_LIMIT < v.obj < _COMPACT_INT_LIMIT:
                ci = ta.cast(Op, graph.add(ConstInt(value=v.obj)))
                insert_ops.append(ci)
                return ci
            u = ta.cast(Op, graph.add(UnboxInt(args=[v], state=st_call)))
            insert_ops.append(u)
            return u

        raw_args = call_op.args[2:]
        start_v: Value
        stop_v: Value
        step_v: Value
        if nargs == 1:
            c0 = ta.cast(Op, graph.add(ConstInt(value=0)))
            insert_ops.append(c0)
            start_v = c0
            stop_v = _unbox_arg(raw_args[0])
            c1 = ta.cast(Op, graph.add(ConstInt(value=1)))
            insert_ops.append(c1)
            step_v = c1
        elif nargs == 2:
            start_v = _unbox_arg(raw_args[0])
            stop_v = _unbox_arg(raw_args[1])
            c1 = ta.cast(Op, graph.add(ConstInt(value=1)))
            insert_ops.append(c1)
            step_v = c1
        else:
            start_v = _unbox_arg(raw_args[0])
            stop_v = _unbox_arg(raw_args[1])
            step_v = _unbox_arg(raw_args[2])

        const_nonzero_step = isinstance(step_v, ConstInt) and step_v.value != 0
        vri = ta.cast(Op, graph.add(VirtualRangeIter(
            args=[start_v, stop_v, step_v],
            state=None if const_nonzero_step else st_call,
        )))
        insert_ops.append(vri)
        for ent in arg_ents:
            if ent.owned and not (isinstance(ent.value, Const) and _is_immortal(ent.value.obj)):
                insert_ops.append(ta.cast(Op, graph.add(Close(args=[ent.value]))))

        def_block.ops[i_def:end_del] = insert_ops

        # Delete loop-exit `Close(gi)` / `Release(gi)` (VirtualRangeIter owns no heap object).
        kills_by_block: dict[Block, set[Op]] = {}
        for kb, kop in kill_locs:
            kills_by_block.setdefault(kb, set()).add(kop)
        for kb, kset in kills_by_block.items():
            kb.ops = [op for op in kb.ops if op not in kset]

        repl_state: dict[Value, Value] = {gi: vri}
        for holder in state_holders:
            if holder.state is not None:
                holder.state = holder.state.replaced(repl_state)

        repl_items: dict[Value, Value] = {}
        for body, item_op in body_loads:
            ridx = ta.cast(Op, graph.add(RangeIdx()))
            rbox = ta.cast(Op, graph.add(BoxInt(args=[ridx])))
            body.ops[0:1] = [ridx, rbox]
            repl_items[item_op] = rbox
        graph.replace(repl_items)
        return True

    @staticmethod
    def _virtualize_reversed_iters(graph: Graph, order: list[Block]) -> bool:
        """
        Scalar-replace non-escaping top-level `for x in reversed(seq):` (exact `list` or `tuple`, including
        polymorphic `list | tuple` via `GuardListOrTuple`) with `VirtualSeqIter(reverse=True)`.
        """

        cands: list[tuple[Block, Call]] = [
            (b, op)
            for b in order
            for op in b.ops
            if (
                type(op) is Call and not op.kw and op.instr.oparg == 1 and len(op.args) == 3 and
                isinstance(op.args[0], Const) and op.args[0].obj is reversed and
                isinstance(op.args[1], Null) and op.state is not None and op.state.callee is None
            )
        ]
        if not cands:
            return False

        changed = False
        for def_block, call_op in cands:
            if EscapeAnalysis._try_virtualize_reversed_iter(graph, order, def_block, call_op):
                changed = True
        return changed

    @staticmethod
    def _try_virtualize_reversed_iter(graph: Graph, order: list[Block], def_block: Block, call_op: Call) -> bool:
        try:
            i_def = def_block.ops.index(call_op)
        except ValueError:
            return False

        st_call = call_op.state
        if st_call is None or len(st_call.stack) < 3:
            return False
        fn_ent, null_ent, seq_ent = st_call.stack[-3], st_call.stack[-2], st_call.stack[-1]
        seq = call_op.args[2]
        if (
                fn_ent.owned or null_ent.owned or seq_ent.value is not seq or
                seq_ent.local is not None or seq_ent.dup or
                seq.rep is not Rep.REF or
                isinstance(seq, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod))
        ):
            return False
        if seq.type is not None and seq.type not in (list, tuple):
            return False

        skip_ops: set[Op] = set()
        k = i_def + 1
        if k < len(def_block.ops) and isinstance(def_block.ops[k], CheckBreaker):
            skip_ops.add(def_block.ops[k])
            k += 1
        if k < len(def_block.ops) and isinstance(def_block.ops[k], GuardNoFrameObject):
            skip_ops.add(def_block.ops[k])
            k += 1
        iter_val: Value = call_op
        if k < len(def_block.ops):
            nxt = def_block.ops[k]
            if (
                    isinstance(nxt, GuardType) and
                    nxt.cls in (_LIST_REV_ITER_TYPE, reversed) and
                    nxt.args[0] is call_op
            ):
                skip_ops.add(nxt)
            elif (
                    isinstance(nxt, Leaf) and nxt.instr.opinfo.name == 'GET_ITER' and
                    len(nxt.args) == 1 and nxt.args[0] is call_op
            ):
                skip_ops.add(nxt)
                iter_val = nxt
        replaced_ops = skip_ops | {call_op}

        seq_immortal = isinstance(seq, Const) and _is_immortal(seq.obj)
        has_for_iter = False
        arg_kill_ops: list[Op] = []
        state_holders: list[Op | ForIter | Leave | Raise] = []

        for b in order:
            for phi in b.phis:
                if any(v is call_op or v is iter_val for v in phi.incoming):
                    return False

            for op in b.ops:
                if op in replaced_ops:
                    continue
                if iter_val is not call_op and any(v is call_op for v in op.operands()):
                    return False
                if any(a is iter_val for a in op.args):
                    if isinstance(op, Release) and not op.observed:
                        if op.state is not None and any(v is iter_val for v in op.state.values()):
                            return False
                        arg_kill_ops.append(op)
                    elif isinstance(op, Close) and seq_immortal:
                        arg_kill_ops.append(op)
                    else:
                        return False

                st = op.state
                if st is not None and any(v is iter_val for v in st.values()):
                    if any(v is iter_val for v in st.drops):
                        return False
                    if any(v is iter_val for _, v in st.pending) or any(v is iter_val for _, v in st.live):
                        return False
                    if st.callee is not None and any(v is iter_val for v in st.callee.values()):
                        return False
                    depths = [d for d, e in enumerate(st.stack) if e.value is iter_val]
                    if len(depths) != 1:
                        return False
                    d = depths[0]
                    ent = st.stack[d]
                    if not ent.owned or ent.local is not None or ent.dup:
                        return False
                    if st.callee is not None:
                        base = len(st.stack) - st.callee.chain()[0].window
                        if d >= base or _has_deeper_handler(d, [st.instr]):
                            return False
                    else:
                        if isinstance(op, Generic):
                            pops = op.instr.opinfo.pops(op.instr.oparg)
                            if d >= len(st.stack) - pops:
                                return False
                            if (
                                    op.instr.opinfo.name in _DEEP_STACK_GENERICS and
                                    d >= len(st.stack) - op.instr.oparg - 2
                            ):
                                return False
                        if isinstance(op, (LoadField, DeleteField, DictItem)) and op.landing is not None:
                            if op.landing.level > d:
                                return False
                        if _has_deeper_handler(d, _op_instrs(op)):
                            return False
                    state_holders.append(op)

            term = b.term
            if term is None:
                continue
            if iter_val is not call_op and any(v is call_op for v in term.operands()):
                return False
            if not any(v is iter_val for v in term.operands()):
                continue
            if isinstance(term, (Return, Yield, Send)):
                return False
            if isinstance(term, (ForIter, Leave, Raise)):
                st = term.state
                if any(v is iter_val for v in st.drops):
                    return False
                if any(v is iter_val for _, v in st.pending) or any(v is iter_val for _, v in st.live):
                    return False
                if st.callee is not None and any(v is iter_val for v in st.callee.values()):
                    return False
                depths = [d for d, e in enumerate(st.stack) if e.value is iter_val]
                if len(depths) != 1:
                    return False
                d = depths[0]
                ent = st.stack[d]
                if not ent.owned or ent.local is not None or ent.dup:
                    return False
                if st.callee is not None:
                    base = len(st.stack) - st.callee.chain()[0].window
                    if d >= base or _has_deeper_handler(d, [st.instr]):
                        return False
                else:
                    instrs = [st.instr]
                    if isinstance(term, (ForIter, Raise)):
                        instrs.append(term.instr)
                    if _has_deeper_handler(d, instrs):
                        return False
                    if isinstance(term, ForIter) and d == len(st.stack) - 1:
                        has_for_iter = True
                state_holders.append(term)
            else:
                return False

        if not has_for_iter:
            return False

        cls = seq.type if seq.type in (list, tuple) else None
        insert_ops: list[Op] = []
        if cls is None:
            insert_ops.append(ta.cast(Op, graph.add(GuardListOrTuple(args=[seq], state=st_call))))
        if seq_ent.owned:
            seq_own: Value = seq
        else:
            dup_op = ta.cast(Op, graph.add(Dup(args=[seq], type=cls)))
            seq_own = dup_op
            insert_ops.append(dup_op)
        vsi = ta.cast(Op, graph.add(VirtualSeqIter(kind=cls, reverse=True, args=[seq_own])))
        insert_ops.append(vsi)

        end_del = i_def + 1 + len(skip_ops)
        def_block.ops[i_def:end_del] = insert_ops

        for kop in arg_kill_ops:
            kop.args = [seq_own if a is iter_val else a for a in kop.args]

        repl_state: dict[Value, Value] = {iter_val: vsi}
        for holder in state_holders:
            if holder.state is not None:
                holder.state = holder.state.replaced(repl_state)
        return True

    @staticmethod
    def _virtualize_tuple_iters(graph: Graph, order: list[Block]) -> bool:
        """
        Scalar-replace `VirtualSeqIter(tuple, BuildTuple(a0..a_{k-1}))` (`1 <= k <= 4`, forward or reversed, e.g.
        `for r in (a0, a1):`) with `VirtualTupleIter(e0..e_{k-1})`, eliminating the temporary `PyTupleObject`
        allocation/deallocation while keeping elements in SSA registers.
        """

        cands: list[tuple[Block, VirtualSeqIter]] = [
            (b, op)
            for b in order
            for op in b.ops
            if (
                isinstance(op, VirtualSeqIter) and op.kind is tuple and
                isinstance(op.args[0], BuildTuple) and 1 <= len(op.args[0].args) <= 4
            )
        ]
        if not cands:
            return False

        changed = False
        for def_block, vsi in cands:
            if EscapeAnalysis._try_virtualize_tuple_iter(graph, order, def_block, vsi):
                changed = True
        return changed

    @staticmethod
    def _try_virtualize_tuple_iter(
            graph: Graph,
            order: list[Block],
            def_block: Block,
            vsi: VirtualSeqIter,
    ) -> bool:
        try:
            i_vsi = def_block.ops.index(vsi)
        except ValueError:
            return False
        bt = vsi.args[0]
        if not isinstance(bt, BuildTuple):
            return False
        try:
            i_bt = def_block.ops.index(bt)
        except ValueError:
            return False
        if i_bt >= i_vsi:
            return False

        # Validate ops between `bt` and `vsi`: non-clobbering, non-leaving, not touching `bt` or killing borrowed args.
        arg_kinds = [
            'ssa' if own else classify_src(def_block, i_bt, a)
            for a, own in zip(bt.args, bt.owned)
        ]
        for mid in def_block.ops[i_bt + 1:i_vsi]:
            if mid.LEAVES or mid.state is not None or not is_non_clobbering(mid):
                return False
            if any(v is bt for v in mid.operands()):
                return False
            for a, kind in zip(bt.args, arg_kinds):
                if op_kills_src(mid, a, kind):
                    return False

        # Verify `bt` has NO uses anywhere outside `vsi` and non-observed `Close`/`Release` kill ops,
        # and collect every `FrameState` holder referencing `vsi`.
        bt_kills: list[tuple[Block, Op]] = []
        vsi_holders: list[Op | ForIter | Leave | Raise] = []
        for b in order:
            for phi in b.phis:
                if any(v is bt or v is vsi for v in phi.incoming):
                    return False
            for op in b.ops:
                if op is bt or op is vsi:
                    continue
                if any(a is vsi for a in op.args):
                    return False
                if op.state is not None and any(v is bt for v in op.state.values()):
                    return False
                if any(a is bt for a in op.args):
                    if isinstance(op, Close) and op.args[0] is bt:
                        bt_kills.append((b, op))
                    elif isinstance(op, Release) and not op.observed:
                        bt_kills.append((b, op))
                    else:
                        return False
                if op.state is not None and any(v is vsi for v in op.state.values()):
                    vsi_holders.append(op)
            term = b.term
            if term is None:
                continue
            if any(v is bt for v in term.operands()):
                return False
            if any(v is vsi for v in term.operands()):
                if isinstance(term, (ForIter, Leave, Raise)):
                    vsi_holders.append(term)
                else:
                    return False

        # Commit rewrite: take owned refs for every tuple element (stealing owned, Duping borrowed).
        dups: list[Op] = []
        elems: list[Value] = []
        for a, own in zip(bt.args, bt.owned):
            if own:
                elems.append(a)
            else:
                dup = ta.cast(Op, graph.add(Dup(args=[a], type=a.type)))
                dups.append(dup)
                elems.append(dup)

        vti = ta.cast(Op, graph.add(VirtualTupleIter(reverse=vsi.reverse, args=elems)))
        # Replace `vsi` with `[...dups, vti]` and remove `bt` (i_vsi > i_bt).
        def_block.ops[i_vsi:i_vsi + 1] = [*dups, vti]
        del def_block.ops[i_bt]

        # Rewrite all `Close(bt)` / `Release(..., bt, ...)` to close every owned element.
        kills_by_block: dict[Block, set[Op]] = {}
        for kb, kop in bt_kills:
            kills_by_block.setdefault(kb, set()).add(kop)
        for kb, kset in kills_by_block.items():
            new_ops: list[Op] = []
            for op in kb.ops:
                if op not in kset:
                    new_ops.append(op)
                    continue
                if isinstance(op, Close):
                    for e in elems:
                        new_ops.append(ta.cast(Op, graph.add(Close(args=[e]))))
                elif isinstance(op, Release):
                    if op.args[0] is bt:
                        tail: list[Value] = []
                        for a in op.args[1:]:
                            if a is bt:
                                tail.extend(elems)
                            else:
                                tail.append(a)
                        for m in range(len(elems)):
                            new_ops.append(ta.cast(Op, graph.add(
                                Release(args=[*elems[m:], *tail], at=op.at, state=op.state),
                            )))
                    else:
                        new_args: list[Value] = []
                        for a in op.args:
                            if a is bt:
                                new_args.extend(elems)
                            else:
                                new_args.append(a)
                        op.args = new_args
                        new_ops.append(op)
            kb.ops = new_ops

        repl_state: dict[Value, Value] = {vsi: vti}
        for holder in vsi_holders:
            if holder.state is not None:
                holder.state = holder.state.replaced(repl_state)
        return True

    @staticmethod
    def _elide_empty_list_extend(order: list[Block]) -> bool:
        """Delete no-op `ListExtend(lst, BuildList 0)` when the empty list has no other uses."""

        use_blocks = _build_use_blocks(order)
        changed = False
        for b in order:
            if not b.ops:
                continue
            i = 0
            while i < len(b.ops):
                op = b.ops[i]
                if isinstance(op, BuildList) and not op.args and use_blocks.get(op) == {b}:
                    if EscapeAnalysis._try_elide_empty_list_extend(b, i, op):
                        changed = True
                        use_blocks.pop(op, None)
                        continue
                i += 1
        return changed

    @staticmethod
    def _try_elide_empty_list_extend(b: Block, i_bl: int, bl: BuildList) -> bool:
        if any(v is bl for phi in b.phis for v in phi.incoming):
            return False
        if b.term is not None and any(v is bl for v in b.term.operands()):
            return False

        uses = [j for j in range(i_bl + 1, len(b.ops)) if any(v is bl for v in b.ops[j].operands())]
        if len(uses) != 2:
            return False
        j_ext, j_kill = uses
        ext = b.ops[j_ext]
        kill = b.ops[j_kill]
        if not isinstance(ext, ListExtend) or ext.args[1] is not bl or ext.args[0] is bl:
            return False
        if not _is_single_kill(kill, bl):
            return False
        # Delete highest index first to preserve indices.
        del b.ops[j_kill]
        del b.ops[j_ext]
        del b.ops[i_bl]
        return True

    @staticmethod
    def _elide_tuple_rebuild(graph: Graph, order: list[Block]) -> bool:
        """
        Elide redundant unpack-and-rebuild of an exact tuple (`a, b = t; ...; return (a, b)`, e.g.
        `JSONDecoder.raw_decode`): when `BuildTuple(n, TupleItem(src, 0), ..., TupleItem(src, n-1))` is preceded
        in the same block by `GuardType(tuple, src)`, `GuardTupleLen(n, src)`, and a single `Close(src)` with only
        non-leaving / top-level `Release` ops between `Close(src)` and `BuildTuple`, drop `Close(src)` (registering
        `src` on any intervening `Release` leave-close list) and reuse `src` directly.
        """

        use_blocks = _build_use_blocks(order)
        changed = False
        for b in order:
            if len(b.ops) < 4:
                continue
            i = 0
            while i < len(b.ops):
                op = b.ops[i]
                if isinstance(op, BuildTuple) and len(op.args) >= 1:
                    if EscapeAnalysis._try_elide_tuple_rebuild(graph, b, i, op, use_blocks):
                        changed = True
                        continue
                i += 1
        return changed

    @staticmethod
    def _try_elide_tuple_rebuild(
            graph: Graph,
            b: Block,
            i_bt: int,
            bt: BuildTuple,
            use_blocks: dict[Value, set[Block]],
    ) -> bool:
        n = len(bt.args)
        src: Value | None = None
        for k, a in enumerate(bt.args):
            if not isinstance(a, TupleItem) or a.index != k:
                return False
            if src is None:
                src = a.args[0]
            elif a.args[0] is not src:
                return False
        if src is None or use_blocks.get(src) != {b}:
            return False
        if any(v is src for phi in b.phis for v in phi.incoming):
            return False
        if b.term is not None and any(v is src for v in b.term.operands()):
            return False

        # Verify GuardType(tuple, src), GuardTupleLen(n, src), and find the single Close(src) before `i_bt`.
        has_type = False
        has_len = False
        i_kill = -1
        for j in range(i_bt):
            prev = b.ops[j]
            if isinstance(prev, GuardType) and prev.cls is tuple and prev.args[0] is src:
                has_type = True
            elif isinstance(prev, GuardTupleLen) and prev.size == n and prev.args[0] is src:
                has_len = True
            if isinstance(prev, Close) and prev.args[0] is src:
                i_kill = j
        if not (has_type and has_len) or i_kill < 0:
            return False

        # Ensure `src` is not used anywhere after `i_kill` in `b.ops`.
        for j in range(i_kill + 1, len(b.ops)):
            if any(v is src for v in b.ops[j].operands()):
                return False

        # Only non-leaving ops or top-level `Release` ops may sit between `i_kill` and `i_bt`.
        releases: list[Release] = []
        for j in range(i_kill + 1, i_bt):
            mid = b.ops[j]
            if isinstance(mid, Release):
                if mid.state is None or mid.state.callee is not None:
                    return False
                releases.append(mid)
            elif mid.LEAVES or not is_non_clobbering(mid):
                return False

        for rel in releases:
            rel.args.append(src)

        # Any operands that `bt` owned (stole) must now be explicitly closed since `src` replaces `bt`.
        extra_closes = [
            ta.cast(Op, graph.add(Close(args=[a])))
            for a, own in zip(bt.args, bt.owned)
            if own
        ]
        b.ops[i_bt:i_bt + 1] = extra_closes
        del b.ops[i_kill]
        graph.replace({bt: src})
        use_blocks[src] = set(use_blocks.get(bt, set())) | {b}
        return True

    @staticmethod
    def _fuse_map_ctor(graph: Graph, order: list[Block]) -> bool:
        """
        Fuse `ctor(map(fn, seq))` (`Call 2 map` immediately followed by `Call 1 ctor` consuming the map iterator)
        into `CallMapCtor(ctor, fn, seq)` so `paal_rt_call_map_ctor` can loop directly over exact `list`/`tuple`
        inputs and invoke compiled functions (including `functools.partial` / bound methods) via direct frames.
        """

        use_blocks = _build_use_blocks(order)
        changed = False
        for b in order:
            if len(b.ops) < 2:
                continue
            i = 0
            while i < len(b.ops):
                op = b.ops[i]
                if (
                        type(op) is Call and not op.kw and not op.observed and
                        op.instr.oparg == 2 and len(op.args) == 4 and
                        isinstance(op.args[0], Const) and op.args[0].obj is map and
                        isinstance(op.args[1], Null) and
                        op.state is not None and op.state.callee is None and
                        len(op.state.stack) >= 6 and
                        use_blocks.get(op) == {b}
                ):
                    if EscapeAnalysis._try_fuse_map_ctor(graph, b, i, op):
                        changed = True
                        use_blocks.pop(op, None)
                        continue
                i += 1
        return changed

    @staticmethod
    def _try_fuse_map_ctor(graph: Graph, b: Block, i_map: int, map_op: Call) -> bool:
        if any(v is map_op for phi in b.phis for v in phi.incoming):
            return False
        if b.term is not None and any(v is map_op for v in b.term.operands()):
            return False

        k = i_map + 1
        if k < len(b.ops) and isinstance(b.ops[k], CheckBreaker):
            k += 1
        if k >= len(b.ops):
            return False
        ctor_op = b.ops[k]
        if (
                type(ctor_op) is not Call or ctor_op.kw or ctor_op.observed or
                ctor_op.instr.oparg != 1 or len(ctor_op.args) != 3 or
                not isinstance(ctor_op.args[1], Null) or ctor_op.args[2] is not map_op or
                ctor_op.state is None or ctor_op.state.callee is not None
        ):
            return False
        if map_op.instr.handler != ctor_op.instr.handler:
            return False
        # Ensure `map_op` has no uses after `ctor_op` (or anywhere else in `b.ops`).
        for j, other in enumerate(b.ops):
            if j in (i_map, k) or (k == i_map + 2 and j == i_map + 1):
                continue
            if any(v is map_op for v in other.operands()):
                return False

        st_map = map_op.state
        if st_map is None or len(st_map.stack) < 6:
            return False
        ctor_e, null0_e, map_e, null1_e, fn_e, seq_e = st_map.stack[-6:]
        if (
                ctor_e.value is not ctor_op.args[0] or
                null0_e.value is not ctor_op.args[1] or
                map_e.value is not map_op.args[0] or
                null1_e.value is not map_op.args[1] or
                fn_e.value is not map_op.args[2] or
                seq_e.value is not map_op.args[3]
        ):
            return False
        if null0_e.owned or map_e.owned or null1_e.owned:
            return False
        for ent in (ctor_e, fn_e, seq_e):
            if (
                    ent.local is not None or ent.dup or ent.value.rep is not Rep.REF or
                    isinstance(ent.value, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod))
            ):
                return False

        fused = ta.cast(Op, graph.add(CallMapCtor(
            args=[ctor_e.value, fn_e.value, seq_e.value],
            owned=(ctor_e.owned, fn_e.owned, seq_e.owned),
            instr=ctor_op.instr,
            state=st_map,
        )))
        b.ops[i_map:k + 1] = [fused]
        graph.replace({ctor_op: fused})
        return True
