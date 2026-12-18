"""
Transactional commit phase for CFG-wide Partial Escape Analysis (`pea`).

Applies a pure `PeaPlan` to a `Graph` in clean ordered stages:
1. Apply cold `Resumed` cuts (redirecting cold spliced-call/ctor resume blocks to `Leave` and pruning dead pred edges).
2. Materialize synthetic `Phi`s (`SyntheticPhi` -> real `Phi`, automatically splitting critical edges and coercing
   constant / boxed incoming operands to match the Phi's `Rep` with balanced ownership).
3. Emit `Dup` captures for non-const, non-unmodified-param `Rep.REF` fields owned by active virtual objects.
4. Rewrite each block's op list:
   - Delete eliminated allocation sites (emitting `GuardClassVersion`/`GuardFunction`/`GuardCell` for `RecordDesc`).
   - Emit deferred materializations (`MatRequest`) right before escaping ops or at block exits (and into locals when
     `into_local` is set so frame locals preserve exact object identity).
   - Apply all `FoldOp` rewrites (constants, direct scalar unboxes, `Dup` ref loads, `LoadField` lazy boxing,
     `GuardClassVersion`, checked `StoreMember` range guards, specialized 2-tuple ops, `Close`/`Release` stripping).
   - Patch cold `FrameState`s (`SnapshotReq`) with lazily constructed `VirtualRecord`/`VirtualTuple` ops or clean
     pre-init rewinds.
5. Run compositional linear SSA liveness over virtual-owned `Rep.REF` captures and insert exact `Close`/`Release`
   ops at virtual-death boundaries and `state.drops` on in-range leaving ops.
6. Clean up unwrapped `BoxInt`/`BoxFloat`/`BoxBool` ops that became dead after virtualization.
"""
import typing as ta

from .....utils import check
from ....ir.graphs import STATE_TERM_TYPES
from ....ir.graphs import Block
from ....ir.graphs import Branch
from ....ir.graphs import ForIter
from ....ir.graphs import Graph
from ....ir.graphs import Jump
from ....ir.graphs import Leave
from ....ir.graphs import Raise
from ....ir.graphs import Return
from ....ir.graphs import Send
from ....ir.graphs import dominators
from ....ir.ops import AllocInstance
from ....ir.ops import BoolNot
from ....ir.ops import BoxBool
from ....ir.ops import BoxFloat
from ....ir.ops import BoxInt
from ....ir.ops import BuildDict
from ....ir.ops import BuildEmptyDict
from ....ir.ops import BuildList
from ....ir.ops import BuildTuple
from ....ir.ops import CallRecord
from ....ir.ops import Close
from ....ir.ops import Const
from ....ir.ops import ConstBool
from ....ir.ops import ConstFloat
from ....ir.ops import ConstInt
from ....ir.ops import Dup
from ....ir.ops import GuardCell
from ....ir.ops import GuardClassVersion
from ....ir.ops import GuardFunction
from ....ir.ops import IsNone
from ....ir.ops import ListAppend
from ....ir.ops import LoadLocal
from ....ir.ops import MaterializeLocal
from ....ir.ops import Null
from ....ir.ops import Op
from ....ir.ops import Release
from ....ir.ops import Resumed
from ....ir.ops import StoreField
from ....ir.ops import StoreLocal
from ....ir.ops import StoreMember
from ....ir.ops import SwapLocal
from ....ir.ops import VirtualDict
from ....ir.ops import VirtualList
from ....ir.ops import VirtualRecord
from ....ir.ops import VirtualTuple
from ....ir.optraits import is_virtual_composite
from ....ir.reps import Rep
from ....ir.states import CalleeFrame
from ....ir.states import FrameState
from ....ir.states import StackEntry
from ....ir.values import Phi
from ....ir.values import Value
from ....matching import CompiledMatcher
from ..common import compress_repl
from ..common import compute_rpo
from ..common import is_single_kill
from ..common import replace_state_unboxed
from ..common import replace_virtual_state
from ..common import term_state_of
from .effects import FoldOp
from .effects import MatRequest
from .effects import PeaPlan
from .effects import ResumedCut
from .effects import SnapshotReq
from .effects import SyntheticPhi
from .foldoprules import FoldApplyCtx
from .foldoprules import default_fold_op_matcher
from .model import AllocDesc
from .model import DictDesc
from .model import FieldKey
from .model import FieldSlot
from .model import ListDesc
from .model import ObjectDesc
from .model import RecordDesc
from .model import TupleDesc
from .model import VId


##


_VrCache: ta.TypeAlias = dict[tuple[VId, tuple[tuple[FieldKey, ta.Any], ...]], Op]


def _split_edge(graph: Graph, pred: Block, succ: Block) -> Block:
    """Split CFG edge `pred -> succ` by inserting a new jump block, preserving `succ.preds` / `succ.phis` alignment."""

    edge = graph.new_block(note='pea_edge')
    edge.term = graph.arena.alloc(Jump, target=succ)
    edge.preds.append(pred)

    # Redirect `pred.term` from `succ` -> `edge` (only the first matching slot if duplicate)
    term = pred.term

    if isinstance(term, Jump):
        if term.target is succ:
            term.target = edge

    elif isinstance(term, Branch):
        if term.then is succ:
            term.then = edge

        elif term.orelse is succ:
            term.orelse = edge

    elif isinstance(term, ForIter):
        if term.exhausted is succ:
            term.exhausted = edge

        elif term.body is succ:
            term.body = edge

    elif isinstance(term, Send):
        if term.finished is succ:
            term.finished = edge

        elif term.yielded is succ:
            term.yielded = edge

    idx = succ.preds.index(pred)
    succ.preds[idx] = edge
    return edge


def _ensure_no_critical_preds(graph: Graph, blk: Block) -> dict[Block, Block]:
    """
    Split any predecessor `p` of `blk` with `len(p.successors()) > 1` so `blk` can legally hold `Phi`s.
    Returns `{original_pred: actual_pred_in_blk_preds}`.
    """

    mapping: dict[Block, Block] = {}
    for p in list(blk.preds):
        if len(p.successors()) > 1:
            edge = _split_edge(graph, p, blk)
            mapping[p] = edge
        else:
            mapping[p] = p
    return mapping


def _clone_prefix_op(graph: Graph, op: Op, repl: ta.Mapping[Value, Value]) -> Op:
    """Clone a simple prefix op (`LoadLocal`, `Const`, `Null`, `SwapLocal`, `StoreLocal`, `Close`, `Release`)."""

    new_args = [repl.get(a, a) for a in op.args]
    new_state = op.state.replaced(repl, graph.arena) if op.state is not None else None
    if isinstance(op, LoadLocal):
        return ta.cast(Op, graph.add(graph.arena.alloc(LoadLocal, index=op.index, type=op.type)))

    if isinstance(op, Const):
        return ta.cast(Op, graph.add(graph.arena.alloc(Const, obj=op.obj, type=op.type)))

    if isinstance(op, Null):
        return ta.cast(Op, graph.add(graph.arena.alloc(Null)))

    if isinstance(op, SwapLocal):
        return ta.cast(Op, graph.add(graph.arena.alloc(SwapLocal, index=op.index, args=new_args, type=op.type)))

    if isinstance(op, StoreLocal):
        return ta.cast(Op, graph.add(graph.arena.alloc(StoreLocal, index=op.index, args=new_args)))

    if isinstance(op, Close):
        return ta.cast(Op, graph.add(graph.arena.alloc(Close, args=new_args)))

    if isinstance(op, Release):
        return ta.cast(Op, graph.add(graph.arena.alloc(
            Release,
            args=new_args,
            at=op.at,
            state=new_state,
            quiet=op.quiet,
            observed=op.observed,
        )))

    raise TypeError(f'unexpected prefix op in ResumedCut: {type(op).__name__}')


