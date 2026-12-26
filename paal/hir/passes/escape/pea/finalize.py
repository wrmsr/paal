"""Plan finalization, benefit pruning, and universal `VId`-ownership abort-propagation fixpoint for PEA."""
import ctypes as ct
import typing as ta

from ..... import _rt
from ....ir.graphs import Block
from ....ir.graphs import Branch
from ....ir.graphs import Leave
from ....ir.graphs import Raise
from ....ir.graphs import Return
from ....ir.graphs import Send
from ....ir.graphs import Yield
from ....ir.ops import Close
from ....ir.ops import Dup
from ....ir.ops import Op
from ....ir.ops import Release
from ....ir.ops import StoreField
from ....ir.ops import StoreLocal
from ....ir.ops import StoreMember
from ....ir.ops import SwapLocal
from ....ir.states import FrameState
from ....ir.values import Phi
from ....ir.values import Value
from ..common import term_state_of
from .cfgindex import PeaCfgIndex
from .effectlog import PeaEffectLog
from .effects import FoldOp
from .effects import MatRequest
from .effects import PeaPlan
from .effects import ResumedCut
from .effects import SnapshotReq
from .effects import SyntheticPhi
from .model import AllocDesc
from .model import FieldKey
from .model import FieldSlot
from .model import ObjectDesc
from .model import VId
from .tracker import PeaEscapeTracker
from .vtable import VirtualObjectTable


##


_LL = _rt.get_ll_layout()
_ROTE = _rt.get_rote_layout()
_TPFLAGS_INLINE_REQ: int = (
    _ROTE['tpflags_heaptype'] |
    _ROTE['tpflags_inline_values'] |
    _ROTE['tpflags_managed_dict']
)


def _cls_has_inline_values(cls: type) -> bool:
    flags = ct.c_ulong.from_address(id(cls) + _LL['type_flags_offset']).value
    if (flags & _TPFLAGS_INLINE_REQ) != _TPFLAGS_INLINE_REQ:
        return False
    return bool(ct.c_void_p.from_address(id(cls) + _ROTE['heaptype_cached_keys_offset']).value)


def _iter_fold_extra_values(extra: ta.Any) -> ta.Iterator[Value]:
    if isinstance(extra, Value):
        yield extra
    elif isinstance(extra, (tuple, list)):
        for item in extra:
            if isinstance(item, Value):
                yield item
            elif isinstance(item, (tuple, list)):
                for sub in item:
                    if isinstance(sub, Value):
                        yield sub


