"""Plan finalization, benefit pruning, and universal `VId`-ownership abort-propagation fixpoint for PEA."""
import typing as ta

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
from .effects import FoldOp
from .effects import MatRequest
from .effects import PeaPlan
from .effects import SnapshotReq
from .effects import SyntheticPhi
from .model import AllocDesc
from .model import VId


if ta.TYPE_CHECKING:
    from .analysis import _Analyzer


##


def finalize_plan(ana: _Analyzer) -> PeaPlan:
    plan = PeaPlan(
        descs=dict(ana.descs),
        placeholders=dict(ana.placeholders),
        unwrapped_boxes=dict(ana.unwrapped_boxes),
    )

    # Precompute transitive derived-vid family for each vid (compatible merges / nullables)
    derived_children: dict[VId, list[VId]] = {}
    for d_vid, s_vids in ana.coupled_vids:
        for src_v in s_vids:
            derived_children.setdefault(src_v, []).append(d_vid)

    def _vid_family(root: VId) -> set[VId]:
        fam = {root}
        stk = [root]
        while stk:
            cur_v = stk.pop()
            for ch_v in derived_children.get(cur_v, ()):
                if ch_v not in fam:
                    fam.add(ch_v)
                    stk.append(ch_v)
        return fam

    # Collect all candidate vids that actually achieved a win (not aborted, not trivially escaping in def block
    # with zero folds!)
    active: set[VId] = set()
    for vid, desc in ana.descs.items():
        if vid in ana.never_virtual_vids:
            plan.aborted_vids.add(vid)
            continue
        # If `vid` borrowed a local-backed value without `Dup`, verify the backing local is never overwritten
        # while `vid` (or any derived compatible-merge/nullable vid) is still virtual!
        if vid in ana.vid_borrowed_locals:
            fam = _vid_family(vid)
            borrow_ok = True
            for lidx_b, _, _, _, _ in ana.vid_borrowed_locals[vid]:
                for wb in ana.local_write_blocks.get(lidx_b, ()):
                    in_st = ana.in_states.get(wb)
                    if in_st is None:
                        continue
                    if any(
                        ((ost_w := in_st.objects.get(fv)) is not None and ost_w.kind == 'virtual') or
                        any(ne.vid == fv for ne in in_st.nullables.values()) or
                        any(lb.vid == fv for lb in in_st.locals_.values())
                        for fv in fam
                    ):
                        borrow_ok = False
                        break
                if not borrow_ok:
                    break
            if not borrow_ok:
                plan.aborted_vids.add(vid)
                continue
        # Any vid holding potentially-finalizable (non-nofin) captured fields MUST be explicitly released at its
        # original Release/Close site(s) along every normal return path (and never materialized or double-released)!
        proven_nofin = ana.vid_proven_nofin_caps.get(vid, ())
        rem_dtor_caps = [c for c in ana.vid_dtor_caps.get(vid, ()) if c not in proven_nofin]
        if rem_dtor_caps:
            has_any_mat_d = any(
                mr.vid == vid
                for b in ana.order
                for mr in ana.block_mats.get(b, ())
            )
            rel_blks = ana.vid_dtor_rel_blocks.get(vid)
            dtor_ok = False
            if rel_blks and not has_any_mat_d:
                # 1. Verify no normal Return/Yield/Send path from `desc.alloc_block` bypasses `rel_blks`.
                dtor_ok = True
                seen_d: set[Block] = {desc.alloc_block}
                work_d: list[Block] = [desc.alloc_block]
                while work_d and dtor_ok:
                    cur_d = work_d.pop()
                    if cur_d in rel_blks:
                        continue
                    t_d = cur_d.term
                    if isinstance(t_d, (Return, Yield, Send)):
                        dtor_ok = False
                        break
                    if isinstance(t_d, (Leave, Raise)) or t_d is None:
                        continue
                    for s_d in t_d.successors():
                        if s_d not in seen_d:
                            seen_d.add(s_d)
                            work_d.append(s_d)
                # 2. Verify no `rel_blk` can reach another `rel_blk` within the same allocation lifetime
                # (stopping at `desc.alloc_block` so loop back-edges to a fresh iteration aren't flagged).
                if dtor_ok and len(rel_blks) > 1:
                    for rb in rel_blks:
                        seen_r: set[Block] = set()
                        work_r = list(rb.successors())
                        while work_r and dtor_ok:
                            cur_r = work_r.pop()
                            if cur_r is desc.alloc_block:
                                continue

                            if cur_r in rel_blks:
                                dtor_ok = False
                                break

                            if cur_r not in seen_r:
                                seen_r.add(cur_r)
                                work_r.extend(cur_r.successors())
            if not dtor_ok:
                plan.aborted_vids.add(vid)
                continue
        if ana.escaped_at_def_only.get(vid, False) and vid not in ana.folded_vids:
            plan.aborted_vids.add(vid)
            continue
        # Skip pointless churn: if `vid` is materialized right back in its own `alloc_block` (at a single
        # `MatRequest` in `alloc_block`) and folded NO reads/guards/tuple2 ops (only init stores/StoreLocal/Dup!),
        # aborting `vid` keeps the original allocation untouched and prevents multi-round ping-pong.
        vid_mats = [
            mr
            for b in ana.order
            for mr in ana.block_mats.get(b, ())
            if mr.vid == vid
        ]
        # Never re-materialize a pre-existing virtual object inside a `Resumed` block (the interpreter already
        # materialized it before `Resumed` ran, so emitting `AllocInstance` + `StoreLocal` overwrites it!).
        if any(mr.block in ana.resumed_blocks and mr.block is not desc.alloc_block for mr in vid_mats):
            plan.aborted_vids.add(vid)
            continue
        has_mat_in_alloc = any(mr.block is desc.alloc_block for mr in vid_mats)
        has_meaningful_fold = any(
            fo.vid == vid and (
                fo.kind != 'delete' or
                not isinstance(fo.op, (StoreField, StoreMember, StoreLocal, SwapLocal, Dup))
            )
            for b in ana.order
            for fo in ana.block_folds.get(b, ())
        )
        if has_mat_in_alloc and not has_meaningful_fold:
            plan.aborted_vids.add(vid)
            continue
        has_mat_elsewhere = any(
            mr.block is not desc.alloc_block or mr.before_op is not None
            for mr in vid_mats
        )
        if vid in ana.folded_vids or not vid_mats or has_mat_elsewhere:
            active.add(vid)
        else:
            plan.aborted_vids.add(vid)

    plan.root_aborted_vids.update(plan.aborted_vids)

    # Precompute placeholder -> owning VId map (`MatRequest`, `SyntheticPhi`, and `Dup` capture placeholders)
    ph_owner: dict[Value, VId] = {
        ph: src_rec.vid
        for ph, src_rec in ana.placeholders.items()
        if src_rec.vid is not None
    } | {
        cap_ph: c_vid
        for b in ana.order
        for c_vid, _, _, _, cap_ph in ana.block_captures.get(b, ())
        if cap_ph.number < 0
    }

    def _val_has_dead_ph(v: Value | None) -> bool:
        if v is None:
            return False
        if v in ph_owner and ph_owner[v] not in active:
            return True
        if isinstance(v, Op):
            return any(a in ph_owner and ph_owner[a] not in active for a in v.args)
        return False

    # Universal abort-propagation fixpoint:
    # 1. Coupled derived vids (compatible merges / nullables) abort if any source vid aborted.
    # 2. If any active vid's effects reference a placeholder owned by an aborted vid -> abort that vid too.
    # 3. If an active vid's snapshot references an inactive nested vid -> abort outer vid.
    # 4. If any KEPT op, KEPT IR Phi, or KEPT terminator references a deleted value owned by an active `vid`
    #    (in args, Phi incoming, terminator operands, or `state` without a covering `SnapshotReq`) -> abort `vid`!
    changed = True
    while changed:
        changed = False
        for derived_vid, src_vids in ana.coupled_vids:
            if derived_vid in active and any(sv not in active for sv in src_vids):
                active.discard(derived_vid)
                plan.aborted_vids.add(derived_vid)
                changed = True

        for b in ana.order:
            for derived_vid, src_vids in ana.block_merge_couplings.get(b, ()):
                if derived_vid in active and any(sv not in active for sv in src_vids):
                    active.discard(derived_vid)
                    plan.aborted_vids.add(derived_vid)
                    changed = True

                elif derived_vid not in active:
                    for src_v in src_vids:
                        if src_v in active:
                            active.discard(src_v)
                            plan.aborted_vids.add(src_v)
                            changed = True

        # Abort any active vid whose effects depend on a placeholder belonging to an aborted vid!
        for b in ana.order:
            for mr in ana.block_mats.get(b, ()):
                if mr.vid in active and any(_val_has_dead_ph(sl.val) for sl in mr.fields.values()):
                    active.discard(mr.vid)
                    plan.aborted_vids.add(mr.vid)
                    changed = True

            for fo in ana.block_folds.get(b, ()):
                if fo.vid is not None and fo.vid in active and _val_has_dead_ph(fo.val):
                    active.discard(fo.vid)
                    plan.aborted_vids.add(fo.vid)
                    changed = True

            for sp in ana.block_phis.get(b, ()):
                if sp.vid is not None and sp.vid in active and any(_val_has_dead_ph(iv) for _, iv in sp.incoming):
                    active.discard(sp.vid)
                    plan.aborted_vids.add(sp.vid)
                    changed = True

            for lem in ana.block_exit_mats.get(b, ()):
                if lem.vid in active and (
                    _val_has_dead_ph(lem.live_flag) or
                    any(_val_has_dead_ph(sl.val) for sl in lem.fields.values())
                ):
                    active.discard(lem.vid)
                    plan.aborted_vids.add(lem.vid)
                    changed = True

            for sn in ana.block_snaps.get(b, ()):
                for v_s, flds in sn.value_snaps.values():
                    if v_s in active and any(_val_has_dead_ph(sl.val) for sl in flds.values()):
                        active.discard(v_s)
                        plan.aborted_vids.add(v_s)
                        changed = True

                for v_p, flds, lf in sn.pending_locals.values():
                    if (
                        v_p in active and
                        (_val_has_dead_ph(lf) or any(_val_has_dead_ph(sl.val) for sl in flds.values()))
                    ):
                        active.discard(v_p)
                        plan.aborted_vids.add(v_p)
                        changed = True

                for v_n, is_n, flds in sn.nullable_snaps.values():
                    if (
                        v_n in active and
                        (_val_has_dead_ph(is_n) or any(_val_has_dead_ph(sl.val) for sl in flds.values()))
                    ):
                        active.discard(v_n)
                        plan.aborted_vids.add(v_n)
                        changed = True

                for v_nf, flds in sn.nested_fields.items():
                    if v_nf in active and any(_val_has_dead_ph(sl.val) for sl in flds.values()):
                        active.discard(v_nf)
                        plan.aborted_vids.add(v_nf)
                        changed = True

            for rw_vid, _, _, nv in ana.block_arg_rewrites.get(b, ()):
                if rw_vid is not None and rw_vid in active and _val_has_dead_ph(nv):
                    active.discard(rw_vid)
                    plan.aborted_vids.add(rw_vid)
                    changed = True

            for t_vid, _, nv, _ in ana.block_term_rewrites.get(b, ()):
                if t_vid is not None and t_vid in active and _val_has_dead_ph(nv):
                    active.discard(t_vid)
                    plan.aborted_vids.add(t_vid)

                    changed = True
            for p_vid, _, _, nv, _ in ana.block_phi_rewrites.get(b, ()):
                if p_vid in active and _val_has_dead_ph(nv):
                    active.discard(p_vid)
                    plan.aborted_vids.add(p_vid)
                    changed = True

        rewritten_arg_pairs: set[tuple[Op, int]] = {
            (rw_op, ai)
            for b in ana.order
            for rw_vid, rw_op, ai, _ in ana.block_arg_rewrites.get(b, ())
            if rw_vid is None or rw_vid in active
        }

        active_phi_rewrites: set[tuple[Phi, Block]] = {
            (ir_phi, pred_blk)
            for b in ana.order
            for p_vid, ir_phi, pred_blk, _, _ in ana.block_phi_rewrites.get(b, ())
            if p_vid in active
        }

        active_term_rewrites: set[Block] = {
            tblk
            for b in ana.order
            for t_vid, tblk, _, _ in ana.block_term_rewrites.get(b, ())
            if t_vid is None or t_vid in active
        }

        active_cut_preds: set[Block] = {
            p_cold for p_cold, cut in ana.resumed_cuts.items() if cut.vid in active
        }

        # Build current map: deleted/unreplaced SSA value -> owning active vid
        del_val_owner: dict[Value, VId] = {}
        for vid in active:
            desc = ana.descs[vid]
            del_val_owner[desc.alloc_op] = vid

        active_dead_phis: set[Phi] = set()
        for b in ana.order:
            for fo in ana.block_folds.get(b, ()):
                if fo.vid is not None and fo.vid in active:
                    if fo.kind == 'delete':
                        del_val_owner[fo.op] = fo.vid

                    elif fo.kind == 'nested_alias':
                        inner_vid = fo.extra[0]
                        if inner_vid in active:
                            del_val_owner[fo.op] = fo.vid

            for dp_vid, _, dp_phi in ana.block_dead_phis.get(b, ()):
                if dp_vid in active:
                    del_val_owner[dp_phi] = dp_vid
                    active_dead_phis.add(dp_phi)

        for cut in ana.resumed_cuts.values():
            if cut.vid in active and len(cut.b_join.preds) == 2:
                del_val_owner[cut.join_phi] = cut.vid
                active_dead_phis.add(cut.join_phi)

        # Verify every local-backed borrow's backing `StoreLocal`/`SwapLocal` was NOT itself deleted!
        for b_vid in list(active):
            if b_vid in ana.vid_borrowed_locals:
                if any(sop_b in del_val_owner for _, _, sop_b, _, _ in ana.vid_borrowed_locals[b_vid]):
                    active.discard(b_vid)
                    plan.aborted_vids.add(b_vid)
                    changed = True

        # Verify no active `ResumedCut`'s `Leave` state references a deleted value owned by an active vid!
        for cut in ana.resumed_cuts.values():
            if cut.vid not in active:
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
                    if rsv in del_val_owner:
                        bad_vid = del_val_owner[rsv]

                        if bad_vid in active:
                            active.discard(bad_vid)
                            plan.aborted_vids.add(bad_vid)
                            changed = True

        # Verify pre-existing virtual objects live across a non-cut `Resumed` block are not mutated inside the
        # spliced call (which would leave `rblk` with stale pre-call virtual fields if the interpreter ran it!).
        for rblk, rvid in ana.vid_at_resumed:
            if rvid not in active or rblk in active_cut_preds or isinstance(rblk.term, Leave):
                continue

            mut_blks = ana.vid_mutated_blocks.get(rvid)
            if not mut_blks:
                continue

            # Check if `rvid` was mutated in any block reachable from the `branch` pred's other (spliced) arm
            # and NOT dominating `rblk` (i.e. inside the spliced call itself!).
            mutated_in_splice = any(not ana.doms(mb, rblk) for mb in mut_blks)
            if mutated_in_splice:
                reach_r: set[Block] = {rblk}
                work_r2: list[Block] = [rblk]
                while work_r2:
                    cb = work_r2.pop()
                    for sb in cb.successors():
                        if sb not in reach_r:
                            reach_r.add(sb)
                            work_r2.append(sb)

                used_after_resumed = False
                for rb in reach_r:
                    if rb in active_cut_preds:
                        continue

                    if any(mr.vid == rvid for mr in ana.block_mats.get(rb, ())):
                        used_after_resumed = True
                        break

                    if any(
                        fo.vid == rvid and not isinstance(fo.op, (Close, Release))
                        for fo in ana.block_folds.get(rb, ())
                    ):
                        used_after_resumed = True
                        break

                    for sn_r in ana.block_snaps.get(rb, ()):
                        if sn_r.rewind_state is not None:
                            continue
                        if (
                            any(v_s == rvid for v_s, _ in sn_r.value_snaps.values()) or
                            any(v_p == rvid for v_p, _, _ in sn_r.pending_locals.values()) or
                            any(v_n == rvid for v_n, _, _ in sn_r.nullable_snaps.values()) or
                            rvid in sn_r.nested_fields
                        ):
                            used_after_resumed = True
                            break

                    if used_after_resumed:
                        break

                if used_after_resumed:
                    active.discard(rvid)
                    plan.aborted_vids.add(rvid)
                    plan.root_aborted_vids.add(rvid)
                    changed = True

        # Map op -> set of args stripped by an active `strip_release` FoldOp
        stripped_rel_args: dict[Op, set[Value]] = {}
        folded_active_ops: set[Op] = set()

        for b in ana.order:
            for fo in ana.block_folds.get(b, ()):
                if fo.kind == 'strip_release':
                    kept_s = {
                        a
                        for a in fo.strip_args
                        if a not in fo.strip_arg_vids or fo.strip_arg_vids[a] in active
                    }
                    if kept_s:
                        stripped_rel_args[fo.op] = kept_s
                        if fo.op.args and fo.op.args[0] in kept_s:
                            # Entire Release will be deleted!
                            folded_active_ops.add(fo.op)

                elif fo.vid is None or fo.vid in active:
                    folded_active_ops.add(fo.op)

        # Map op / term-block -> SnapshotReq (if any) so we know which `state` values are covered
        snap_by_op: dict[Op, SnapshotReq] = {}
        snap_by_term: dict[Block, SnapshotReq] = {}
        for b in ana.order:
            for sn in ana.block_snaps.get(b, ()):
                if sn.op is not None:
                    snap_by_op[sn.op] = sn
                else:
                    snap_by_term[b] = sn

        active_alloc_set: set[Op] = {ana.descs[vid].alloc_op for vid in active}

        # `VirtualRecord(ctor=None)` only materializes `__slots__` offsets, not managed-dict inline values:
        # abort any non-slot `AllocDesc` that still requires a non-rewound `SnapshotReq` on a KEPT op/terminator!
        for vid_ns in list(active):
            desc_ns = ana.descs[vid_ns]
            if not (isinstance(desc_ns, AllocDesc) and desc_ns.cls.__dictoffset__ != 0):
                continue

            needs_non_slot_vr = False
            for b_sn in ana.order:
                if b_sn in active_cut_preds:
                    continue

                for sn_chk in ana.block_snaps.get(b_sn, ()):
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

            if needs_non_slot_vr:
                active.discard(vid_ns)
                plan.aborted_vids.add(vid_ns)
                plan.root_aborted_vids.add(vid_ns)
                changed = True

        # Verify no active `SnapshotReq` field slot references a deleted value (unless covered by an active nested vid!)
        for b_sn in ana.order:
            if b_sn in active_cut_preds:
                continue

            for sn_chk in ana.block_snaps.get(b_sn, ()):
                if (
                    sn_chk.op is not None and
                    (sn_chk.op in folded_active_ops or sn_chk.op in active_alloc_set)
                ):
                    continue

                slot_groups: list[tuple[VId, dict[ta.Any, ta.Any]]] = [
                    (v_s, flds) for v_s, flds in sn_chk.value_snaps.values() if v_s in active
                ]
                slot_groups.extend(
                    (v_p, flds) for v_p, flds, _ in sn_chk.pending_locals.values() if v_p in active
                )
                slot_groups.extend(
                    (v_n, flds) for v_n, _, flds in sn_chk.nullable_snaps.values() if v_n in active
                )
                slot_groups.extend(
                    (v_nf, flds) for v_nf, flds in sn_chk.nested_fields.items() if v_nf in active
                )

                for owner_vid, flds in slot_groups:
                    for sl in flds.values():
                        if sl.vid is not None and sl.vid in active and sl.vid in sn_chk.nested_fields:
                            continue

                        if sl.val in del_val_owner:
                            bad_vid = del_val_owner[sl.val]
                            if bad_vid in active:
                                active.discard(bad_vid)
                                plan.aborted_vids.add(bad_vid)
                                changed = True

                        elif owner_vid in active and sl.val in ana.placeholders:
                            pass  # placeholder deadness already checked above

        for b in ana.order:
            if b in active_cut_preds:
                # Cut `Resumed` blocks still retain their prefix ops (and cloned `cut.prefix_ops`),
                # so verify none of those kept ops reference a deleted value!
                cut = ana.resumed_cuts[b]
                kept_cut_ops = b.ops[:cut.cut_idx] if cut.mode == 'cut' else b.ops

                for op in kept_cut_ops:
                    if op in active_alloc_set or op in folded_active_ops:
                        continue

                    s_rel = stripped_rel_args.get(op)
                    for ai, a in enumerate(op.args):
                        if s_rel is not None and a in s_rel:
                            continue

                        if a in del_val_owner and (op, ai) not in rewritten_arg_pairs:
                            bad_vid = del_val_owner[a]
                            if bad_vid in active:
                                active.discard(bad_vid)
                                plan.aborted_vids.add(bad_vid)
                                changed = True

                    if op.state is not None:
                        sn_op = snap_by_op.get(op)
                        eff_op_st = (
                            sn_op.rewind_state
                            if (sn_op is not None and sn_op.rewind_state is not None) else op.state
                        )

                        for sv in eff_op_st.values():
                            if sv in del_val_owner:
                                bad_vid = del_val_owner[sv]
                                if bad_vid not in active:
                                    continue

                                covered = (
                                    sn_op is not None and (
                                        sv in sn_op.value_snaps or
                                        sv in sn_op.nullable_snaps or
                                        sv in sn_op.escaped_val_repl or
                                        sv in sn_op.strip_drops
                                    )
                                )

                                if not covered:
                                    active.discard(bad_vid)
                                    plan.aborted_vids.add(bad_vid)
                                    changed = True

                if cut.prefix_ops and b in cut.b_join.preds:
                    c_idx_p = cut.b_join.preds.index(b)
                    c_repl_p: dict[Value, Value] = {q: q.incoming[c_idx_p] for q in cut.b_join.phis}

                    for pop in cut.prefix_ops:
                        for a in pop.args:
                            ra = c_repl_p.get(a, a)
                            if ra in del_val_owner:
                                bad_vid = del_val_owner[ra]
                                if bad_vid in active:
                                    active.discard(bad_vid)
                                    plan.aborted_vids.add(bad_vid)
                                    changed = True

                        if pop.state is not None:
                            for sv in pop.state.values():
                                rsv = c_repl_p.get(sv, sv)
                                if rsv in del_val_owner:
                                    bad_vid = del_val_owner[rsv]
                                    if bad_vid in active:
                                        active.discard(bad_vid)
                                        plan.aborted_vids.add(bad_vid)
                                        changed = True
                continue

            # Check kept IR Phis on `b`
            for phi in b.phis:
                if phi in active_dead_phis:
                    continue

                for pi, p_in in enumerate(b.preds):
                    if p_in in active_cut_preds or (phi, p_in) in active_phi_rewrites:
                        continue

                    inc_v = phi.incoming[pi]
                    if inc_v in del_val_owner:
                        bad_vid = del_val_owner[inc_v]
                        if bad_vid in active:
                            active.discard(bad_vid)
                            plan.aborted_vids.add(bad_vid)
                            changed = True

            for op in b.ops:
                if op in active_alloc_set or op in folded_active_ops:
                    continue

                s_rel = stripped_rel_args.get(op)
                for ai, a in enumerate(op.args):
                    if s_rel is not None and a in s_rel:
                        continue

                    if a in del_val_owner and (op, ai) not in rewritten_arg_pairs:
                        bad_vid = del_val_owner[a]
                        if bad_vid in active:
                            active.discard(bad_vid)
                            plan.aborted_vids.add(bad_vid)
                            changed = True

                # Check effective `op.state` (using `rewind_state` if rewound!) for uncovered references!
                if op.state is not None:
                    sn_op = snap_by_op.get(op)
                    eff_op_st = (
                        sn_op.rewind_state
                        if (sn_op is not None and sn_op.rewind_state is not None) else op.state
                    )

                    for sv in eff_op_st.values():
                        if sv in del_val_owner:
                            bad_vid = del_val_owner[sv]
                            if bad_vid not in active:
                                continue

                            covered = (
                                sn_op is not None and (
                                    sv in sn_op.value_snaps or
                                    sv in sn_op.nullable_snaps or
                                    sv in sn_op.escaped_val_repl or
                                    sv in sn_op.strip_drops
                                )
                            )

                            if not covered:
                                active.discard(bad_vid)
                                plan.aborted_vids.add(bad_vid)
                                changed = True

            # Check kept terminator non-state operands & `term.state`!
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
                        if tv in del_val_owner:
                            bad_vid = del_val_owner[tv]
                            if bad_vid in active:
                                active.discard(bad_vid)
                                plan.aborted_vids.add(bad_vid)
                                changed = True

                tstate = term_state_of(term)
                if tstate is not None:
                    sn_t = snap_by_term.get(b)
                    eff_t_st = sn_t.rewind_state if (sn_t is not None and sn_t.rewind_state is not None) else tstate

                    for sv in eff_t_st.values():
                        if sv in del_val_owner:
                            bad_vid = del_val_owner[sv]
                            if bad_vid not in active:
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
                            if not covered_t:
                                active.discard(bad_vid)
                                plan.aborted_vids.add(bad_vid)
                                changed = True

            # If any SnapshotReq for an active vid references an aborted nested vid, abort outer vid
            for snap in ana.block_snaps.get(b, ()):
                for vid, fields in snap.value_snaps.values():
                    if vid in active:
                        for sl in fields.values():
                            if sl.vid is not None and sl.vid not in active:
                                active.discard(vid)
                                plan.aborted_vids.add(vid)
                                changed = True

                for vid, fields, _ in snap.pending_locals.values():
                    if vid in active:
                        for sl in fields.values():
                            if sl.vid is not None and sl.vid not in active:
                                active.discard(vid)
                                plan.aborted_vids.add(vid)
                                changed = True

                for vid, _, fields in snap.nullable_snaps.values():
                    if vid in active:
                        for sl in fields.values():
                            if sl.vid is not None and sl.vid not in active:
                                active.discard(vid)
                                plan.aborted_vids.add(vid)
                                changed = True

    plan.active_vids = active
    if not active:
        return plan

    def _filter_snap(sn: SnapshotReq) -> SnapshotReq | None:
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
                    (v not in ana.placeholders) or
                    (isinstance(ph_o := ana.placeholders[v], MatRequest) and ph_o.vid in active) or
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

    # Assemble effects in RPO order, filtering to active vids only
    for b in ana.order:
        for sp in ana.block_phis.get(b, ()):
            if sp.vid is None or sp.vid in active:
                plan.synth_phis.append(sp)

        for mr in ana.block_mats.get(b, ()):
            if mr.vid in active:
                if mr.mat_snap is not None:
                    mr.mat_snap = _filter_snap(mr.mat_snap)
                plan.mat_requests.append(mr)

        for fo in ana.block_folds.get(b, ()):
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

        for sn in ana.block_snaps.get(b, ()):
            fsn = _filter_snap(sn)
            if fsn is not None:
                plan.snapshots.append(fsn)

        for cap in ana.block_captures.get(b, ()):
            if cap[0] in active:
                plan.field_captures.append(cap)

        for rel in ana.block_releases.get(b, ()):
            if rel[0] in active:
                plan.field_releases.append(rel)

        for ar in ana.block_arg_rewrites.get(b, ()):
            if ar[0] is None or ar[0] in active:
                plan.op_arg_rewrites.append(ar)

        for tr in ana.block_term_rewrites.get(b, ()):
            if tr[0] is None or tr[0] in active:
                plan.term_val_rewrites.append(tr)

        for pr in ana.block_phi_rewrites.get(b, ()):
            if pr[0] in active:
                plan.phi_inc_rewrites.append(pr)

        for dp in ana.block_dead_phis.get(b, ()):
            if dp[0] in active:
                plan.dead_ir_phis.append(dp)

    for cut in ana.resumed_cuts.values():
        if cut.vid in active:
            plan.resumed_cuts.append(cut)

    for s_vid, s_op in ana.stolen_scalar_box_loads:
        if s_vid in active:
            plan.stolen_scalar_box_loads.add(s_op)

    return plan
