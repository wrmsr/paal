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
from ....ir.graphs import Graph
from ....ir.graphs import Leave
from ....ir.graphs import Return
from ....ir.graphs import dominators
from ....ir.ops import BoxBool
from ....ir.ops import BoxFloat
from ....ir.ops import BoxInt
from ....ir.ops import BuildTuple
from ....ir.ops import CallBound
from ....ir.ops import CallKnown
from ....ir.ops import Close
from ....ir.ops import Const
from ....ir.ops import ConstBool
from ....ir.ops import ConstFloat
from ....ir.ops import ConstInt
from ....ir.ops import Dup
from ....ir.ops import ExtractOut
from ....ir.ops import IsNone
from ....ir.ops import LoadLocal
from ....ir.ops import MaterializeLocal
from ....ir.ops import Null
from ....ir.ops import Op
from ....ir.ops import Release
from ....ir.ops import StoreField
from ....ir.ops import StoreLocal
from ....ir.ops import SwapLocal
from ....ir.ops import UnboxFloat
from ....ir.ops import UnboxInt
from ....ir.ops import is_s59_int
from ....ir.ops import unpack_unboxed_sig_full
from ....ir.reps import Rep
from ....ir.states import FrameState
from ....ir.values import Phi
from ....ir.values import Value
from ....matching import CompiledMatcher
from ..common import compress_repl
from ..common import compute_rpo
from ..common import replace_state_unboxed
from ..common import term_state_of
from .commitliveness import cleanup_dead_unwrapped_boxes
from .commitliveness import cleanup_scalar_box_loads
from .commitliveness import close_owned_captures
from .commitliveness import ensure_no_critical_preds
from .commitsnap import VrCache as _VrCache
from .commitsnap import apply_snapshot
from .commitsnap import apply_term_snapshot
from .commitsnap import build_patched_state
from .commitsnap import emit_mat_request
from .commitsnap import emit_record_guards
from .effects import FoldOp
from .effects import MatRequest
from .effects import PeaPlan
from .effects import ResumedCut
from .effects import SnapshotReq
from .effects import SyntheticPhi
from .foldoprules import FoldApplyCtx
from .foldoprules import default_fold_op_matcher
from .model import RecordDesc
from .model import VId


##