class _PlanFinalizer:
    """Short-lived collaborator that prunes unprofitable `VId`s, runs abort propagation, and builds `PeaPlan`."""

    def __init__(
            self,
            cfg: PeaCfgIndex,
            vtable: VirtualObjectTable,
            tracker: PeaEscapeTracker,
            effects: PeaEffectLog,
    ) -> None:
        super().__init__()

        self._cfg = cfg
        self._vtable = vtable
        self._tracker = tracker
        self._effects = effects
        self.plan = PeaPlan(
            descs=dict(vtable.descs),
            placeholders=dict(effects.placeholders),
            unwrapped_boxes=dict(tracker.unwrapped_boxes),
        )
        self.active: set[VId] = set()

        # Precompute transitive derived-vid family for each vid (compatible merges / nullables).
        derived_children: dict[VId, list[VId]] = {}
        for d_vid, s_vids in tracker.coupled_vids:
            for src_v in s_vids:
                derived_children.setdefault(src_v, []).append(d_vid)
        self._derived_children = derived_children

        # Precompute placeholder -> owning VId map (`MatRequest`, `SyntheticPhi`, `Dup` capture, and `MultiRet` outs).
        self._ph_owner: dict[Value, VId] = {
            ph: src_rec.vid
            for ph, src_rec in effects.placeholders.items()
            if src_rec.vid is not None
        } | {
            cap_ph: c_vid
            for b in cfg.order
            for c_vid, _, _, _, cap_ph in effects.block_captures.get(b, ())
            if cap_ph.number < 0
        } | {
            out_ph: o_vid
            for o_vid, o_desc in vtable.descs.items()
            for out_ph in getattr(o_desc, 'out_placeholders', ())
            if out_ph.number < 0
        }

    def _cut_active(self, cut: ResumedCut) -> bool:
        if cut.vids:
            return any(v in self.active for v in cut.vids)
        return cut.vid in self.active

    def _abort(self, vid: VId, *, root: bool = False) -> bool:
        if vid not in self.active:
            return False
        self.active.discard(vid)
        self.plan.aborted_vids.add(vid)
        if root:
            self.plan.root_aborted_vids.add(vid)
        return True

    def _vid_family(self, root: VId) -> set[VId]:
        fam = {root}
        stk = [root]
        while stk:
            cur_v = stk.pop()
            for ch_v in self._derived_children.get(cur_v, ()):
                if ch_v not in fam:
                    fam.add(ch_v)
                    stk.append(ch_v)
        return fam

    def _val_has_dead_ph(self, v: Value | None) -> bool:
        if v is None:
            return False
        if v in self._ph_owner and self._ph_owner[v] not in self.active:
            return True
        if isinstance(v, Op):
            return any(a in self._ph_owner and self._ph_owner[a] not in self.active for a in v.args)
        return False

    ##
    # Phase 1: Initial benefit pruning & borrow/destructor safety checks

    def _borrowed_locals_ok(self, vid: VId) -> bool:
        """Verify no borrowed local backing `vid` (or a derived vid) is overwritten while virtual."""

        cfg = self._cfg
        tr = self._tracker
        eff = self._effects
        if vid not in tr.vid_borrowed_locals:
            return True
        fam = self._vid_family(vid)
        for lidx_b, _, _, _, _ in tr.vid_borrowed_locals[vid]:
            for wb in cfg.local_write_blocks.get(lidx_b, ()):
                in_st = eff.in_states.get(wb)
                if in_st is None:
                    continue
                if any(
                    ((ost_w := in_st.objects.get(fv)) is not None and ost_w.kind == 'virtual') or
                    any(ne.vid == fv for ne in in_st.nullables.values()) or
                    any(lb.vid == fv for lb in in_st.locals_.values())
                    for fv in fam
                ):
                    return False
        return True

    def _dtor_caps_ok(self, vid: VId, desc: ObjectDesc) -> bool:
        """
        Verify any vid holding potentially-finalizable captured fields preserves exact `__del__` timing along every
        normal return path from `desc.alloc_block`: every path either hits a single explicit `release_dtors` site
        (`rel_blks`) or transfers every live captured field into a deferred heap materialization (`vid_mats`)
        before the capture is closed (`rc >= 2 -> rc >= 1`).
        """

        cfg = self._cfg
        tr = self._tracker
        eff = self._effects
        proven_nofin = tr.vid_proven_nofin_caps.get(vid, ())
        rem_dtor_caps = [c for c in tr.vid_dtor_caps.get(vid, ()) if c not in proven_nofin]
        if not rem_dtor_caps:
            return True

        vid_mats = [
            mr
            for b in cfg.order
            for mr in eff.block_mats.get(b, ())
            if mr.vid == vid
        ]
        rel_blks = tr.vid_dtor_rel_blocks.get(vid) or set()
        if not rel_blks:
            return False

        alloc_loops = cfg.block_loops.get(desc.alloc_block, set())
        uncond_mat_blks: set[Block] = set()
        mat_edges: set[tuple[Block, Block]] = set()
        for mr in vid_mats:
            if cfg.block_loops.get(mr.block, set()) != alloc_loops:
                return False
            mr_vals = {sl.val for sl in mr.fields.values()}
            for cap_v in rem_dtor_caps:
                cap_def = cfg.def_block.get(cap_v)
                if (cap_def is None or cfg.doms(cap_def, mr.block)) and cap_v not in mr_vals:
                    return False
            if mr.edge_target is None:
                uncond_mat_blks.add(mr.block)
            else:
                mat_edges.add((mr.block, mr.edge_target))

        # 1. Verify no normal Return/Yield/Send path from `desc.alloc_block` bypasses both `rel_blks` and `vid_mats`.
        seen_d: set[Block] = {desc.alloc_block}
        work_d: list[Block] = [desc.alloc_block]
        while work_d:
            cur_d = work_d.pop()
            if cur_d in rel_blks or cur_d in uncond_mat_blks:
                continue
            t_d = cur_d.term
            if isinstance(t_d, (Return, Yield, Send)):
                return False
            if isinstance(t_d, (Leave, Raise)) or t_d is None:
                continue
            for s_d in t_d.successors():
                if (cur_d, s_d) in mat_edges:
                    continue
                if s_d not in seen_d:
                    seen_d.add(s_d)
                    work_d.append(s_d)

        # 2. Verify strict mutual exclusion between `rel_blks` and `vid_mats` within the same allocation
        # lifetime (stopping at `desc.alloc_block` so loop back-edges to a fresh iteration aren't flagged):
        # no path may release twice, release then materialize, or materialize then release.
        mat_edge_srcs = {src for src, _ in mat_edges}
        if any(rb in uncond_mat_blks or rb in mat_edge_srcs for rb in rel_blks):
            return False

        for rb in rel_blks:
            seen_r: set[Block] = set()
            work_r = list(rb.successors())
            while work_r:
                cur_r = work_r.pop()
                if cur_r is desc.alloc_block:
                    continue
                if cur_r in rel_blks or cur_r in uncond_mat_blks:
                    return False
                if cur_r not in seen_r:
                    seen_r.add(cur_r)
                    for succ_r in cur_r.successors():
                        if (cur_r, succ_r) in mat_edges:
                            return False
                        work_r.append(succ_r)

        mat_after_starts: list[Block] = list(uncond_mat_blks)
        for _, dst_m in mat_edges:
            if dst_m is not desc.alloc_block:
                if dst_m in rel_blks:
                    return False
                mat_after_starts.append(dst_m)
        if mat_after_starts:
            seen_m: set[Block] = set()
            work_m: list[Block] = []
            for ms in mat_after_starts:
                if ms in uncond_mat_blks:
                    work_m.extend(ms.successors())
                else:
                    work_m.append(ms)
            while work_m:
                cur_m = work_m.pop()
                if cur_m is desc.alloc_block:
                    continue
                if cur_m in rel_blks:
                    return False
                if cur_m not in seen_m:
                    seen_m.add(cur_m)
                    work_m.extend(cur_m.successors())

        return True

    def _select_initial_active(self) -> None:
        cfg = self._cfg
        vt = self._vtable
        tr = self._tracker
        eff = self._effects
        for vid, desc in vt.descs.items():
            if (
                vid in tr.never_virtual_vids or
                not self._borrowed_locals_ok(vid) or
                not self._dtor_caps_ok(vid, desc) or
                (tr.escaped_at_def_only.get(vid, False) and vid not in tr.folded_vids)
            ):
                self.plan.aborted_vids.add(vid)
                continue

            vid_mats = [
                mr
                for b in cfg.order
                for mr in eff.block_mats.get(b, ())
                if mr.vid == vid
            ]
            # Never re-materialize a pre-existing virtual object inside a `Resumed` block.
            if any(mr.block in tr.resumed_blocks and mr.block is not desc.alloc_block for mr in vid_mats):
                self.plan.aborted_vids.add(vid)
                continue

            has_mat_in_alloc = any(mr.block is desc.alloc_block for mr in vid_mats)
            has_meaningful_fold = any(
                fo.vid == vid and
                (
                    fo.kind != 'delete' or
                    not isinstance(fo.op, (StoreField, StoreMember, StoreLocal, SwapLocal, Dup))
                )
                for b in cfg.order
                for fo in eff.block_folds.get(b, ())
            )
            if has_mat_in_alloc and not has_meaningful_fold:
                self.plan.aborted_vids.add(vid)
                continue

            if vid_mats and getattr(desc, 'from_call', False):
                # Multi-return call specialization only pays off when allocation is eliminated on >=1 normal path;
                # if every path materializes it, keep the regular boxed frameless call with zero regression!
                if not self._has_non_mat_return_path(desc.alloc_block, vid_mats):
                    self.plan.aborted_vids.add(vid)
                    continue

            if vid_mats and isinstance(desc, AllocDesc):
                # If every normal return path still materializes an `AllocDesc`, sinking `AllocInstance` +
                # `StoreField`s across spliced constructors/methods bloats `VirtualRecord` deopt snapshots
                # without eliminating any heap allocation unless PEA folded an actual read/query.
                has_value_fold = any(
                    fo.vid == vid and fo.kind not in ('delete', 'strip_release', 'release_dtors')
                    for b in cfg.order
                    for fo in eff.block_folds.get(b, ())
                )
                if not has_value_fold and not self._has_non_mat_return_path(desc.alloc_block, vid_mats):
                    self.plan.aborted_vids.add(vid)
                    continue

            has_mat_elsewhere = any(
                mr.block is not desc.alloc_block or mr.before_op is not None
                for mr in vid_mats
            )
            if vid in tr.folded_vids or not vid_mats or has_mat_elsewhere:
                self.active.add(vid)
            else:
                self.plan.aborted_vids.add(vid)

        self.plan.root_aborted_vids.update(self.plan.aborted_vids)

    @staticmethod
    def _has_non_mat_return_path(alloc_block: Block, vid_mats: list[MatRequest]) -> bool:
        uncond_mat_blks = {mr.block for mr in vid_mats if mr.edge_target is None}
        mat_edges = {(mr.block, mr.edge_target) for mr in vid_mats if mr.edge_target is not None}
        seen: set[Block] = {alloc_block}
        work: list[Block] = [alloc_block]
        while work:
            cur = work.pop()
            if cur in uncond_mat_blks:
                continue
            t = cur.term
            if isinstance(t, (Return, Yield, Send)):
                return True
            if isinstance(t, (Leave, Raise)) or t is None:
                continue
            for s in t.successors():
                if (cur, s) in mat_edges:
                    continue
                if s not in seen:
                    seen.add(s)
                    work.append(s)
        return False

    ##
    # Phase 2: Universal abort-propagation fixpoint

    def _propagate_snap_dead_placeholders(self, sn: SnapshotReq) -> bool:
        changed = False
        for v_s, flds in sn.value_snaps.values():
            if v_s in self.active and any(self._val_has_dead_ph(sl.val) for sl in flds.values()):
                if self._abort(v_s):
                    changed = True
        for v_p, flds, lf in sn.pending_locals.values():
            if (
                v_p in self.active and
                (self._val_has_dead_ph(lf) or any(self._val_has_dead_ph(sl.val) for sl in flds.values()))
            ):
                if self._abort(v_p):
                    changed = True
        for v_n, is_n, flds in sn.nullable_snaps.values():
            if (
                v_n in self.active and
                (self._val_has_dead_ph(is_n) or any(self._val_has_dead_ph(sl.val) for sl in flds.values()))
            ):
                if self._abort(v_n):
                    changed = True
        for v_nf, flds in sn.nested_fields.items():
            if v_nf in self.active and any(self._val_has_dead_ph(sl.val) for sl in flds.values()):
                if self._abort(v_nf):
                    changed = True
        return changed

    def _propagate_couplings_and_placeholders(self) -> bool:
        cfg = self._cfg
        tr = self._tracker
        eff = self._effects
        changed = False

        for derived_vid, src_vids in tr.coupled_vids:
            if derived_vid in self.active and any(sv not in self.active for sv in src_vids):
                if self._abort(derived_vid):
                    changed = True

        for b in cfg.order:
            for derived_vid, src_vids in eff.block_merge_couplings.get(b, ()):
                if derived_vid in self.active and any(sv not in self.active for sv in src_vids):
                    if self._abort(derived_vid):
                        changed = True
                elif derived_vid not in self.active:
                    for src_v in src_vids:
                        if self._abort(src_v):
                            changed = True

        for b in cfg.order:
            for mr in eff.block_mats.get(b, ()):
                if mr.vid in self.active and any(self._val_has_dead_ph(sl.val) for sl in mr.fields.values()):
                    if self._abort(mr.vid):
                        changed = True

            for fo in eff.block_folds.get(b, ()):
                if fo.vid is not None and fo.vid in self.active and (
                    self._val_has_dead_ph(fo.val) or
                    any(self._val_has_dead_ph(ev) for ev in _iter_fold_extra_values(fo.extra))
                ):
                    if self._abort(fo.vid):
                        changed = True

            for sp in eff.block_phis.get(b, ()):
                if (
                    sp.vid is not None and
                    sp.vid in self.active and
                    any(self._val_has_dead_ph(iv) for _, iv in sp.incoming)
                ):
                    if self._abort(sp.vid):
                        changed = True

            for lem in eff.block_exit_mats.get(b, ()):
                if lem.vid in self.active and (
                    self._val_has_dead_ph(lem.live_flag) or
                    any(self._val_has_dead_ph(sl.val) for sl in lem.fields.values())
                ):
                    if self._abort(lem.vid):
                        changed = True

            for sn in eff.block_snaps.get(b, ()):
                if self._propagate_snap_dead_placeholders(sn):
                    changed = True

            for rw_vid, _, _, nv in eff.block_arg_rewrites.get(b, ()):
                if rw_vid is not None and rw_vid in self.active and self._val_has_dead_ph(nv):
                    if self._abort(rw_vid):
                        changed = True

            for t_vid, _, nv, _ in eff.block_term_rewrites.get(b, ()):
                if t_vid is not None and t_vid in self.active and self._val_has_dead_ph(nv):
                    if self._abort(t_vid):
                        changed = True

            for p_vid, _, _, nv, _ in eff.block_phi_rewrites.get(b, ()):
                if p_vid in self.active and self._val_has_dead_ph(nv):
                    if self._abort(p_vid):
                        changed = True

        return changed

    def _build_deleted_value_owners(self) -> tuple[dict[Value, VId], set[Phi]]:
        cfg = self._cfg
        vt = self._vtable
        tr = self._tracker
        eff = self._effects
        del_val_owner: dict[Value, VId] = {}
        for vid in self.active:
            del_val_owner[vt.descs[vid].alloc_op] = vid

        active_dead_phis: set[Phi] = set()
        for b in cfg.order:
            for fo in eff.block_folds.get(b, ()):
                if fo.vid is not None and fo.vid in self.active:
                    if fo.kind == 'delete':
                        del_val_owner[fo.op] = fo.vid
                    elif fo.kind == 'nested_alias' and fo.extra[0] in self.active:
                        del_val_owner[fo.op] = fo.vid

            for dp_vid, _, dp_phi in eff.block_dead_phis.get(b, ()):
                if dp_vid in self.active:
                    del_val_owner[dp_phi] = dp_vid
                    active_dead_phis.add(dp_phi)

        for cut in tr.resumed_cuts.values():
            if self._cut_active(cut) and len(cut.b_join.preds) == 2 and cut.join_phi is not None:
                owner_v = next((v for v in (cut.vids or (cut.vid,)) if v in self.active), cut.vid)
                del_val_owner[cut.join_phi] = owner_v
                active_dead_phis.add(cut.join_phi)

        return del_val_owner, active_dead_phis

    def _check_borrows_resumed_and_mutations(
            self,
            active_cut_preds: set[Block],
            del_val_owner: dict[Value, VId],
    ) -> bool:
        cfg = self._cfg
        vt = self._vtable
        tr = self._tracker
        changed = False

        # Verify every local-backed borrow's backing `StoreLocal`/`SwapLocal` was NOT itself deleted.
        for b_vid in list(self.active):
            if b_vid in tr.vid_borrowed_locals:
                if any(sop_b in del_val_owner for _, _, sop_b, _, _ in tr.vid_borrowed_locals[b_vid]):
                    if self._abort(b_vid):
                        changed = True

        # Verify no active `ResumedCut`'s `Leave` state references a deleted value owned by an active vid.
        for cut in tr.resumed_cuts.values():
            if not self._cut_active(cut):
                continue

            cut_st: FrameState | None = None
            c_repl: dict[Value, Value] = {}
            if cut.mode == 'cut' and cut.cut_idx < len(cut.p_cold.ops):
                cut_st = cut.p_cold.ops[cut.cut_idx].state
            elif cut.leave_op is not None:
                cut_st = cut.leave_op.state
                if cut.mode != 'is_none_branch' and cut.p_cold in cut.b_join.preds:
                    c_idx = cut.b_join.preds.index(cut.p_cold)
                    c_repl = {q: q.incoming[c_idx] for q in cut.b_join.phis}

            if cut_st is not None:
                for sv in cut_st.values():
                    if sv is cut.join_phi and cut.mode != 'cut':
                        continue
                    rsv = c_repl.get(sv, sv)
                    if rsv in del_val_owner and self._abort(del_val_owner[rsv]):
                        changed = True

        # Verify pre-existing virtual objects live across a non-cut `Resumed` block are neither mutated inside the
        # splice nor exposed to the resumed Python callee (which can mutate or capture identity via cold/guard exits).
        exposed_at_resumed = self._resumed_exposed_vids()
        for rblk, rvid in tr.vid_at_resumed:
            if rvid not in self.active or rblk in active_cut_preds or isinstance(rblk.term, Leave):
                continue
            mut_blks = tr.vid_mutated_blocks.get(rvid)
            mutated_in_splice = bool(mut_blks and any(not cfg.doms(mb, rblk) for mb in mut_blks))
            exposed_in_splice = rvid in exposed_at_resumed.get(rblk, ())
            if not mutated_in_splice and not exposed_in_splice:
                continue

            def_blk = vt.vid_def_block.get(rvid, vt.descs[rvid].alloc_block)
            reach_r: set[Block] = {rblk}
            work_r: list[Block] = [rblk]
            reached_def_blk = rblk is def_blk
            while work_r:
                cb = work_r.pop()
                for sb in cb.successors():
                    if sb is def_blk:
                        reached_def_blk = True
                        continue
                    if sb not in reach_r:
                        reach_r.add(sb)
                        work_r.append(sb)

            if self._vid_used_after_resumed(rvid, def_blk, reached_def_blk, reach_r, active_cut_preds):
                if self._abort(rvid, root=True):
                    changed = True

        return changed

    def _resumed_exposed_vids(self) -> dict[Block, set[VId]]:
        """
        Return `{rblk: {vid, ...}}` for virtual objects passed into a spliced call (via the caller's call window or
        any spliced `CalleeFrame`'s locals/stack/ctor_inst, including transitively nested virtuals) whose guard or
        cold exit can resume native execution at `rblk`.
        """

        cfg = self._cfg
        eff = self._effects
        exposed: dict[Block, set[VId]] = {}
        for b in cfg.order:
            for sn in eff.block_snaps.get(b, ()):
                eff_st = (
                    sn.rewind_state
                    if sn.rewind_state is not None else
                    (sn.op.state if sn.op is not None else term_state_of(sn.block.term))
                )
                if eff_st is None or eff_st.callee is None:
                    continue
                chain = eff_st.callee.chain()
                outermost = chain[0]
                rblk = outermost.resumed
                if not isinstance(rblk, Block):
                    continue

                base = max(0, len(eff_st.stack) - outermost.window)
                cand_vals: list[Value] = [e.value for e in eff_st.stack[base:]]
                for cf in chain:
                    for lv in cf.locals:
                        if lv is not None:
                            cand_vals.append(lv)
                    for ce in cf.stack:
                        cand_vals.append(ce.value)
                    if cf.ctor_inst is not None:
                        cand_vals.append(cf.ctor_inst)

                out_set = exposed.setdefault(rblk, set())
                work: list[tuple[VId, dict[FieldKey, FieldSlot]]] = []
                for cv in cand_vals:
                    if cv in sn.value_snaps:
                        svid, sfields = sn.value_snaps[cv]
                        if svid not in out_set:
                            out_set.add(svid)
                            work.append((svid, sfields))
                    elif cv in sn.nullable_snaps:
                        svid, _is_none, sfields = sn.nullable_snaps[cv]
                        if svid not in out_set:
                            out_set.add(svid)
                            work.append((svid, sfields))
                while work:
                    _pvid, flds = work.pop()
                    for sl in flds.values():
                        cvid = sl.vid
                        if cvid is not None and cvid not in out_set:
                            out_set.add(cvid)
                            nf = sn.nested_fields.get(cvid)
                            if nf is not None:
                                work.append((cvid, nf))
        return exposed

    def _vid_live_across_edge(self, rvid: VId, pred: Block, succ: Block) -> bool:
        eff = self._effects
        if pred not in eff.out_states:
            return False
        out_st = eff.edge_out_state_ro(pred, succ)
        seen: set[VId] = set()
        work: list[VId] = []

        def add_v(vid: VId | None) -> None:
            if vid is not None and vid not in seen:
                seen.add(vid)
                work.append(vid)

        for lb in out_st.locals_.values():
            add_v(lb.vid)
            if lb.nullable is not None:
                add_v(lb.nullable.vid)

        if pred in succ.preds:
            p_idx = succ.preds.index(pred)
            for phi in succ.phis:
                inc = phi.incoming[p_idx]
                add_v(out_st.aliases.get(inc))
                ne = out_st.nullables.get(inc)
                if ne is not None:
                    add_v(ne.vid)

        while work:
            cur = work.pop()
            if cur == rvid:
                return True
            ost = out_st.objects.get(cur)
            if ost is not None and ost.fields is not None:
                for sl in ost.fields.values():
                    add_v(sl.vid)
        return False

    def _vid_used_after_resumed(
            self,
            rvid: VId,
            def_blk: Block,
            reached_def_blk: bool,
            reach_r: set[Block],
            active_cut_preds: set[Block],
    ) -> bool:
        cfg = self._cfg
        vt = self._vtable
        eff = self._effects
        for rb in reach_r:
            if rb in active_cut_preds:
                continue
            if any(mr.vid == rvid for mr in eff.block_mats.get(rb, ())):
                return True
            if any(lem.vid == rvid for lem in eff.block_exit_mats.get(rb, ())):
                return True
            if any(
                fo.vid == rvid and not isinstance(fo.op, (Close, Release))
                for fo in eff.block_folds.get(rb, ())
            ):
                return True
            if any(rvid in src_vids for _, src_vids in eff.block_merge_couplings.get(rb, ())):
                return True
            if any(pr_vid == rvid for pr_vid, _, _, _, _ in eff.block_phi_rewrites.get(rb, ())):
                return True
            for sn_r in eff.block_snaps.get(rb, ()):
                if sn_r.rewind_state is not None:
                    continue
                if (
                    any(v_s == rvid for v_s, _ in sn_r.value_snaps.values()) or
                    any(v_p == rvid for v_p, _, _ in sn_r.pending_locals.values()) or
                    any(v_n == rvid for v_n, _, _ in sn_r.nullable_snaps.values()) or
                    rvid in sn_r.nested_fields
                ):
                    return True
            for sb in rb.successors():
                if (
                    ((sb in cfg.loops_raw and rb in cfg.loops_raw[sb]) or sb is def_blk) and
                    self._vid_live_across_edge(rvid, rb, sb)
                ):
                    return True

        # If `def_blk` itself is re-entered from `reach_r` (e.g. a loop whose header is `def_blk`), check any use
        # strictly before `alloc_op` (later ops in `def_blk` observe the newly allocated next-iteration instance).
        if reached_def_blk and def_blk not in reach_r and def_blk not in active_cut_preds:
            if any(rvid in src_vids for _, src_vids in eff.block_merge_couplings.get(def_blk, ())):
                return True
            if any(pr_vid == rvid for pr_vid, _, _, _, _ in eff.block_phi_rewrites.get(def_blk, ())):
                return True
            desc = vt.descs[rvid]
            alloc_idx = cfg.op_idx.get(desc.alloc_op) if desc.alloc_block is def_blk else None
            if alloc_idx is not None:
                for mr in eff.block_mats.get(def_blk, ()):
                    if (
                        mr.vid == rvid and
                        mr.before_op is not None and
                        cfg.op_idx.get(mr.before_op, alloc_idx) < alloc_idx
                    ):
                        return True
                for fo in eff.block_folds.get(def_blk, ()):
                    if (
                        fo.vid == rvid and
                        not isinstance(fo.op, (Close, Release)) and
                        cfg.op_idx.get(fo.op, alloc_idx) < alloc_idx
                    ):
                        return True
                for sn_r in eff.block_snaps.get(def_blk, ()):
                    if sn_r.rewind_state is not None or sn_r.op is None:
                        continue
                    if cfg.op_idx.get(sn_r.op, alloc_idx) < alloc_idx and (
                        any(v_s == rvid for v_s, _ in sn_r.value_snaps.values()) or
                        any(v_p == rvid for v_p, _, _ in sn_r.pending_locals.values()) or
                        any(v_n == rvid for v_n, _, _ in sn_r.nullable_snaps.values()) or
                        rvid in sn_r.nested_fields
                    ):
                        return True
        return False

    def _check_non_slot_and_snap_fields(
            self,
            active_cut_preds: set[Block],
            folded_active_ops: set[Op],
            active_alloc_set: set[Op],
            del_val_owner: dict[Value, VId],
    ) -> bool:
        cfg = self._cfg
        vt = self._vtable
        eff = self._effects
        changed = False

        # `VirtualRecord(ctor=None)` materializes `__slots__` and inline-values (`Py_TPFLAGS_INLINE_VALUES`) fields;
        # dict-bearing classes without inline split keys cannot materialize non-slot fields in cold snapshots.
        for vid_ns in list(self.active):
            desc_ns = vt.descs[vid_ns]
            if not (isinstance(desc_ns, AllocDesc) and desc_ns.cls.__dictoffset__ != 0):
                continue
            if _cls_has_inline_values(desc_ns.cls):
                continue

            needs_non_slot_vr = False
            for b_sn in cfg.order:
                if b_sn in active_cut_preds:
                    continue
                for sn_chk in eff.block_snaps.get(b_sn, ()):
                    if sn_chk.rewind_state is not None:
                        continue
                    if (
                        sn_chk.op is not None and
                        (sn_chk.op in folded_active_ops or sn_chk.op in active_alloc_set)
                    ):
                        continue
                    if (
                        any(v_s == vid_ns for v_s, _ in sn_chk.value_snaps.values()) or
                        any(v_p == vid_ns for v_p, _, _ in sn_chk.pending_locals.values()) or
                        any(v_n == vid_ns for v_n, _, _ in sn_chk.nullable_snaps.values()) or
                        vid_ns in sn_chk.nested_fields
                    ):
                        needs_non_slot_vr = True
                        break
                if needs_non_slot_vr:
                    break

            if needs_non_slot_vr and self._abort(vid_ns, root=True):
                changed = True

        # Verify no active `SnapshotReq` field slot references a deleted value (unless covered by an active nested vid).
        for b_sn in cfg.order:
            if b_sn in active_cut_preds:
                continue
            for sn_chk in eff.block_snaps.get(b_sn, ()):
                if (
                    sn_chk.op is not None and
                    (sn_chk.op in folded_active_ops or sn_chk.op in active_alloc_set)
                ):
                    continue

                slot_groups: list[tuple[VId, dict[ta.Any, ta.Any]]] = [
                    (v_s, flds) for v_s, flds in sn_chk.value_snaps.values() if v_s in self.active
                ]
                slot_groups.extend(
                    (v_p, flds) for v_p, flds, _ in sn_chk.pending_locals.values() if v_p in self.active
                )
                slot_groups.extend(
                    (v_n, flds) for v_n, _, flds in sn_chk.nullable_snaps.values() if v_n in self.active
                )
                slot_groups.extend(
                    (v_nf, flds) for v_nf, flds in sn_chk.nested_fields.items() if v_nf in self.active
                )

                for _, flds in slot_groups:
                    for sl in flds.values():
                        if sl.vid is not None and sl.vid in self.active and sl.vid in sn_chk.nested_fields:
                            continue
                        if sl.val in del_val_owner and self._abort(del_val_owner[sl.val]):
                            changed = True

        return changed

    def _check_kept_op_refs(
            self,
            op: Op,
            del_val_owner: dict[Value, VId],
            stripped_rel_args: dict[Op, set[Value]],
            rewritten_arg_pairs: set[tuple[Op, int]],
            snap_by_op: dict[Op, SnapshotReq],
    ) -> bool:
        changed = False
        s_rel = stripped_rel_args.get(op)
        for ai, a in enumerate(op.args):
            if s_rel is not None and a in s_rel:
                continue
            if a in del_val_owner and (op, ai) not in rewritten_arg_pairs:
                if self._abort(del_val_owner[a]):
                    changed = True

        if op.state is not None:
            sn_op = snap_by_op.get(op)
            eff_op_st = (
                sn_op.rewind_state
                if (sn_op is not None and sn_op.rewind_state is not None) else op.state
            )
            for sv in eff_op_st.values():
                if sv not in del_val_owner:
                    continue
                bad_vid = del_val_owner[sv]
                if bad_vid not in self.active:
                    continue
                covered = (
                    sn_op is not None and
                    (
                        sv in sn_op.value_snaps or
                        sv in sn_op.nullable_snaps or
                        sv in sn_op.escaped_val_repl or
                        sv in sn_op.strip_drops
                    )
                )
                if not covered and self._abort(bad_vid):
                    changed = True

        return changed

    def _check_kept_block_refs(
            self,
            active_cut_preds: set[Block],
            active_dead_phis: set[Phi],
            active_phi_rewrites: set[tuple[Phi, Block]],
            active_term_rewrites: set[Block],
            folded_active_ops: set[Op],
            active_alloc_set: set[Op],
            stripped_rel_args: dict[Op, set[Value]],
            rewritten_arg_pairs: set[tuple[Op, int]],
            snap_by_op: dict[Op, SnapshotReq],
            snap_by_term: dict[Block, SnapshotReq],
            del_val_owner: dict[Value, VId],
    ) -> bool:
        cfg = self._cfg
        tr = self._tracker
        eff = self._effects
        changed = False

        for b in cfg.order:
            if b in active_cut_preds:
                cut = tr.resumed_cuts[b]
                kept_cut_ops = b.ops[:cut.cut_idx] if cut.mode == 'cut' else b.ops
                for op in kept_cut_ops:
                    if op in active_alloc_set or op in folded_active_ops:
                        continue
                    if self._check_kept_op_refs(op, del_val_owner, stripped_rel_args, rewritten_arg_pairs, snap_by_op):
                        changed = True

                if cut.prefix_ops and b in cut.b_join.preds:
                    c_idx_p = cut.b_join.preds.index(b)
                    c_repl_p: dict[Value, Value] = {q: q.incoming[c_idx_p] for q in cut.b_join.phis}
                    for pop in cut.prefix_ops:
                        for a in pop.args:
                            ra = c_repl_p.get(a, a)
                            if ra in del_val_owner and self._abort(del_val_owner[ra]):
                                changed = True
                        if pop.state is not None:
                            for sv in pop.state.values():
                                rsv = c_repl_p.get(sv, sv)
                                if rsv in del_val_owner and self._abort(del_val_owner[rsv]):
                                    changed = True
                continue

            for phi in b.phis:
                if phi in active_dead_phis:
                    continue
                for pi, p_in in enumerate(b.preds):
                    if p_in in active_cut_preds or (phi, p_in) in active_phi_rewrites:
                        continue
                    inc_v = phi.incoming[pi]
                    if inc_v in del_val_owner and self._abort(del_val_owner[inc_v]):
                        changed = True

            for op in b.ops:
                if op in active_alloc_set or op in folded_active_ops:
                    continue
                if self._check_kept_op_refs(op, del_val_owner, stripped_rel_args, rewritten_arg_pairs, snap_by_op):
                    changed = True

            for fo in eff.block_folds.get(b, ()):
                if fo.vid is None or fo.vid not in self.active:
                    continue
                for ev in _iter_fold_extra_values(fo.extra):
                    if ev in del_val_owner and self._abort(del_val_owner[ev]):
                        changed = True

            term = b.term
            if term is not None:
                if b not in active_term_rewrites:
                    if isinstance(term, Return):
                        term_val_ops: tuple[Value, ...] = (term.value,)
                    elif isinstance(term, Branch):
                        term_val_ops = (term.cond,)
                    else:
                        term_val_ops = ()
                    for tv in term_val_ops:
                        if tv in del_val_owner and self._abort(del_val_owner[tv]):
                            changed = True

                tstate = term_state_of(term)
                if tstate is not None:
                    sn_t = snap_by_term.get(b)
                    eff_t_st = sn_t.rewind_state if (sn_t is not None and sn_t.rewind_state is not None) else tstate
                    for sv in eff_t_st.values():
                        if sv not in del_val_owner:
                            continue
                        bad_vid = del_val_owner[sv]
                        if bad_vid not in self.active:
                            continue
                        covered_t = (
                            sn_t is not None and
                            (
                                sv in sn_t.value_snaps or
                                sv in sn_t.nullable_snaps or
                                sv in sn_t.escaped_val_repl or
                                sv in sn_t.strip_drops
                            )
                        )
                        if not covered_t and self._abort(bad_vid):
                            changed = True

            # If any SnapshotReq for an active vid references an aborted nested vid, abort outer vid.
            for snap in eff.block_snaps.get(b, ()):
                for vid, fields in snap.value_snaps.values():
                    if vid in self.active and any(sl.vid is not None and sl.vid not in self.active for sl in fields.values()):  # noqa: E501
                        if self._abort(vid):
                            changed = True
                for vid, fields, _ in snap.pending_locals.values():
                    if vid in self.active and any(sl.vid is not None and sl.vid not in self.active for sl in fields.values()):  # noqa: E501
                        if self._abort(vid):
                            changed = True
                for vid, _, fields in snap.nullable_snaps.values():
                    if vid in self.active and any(sl.vid is not None and sl.vid not in self.active for sl in fields.values()):  # noqa: E501
                        if self._abort(vid):
                            changed = True

        return changed

    def _val_doms_at(self, v: Value | None, use_blk: Block, active_cuts: list[ResumedCut]) -> bool:
        if v is None:
            return True
        cfg = self._cfg
        db = cfg.def_block.get(v)
        if db is None or cfg.doms(db, use_blk):
            return True
        for cut in active_cuts:
            if (
                len(cut.b_join.preds) == 2 and
                cfg.doms(cut.b_join, use_blk) and
                cfg.doms(db, cut.b_join.preds[cut.hot_idx])
            ):
                return True
        return False

    def _check_aborted_resumed_cut_dominance(self) -> bool:
        """
        If any speculative `ResumedCut` was aborted, its hot predecessor no longer dominates `cut.b_join`. Abort any
        active `vid` whose recorded effects at `use_blk` reference an SSA value that no longer dominates `use_blk`
        (cascading cleanly to `analyze_graph`'s next round without the aborted cut).
        """

        cfg = self._cfg
        tr = self._tracker
        eff = self._effects
        if not tr.resumed_cuts:
            return False
        active_cuts: list[ResumedCut] = []
        has_aborted = False
        for cut in tr.resumed_cuts.values():
            if self._cut_active(cut):
                active_cuts.append(cut)
            else:
                has_aborted = True
        if not has_aborted:
            return False

        changed = False
        for b in cfg.order:
            for mr in eff.block_mats.get(b, ()):
                if mr.vid in self.active and any(
                    not self._val_doms_at(sl.val, b, active_cuts)
                    for sl in mr.fields.values()
                ):
                    if self._abort(mr.vid):
                        changed = True

            for fo in eff.block_folds.get(b, ()):
                if fo.vid is not None and fo.vid in self.active and (
                    not self._val_doms_at(fo.val, b, active_cuts) or
                    any(not self._val_doms_at(ev, b, active_cuts) for ev in _iter_fold_extra_values(fo.extra))
                ):
                    if self._abort(fo.vid):
                        changed = True

            for lem in eff.block_exit_mats.get(b, ()):
                if lem.vid in self.active and (
                    not self._val_doms_at(lem.live_flag, b, active_cuts) or
                    any(not self._val_doms_at(sl.val, b, active_cuts) for sl in lem.fields.values())
                ):
                    if self._abort(lem.vid):
                        changed = True

            for cap_vid, _, _, raw_v, _ in eff.block_captures.get(b, ()):
                if cap_vid in self.active and not self._val_doms_at(raw_v, b, active_cuts):
                    if self._abort(cap_vid):
                        changed = True

            for rw_vid, _, _, nv in eff.block_arg_rewrites.get(b, ()):
                if rw_vid is not None and rw_vid in self.active and not self._val_doms_at(nv, b, active_cuts):
                    if self._abort(rw_vid):
                        changed = True

            for t_vid, _, nv, _ in eff.block_term_rewrites.get(b, ()):
                if t_vid is not None and t_vid in self.active and not self._val_doms_at(nv, b, active_cuts):
                    if self._abort(t_vid):
                        changed = True

            for sn in eff.block_snaps.get(b, ()):
                for v_s, flds in sn.value_snaps.values():
                    if v_s in self.active and any(
                        not self._val_doms_at(sl.val, b, active_cuts) for sl in flds.values()
                    ):
                        if self._abort(v_s):
                            changed = True
                for v_p, flds, lf in sn.pending_locals.values():
                    if v_p in self.active and (
                        not self._val_doms_at(lf, b, active_cuts) or
                        any(not self._val_doms_at(sl.val, b, active_cuts) for sl in flds.values())
                    ):
                        if self._abort(v_p):
                            changed = True
                for v_n, is_n, flds in sn.nullable_snaps.values():
                    if v_n in self.active and (
                        not self._val_doms_at(is_n, b, active_cuts) or
                        any(not self._val_doms_at(sl.val, b, active_cuts) for sl in flds.values())
                    ):
                        if self._abort(v_n):
                            changed = True
                for v_nf, flds in sn.nested_fields.items():
                    if v_nf in self.active and any(
                        not self._val_doms_at(sl.val, b, active_cuts) for sl in flds.values()
                    ):
                        if self._abort(v_nf):
                            changed = True

        return changed

    def _propagate_aborts(self) -> None:
        cfg = self._cfg
        vt = self._vtable
        tr = self._tracker
        eff = self._effects
        changed = True
        while changed:
            changed = self._propagate_couplings_and_placeholders()
            if self._check_aborted_resumed_cut_dominance():
                changed = True

            rewritten_arg_pairs: set[tuple[Op, int]] = {
                (rw_op, ai)
                for b in cfg.order
                for rw_vid, rw_op, ai, _ in eff.block_arg_rewrites.get(b, ())
                if rw_vid is None or rw_vid in self.active
            }
            active_phi_rewrites: set[tuple[Phi, Block]] = {
                (ir_phi, pred_blk)
                for b in cfg.order
                for p_vid, ir_phi, pred_blk, _, _ in eff.block_phi_rewrites.get(b, ())
                if p_vid in self.active
            }
            active_term_rewrites: set[Block] = {
                tblk
                for b in cfg.order
                for t_vid, tblk, _, _ in eff.block_term_rewrites.get(b, ())
                if t_vid is None or t_vid in self.active
            }
            active_cut_preds: set[Block] = {
                p_cold for p_cold, cut in tr.resumed_cuts.items() if self._cut_active(cut)
            }

            del_val_owner, active_dead_phis = self._build_deleted_value_owners()
            if self._check_borrows_resumed_and_mutations(active_cut_preds, del_val_owner):
                changed = True

            stripped_rel_args: dict[Op, set[Value]] = {}
            folded_active_ops: set[Op] = set()
            for b in cfg.order:
                for fo in eff.block_folds.get(b, ()):
                    if fo.kind == 'strip_release':
                        kept_s = {
                            a
                            for a in fo.strip_args
                            if a not in fo.strip_arg_vids or fo.strip_arg_vids[a] in self.active
                        }
                        if kept_s:
                            stripped_rel_args[fo.op] = kept_s
                            if fo.op.args and fo.op.args[0] in kept_s:
                                folded_active_ops.add(fo.op)
                    elif fo.vid is None or fo.vid in self.active:
                        folded_active_ops.add(fo.op)

            snap_by_op: dict[Op, SnapshotReq] = {}
            snap_by_term: dict[Block, SnapshotReq] = {}
            for b in cfg.order:
                for sn in eff.block_snaps.get(b, ()):
                    if sn.op is not None:
                        snap_by_op[sn.op] = sn
                    else:
                        snap_by_term[b] = sn

            active_alloc_set: set[Op] = {
                vt.descs[vid].alloc_op
                for vid in self.active
                if not getattr(vt.descs[vid], 'from_call', False)
            }
            if self._check_non_slot_and_snap_fields(active_cut_preds, folded_active_ops, active_alloc_set, del_val_owner):  # noqa: E501
                changed = True
            if self._check_kept_block_refs(
                active_cut_preds,
                active_dead_phis,
                active_phi_rewrites,
                active_term_rewrites,
                folded_active_ops,
                active_alloc_set,
                stripped_rel_args,
                rewritten_arg_pairs,
                snap_by_op,
                snap_by_term,
                del_val_owner,
            ):
                changed = True

    ##
    # Phase 3: Assemble filtered PeaPlan

    def _filter_snap(self, sn: SnapshotReq) -> SnapshotReq | None:
        eff = self._effects
        active = self.active
        vsnaps = {k: v for k, v in sn.value_snaps.items() if v[0] in active}
        plocs = {k: v for k, v in sn.pending_locals.items() if v[0] in active}
        nsnaps = {k: v for k, v in sn.nullable_snaps.items() if v[0] in active}
        nfields = {k: v for k, v in sn.nested_fields.items() if k in active}
        sdrops = {
            v for v in sn.strip_drops
            if v not in sn.strip_drop_vids or sn.strip_drop_vids[v] in active
        }
        erepl = {
            k: v for k, v in sn.escaped_val_repl.items()
            if (
                (k not in sn.escaped_val_vids or sn.escaped_val_vids[k] in active) and
                (
                    (v not in eff.placeholders) or
                    (isinstance(ph_o := eff.placeholders[v], MatRequest) and ph_o.vid in active) or
                    (isinstance(ph_o, SyntheticPhi) and (ph_o.vid is None or ph_o.vid in active))
                )
            )
        }
        if vsnaps or plocs or nsnaps or erepl or sdrops or sn.rewind_state is not None:
            return SnapshotReq(
                block=sn.block,
                op=sn.op,
                value_snaps=vsnaps,
                pending_locals=plocs,
                nullable_snaps=nsnaps,
                nested_fields=nfields,
                escaped_val_repl=erepl,
                rewind_state=sn.rewind_state,
                extra_drops=sn.extra_drops,
                strip_drops=sdrops,
            )
        return None

    def _assemble_plan(self) -> None:
        cfg = self._cfg
        tr = self._tracker
        eff = self._effects
        plan = self.plan
        active = self.active

        for b in cfg.order:
            for sp in eff.block_phis.get(b, ()):
                if sp.vid is None or sp.vid in active:
                    plan.synth_phis.append(sp)

            for mr in eff.block_mats.get(b, ()):
                if mr.vid in active:
                    if mr.mat_snap is not None:
                        mr.mat_snap = self._filter_snap(mr.mat_snap)
                    plan.mat_requests.append(mr)

            for fo in eff.block_folds.get(b, ()):
                if fo.kind == 'strip_release':
                    kept_strip = {
                        a for a in fo.strip_args
                        if a not in fo.strip_arg_vids or fo.strip_arg_vids[a] in active
                    }
                    if kept_strip:
                        plan.folds.append(FoldOp(
                            block=fo.block,
                            op=fo.op,
                            kind='strip_release',
                            vid=fo.vid,
                            strip_args=kept_strip,
                        ))
                elif fo.vid is None or fo.vid in active:
                    plan.folds.append(fo)

            for sn in eff.block_snaps.get(b, ()):
                fsn = self._filter_snap(sn)
                if fsn is not None:
                    # A `Resumed` block being cut to `Leave` is only entered after the spliced call's deopt
                    # already flushed all live virtual locals to `frame->localsplus`; never re-flush stale
                    # `pending_locals` snapshots inside it.
                    if b in tr.resumed_cuts and self._cut_active(tr.resumed_cuts[b]) and fsn.pending_locals:
                        fsn = SnapshotReq(
                            block=fsn.block,
                            op=fsn.op,
                            value_snaps=fsn.value_snaps,
                            pending_locals={},
                            nullable_snaps=fsn.nullable_snaps,
                            nested_fields=fsn.nested_fields,
                            escaped_val_repl=fsn.escaped_val_repl,
                            rewind_state=fsn.rewind_state,
                            extra_drops=fsn.extra_drops,
                            strip_drops=fsn.strip_drops,
                        )
                        if not (
                            fsn.value_snaps or
                            fsn.nullable_snaps or
                            fsn.escaped_val_repl or
                            fsn.strip_drops or
                            fsn.rewind_state is not None
                        ):
                            continue
                    plan.snapshots.append(fsn)

            for cap in eff.block_captures.get(b, ()):
                if cap[0] in active:
                    plan.field_captures.append(cap)

            for rel in eff.block_releases.get(b, ()):
                if rel[0] in active:
                    plan.field_releases.append(rel)

            for ar in eff.block_arg_rewrites.get(b, ()):
                if ar[0] is None or ar[0] in active:
                    plan.op_arg_rewrites.append(ar)

            for tr_w in eff.block_term_rewrites.get(b, ()):
                if tr_w[0] is None or tr_w[0] in active:
                    plan.term_val_rewrites.append(tr_w)

            for pr in eff.block_phi_rewrites.get(b, ()):
                if pr[0] in active:
                    plan.phi_inc_rewrites.append(pr)

            for dp in eff.block_dead_phis.get(b, ()):
                if dp[0] in active:
                    plan.dead_ir_phis.append(dp)

        for cut in tr.resumed_cuts.values():
            if self._cut_active(cut):
                plan.resumed_cuts.append(cut)

        for s_vid, s_op in tr.stolen_scalar_box_loads:
            if s_vid in active:
                plan.stolen_scalar_box_loads.add(s_op)

    def run(self) -> PeaPlan:
        self._select_initial_active()
        self._propagate_aborts()
        self.plan.active_vids = self.active
        if not self.active:
            return self.plan
        self._assemble_plan()
        return self.plan


def finalize_plan(
        cfg: PeaCfgIndex,
        vtable: VirtualObjectTable,
        tracker: PeaEscapeTracker,
        effects: PeaEffectLog,
) -> PeaPlan:
    return _PlanFinalizer(cfg, vtable, tracker, effects).run()