class _Committer:
    def __init__(
            self,
            graph: Graph,
            plan: PeaPlan,
            *,
            fold_matcher: CompiledMatcher[FoldApplyCtx, tuple[Block, list[Op]]] | None = None,
    ) -> None:
        self._g = graph
        self._plan = plan
        self._fold_matcher = fold_matcher or default_fold_op_matcher()
        self._fold_table = self._fold_matcher.table
        self._fold_fallback = self._fold_matcher.fallback
        self._order = compute_rpo(graph)

        # Global replacement map (placeholders, folded ops, eliminated Phis -> real SSA Values)
        self._repl: dict[Value, Value] = {}
        # Unboxed scalar replacements for cold FrameState unboxing (`LoadField` -> raw scalar)
        self._state_unbox_repl: dict[Value, Value] = {}

        # Identify unmodified function parameters (never written by StoreLocal/SwapLocal/MaterializeLocal):
        # reading/holding an unmodified param inside a virtual object needs ZERO Dup and ZERO Close!
        written_locals: set[int] = set()
        for b in self._order:
            for op in b.ops:
                if isinstance(op, (StoreLocal, SwapLocal, MaterializeLocal)):
                    written_locals.add(op.index)
        self._unmod_param_vals: set[Value] = {
            op
            for b in self._order
            for op in b.ops
            if isinstance(op, LoadLocal)
            and 0 <= op.index < graph.argcount
            and op.index not in written_locals
        }

        # Active allocation ops to delete/replace
        self._active_alloc_ops: dict[Op, VId] = {
            desc.alloc_op: vid
            for vid, desc in plan.descs.items()
            if vid in plan.active_vids
            and desc.alloc_op in self._all_ops()
        }
        # Track emitted synthetic owned captures that need linear liveness cleanup
        self._owned_captures: set[Value] = set()
        # Track recursively materialized nested objects (without `into_locals`) that may need `Close`
        self._nested_mats: list[Value] = []
        # Track owned refs already consumed/transferred into a materialized op or Phi (per-block/edge)
        self._transferred_on_edge: dict[tuple[Block, Block], set[Value]] = {}
        self._consumed_at_op: dict[Op, set[Value]] = {}
        # Track materialized local bindings that had `NullableEntry` (need `StoreLocal idx Const(None)` on entry)
        self._nullable_none_stores: set[tuple[Block, int]] = set()
        # Dominator-aware `VirtualRecord`/`VirtualTuple` reuse across dominated blocks during Stage 4
        self._idom: dict[Block, Block | None] = {}
        self._cur_blk: Block = graph.entry
        self._dom_vr_cache: dict[ta.Any, list[tuple[Block, Op]]] = {}

    def _doms(self, a: Block, b: Block) -> bool:
        at: Block | None = b
        while at is not None:
            if at is a:
                return True
            at = self._idom.get(at)
        return False

    def _all_ops(self) -> set[Op]:
        return {op for b in self._order for op in b.ops}

    def _resolve(self, v: Value) -> Value:
        seen: set[Value] | None = None
        while v in self._repl and self._repl[v] is not v:
            if seen is None:
                seen = {v}
            elif self._repl[v] in seen:
                break
            else:
                seen.add(self._repl[v])
            v = self._repl[v]
        return v

    def _is_always_alive_ref(self, v: Value) -> bool:
        v = self._resolve(v)
        if v.rep in (Rep.INT, Rep.FLOAT, Rep.BOOL):
            return True
        if isinstance(v, (Const, Null, BoxBool)):
            return True
        return v in self._unmod_param_vals

    def _emit_const_for_sentinel(self, blk_ops: list[Op], v: Value) -> Value:
        """If `v` is an un-added sentinel `ConstInt`/`ConstFloat`/`ConstBool`/`Const`, add a real op to `blk_ops`."""

        if v.number >= 0:
            return v

        if isinstance(v, ConstBool):
            op = ta.cast(Op, self._g.add(self._g.arena.alloc(ConstBool, value=v.value)))
            blk_ops.append(op)
            return op

        if isinstance(v, ConstInt):
            op = ta.cast(Op, self._g.add(self._g.arena.alloc(ConstInt, value=v.value)))
            blk_ops.append(op)
            return op

        if isinstance(v, ConstFloat):
            op = ta.cast(Op, self._g.add(self._g.arena.alloc(ConstFloat, obj=v.obj)))
            blk_ops.append(op)
            return op

        if isinstance(v, Const):
            op = ta.cast(Op, self._g.add(self._g.arena.alloc(Const, obj=v.obj, type=v.type)))
            blk_ops.append(op)
            return op

        return v

    def _coerce_to_rep(
            self,
            blk_ops: list[Op],
            v: Value,
            target_rep: Rep,
            *,
            need_owned: bool = False,
    ) -> Value:
        """Coerce SSA value `v` to `target_rep`, emitting constant/box/dup ops into `blk_ops` as needed."""

        v = self._resolve(v)
        v = self._emit_const_for_sentinel(blk_ops, v)

        if v.rep is target_rep:
            if target_rep is Rep.REF and need_owned:
                # Owned `Rep.REF` Phi requires 1 independent owned ref from EVERY incoming edge (including
                # unmodified params and Consts) so `_close_owned_captures` is unconditionally balanced!
                d = ta.cast(Op, self._g.add(self._g.arena.alloc(Dup, args=[v], type=v.type)))
                blk_ops.append(d)
                return d
            return v

        if isinstance(v, Const):
            if target_rep is Rep.INT and type(v.obj) is int:
                ci = ta.cast(Op, self._g.add(self._g.arena.alloc(ConstInt, value=v.obj)))
                blk_ops.append(ci)
                return ci

            if target_rep is Rep.FLOAT and type(v.obj) is float:
                cf = ta.cast(Op, self._g.add(self._g.arena.alloc(ConstFloat, obj=v.obj)))
                blk_ops.append(cf)
                return cf

            if target_rep is Rep.BOOL and type(v.obj) is bool:
                cb = ta.cast(Op, self._g.add(self._g.arena.alloc(ConstBool, value=v.obj)))
                blk_ops.append(cb)
                return cb

        if target_rep is Rep.REF:
            if v.rep is Rep.INT:
                bx = ta.cast(Op, self._g.add(self._g.arena.alloc(BoxInt, args=[v], type=int)))
                blk_ops.append(bx)
                return bx

            if v.rep is Rep.FLOAT:
                bx = ta.cast(Op, self._g.add(self._g.arena.alloc(BoxFloat, args=[v], type=float)))
                blk_ops.append(bx)
                return bx

            if v.rep is Rep.BOOL:
                bx = ta.cast(Op, self._g.add(self._g.arena.alloc(BoxBool, args=[v], type=bool)))
                blk_ops.append(bx)
                return bx

        return v

    ##
    # Main commit pipeline

    def _collect_live_synth_phi_placeholders(self) -> set[Value]:
        plan = self._plan
        sp_by_ph: dict[Value, SyntheticPhi] = {sp.placeholder: sp for sp in plan.synth_phis}
        used_phs: set[Value] = set()

        def _mark_val(v: ta.Any) -> None:
            if isinstance(v, Value):
                if v in sp_by_ph:
                    used_phs.add(v)
                elif isinstance(v, Op):
                    for a in v.args:
                        if a in sp_by_ph:
                            used_phs.add(a)

        def _mark_snap(sn: SnapshotReq) -> None:
            for _, flds in sn.value_snaps.values():
                for sl in flds.values():
                    _mark_val(sl.val)
            for _, flds, lf in sn.pending_locals.values():
                for sl in flds.values():
                    _mark_val(sl.val)
                if lf is not None:
                    _mark_val(lf)
            for _, is_n, flds in sn.nullable_snaps.values():
                _mark_val(is_n)
                for sl in flds.values():
                    _mark_val(sl.val)
            for flds in sn.nested_fields.values():
                for sl in flds.values():
                    _mark_val(sl.val)
            for ev in sn.escaped_val_repl.values():
                _mark_val(ev)
            for ed in sn.extra_drops:
                _mark_val(ed)

        for fo in plan.folds:
            if fo.val is not None:
                _mark_val(fo.val)
            if isinstance(fo.extra, (list, tuple)):
                for item in fo.extra:
                    if isinstance(item, (list, tuple)):
                        for sub in item:
                            _mark_val(sub)
                    else:
                        _mark_val(item)

        for sn in plan.snapshots:
            _mark_snap(sn)
        for mr in plan.mat_requests:
            for sl in mr.fields.values():
                _mark_val(sl.val)
            if mr.mat_snap is not None:
                _mark_snap(mr.mat_snap)
        for _, _, _, nv in plan.op_arg_rewrites:
            _mark_val(nv)
        for _, _, nv, _ in plan.term_val_rewrites:
            _mark_val(nv)
        for _, _, _, nv, _ in plan.phi_inc_rewrites:
            _mark_val(nv)
        for _, _, _, ov, _ in plan.field_releases:
            _mark_val(ov)
        for _, _, _, rv, _ in plan.field_captures:
            _mark_val(rv)
        for lem in plan.local_exit_mats:
            for sl in lem.fields.values():
                _mark_val(sl.val)
            if lem.live_flag is not None:
                _mark_val(lem.live_flag)

        ph_work = list(used_phs)
        while ph_work:
            cur_ph = ph_work.pop()
            for _, inc_v in sp_by_ph[cur_ph].incoming:
                if inc_v in sp_by_ph and inc_v not in used_phs:
                    used_phs.add(inc_v)
                    ph_work.append(inc_v)

        return used_phs

    def _create_active_synth_phis(self) -> tuple[dict[Block, dict[Block, Block]], list[SyntheticPhi]]:
        g = self._g
        plan = self._plan
        used_phs = self._collect_live_synth_phi_placeholders()
        edge_remaps: dict[Block, dict[Block, Block]] = {}
        active_sphis: list[SyntheticPhi] = []

        for sp in plan.synth_phis:
            if not sp.incoming or sp.placeholder not in used_phs:
                continue

            uniq = {self._resolve(v) for _, v in sp.incoming if self._resolve(v) is not sp.placeholder}
            if len(uniq) == 1:
                only_v = next(iter(uniq))
                if only_v.rep is sp.rep and only_v.number >= 0:
                    self._repl[sp.placeholder] = only_v
                    continue

            if sp.block not in edge_remaps:
                edge_remaps[sp.block] = _ensure_no_critical_preds(g, sp.block)

            phi = ta.cast(Phi, g.add(g.arena.alloc(Phi, incoming=[], rep=sp.rep, type=sp.type)))
            sp.resolved = phi
            sp.block.phis.append(phi)
            self._repl[sp.placeholder] = phi
            active_sphis.append(sp)

        for mr in plan.mat_requests:
            if mr.before_op is None and mr.edge_target is not None and len(mr.block.successors()) > 1:
                if mr.edge_target not in edge_remaps:
                    edge_remaps[mr.edge_target] = _ensure_no_critical_preds(g, mr.edge_target)

        return edge_remaps, active_sphis

    def _wire_phi_rewrites_and_synth_phis(
            self,
            edge_remaps: dict[Block, dict[Block, Block]],
            split_tail: dict[Block, Block],
            dead_ir_phis_set: set[Phi],
            active_sphis: list[SyntheticPhi],
    ) -> None:
        g = self._g
        for _, ir_phi, pred_blk, new_v, need_dup in self._plan.phi_inc_rewrites:
            if ir_phi in dead_ir_phis_set:
                continue
            for b in compute_rpo(g):
                if ir_phi in b.phis:
                    remap = edge_remaps.get(b, {})
                    actual_p = split_tail.get(remap.get(pred_blk, pred_blk), remap.get(pred_blk, pred_blk))
                    if actual_p in b.preds:
                        pi = b.preds.index(actual_p)
                        rv = self._resolve(new_v)
                        if need_dup and rv.rep is Rep.REF and not isinstance(rv, (Const, Null, BoxBool)):
                            dup_p = ta.cast(Op, g.add(g.arena.alloc(Dup, args=[rv], type=rv.type)))
                            actual_p.ops.append(dup_p)
                            rv = dup_p
                        ir_phi.incoming[pi] = rv
                    break

        for sp in active_sphis:
            phi = check.not_none(sp.resolved)
            remap = edge_remaps.get(sp.block, {})
            inc_by_pred: dict[Block, Value] = {}
            for orig_p, raw_v in sp.incoming:
                actual_p = split_tail.get(remap.get(orig_p, orig_p), remap.get(orig_p, orig_p))
                if actual_p not in sp.block.preds:
                    for cand_p in sp.block.preds:
                        if cand_p not in inc_by_pred:
                            actual_p = cand_p
                            break
                inc_by_pred[actual_p] = raw_v

            ordered_in: list[Value] = []
            need_owned_ref = (
                sp.rep is Rep.REF and
                any(
                    (rv_i := self._resolve(v)) is not phi and (
                        rv_i.rep in (Rep.INT, Rep.FLOAT) or
                        not self._is_always_alive_ref(rv_i)
                    )
                    for v in inc_by_pred.values()
                )
            )
            for pred in sp.block.preds:
                raw_opt = inc_by_pred.get(pred)
                raw_v_p = self._dummy_for_rep(sp.rep) if raw_opt is None else raw_opt
                ordered_in.append(self._coerce_to_rep(pred.ops, raw_v_p, sp.rep, need_owned=need_owned_ref))

            phi.incoming = ordered_in
            if need_owned_ref:
                self._owned_captures.add(phi)

    def _track_unconsumed_nested_mats(self) -> None:
        if not self._nested_mats:
            return
        consumed_nested: set[Value] = set()
        for b in compute_rpo(self._g):
            for phi in b.phis:
                consumed_nested.update(phi.incoming)
            for op in b.ops:
                if isinstance(op, (Close, Release, StoreLocal, SwapLocal)):
                    consumed_nested.update(op.args)
                elif isinstance(op, BuildTuple) and op.owned:
                    for a, ow in zip(op.args, op.owned):
                        if ow:
                            consumed_nested.add(a)
                elif isinstance(op, StoreField) and op.owned and len(op.args) >= 2:
                    consumed_nested.add(op.args[1])
            if isinstance(b.term, Return):
                consumed_nested.add(b.term.value)

        for nm in self._nested_mats:
            if nm not in consumed_nested:
                self._owned_captures.add(nm)

    def commit(self) -> bool:
        g = self._g
        plan = self._plan

        # Stage 1: Apply cold `Resumed` cuts first (simplifies `b_join.preds` and `b_join.phis`)
        for cut in plan.resumed_cuts:
            self._apply_resumed_cut(cut)

        # Stage 2: Prune dead `SyntheticPhi`s, create live `Phi`s, and split critical edges
        edge_remaps, active_sphis = self._create_active_synth_phis()

        # Stage 3: Index per-block effects
        folds_by_op: dict[Op, FoldOp] = {fo.op: fo for fo in plan.folds}
        mats_before_op: dict[Op, list[MatRequest]] = {}
        mats_at_end: dict[Block, list[MatRequest]] = {}
        for mr in plan.mat_requests:
            if mr.before_op is not None:
                mats_before_op.setdefault(mr.before_op, []).append(mr)
            else:
                mat_blk = (
                    edge_remaps.get(mr.edge_target, {}).get(mr.block, mr.block)
                    if mr.edge_target is not None else
                    mr.block
                )
                mats_at_end.setdefault(mat_blk, []).append(mr)

        snaps_by_op: dict[Op, SnapshotReq] = {}
        snaps_at_term: dict[Block, SnapshotReq] = {}
        for sn in plan.snapshots:
            if sn.op is not None:
                snaps_by_op[sn.op] = sn
            else:
                snaps_at_term[sn.block] = sn

        releases_at_op: dict[Op, list[tuple[VId, Value, bool]]] = {}
        for vid, _, before_op, oval, quiet in plan.field_releases:
            if before_op is not None:
                releases_at_op.setdefault(before_op, []).append((vid, oval, quiet))

        captures_at_op: dict[Op, list[tuple[VId, Value, Value]]] = {}
        for vid, _, cap_op, raw_v, cap_ph in plan.field_captures:
            captures_at_op.setdefault(cap_op, []).append((vid, raw_v, cap_ph))

        arg_rewrites_by_op: dict[Op, list[tuple[int, Value]]] = {}
        for _, rw_op, ai, new_v in plan.op_arg_rewrites:
            arg_rewrites_by_op.setdefault(rw_op, []).append((ai, new_v))

        term_rewrites_by_blk: dict[Block, tuple[Value, bool | None]] = {}
        for _, tblk, new_v, new_own in plan.term_val_rewrites:
            term_rewrites_by_blk[tblk] = (new_v, new_own)

        dead_ir_phis_set: set[Phi] = {p for _, _, p in plan.dead_ir_phis}
        scalar_box_loads: dict[Op, tuple[Block, Value, bool]] = {
            fo.op: (fo.block, fo.val, bool(fo.extra))
            for fo in plan.folds
            if fo.kind == 'load_scalar_box' and fo.val is not None
        }

        # Stage 4: Rewrite blocks in RPO
        self._order = compute_rpo(g)
        self._idom = dominators(self._order)
        self._dom_vr_cache.clear()

        deleted_ops: set[Op] = set()
        split_tail: dict[Block, Block] = {}
        for blk in list(self._order):
            if blk.phis and dead_ir_phis_set:
                blk.phis = [p for p in blk.phis if p not in dead_ir_phis_set]

            new_ops: list[Op] = []
            cur_blk = blk
            self._cur_blk = blk
            orig_term = blk.term
            blk_vr_cache: _VrCache = {}

            for op in blk.ops:
                if op in mats_before_op:
                    for mr in mats_before_op[op]:
                        self._emit_mat_request(cur_blk, new_ops, mr, blk_vr_cache)

                if op in captures_at_op:
                    for _, raw_v, cap_ph in captures_at_op[op]:
                        rv = self._emit_const_for_sentinel(new_ops, self._resolve(raw_v))
                        if cap_ph is raw_v:
                            if not (isinstance(rv, Op) and rv in self._active_alloc_ops):
                                self._owned_captures.add(rv)
                        else:
                            dup_c = ta.cast(Op, g.add(g.arena.alloc(Dup, args=[rv], type=rv.type)))
                            new_ops.append(dup_c)
                            self._repl[cap_ph] = dup_c
                            self._owned_captures.add(dup_c)

                if op in self._active_alloc_ops:
                    vid = self._active_alloc_ops[op]
                    desc = plan.descs[vid]
                    if isinstance(desc, RecordDesc):
                        self._emit_record_guards(new_ops, desc, op, snaps_by_op.get(op), blk_vr_cache)
                    deleted_ops.add(op)
                    continue

                fo_opt = folds_by_op.get(op)
                if fo_opt is not None:
                    cur_blk, new_ops = self._apply_fold_op(
                        cur_blk, new_ops, op, fo_opt, snaps_by_op.get(op), deleted_ops,
                        releases_at_op.get(op, ()), blk_vr_cache,
                    )
                    self._cur_blk = cur_blk
                    continue

                if op in arg_rewrites_by_op:
                    for ai, new_v in arg_rewrites_by_op[op]:
                        op.args[ai] = self._emit_const_for_sentinel(new_ops, self._resolve(new_v))

                if op in snaps_by_op:
                    self._apply_snapshot(cur_blk, new_ops, op, snaps_by_op[op], blk_vr_cache)

                new_ops.append(op)

            if blk in mats_at_end:
                for mr in mats_at_end[blk]:
                    self._emit_mat_request(cur_blk, new_ops, mr, blk_vr_cache)

            if blk in term_rewrites_by_blk and orig_term is not None:
                t_val, t_own = term_rewrites_by_blk[blk]
                rtv = self._emit_const_for_sentinel(new_ops, self._resolve(t_val))
                if isinstance(orig_term, Return):
                    orig_term.value = rtv
                    if t_own is not None:
                        orig_term.owned = t_own
                elif isinstance(orig_term, Branch):
                    orig_term.cond = rtv

            if blk in snaps_at_term and orig_term is not None:
                self._apply_term_snapshot(cur_blk, new_ops, orig_term, snaps_at_term[blk], blk_vr_cache)

            cur_blk.ops = new_ops
            if cur_blk is not blk:
                split_tail[blk] = cur_blk
                cur_blk.term = orig_term
                if orig_term is not None:
                    for s in orig_term.successors():
                        for pi, p in enumerate(s.preds):
                            if p is blk:
                                s.preds[pi] = cur_blk

        # Stage 4i & Stage 5: Wire kept IR Phi rewrites and active SyntheticPhi incoming lists
        self._wire_phi_rewrites_and_synth_phis(edge_remaps, split_tail, dead_ir_phis_set, active_sphis)

        # Stage 6: Apply global SSA replacements + unboxed cold-state replacements
        compress_repl(self._repl)
        if self._repl:
            g.replace(self._repl)

        self._cleanup_scalar_box_loads(scalar_box_loads)

        if self._state_unbox_repl:
            compress_repl(self._state_unbox_repl)
            for b in compute_rpo(g):
                for op in b.ops:
                    if op.state is not None:
                        op.state = replace_state_unboxed(op.state, self._state_unbox_repl)

                ts = term_state_of(b.term)
                if ts is not None and isinstance(b.term, STATE_TERM_TYPES):
                    b.term.state = replace_state_unboxed(ts, self._state_unbox_repl)

        # Stage 7: Clean up dead unwrapped boxes and unconsumed nested materializations
        self._cleanup_dead_unwrapped_boxes()
        self._track_unconsumed_nested_mats()

        # Stage 8: Compositional linear liveness cleanup for any owned captures / stolen refs
        if self._owned_captures:
            self._close_owned_captures()

        return True

    def _dummy_for_rep(self, rep: Rep) -> Value:
        if rep is Rep.INT:
            return ConstInt(value=0, rep=Rep.INT)

        if rep is Rep.FLOAT:
            return ConstFloat(obj=0.0, rep=Rep.FLOAT)

        if rep is Rep.BOOL:
            return ConstBool(value=False, rep=Rep.BOOL)

        return Const(obj=None, rep=Rep.REF, type=type(None))

    ##
    # Stage 1 helper: cold `Resumed` cuts

    def _apply_resumed_cut(self, cut: ResumedCut) -> None:
        g = self._g
        b_join = cut.b_join
        p_cold = cut.p_cold
        if p_cold not in b_join.preds:
            return
        cold_idx = b_join.preds.index(p_cold)

        if cut.mode == 'cut':
            cut_op = p_cold.ops[cut.cut_idx]
            cut_state = check.not_none(cut_op.state)
            p_cold.ops = p_cold.ops[:cut.cut_idx]
            p_cold.term = g.arena.alloc(Leave, state=cut_state)

        elif cut.mode == 'is_none_branch':
            b_none, cold_v = cut.extra
            rel_nn = check.isinstance(cut.leave_op, Release)
            rel_st = check.not_none(rel_nn.state)
            is_n = ta.cast(Op, g.add(g.arena.alloc(IsNone, args=[cold_v])))
            p_cold.ops.append(is_n)
            b_cold_nn = g.new_block(note='cold_not_none')
            b_cold_nn.ops.append(ta.cast(Op, g.add(g.arena.alloc(
                Release,
                args=[cold_v],
                at=rel_nn.at,
                state=rel_st,
                quiet=rel_nn.quiet,
                observed=rel_nn.observed,
            ))))
            b_cold_nn.term = g.arena.alloc(Leave, state=rel_st)
            p_cold.term = g.arena.alloc(Branch, cond=is_n, then=b_none, orelse=b_cold_nn)
            b_none.preds.append(p_cold)
            b_cold_nn.preds.append(p_cold)

        else:
            # `'join_leave'` or `'join_leave_after_release'`
            cold_repl: dict[Value, Value] = {q: q.incoming[cold_idx] for q in b_join.phis}
            for pop in cut.prefix_ops:
                cloned = _clone_prefix_op(g, pop, cold_repl)
                p_cold.ops.append(cloned)
                cold_repl[pop] = cloned
            leave_op = check.not_none(cut.leave_op)
            leave_op_state = check.not_none(leave_op.state)
            leave_st = leave_op_state.replaced(cold_repl, g.arena)
            p_cold.term = g.arena.alloc(Leave, state=leave_st)

        # Detach `p_cold` from `b_join.preds`: if only 1 pred remains, collapse all Phis on `b_join`;
        # otherwise (3+ pred join such as nullable inline!) pop `cold_idx` from every Phi cleanly!
        b_join.preds.pop(cold_idx)
        if len(b_join.preds) == 1:
            kept_idx = 0 if cold_idx == 1 else 1
            for q in list(b_join.phis):
                self._repl[q] = q.incoming[kept_idx]
            b_join.phis.clear()

        else:
            for q in b_join.phis:
                q.incoming.pop(cold_idx)

    ##
    # Stage 4 helpers: guards, folds, materializations, snapshots

    def _emit_record_guards(
            self,
            out_ops: list[Op],
            desc: RecordDesc,
            cr: Op,
            snap: SnapshotReq | None,
            blk_vr_cache: _VrCache,
    ) -> None:
        g = self._g
        st = cr.state
        if snap is not None and st is not None:
            st = self._build_patched_state(out_ops, st, snap, blk_vr_cache)

        out_ops.append(ta.cast(Op, g.add(g.arena.alloc(
            GuardClassVersion,
            args=[desc.cls_val],
            version=desc.version,
            state=st,
        ))))

        out_ops.append(ta.cast(Op, g.add(g.arena.alloc(
            GuardFunction,
            func=desc.init_fn,
            code=desc.init_fn.__code__,
            defaults=desc.init_fn.__defaults__,
            version=desc.init_ver,
            own=True,
            state=st,
        ))))
        if desc.cell_obj is not None:
            out_ops.append(ta.cast(Op, g.add(g.arena.alloc(
                GuardCell,
                cell=desc.cell_obj,
                obj=desc.cell_want,
                state=st,
            ))))

    def _emit_mat_request(
            self,
            blk: Block,
            out_ops: list[Op],
            mr: MatRequest,
            blk_vr_cache: _VrCache,
    ) -> None:
        g = self._g
        desc = self._plan.descs[mr.vid]
        mat_state = self._safe_mat_state(out_ops, mr, desc, blk_vr_cache)
        mat_op: Value

        if isinstance(desc, TupleDesc):
            elems: list[Value] = []
            owned_flags: list[bool] = []
            for k in range(desc.size):
                slot = mr.fields[('t', k)]
                n_before = len(out_ops)
                ev = self._coerce_to_rep(out_ops, slot.val, Rep.REF)
                elems.append(ev)
                is_fresh_box = len(out_ops) > n_before and isinstance(ev, (BoxInt, BoxFloat, BoxBool))
                owned_flags.append(is_fresh_box)

            bt = ta.cast(Op, g.add(g.arena.alloc(BuildTuple, args=elems, owned=tuple(owned_flags), type=tuple)))
            out_ops.append(bt)
            mat_op = bt

        elif isinstance(desc, ListDesc):
            n_lst = len(mr.fields)
            elems_l: list[Value] = []
            owned_l: list[bool] = []
            for k in range(n_lst):
                slot = mr.fields[('l', k)]
                n_before = len(out_ops)
                ev = self._coerce_to_rep(out_ops, slot.val, Rep.REF)
                elems_l.append(ev)
                is_fresh_box = len(out_ops) > n_before and isinstance(ev, (BoxInt, BoxFloat, BoxBool))
                owned_l.append(is_fresh_box)

            head_n = min(n_lst, 8)
            bl = ta.cast(Op, g.add(g.arena.alloc(
                BuildList,
                args=elems_l[:head_n],
                owned=tuple(owned_l[:head_n]),
                type=list,
            )))
            out_ops.append(bl)

            for k in range(head_n, n_lst):
                out_ops.append(ta.cast(Op, g.add(g.arena.alloc(
                    ListAppend,
                    args=[bl, elems_l[k]],
                    owned=owned_l[k],
                ))))

            mat_op = bl

        elif isinstance(desc, DictDesc):
            n_dct = len(mr.fields)
            if n_dct == 0:
                bd = ta.cast(Op, g.add(g.arena.alloc(BuildEmptyDict, type=dict)))
                out_ops.append(bd)
                mat_op = bd
            else:
                kv_args: list[Value] = []
                kv_owned: list[bool] = []
                for slot in mr.fields.values():
                    k_meta = check.isinstance(slot.meta, Const)
                    k_op = ta.cast(Op, g.add(g.arena.alloc(Const, obj=k_meta.obj, type=type(k_meta.obj))))
                    out_ops.append(k_op)

                    n_before = len(out_ops)
                    vv = self._coerce_to_rep(out_ops, slot.val, Rep.REF)
                    is_fresh_box = len(out_ops) > n_before and isinstance(vv, (BoxInt, BoxFloat, BoxBool))

                    kv_args.append(k_op)
                    kv_args.append(vv)
                    kv_owned.append(False)
                    kv_owned.append(is_fresh_box)

                bd = ta.cast(Op, g.add(g.arena.alloc(
                    BuildDict,
                    args=kv_args,
                    owned=tuple(kv_owned),
                    type=dict,
                )))
                out_ops.append(bd)
                mat_op = bd

        elif isinstance(desc, AllocDesc):
            ai = ta.cast(Op, g.add(g.arena.alloc(
                AllocInstance,
                cls=desc.cls,
                version=desc.version,
                instr=desc.instr,
                state=mat_state,
                type=desc.cls,
            )))
            out_ops.append(ai)

            for fk in sorted(mr.fields.keys(), key=lambda k: (k[1], k[0])):
                slot = mr.fields[fk]

                if fk[0] == 'f':
                    off = fk[1]
                    attr, is_slot = slot.meta if isinstance(slot.meta, tuple) else ('', True)
                    fv = self._coerce_to_rep(out_ops, slot.val, Rep.REF)
                    is_fresh_box = isinstance(fv, (BoxInt, BoxFloat, BoxBool)) and fv in out_ops
                    out_ops.append(ta.cast(Op, g.add(g.arena.alloc(
                        StoreField,
                        args=[ai, fv],
                        offset=off,
                        attr=attr,
                        version=desc.version,
                        slot=is_slot,
                        fresh=True,
                        owned=is_fresh_box,
                        keeps=False,
                        instr=desc.instr,
                        state=mat_state,
                    ))))

                elif fk[0] == 'm':
                    off, mkind = fk[1], fk[2]
                    attr = slot.meta if isinstance(slot.meta, str) else ''
                    mv = self._resolve(slot.val)
                    mv = self._emit_const_for_sentinel(out_ops, mv)
                    out_ops.append(ta.cast(Op, g.add(g.arena.alloc(
                        StoreMember,
                        args=[ai, mv],
                        offset=off,
                        kind=mkind,
                        attr=attr,
                        cls=desc.cls,
                        via_object_setattr=(desc.cls.__setattr__ is not object.__setattr__),
                        checked=False,
                        state=None,
                    ))))

            mat_op = ai

        elif isinstance(desc, RecordDesc):
            if desc.cls.__dictoffset__ == 0:
                # Slotted dataclass: direct `AllocInstance` + `StoreField(fresh=True)` (frameless-safe & zero guards!)
                instr = desc.alloc_op.state.instr if desc.alloc_op.state is not None else mat_state.instr
                ai = ta.cast(Op, g.add(g.arena.alloc(
                    AllocInstance,
                    cls=desc.cls,
                    version=desc.version,
                    instr=instr,
                    state=mat_state,
                    type=desc.cls,
                )))
                out_ops.append(ai)

                for off, fidx in sorted(desc.offset_to_idx.items()):
                    slot = mr.fields[('r', fidx)]
                    fv = self._coerce_to_rep(out_ops, slot.val, Rep.REF)
                    is_fresh_box = isinstance(fv, (BoxInt, BoxFloat, BoxBool)) and fv in out_ops
                    out_ops.append(ta.cast(Op, g.add(g.arena.alloc(
                        StoreField,
                        args=[ai, fv],
                        offset=off,
                        attr='',
                        version=desc.version,
                        slot=True,
                        fresh=True,
                        owned=is_fresh_box,
                        keeps=False,
                        instr=instr,
                        state=mat_state,
                    ))))
                mat_op = ai

            else:
                # Dict-backed dataclass: emit `CallRecord`
                fargs: list[Value] = []
                temp_boxes: list[Op] = []
                for k in range(desc.nfields):
                    slot = mr.fields[('r', k)]
                    fv = self._coerce_to_rep(out_ops, slot.val, Rep.REF)
                    fargs.append(fv)
                    if isinstance(fv, (BoxInt, BoxFloat, BoxBool)) and fv in out_ops:
                        temp_boxes.append(fv)

                orig_cr = ta.cast(CallRecord, desc.alloc_op)
                c_cls_cr = ta.cast(Op, g.add(g.arena.alloc(Const, obj=desc.cls, type=type)))
                c_null_cr = ta.cast(Op, g.add(g.arena.alloc(Null)))
                out_ops.append(c_cls_cr)
                out_ops.append(c_null_cr)
                cr = ta.cast(Op, g.add(g.arena.alloc(
                    CallRecord,
                    args=[c_cls_cr, c_null_cr, *fargs],
                    ctor=desc.ctor,
                    cell=orig_cr.cell,
                    instr=orig_cr.instr,
                    pure=True,
                    state=mat_state,
                    type=desc.cls,
                )))
                out_ops.append(cr)
                for tb in temp_boxes:
                    out_ops.append(ta.cast(Op, g.add(g.arena.alloc(Close, args=[tb]))))
                mat_op = cr

        else:
            raise TypeError(f'unsupported ObjectDesc: {type(desc).__name__}')

        self._repl[mr.placeholder] = mat_op

        # If bound in frame local(s), transfer ownership of `mat_op` into the first local (zero Dup!) and
        # `Dup(mat_op)` into any additional aliased locals so `f_locals[idx] is mat_op` holds with balanced refcounts!
        if mr.into_locals:
            out_ops.append(ta.cast(Op, g.add(g.arena.alloc(StoreLocal, index=mr.into_locals[0], args=[mat_op]))))
            for extra_idx in mr.into_locals[1:]:
                d = ta.cast(Op, g.add(g.arena.alloc(Dup, args=[mat_op], type=desc.cls)))
                out_ops.append(d)
                out_ops.append(ta.cast(Op, g.add(g.arena.alloc(StoreLocal, index=extra_idx, args=[d]))))
        elif mr.is_nested_mat:
            self._nested_mats.append(mat_op)

    def _safe_mat_state(
            self,
            out_ops: list[Op],
            mr: MatRequest,
            desc: ObjectDesc,
            blk_vr_cache: _VrCache,
    ) -> FrameState:
        """
        Return a dominating `FrameState` suitable for OOM-only unwinding on `AllocInstance`/`StoreField(fresh)`:
        never returns raw unpatched `mr.state` (which could contain deleted virtual SSA values!).
        """

        if mr.state is not None:
            if mr.mat_snap is not None:
                return self._build_patched_state(out_ops, mr.state, mr.mat_snap, blk_vr_cache)
            return FrameState(mr.state.instr, (), (), (), (), None)
        if desc.alloc_op.state is not None:
            return FrameState(desc.alloc_op.state.instr, (), (), (), (), None)
        # Fallback: first decoded instruction
        return FrameState(self._g.decoded.instrs[0], (), (), (), (), None)

    def _apply_fold_op(
            self,
            cur_blk: Block,
            out_ops: list[Op],
            op: Op,
            fo: FoldOp,
            snap: SnapshotReq | None,
            deleted_ops: set[Op],
            extra_releases: ta.Sequence[tuple[VId, Value, bool]],
            blk_vr_cache: _VrCache,
    ) -> tuple[Block, list[Op]]:
        g = self._g

        # Emit any field-overwrite releases scheduled at this op
        for _, oval, _quiet in extra_releases:
            rv = self._resolve(oval)
            if not self._is_always_alive_ref(rv):
                out_ops.append(ta.cast(Op, g.add(g.arena.alloc(Close, args=[rv]))))

        fctx = FoldApplyCtx(self, cur_blk, out_ops, op, snap, deleted_ops, blk_vr_cache)
        ffn = self._fold_table.get(fo.kind) or self._fold_fallback
        return check.not_none(check.not_none(ffn)(fctx, fo))

    def _build_virtual_snapshot_op(
            self,
            out_ops: list[Op],
            vid: VId,
            fields: dict[FieldKey, FieldSlot],
            cache: dict[VId, Op],
            blk_vr_cache: _VrCache,
            nested_fields: ta.Mapping[VId, dict[FieldKey, FieldSlot]] = {},
            _visiting: set[VId] | None = None,
            *,
            nullable_flag: Value | None = None,
    ) -> Op:
        """Build (or reuse across dominated blocks) a `VirtualRecord`/`VirtualTuple` op capturing `vid`'s fields."""

        if nullable_flag is None and vid in cache:
            return cache[vid]
        visiting = _visiting if _visiting is not None else set()
        visiting.add(vid)

        g = self._g
        desc = self._plan.descs[vid]

        def _snap_val(slot: FieldSlot) -> Value:
            if (
                    slot.vid is not None and slot.vid in self._plan.active_vids and
                    slot.vid not in visiting and slot.vid in nested_fields
            ):
                return self._build_virtual_snapshot_op(
                    out_ops, slot.vid, nested_fields[slot.vid], cache, blk_vr_cache, nested_fields, visiting,
                )
            rv = self._resolve(slot.val)
            return self._emit_const_for_sentinel(out_ops, rv)

        def _lookup_dom_vr(key: ta.Any) -> Op | None:
            for def_b, cached_op in self._dom_vr_cache.get(key, ()):
                if self._doms(def_b, self._cur_blk):
                    return cached_op
            return None

        nf_val: Value | None = None
        if nullable_flag is not None:
            nf_val = self._emit_const_for_sentinel(out_ops, self._resolve(nullable_flag))

        if isinstance(desc, TupleDesc):
            targs = [_snap_val(fields[('t', k)]) for k in range(desc.size)]
            dom_sig: ta.Any = ('tuple', desc.size, tuple(targs))
            if (cached := _lookup_dom_vr(dom_sig)) is not None:
                cache[vid] = cached
                return cached

            vt = ta.cast(Op, g.add(g.arena.alloc(VirtualTuple, args=targs)))
            out_ops.append(vt)
            cache[vid] = vt
            self._dom_vr_cache.setdefault(dom_sig, []).append((self._cur_blk, vt))
            return vt

        if isinstance(desc, ListDesc):
            n_lst_s = len(fields)
            lvals = [_snap_val(fields[('l', k)]) for k in range(n_lst_s)]
            dom_sig = ('list', nf_val, tuple(lvals))
            if (cached := _lookup_dom_vr(dom_sig)) is not None:
                if nf_val is None:
                    cache[vid] = cached
                return cached

            largs = [nf_val, *lvals] if nf_val is not None else lvals
            vl = ta.cast(Op, g.add(g.arena.alloc(
                VirtualList,
                args=largs,
                nullable=(nf_val is not None),
            )))
            out_ops.append(vl)
            if nf_val is None:
                cache[vid] = vl
            self._dom_vr_cache.setdefault(dom_sig, []).append((self._cur_blk, vl))
            return vl

        if isinstance(desc, DictDesc):
            d_items: list[tuple[object, type, Value]] = []
            for slot in fields.values():
                k_meta = check.isinstance(slot.meta, Const)
                d_items.append((k_meta.obj, type(k_meta.obj), _snap_val(slot)))

            dom_sig = ('dict', nf_val, tuple(d_items))
            if (cached := _lookup_dom_vr(dom_sig)) is not None:
                if nf_val is None:
                    cache[vid] = cached
                return cached

            dargs: list[Value] = [nf_val] if nf_val is not None else []
            for k_obj, k_cls, v_snap in d_items:
                k_op = ta.cast(Op, g.add(g.arena.alloc(Const, obj=k_obj, type=k_cls)))
                out_ops.append(k_op)
                dargs.append(k_op)
                dargs.append(v_snap)

            vd = ta.cast(Op, g.add(g.arena.alloc(
                VirtualDict,
                args=dargs,
                nullable=(nf_val is not None),
            )))
            out_ops.append(vd)
            if nf_val is None:
                cache[vid] = vd
            self._dom_vr_cache.setdefault(dom_sig, []).append((self._cur_blk, vd))
            return vd

        if isinstance(desc, RecordDesc):
            fvals_r = [_snap_val(fields[('r', k)]) for k in range(desc.nfields)]
            dom_sig = ('record', desc.cls, desc.ctor, nf_val, tuple(fvals_r))
            if (cached := _lookup_dom_vr(dom_sig)) is not None:
                if nf_val is None:
                    cache[vid] = cached
                return cached
            c_cls_r = ta.cast(Op, g.add(g.arena.alloc(Const, obj=desc.cls, type=type)))
            out_ops.append(c_cls_r)
            rargs = [c_cls_r, nf_val, *fvals_r] if nf_val is not None else [c_cls_r, *fvals_r]
            vr = ta.cast(Op, g.add(g.arena.alloc(
                VirtualRecord,
                args=rargs,
                ctor=desc.ctor,
                type=desc.cls,
                owned_mask=0,
                nullable=(nf_val is not None),
            )))
            out_ops.append(vr)
            if nf_val is None:
                cache[vid] = vr
            self._dom_vr_cache.setdefault(dom_sig, []).append((self._cur_blk, vr))
            return vr

        check.isinstance(desc, AllocDesc)
        store_items: list[tuple[int, str, str, Value]] = []
        for fk, slot in fields.items():
            if fk[0] == 'f':
                off = fk[1]
                attr = slot.meta[0] if isinstance(slot.meta, tuple) else ''
                store_items.append((off, 'obj', attr, _snap_val(slot)))
            elif fk[0] == 'm':
                off, mkind = fk[1], fk[2]
                attr = slot.meta if isinstance(slot.meta, str) else ''
                store_items.append((off, mkind, attr, _snap_val(slot)))
        store_items.sort(key=lambda it: it[0])
        alloc_stores = tuple((off, kind, attr) for off, kind, attr, _ in store_items)
        fvals_a = tuple(v for _, _, _, v in store_items)
        dom_sig = ('alloc', desc.cls, alloc_stores, nf_val, fvals_a)
        if (cached := _lookup_dom_vr(dom_sig)) is not None:
            if nf_val is None:
                cache[vid] = cached
            return cached
        c_cls = ta.cast(Op, g.add(g.arena.alloc(Const, obj=desc.cls, type=type)))
        out_ops.append(c_cls)
        a_args = [c_cls, nf_val, *fvals_a] if nf_val is not None else [c_cls, *fvals_a]
        vr_a = ta.cast(Op, g.add(g.arena.alloc(
            VirtualRecord,
            args=a_args,
            ctor=None,
            alloc_stores=alloc_stores,
            type=desc.cls,
            owned_mask=0,
            nullable=(nf_val is not None),
        )))
        out_ops.append(vr_a)
        if nf_val is None:
            cache[vid] = vr_a
        self._dom_vr_cache.setdefault(dom_sig, []).append((self._cur_blk, vr_a))
        return vr_a

    def _build_patched_state(
            self,
            out_ops: list[Op],
            st: FrameState,
            snap: SnapshotReq,
            blk_vr_cache: _VrCache,
    ) -> FrameState:
        vr_cache: dict[VId, Op] = {}
        cur = snap.rewind_state if snap.rewind_state is not None else st
        if snap.escaped_val_repl:
            resolved_erepl = {
                k: self._emit_const_for_sentinel(out_ops, self._resolve(v))
                for k, v in snap.escaped_val_repl.items()
            }
            cur = cur.replaced(resolved_erepl, self._g.arena)

        if snap.strip_drops:
            cur = FrameState(
                cur.instr,
                cur.stack,
                cur.pending,
                cur.live,
                tuple(v for v in cur.drops if v not in snap.strip_drops),
                cur.callee,
            )

        # Group value_snaps by `vid` so aliases share the same `VirtualRecord`/`VirtualTuple` op (preserving identity!)
        by_vid: dict[VId, tuple[set[Value], dict[FieldKey, FieldSlot]]] = {}
        for val, (vid, fields) in snap.value_snaps.items():
            entry = by_vid.get(vid)
            if entry is None:
                by_vid[vid] = ({val}, fields)
            else:
                entry[0].add(val)

        for vid, (targets, fields) in by_vid.items():
            vr_op = self._build_virtual_snapshot_op(
                out_ops, vid, fields, vr_cache, blk_vr_cache, snap.nested_fields,
            )
            cur = replace_virtual_state(cur, targets, vr_op)

        if snap.nullable_snaps:
            n_by_key: dict[tuple[VId, Value], tuple[set[Value], dict[FieldKey, FieldSlot]]] = {}
            for val, (vid, is_n, fields) in snap.nullable_snaps.items():
                nkey = (vid, is_n)
                nentry = n_by_key.get(nkey)
                if nentry is None:
                    n_by_key[nkey] = ({val}, fields)
                else:
                    nentry[0].add(val)
            for (vid, is_n), (targets, fields) in n_by_key.items():
                nvr_op = self._build_virtual_snapshot_op(
                    out_ops, vid, fields, vr_cache, blk_vr_cache, snap.nested_fields, nullable_flag=is_n,
                )
                cur = replace_virtual_state(cur, targets, nvr_op)

        for lidx, (vid, fields, live_flag) in sorted(snap.pending_locals.items()):
            vr_op = self._build_virtual_snapshot_op(
                out_ops, vid, fields, vr_cache, blk_vr_cache, snap.nested_fields,
            )
            add_live: tuple[int, Value] | None = None
            if live_flag is not None:
                if isinstance(live_flag, BoolNot) and live_flag.number < 0:
                    arg = self._resolve(live_flag.args[0])
                    bn = ta.cast(Op, self._g.add(self._g.arena.alloc(BoolNot, args=[arg])))
                    out_ops.append(bn)
                    add_live = (lidx, bn)
                else:
                    add_live = (lidx, self._resolve(live_flag))
            cur = replace_virtual_state(
                cur,
                frozenset(),
                vr_op,
                add_pending=(lidx, vr_op),
                add_live=add_live,
            )

        return cur

    def _apply_snapshot(
            self,
            blk: Block,
            out_ops: list[Op],
            op: Op,
            snap: SnapshotReq,
            blk_vr_cache: _VrCache,
    ) -> None:
        if op.state is None:
            return
        op.state = self._build_patched_state(out_ops, op.state, snap, blk_vr_cache)

    def _apply_term_snapshot(
            self,
            blk: Block,
            out_ops: list[Op],
            term: ta.Any,
            snap: SnapshotReq,
            blk_vr_cache: _VrCache,
    ) -> None:
        ts = term_state_of(term)
        if ts is None:
            return
        if isinstance(term, STATE_TERM_TYPES):
            term.state = self._build_patched_state(out_ops, ts, snap, blk_vr_cache)

    ##
    # Stage 6b / 7 / 8 cleanup passes

    def _cleanup_scalar_box_loads(self, scalar_box_loads: dict[Op, tuple[Block, Value, bool]]) -> None:
        """Delete `BoxInt`/`BoxFloat`/`BoxBool` emitted for `LoadField` of a scalar if all real uses were unboxed."""

        if not scalar_box_loads:
            return
        order = compute_rpo(self._g)
        box_to_raw: dict[Op, tuple[Value, bool]] = {}
        stolen_loads = self._plan.stolen_scalar_box_loads
        for orig_lf, (_, raw_v, is_borrowed) in scalar_box_loads.items():
            bx = self._repl.get(orig_lf)
            if isinstance(bx, (BoxInt, BoxFloat, BoxBool)):
                box_to_raw[bx] = (self._resolve(raw_v), is_borrowed or orig_lf in stolen_loads)
        if not box_to_raw:
            return

        # Count non-kill, non-cold-state uses of each `bx`
        dead_boxes: set[Op] = set(box_to_raw.keys())
        box_kills: dict[Op, list[Op]] = {bx: [] for bx in box_to_raw}
        multi_rel_strips: dict[Op, list[Op]] = {bx: [] for bx in box_to_raw}

        for b in order:
            for phi in b.phis:
                for v in phi.incoming:
                    if isinstance(v, Op) and v in dead_boxes:
                        dead_boxes.discard(v)

            for op in b.ops:
                for a in op.args:
                    if isinstance(a, Op) and a in dead_boxes:
                        if is_single_kill(op, a):
                            box_kills[a].append(op)

                        elif (
                                isinstance(op, Release) and
                                not op.observed and
                                (op.state is None or not any(sv is a for sv in op.state.values()))
                        ):
                            multi_rel_strips[a].append(op)

                        else:
                            dead_boxes.discard(a)

                if op.state is not None:
                    for _, pv in op.state.pending:
                        if isinstance(pv, Op) and pv in dead_boxes:
                            dead_boxes.discard(pv)

                    for _, lv in op.state.live:
                        if isinstance(lv, Op) and lv in dead_boxes:
                            dead_boxes.discard(lv)

            if b.term is not None:
                if not isinstance(b.term, Leave):
                    for v in b.term.operands():
                        if isinstance(v, Op) and v in dead_boxes:
                            dead_boxes.discard(v)

        # Any surviving `Box*` from a `borrowed=True` read or stolen virtual capture has no Close/Release ->
        # manage via `_owned_captures`!
        for bx, (_, needs_close) in box_to_raw.items():
            if needs_close and bx not in dead_boxes:
                self._owned_captures.add(bx)

        if not dead_boxes:
            return

        to_delete: set[Op] = set(dead_boxes)
        rels_to_strip: dict[Op, set[Op]] = {}
        for bx in dead_boxes:
            self._state_unbox_repl[bx] = box_to_raw[bx][0]
            to_delete.update(box_kills[bx])
            for rop in multi_rel_strips[bx]:
                rels_to_strip.setdefault(rop, set()).add(bx)

        for rop, strip_set in rels_to_strip.items():
            rop.args = [a for a in rop.args if a not in strip_set]
            if not rop.args:
                to_delete.add(rop)

        for b in order:
            if any(op in to_delete for op in b.ops):
                b.ops = [op for op in b.ops if op not in to_delete]

    def _cleanup_dead_unwrapped_boxes(self) -> None:
        """
        Delete original `BoxInt`/`BoxFloat`/`BoxBool` ops unwrapped by active virtual objects if no real uses remain.
        """

        cands: dict[Op, Value] = {}
        for vid in self._plan.active_vids:
            for _, bx in self._plan.unwrapped_boxes.get(vid, ()):
                if isinstance(bx, (BoxInt, BoxFloat, BoxBool)):
                    cands[bx] = self._resolve(bx.args[0])
        if not cands:
            return

        order = compute_rpo(self._g)
        dead: set[Op] = set(cands.keys())
        kills: dict[Op, list[Op]] = {bx: [] for bx in cands}

        for b in order:
            for phi in b.phis:
                for v in phi.incoming:
                    if isinstance(v, Op) and v in dead:
                        dead.discard(v)

            for op in b.ops:
                for a in op.args:
                    if isinstance(a, Op) and a in dead:
                        if is_single_kill(op, a):
                            kills[a].append(op)
                        else:
                            dead.discard(a)

                if op.state is not None:
                    for _, pv in op.state.pending:
                        if isinstance(pv, Op) and pv in dead:
                            dead.discard(pv)

                    for _, lv in op.state.live:
                        if isinstance(lv, Op) and lv in dead:
                            dead.discard(lv)

            if b.term is not None and not isinstance(b.term, Leave):
                for v in b.term.operands():
                    if isinstance(v, Op) and v in dead:
                        dead.discard(v)

        if not dead:
            return

        to_del: set[Op] = set(dead)
        for bx in dead:
            self._state_unbox_repl[bx] = cands[bx]
            to_del.update(kills[bx])

        for b in order:
            if any(op in to_del for op in b.ops):
                b.ops = [op for op in b.ops if op not in to_del]

        if self._state_unbox_repl:
            compress_repl(self._state_unbox_repl)

            for b in order:
                for op in b.ops:
                    if op.state is not None:
                        op.state = replace_state_unboxed(op.state, self._state_unbox_repl)

                ts = term_state_of(b.term)
                if ts is not None and isinstance(b.term, STATE_TERM_TYPES):
                    b.term.state = replace_state_unboxed(ts, self._state_unbox_repl)

    def _close_owned_captures(self) -> None:
        """
        Compositional linear SSA liveness cleanup for synthetic owned REF `Phi`s/captures:
        - Adds each live owned capture to `state.drops` on top-level leaving ops/terminators inside its live range.
        - Transitively treats `VirtualRecord`/`VirtualTuple` operands inside `FrameState`s as uses of those leaving ops
          so a capture is NEVER closed before a leaving op that may materialize it.
        - Inserts `Close(v)` at the exact point `v` transitions from live to dead (including `Branch`/`ForIter` edges
          where `v` dies on one outgoing edge, splitting critical edges automatically).
        """

        order = compute_rpo(self._g)
        owned = {v for v in self._owned_captures if not self._is_always_alive_ref(v)}
        if not owned:
            return
        self._idom = dominators(order)

        # Compute def block and backward liveness (live_in / live_out) over `owned`
        def_blk: dict[Value, Block] = {}

        for b in order:
            for phi in b.phis:
                if phi in owned:
                    def_blk[phi] = b

            for op in b.ops:
                if op in owned:
                    def_blk[op] = b

        owned &= set(def_blk.keys())
        if not owned:
            return

        def _collect_owned_uses(vals: ta.Iterable[Value]) -> set[Value]:
            res: set[Value] = set()
            stack = list(vals)
            seen_vr: set[Value] = set()
            while stack:
                v = stack.pop()
                if v in owned:
                    res.add(v)
                elif is_virtual_composite(v) and v not in seen_vr:
                    seen_vr.add(v)
                    stack.extend(v.args)
            return res

        live_in: dict[Block, set[Value]] = {b: set() for b in order}
        live_out: dict[Block, set[Value]] = {b: set() for b in order}

        def _resumed_block_of(st: FrameState | None) -> Block | None:
            if st is None or st.callee is None:
                return None
            rblk = ta.cast(Block, st.callee.chain()[0].resumed)
            return rblk if rblk in live_in else None

        changed = True
        while changed:
            changed = False

            for b in reversed(order):
                out_s: set[Value] = set()
                for s in b.successors():
                    if s not in live_in:
                        continue

                    out_s.update(live_in[s])
                    if s.phis and b in s.preds:
                        pi = s.preds.index(b)

                        for phi in s.phis:
                            inc = phi.incoming[pi]
                            if inc in owned:
                                out_s.add(inc)

                # A leaving/spliced terminator inside a spliced body (`state.callee is not None`) resumes at
                # `outermost.resumed` on normal interpreter finish rather than exiting the outer function: keep
                # any outer-live owned capture needed at `outermost.resumed` live through this block so it is not
                # prematurely `Close`d before leaving (and instead rides in `term.state.drops`, where
                # `resuming._split_drops` keeps it alive on normal resume and closes it only on `raised`/`fo_leave`).
                ts_rblk = _resumed_block_of(term_state_of(b.term))
                if ts_rblk is not None:
                    out_s.update(live_in[ts_rblk])

                out_s = {v for v in out_s if self._doms(def_blk[v], b)}

                cur = set(out_s)
                if b.term is not None:
                    cur.update(_collect_owned_uses(b.term.operands()))

                for op in reversed(b.ops):
                    if op in owned:
                        cur.discard(op)
                    cur.update(_collect_owned_uses(op.operands()))
                    op_rblk = _resumed_block_of(op.state)
                    if op_rblk is not None:
                        cur.update(live_in[op_rblk])

                for phi in b.phis:
                    if phi in owned:
                        cur.discard(phi)

                cur = {v for v in cur if self._doms(def_blk[v], b)}

                if out_s != live_out[b] or cur != live_in[b]:
                    live_out[b] = out_s
                    live_in[b] = cur
                    changed = True

        # Walk each block forward to add `state.drops` on leaving ops/terminators and emit `Close` when dead
        g = self._g

        def _promote_callee_dups(cf: CalleeFrame | None, drop_set: set[Value]) -> CalleeFrame | None:
            if cf is None:
                return None

            new_parent = _promote_callee_dups(cf.parent, drop_set)
            changed_cf = new_parent is not cf.parent
            new_cstack = tuple(
                StackEntry(e.value, e.owned, e.local, True)
                if (e.value in drop_set and not e.owned and not e.dup) else e
                for e in cf.stack
            )
            if new_cstack != cf.stack:
                changed_cf = True
            if not changed_cf:
                return cf

            return CalleeFrame(
                cf.func,
                cf.instr,
                cf.locals,
                new_cstack,
                cf.resumed,
                cf.done,
                cf.window,
                cf.quiet,
                new_parent,
                cf.next_offset,
                cf.push_null,
                cf.ctor_inst,
                cf.discard_result,
            )

        def _owned_on_state(st: FrameState) -> set[Value]:
            # Values already owned by a Python stack slot (caller or any spliced callee) MUST NOT also be added
            # to `state.drops`: on a leave before the stealing capture (e.g. virtual `BuildTuple`), the interpreter
            # stack already owns the value's single refcount, so dropping it too would double-free it!
            out = {e.value for e in st.stack if e.owned}
            cf = st.callee
            while cf is not None:
                for e in cf.stack:
                    if e.owned:
                        out.add(e.value)
                cf = cf.parent
            return out

        edge_closes: list[tuple[Block, Block, list[Value]]] = []
        for b in order:
            # Find last use index in `b` for each owned value live in `b` that is NOT in `live_out[b]`
            last_use: dict[Value, int] = {}
            for j, op in enumerate(b.ops):
                for v in _collect_owned_uses(op.operands()):
                    last_use[v] = j
                op_rblk = _resumed_block_of(op.state)
                if op_rblk is not None:
                    for v in live_in[op_rblk]:
                        if self._doms(def_blk[v], b):
                            last_use[v] = j
            term_uses = _collect_owned_uses(b.term.operands()) if b.term is not None else set()

            cur_live = set(live_in[b]) | {p for p in b.phis if p in owned}
            new_ops: list[Op] = []
            for j, op in enumerate(b.ops):
                # Add currently live owned refs to leaving op's `state.drops` (including spliced ops!)
                if op.state is not None and cur_live:
                    rel_args = set(op.args) if isinstance(op, Release) else ()
                    owned_on_st = _owned_on_state(op.state)

                    add_d = [
                        v for v in cur_live
                        if (
                            v not in op.state.drops and
                            v is not op and
                            v not in rel_args and
                            v not in owned_on_st
                        )
                    ]
                    if add_d:
                        add_d_set = set(add_d)

                        # If a dropped owned capture is also borrowed on `state.stack` (caller or spliced callee),
                        # promote that stack entry to `dup=True` so `_leave` dups it BEFORE `drops` closes it!
                        new_stack = tuple(
                            StackEntry(e.value, e.owned, e.local, True)
                            if (e.value in add_d_set and not e.owned and not e.dup) else e
                            for e in op.state.stack
                        )
                        new_callee = _promote_callee_dups(op.state.callee, add_d_set)

                        op.state = FrameState(
                            op.state.instr,
                            new_stack,
                            op.state.pending,
                            op.state.live,
                            (*op.state.drops, *add_d),
                            new_callee,
                        )

                new_ops.append(op)
                if op in owned:
                    cur_live.add(op)

                # Owned refs explicitly consumed by `release_dtors` at `op` retire here without an extra `Close`!
                if op in self._consumed_at_op:
                    cur_live.difference_update(self._consumed_at_op[op])

                # Close any owned ref whose last use was <= j and is NOT live_out and NOT used by `term`
                for v in list(cur_live):
                    if v not in live_out[b] and v not in term_uses and last_use.get(v, -1) <= j:
                        new_ops.append(ta.cast(Op, g.add(g.arena.alloc(Close, args=[v]))))
                        cur_live.discard(v)

            # Handle terminator drops and outgoing-edge transitions
            term = b.term
            if isinstance(term, (Leave, Raise, ForIter)) and cur_live:
                owned_on_tst = _owned_on_state(term.state)
                add_td = [
                    v for v in cur_live
                    if v not in term.state.drops and v not in owned_on_tst
                ]
                if add_td:
                    add_td_set = set(add_td)
                    new_tstack = tuple(
                        StackEntry(e.value, e.owned, e.local, True)
                        if (e.value in add_td_set and not e.owned and not e.dup) else e
                        for e in term.state.stack
                    )
                    new_tcallee = _promote_callee_dups(term.state.callee, add_td_set)
                    term.state = FrameState(
                        term.state.instr,
                        new_tstack,
                        term.state.pending,
                        term.state.live,
                        (*term.state.drops, *add_td),
                        new_tcallee,
                    )

            if isinstance(term, Return):
                for v in list(cur_live):
                    if v is term.value:
                        if not term.owned:
                            term.owned = True
                        cur_live.discard(v)
                    else:
                        new_ops.append(ta.cast(Op, g.add(g.arena.alloc(Close, args=[v]))))
                        cur_live.discard(v)

            elif isinstance(term, Jump):
                s = term.target
                xf: ta.AbstractSet[Value] = self._transferred_on_edge.get((b, s), frozenset())
                s_in: ta.AbstractSet[Value] = live_in.get(s, frozenset())
                s_phi_uses: set[Value] = set()
                if s.phis and b in s.preds:
                    pi = s.preds.index(b)
                    s_phi_uses = {phi.incoming[pi] for phi in s.phis if phi.incoming[pi] in owned}
                for v in list(cur_live):
                    if v not in s_in and v not in xf and v not in s_phi_uses:
                        new_ops.append(ta.cast(Op, g.add(g.arena.alloc(Close, args=[v]))))
                        cur_live.discard(v)

            elif isinstance(term, (Branch, ForIter, Send)) and cur_live:
                for s in set(term.successors()):
                    xf_s: ta.AbstractSet[Value] = self._transferred_on_edge.get((b, s), frozenset())
                    s_in_s: ta.AbstractSet[Value] = live_in.get(s, frozenset())
                    s_phi_s: set[Value] = set()
                    if s.phis and b in s.preds:
                        pi_s = s.preds.index(b)
                        s_phi_s = {phi.incoming[pi_s] for phi in s.phis if phi.incoming[pi_s] in owned}
                    dying = [v for v in cur_live if v not in s_in_s and v not in xf_s and v not in s_phi_s]
                    if dying:
                        edge_closes.append((b, s, dying))

            b.ops = new_ops

        # Emit per-edge `Close` ops on multi-successor edges where an owned capture died on one arm
        for b, s, dying in edge_closes:
            if s.ops and isinstance(s.ops[0], Resumed):
                # Never emit a fake-edge `Close` into a `Resumed` block (`Branch(True) -> Resumed` is never taken;
                # any live owned capture inside the spliced body is already closed via `op.state.drops` on leave,
                # and `Resumed` must remain `s.ops[0]`!).
                continue

            if len(s.preds) == 1 and s.preds[0] is b:
                prefix_c = [ta.cast(Op, g.add(g.arena.alloc(Close, args=[v]))) for v in dying]
                s.ops = prefix_c + s.ops
            else:
                eb = _split_edge(g, b, s)
                eb.ops = [ta.cast(Op, g.add(g.arena.alloc(Close, args=[v]))) for v in dying]


def commit_plan(graph: Graph, plan: PeaPlan) -> bool:
    return _Committer(graph, plan).commit()