def _clone_prefix_op(graph: Graph, op: Op, repl: ta.Mapping[Value, Value]) -> Op:
    """Clone a simple prefix op (`LoadLocal`, `Const`, `Null`, `SwapLocal`, `StoreLocal`, `Close`, `Release`)."""

    new_args = [repl.get(a, a) for a in op.args]
    new_state = op.state.replaced(repl) if op.state is not None else None
    if isinstance(op, LoadLocal):
        return ta.cast(Op, graph.add(LoadLocal(index=op.index, type=op.type)))

    if isinstance(op, Const):
        return ta.cast(Op, graph.add(Const(obj=op.obj, type=op.type)))

    if isinstance(op, Null):
        return ta.cast(Op, graph.add(Null()))

    if isinstance(op, SwapLocal):
        return ta.cast(Op, graph.add(SwapLocal(index=op.index, args=new_args, type=op.type)))

    if isinstance(op, StoreLocal):
        return ta.cast(Op, graph.add(StoreLocal(index=op.index, args=new_args)))

    if isinstance(op, Close):
        return ta.cast(Op, graph.add(Close(args=new_args)))

    if isinstance(op, Release):
        return ta.cast(Op, graph.add(Release(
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
            if (
                isinstance(op, LoadLocal) and
                0 <= op.index < graph.argcount and
                op.index not in written_locals
            )
        }

        # Active allocation ops to delete/replace (first/original vid wins over any merged synthetic vid)
        all_ops = self._all_ops()
        self._active_alloc_ops: dict[Op, VId] = {}
        for vid, desc in plan.descs.items():
            if vid in plan.active_vids and desc.alloc_op in all_ops:
                self._active_alloc_ops.setdefault(desc.alloc_op, vid)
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
            op = ta.cast(Op, self._g.add(ConstBool(value=v.value)))
            blk_ops.append(op)
            return op

        if isinstance(v, ConstInt):
            op = ta.cast(Op, self._g.add(ConstInt(value=v.value)))
            blk_ops.append(op)
            return op

        if isinstance(v, ConstFloat):
            op = ta.cast(Op, self._g.add(ConstFloat(obj=v.obj)))
            blk_ops.append(op)
            return op

        if isinstance(v, Const):
            op = ta.cast(Op, self._g.add(Const(obj=v.obj, type=v.type)))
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
                d = ta.cast(Op, self._g.add(Dup(args=[v], type=v.type)))
                blk_ops.append(d)
                return d
            return v

        if isinstance(v, Const):
            if target_rep is Rep.INT and type(v.obj) is int:
                ci = ta.cast(Op, self._g.add(ConstInt(value=v.obj)))
                blk_ops.append(ci)
                return ci

            if target_rep is Rep.FLOAT and type(v.obj) is float:
                cf = ta.cast(Op, self._g.add(ConstFloat(obj=v.obj)))
                blk_ops.append(cf)
                return cf

            if target_rep is Rep.BOOL and type(v.obj) is bool:
                cb = ta.cast(Op, self._g.add(ConstBool(value=v.obj)))
                blk_ops.append(cb)
                return cb

        if target_rep is Rep.REF:
            if v.rep is Rep.INT:
                bx = ta.cast(Op, self._g.add(BoxInt(args=[v], type=int)))
                blk_ops.append(bx)
                return bx

            if v.rep is Rep.FLOAT:
                bx = ta.cast(Op, self._g.add(BoxFloat(args=[v], type=float)))
                blk_ops.append(bx)
                return bx

            if v.rep is Rep.BOOL:
                bx = ta.cast(Op, self._g.add(BoxBool(args=[v], type=bool)))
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
                edge_remaps[sp.block] = ensure_no_critical_preds(g, sp.block)

            phi = ta.cast(Phi, g.add(Phi(incoming=[], rep=sp.rep, type=sp.type)))
            sp.resolved = phi
            sp.block.phis.append(phi)
            self._repl[sp.placeholder] = phi
            active_sphis.append(sp)

        for mr in plan.mat_requests:
            if mr.before_op is None and mr.edge_target is not None and len(mr.block.successors()) > 1:
                if mr.edge_target not in edge_remaps:
                    edge_remaps[mr.edge_target] = ensure_no_critical_preds(g, mr.edge_target)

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
                            dup_p = ta.cast(Op, g.add(Dup(args=[rv], type=rv.type)))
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
                            dup_c = ta.cast(Op, g.add(Dup(args=[rv], type=rv.type)))
                            new_ops.append(dup_c)
                            self._repl[cap_ph] = dup_c
                            self._owned_captures.add(dup_c)

                if op in self._active_alloc_ops:
                    vid = self._active_alloc_ops[op]
                    desc = plan.descs[vid]
                    if getattr(desc, 'from_call', False):
                        if op in arg_rewrites_by_op:
                            for ai, new_v in arg_rewrites_by_op[op]:
                                op.args[ai] = self._emit_const_for_sentinel(new_ops, self._resolve(new_v))
                        if op in snaps_by_op:
                            self._apply_snapshot(cur_blk, new_ops, op, snaps_by_op[op], blk_vr_cache)
                        self._commit_multi_ret_call(new_ops, op, desc)
                        continue
                    if isinstance(desc, RecordDesc):
                        self._emit_record_guards(new_ops, desc, op, snaps_by_op.get(op), blk_vr_cache)
                    deleted_ops.add(op)
                    continue

                fo_opt = folds_by_op.get(op)
                if fo_opt is not None:
                    cur_blk, new_ops = self._apply_fold_op(
                        cur_blk,
                        new_ops,
                        op,
                        fo_opt,
                        snaps_by_op.get(op),
                        deleted_ops,
                        releases_at_op.get(op, ()),
                        blk_vr_cache,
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
            p_cold.term = Leave(state=cut_state)

        elif cut.mode == 'is_none_branch':
            b_none, cold_v = cut.extra
            rel_nn = check.isinstance(cut.leave_op, Release)
            rel_st = check.not_none(rel_nn.state)
            is_n = ta.cast(Op, g.add(IsNone(args=[cold_v])))
            p_cold.ops.append(is_n)
            b_cold_nn = g.new_block(note='cold_not_none')
            b_cold_nn.ops.append(ta.cast(Op, g.add(Release(
                args=[cold_v],
                at=rel_nn.at,
                state=rel_st,
                quiet=rel_nn.quiet,
                observed=rel_nn.observed,
            ))))
            b_cold_nn.term = Leave(state=rel_st)
            p_cold.term = Branch(cond=is_n, then=b_none, orelse=b_cold_nn)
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
            leave_st = leave_op_state.replaced(cold_repl)
            p_cold.term = Leave(state=leave_st)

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

    # Stage 4 helpers: multi-return call commit, guards, folds, materializations, snapshots

    def _commit_multi_ret_call(
            self,
            out_ops: list[Op],
            op: Op,
            desc: ta.Any,
    ) -> None:
        g = self._g
        call_op = check.isinstance(op, (CallKnown, CallBound))
        sig = call_op.ret_ub_sig
        shape = check.not_none(call_op.ret_shape)
        info = unpack_unboxed_sig_full(sig)
        arg_start = (1 if call_op.has_self else 2) if isinstance(call_op, CallKnown) else 1
        ub_state = call_op.state

        for arg_i in range(info.nparams):
            pos = arg_start + arg_i
            a = self._resolve(call_op.args[pos])
            if (info.arg_int_mask >> arg_i) & 1:
                if a.rep is Rep.INT or (isinstance(a, Const) and is_s59_int(a.obj)):
                    new_a: Value = a
                elif isinstance(a, BoxInt) or (
                    isinstance(a, MaterializeLocal) and len(a.args) == 1 and a.args[0].rep is Rep.INT
                ):
                    new_a = self._resolve(a.args[0])
                else:
                    ub_i = ta.cast(Op, g.add(UnboxInt(args=[a], state=ub_state)))
                    out_ops.append(ub_i)
                    new_a = ub_i
                call_op.args[pos] = new_a
            elif (info.arg_float_mask >> arg_i) & 1:
                if a.rep is Rep.FLOAT or (isinstance(a, Const) and type(a.obj) is float):
                    new_a = a
                elif isinstance(a, BoxFloat) or (
                    isinstance(a, MaterializeLocal) and len(a.args) == 1 and a.args[0].rep is Rep.FLOAT
                ):
                    new_a = self._resolve(a.args[0])
                else:
                    ub_f = ta.cast(Op, g.add(UnboxFloat(args=[a], state=ub_state)))
                    out_ops.append(ub_f)
                    new_a = ub_f
                call_op.args[pos] = new_a

        call_op.unboxed_sig = sig
        call_op.rep = Rep.INT
        call_op.type = None
        if shape.kind == 'record':
            g.pins.append(shape)
        out_ops.append(call_op)

        out_reps = shape.out_reps
        out_phs = desc.out_placeholders
        for k, (rep, ph) in enumerate(zip(out_reps, out_phs, strict=True)):
            ext = ta.cast(Op, g.add(ExtractOut(index=k, rep=rep, args=[call_op])))
            out_ops.append(ext)
            self._repl[ph] = ext
            if rep is Rep.REF:
                self._owned_captures.add(ext)

    def _emit_record_guards(
            self,
            out_ops: list[Op],
            desc: RecordDesc,
            cr: Op,
            snap: SnapshotReq | None,
            blk_vr_cache: _VrCache,
    ) -> None:
        emit_record_guards(self, out_ops, desc, cr, snap, blk_vr_cache)

    def _emit_mat_request(
            self,
            blk: Block,
            out_ops: list[Op],
            mr: MatRequest,
            blk_vr_cache: _VrCache,
    ) -> None:
        emit_mat_request(self, blk, out_ops, mr, blk_vr_cache)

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
                out_ops.append(ta.cast(Op, g.add(Close(args=[rv]))))

        fctx = FoldApplyCtx(self, cur_blk, out_ops, op, snap, deleted_ops, blk_vr_cache)
        ffn = self._fold_table.get(fo.kind) or self._fold_fallback
        return check.not_none(check.not_none(ffn)(fctx, fo))

    def _build_patched_state(
            self,
            out_ops: list[Op],
            st: FrameState,
            snap: SnapshotReq,
            blk_vr_cache: _VrCache,
    ) -> FrameState:
        return build_patched_state(self, out_ops, st, snap, blk_vr_cache)

    def _apply_snapshot(
            self,
            blk: Block,
            out_ops: list[Op],
            op: Op,
            snap: SnapshotReq,
            blk_vr_cache: _VrCache,
    ) -> None:
        apply_snapshot(self, blk, out_ops, op, snap, blk_vr_cache)

    def _apply_term_snapshot(
            self,
            blk: Block,
            out_ops: list[Op],
            term: ta.Any,
            snap: SnapshotReq,
            blk_vr_cache: _VrCache,
    ) -> None:
        apply_term_snapshot(self, blk, out_ops, term, snap, blk_vr_cache)

    # Stage 6b / 7 / 8 cleanup passes

    def _cleanup_scalar_box_loads(self, scalar_box_loads: dict[Op, tuple[Block, Value, bool]]) -> None:
        cleanup_scalar_box_loads(self, scalar_box_loads)

    def _cleanup_dead_unwrapped_boxes(self) -> None:
        cleanup_dead_unwrapped_boxes(self)

    def _close_owned_captures(self) -> None:
        close_owned_captures(self)


def commit_plan(graph: Graph, plan: PeaPlan) -> bool:
    return _Committer(graph, plan).commit()
